"""Player embeddings on top of Weng-Lin: per-player bias, teammate synergy, matchups, set network.

Same protocol as scripts/gbm_stack.py: production Weng-Lin runs once over the stream; each
half-year from 2023 on is predicted by models fit only on earlier non-legacy games, with the
Weng-Lin logit as an offset (learned scale). Every model also has the linear pregame-state
terms of gbm_stack's "linear" model. Keys are (player, role); a key not seen in training
gets a zero embedding, i.e. falls back to Weng-Lin + linear terms.

  linear             wl offset + w . features (blue - gold), the gbm_stack baseline
  + player bias      + sum over the team of a learned per-(player, role) scalar
  + synergy (FM)     + sum over teammate pairs <v_i, v_j>, v in R^k
  + matchups         + sum over blue i, gold j of <p_i, q_j> - <p_j, q_i>
  set network        team vector = sum_i phi(embedding_i, mu, sigma, log games, queen);
                     z += h(T_blue, T_gold) - h(T_gold, T_blue)

Each model is fit to convergence (full-batch L-BFGS); the embedding L2 strength is chosen on the
last 10% of the training games, then the model is refit on all of them (3 seeds averaged). --synthetic S replaces the outcomes with draws from
Weng-Lin + a planted teammate synergy whose per-game logit sd is S (a power check: can the
FM find synergy of that size with this much data?).

    KQ_CORPUS=1 python scripts/embed_stack.py
    KQ_CORPUS=1 python scripts/embed_stack.py --synthetic 0.3
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gbm_stack import collect, design  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import label, periods  # noqa: E402

torch.set_num_threads(2)
DIM = 8


class Model(nn.Module):
    def __init__(self, n_keys: int, n_feat: int, kind: str, dim: int = DIM):
        super().__init__()
        self.kind = kind
        self.scale = nn.Parameter(torch.ones(1))
        self.lin = nn.Linear(n_feat, 1, bias=False)
        nn.init.zeros_(self.lin.weight)
        if kind in ("bias", "fm", "matchup"):
            self.bias = nn.Embedding(n_keys, 1, padding_idx=0)
            nn.init.zeros_(self.bias.weight)
        if kind in ("fm", "matchup"):
            self.v = nn.Embedding(n_keys, dim, padding_idx=0)
            nn.init.normal_(self.v.weight, std=0.2)  # off the saddle at 0
        if kind == "matchup":
            self.p = nn.Embedding(n_keys, dim, padding_idx=0)
            self.q = nn.Embedding(n_keys, dim, padding_idx=0)
            nn.init.normal_(self.p.weight, std=0.2)
            nn.init.normal_(self.q.weight, std=0.2)
        if kind == "set":
            self.e = nn.Embedding(n_keys, dim, padding_idx=0)
            nn.init.normal_(self.e.weight, std=0.2)
            self.phi = nn.Sequential(nn.Linear(dim + 4, 32), nn.GELU(), nn.Linear(32, 32))
            self.h = nn.Sequential(nn.Linear(64, 32), nn.GELU(), nn.Linear(32, 1))
        with torch.no_grad():  # padding rows stay zero
            for name in ("bias", "v", "p", "q", "e"):
                if hasattr(self, name):
                    getattr(self, name).weight[0].zero_()

    @staticmethod
    def fm(v):  # sum over pairs <v_i, v_j> = ((sum v)^2 - sum v^2) / 2
        return 0.5 * (v.sum(1).pow(2) - v.pow(2).sum(1)).sum(-1)

    def forward(self, wl, x, kb, kg, sb, sg):
        z = self.scale * wl + self.lin(x).squeeze(-1)
        if self.kind in ("bias", "fm", "matchup"):
            z = z + self.bias(kb).sum((1, 2)) - self.bias(kg).sum((1, 2))
        if self.kind in ("fm", "matchup"):
            z = z + self.fm(self.v(kb)) - self.fm(self.v(kg))
        if self.kind == "matchup":
            pb, qb, pg, qg = self.p(kb).sum(1), self.q(kb).sum(1), self.p(kg).sum(1), self.q(kg).sum(1)
            z = z + (pb * qg).sum(-1) - (pg * qb).sum(-1)
        if self.kind == "set":
            tb = self.phi(torch.cat([self.e(kb), sb], -1)).sum(1)
            tg = self.phi(torch.cat([self.e(kg), sg], -1)).sum(1)
            z = z + (self.h(torch.cat([tb, tg], -1)) - self.h(torch.cat([tg, tb], -1))).squeeze(-1)
        return z

    def penalty(self):
        return sum(getattr(self, n).weight.pow(2).sum() for n in ("bias", "v", "p", "q", "e") if hasattr(self, n))


def features(df):
    """Antisymmetric linear terms: blue-minus-gold differences, and symmetric context only through
    its interaction with the Weng-Lin logit (how far to trust it), so swapping sides flips z."""
    X = design(df)
    out = X[[c for c in X.columns if c.startswith("d_")]].copy()
    for c in [c for c in X.columns if c.startswith("s_")] + ["abs_wl", "tournament"]:
        out[f"wl*{c}"] = X.wl * X[c]
    return out


def tensors(df, vocab, cols, mu, sd):
    X = features(df)
    x = torch.tensor((X[cols].fillna(0.0) / sd).to_numpy(), dtype=torch.float32)  # scaled, not centered: 0 = even
    k = lambda side: torch.tensor([[vocab.get(key, 0) for key in row] for row in df[f"{side}_keys"]])  # noqa: E731
    s = lambda side: torch.tensor(np.array(df[f"{side}_seat"].tolist()), dtype=torch.float32)  # noqa: E731
    return (torch.tensor(df.wl.to_numpy(), dtype=torch.float32), x, k("blue"), k("gold"), s("blue"), s("gold"))


def train(kind, tr, ytr, n_keys, n_feat, lam, seed=0, iters=300):
    """Full-batch L-BFGS to convergence: log loss + lam/N * (embedding L2) + small L2 on the linear terms."""
    torch.manual_seed(seed)
    m = Model(n_keys, n_feat, kind)
    opt = torch.optim.LBFGS(m.parameters(), lr=1, max_iter=iters, history_size=20, line_search_fn="strong_wolfe",
                            tolerance_grad=1e-6, tolerance_change=1e-9)
    bce = nn.BCEWithLogitsLoss()
    n = len(ytr)
    hidden = [p for name, p in m.named_parameters() if name.startswith(("phi", "h."))]

    def closure():
        opt.zero_grad()
        loss = (bce(m(*tr), ytr) + lam * m.penalty() / n + 3e-4 * m.lin.weight.pow(2).sum()
                + 1e-3 * sum(p.pow(2).sum() for p in hidden))
        loss.backward()
        return loss

    opt.step(closure)
    return m


def fit_predict(kind, train_df, test_df):
    Xtr = features(train_df)
    cols = list(Xtr.columns)
    mu, sd = Xtr.mean(), Xtr.std().replace(0, 1)
    cut = int(len(train_df) * 0.9)
    fit_part, val_part = train_df.iloc[:cut], train_df.iloc[cut:]

    def vocab_of(d):
        keys = pd.Series([k for side in ("blue", "gold") for row in d[f"{side}_keys"] for k in row]).value_counts()
        keys = keys[keys >= 3].index  # a key needs a few games to earn an embedding
        return {k: i + 1 for i, k in enumerate(keys)}

    voc = vocab_of(fit_part)
    tr, va = tensors(fit_part, voc, cols, mu, sd), tensors(val_part, voc, cols, mu, sd)
    ytr, yva = (torch.tensor(d.y.to_numpy(), dtype=torch.float32) for d in (fit_part, val_part))
    lams = [0.0] if kind == "linear" else [3.0, 10.0, 30.0, 100.0, 300.0]
    choice = None
    bce = nn.BCEWithLogitsLoss()
    for lam in lams:
        m = train(kind, tr, ytr, len(voc) + 1, len(cols), lam)
        with torch.no_grad():
            v = bce(m(*va), yva).item()
        if choice is None or v < choice[1]:
            choice = (lam, v)
    lam = choice[0]
    voc = vocab_of(train_df)
    full = tensors(train_df, voc, cols, mu, sd)
    y = torch.tensor(train_df.y.to_numpy(), dtype=torch.float32)
    preds = []
    for seed in range(3):  # small seed ensemble: the embeddings' init is random
        m = train(kind, full, y, len(voc) + 1, len(cols), lam, seed=seed)
        with torch.no_grad():
            preds.append(torch.sigmoid(m(*tensors(test_df, voc, cols, mu, sd))).numpy())
    return np.mean(preds, 0), {"lam": lam}


def plant_synergy(df, sd_target, seed=0):
    """Outcomes from Weng-Lin's logit + a random teammate synergy FM scaled to sd_target per game."""
    rng = np.random.default_rng(seed)
    keys = sorted({k for side in ("blue", "gold") for row in df[f"{side}_keys"] for k in row})
    v = {k: rng.normal(size=4) for k in keys}

    def fm(row):
        a = np.array([v[k] for k in row])
        return 0.5 * ((a.sum(0) ** 2).sum() - (a ** 2).sum())

    s = np.array([fm(b) - fm(g) for b, g in zip(df.blue_keys, df.gold_keys)])
    s = s / s.std() * sd_target
    z = df.wl.to_numpy() + s
    out = df.copy()
    out["y"] = (rng.random(len(df)) < 1 / (1 + np.exp(-z))).astype(float)
    out["oracle"] = 1 / (1 + np.exp(-z))
    return out


KINDS = {"linear": "linear", "+ player bias": "bias", "+ synergy (FM)": "fm", "+ matchups": "matchup",
         "set network": "set"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", type=float)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    games, _ = load_stream()
    df = collect(games)
    df = df[df.source != "legacy"].reset_index(drop=True)
    kinds = {k: v for k, v in KINDS.items() if not args.only or v in args.only}
    if args.synthetic:
        df = plant_synergy(df, args.synthetic)
        kinds = {k: v for k, v in kinds.items() if v in ("linear", "fm")}
    preds = {"Weng-Lin": 1 / (1 + np.exp(-df.wl.to_numpy()))} | {k: np.full(len(df), np.nan) for k in kinds}
    settings = {k: [] for k in kinds}
    for start, end in periods():
        tr, te = (df.t < start).to_numpy(), ((df.t >= start) & (df.t < end)).to_numpy()
        if not te.any():
            continue
        for name, kind in kinds.items():
            p, st = fit_predict(kind, df[tr], df[te])
            preds[name][te] = p
            settings[name].append(f"{label(start)} {st}")
            print(f"  {label(start)} {name}: {st}", flush=True)

    y, src, blocks = df.y.to_numpy(), df.source.to_numpy(), df.session.to_numpy()
    scored = ~np.isnan(preds["linear"])
    if args.synthetic:
        preds["oracle (true synergy)"] = df.oracle.to_numpy()
    ref = preds["Weng-Lin"]
    title = (f"# Synthetic check: planted teammate synergy, sd {args.synthetic} logit per game" if args.synthetic
             else "# Player embeddings on top of Weng-Lin (log loss in bits, 2023+)")
    lines = [title, "", "Each half-year predicted by models fit on all earlier non-legacy games. Δ vs Weng-Lin, "
             "95% bootstrap over cabinet-days.", "", "| Model | Games | n | LL | Δ vs Weng-Lin [95% CI] |",
             "|---|---|---|---|---|"]
    for name in [k for k in preds if k != "Weng-Lin"]:
        for sname, m in (("all", scored), ("logged-in", scored & (src == "hm")),
                         ("tournament", scored & (src == "tournament"))):
            a, b = log_loss(preds[name][m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
            lines.append(f"| {name} | {sname} | {m.sum():,} | {a.mean():.4f} | {d:+.4f} [{lo:+.4f}, {hi:+.4f}] |")
    if "linear" in preds:
        lines += ["", "Against the linear model, all scored games:", ""]
        for name in [k for k in preds if k not in ("Weng-Lin", "linear")]:
            d, lo, hi = block_bootstrap_diff(log_loss(preds[name][scored], y[scored]),
                                             log_loss(preds["linear"][scored], y[scored]), blocks[scored])
            lines.append(f"- {name}: {d:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    lines += ["", "Chosen settings:", ""] + [f"- {k}: " + "; ".join(v) for k, v in settings.items()]
    out = Path(f"results/embed_stack{'_synthetic_' + str(args.synthetic) if args.synthetic else ''}.md")
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
