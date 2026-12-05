"""Does a gradient-boosted correction on top of Weng-Lin beat a linear one?

Runs production Weng-Lin once over the stream and records, before each game, the state it
predicts from: the Weng-Lin logit, each side's queen and drone mu/sigma, games played per
seat, days since each seat last played, new players, map, source. Then each half-year from
2023 on is predicted by models fit only on earlier (non-legacy) games:

  Weng-Lin           as is
  recalibrated       logistic  a * logit + b
  linear             logistic with the Weng-Lin logit as an offset, L2, all features
  LightGBM           boosted trees from the Weng-Lin logit (init_score), same features,
                     shallow, early-stopped on the last 10% of the training games

Features are blue-minus-gold differences plus side-symmetric context (sums, |diff|);
training rows are doubled with the sides swapped so a model can't learn a fake side bias.
Log loss in bits; Δ vs Weng-Lin with a 95% bootstrap over cabinet-days.

    KQ_CORPUS=1 python scripts/gbm_stack.py
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.grids import latest_params  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.raters import WengLin, _key, logit  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import label, periods  # noqa: E402


def collect(games):
    """Per game: pregame features for each side, the Weng-Lin logit and the outcome."""
    wl = WengLin(**latest_params())
    n_games: dict = defaultdict(int)
    rows = []
    for g in games:
        day = wl._day(g)
        p = wl.predict(g)
        r = {"wl": logit(min(max(p, 1e-9), 1 - 1e-9)), "y": float(g.blue_won), "source": g.source,
             "t": g.start, "session": g.session, "map": g.map}
        for side, team in (("blue", g.blue), ("gold", g.gold)):
            ms, priors, mean, var = wl._team(g, team, day)
            q = [(m, pr) for m, pr in zip(ms, priors) if m[1] == "queen"]
            d = [(m, pr) for m, pr in zip(ms, priors) if m[1] != "queen"]
            ks = [_key(m, True) for m in ms]
            ns = [n_games[k] for k in ks]
            gaps = [day - wl.last_seen[k] if k in wl.last_seen else 365.0 for k in ks]
            dm = sorted((pr[0] for _, pr in d), reverse=True)
            r[f"{side}_keys"] = [f"{k[0]}:{k[1]}" for k in ks]
            r[f"{side}_seat"] = [(pr[0], math.sqrt(pr[1]), math.log1p(n), float(m[1] == "queen"))
                                 for m, pr, n in zip(ms, priors, ns)]
            r |= {f"{side}_mean": mean, f"{side}_sd": math.sqrt(var),
                  f"{side}_q_mu": q[0][1][0] if q else np.nan, f"{side}_q_sd": math.sqrt(q[0][1][1]) if q else np.nan,
                  f"{side}_d_top": dm[0] if dm else np.nan, f"{side}_d_bot": dm[-1] if dm else np.nan,
                  f"{side}_d_spread": dm[0] - dm[-1] if dm else np.nan,
                  f"{side}_d_sd": float(np.mean([math.sqrt(pr[1]) for _, pr in d])) if d else np.nan,
                  f"{side}_q_n": math.log1p(ns[0]) if q else np.nan,
                  f"{side}_min_n": math.log1p(min(ns)), f"{side}_new": sum(n < 5 for n in ns),
                  f"{side}_q_gap": math.log1p(min(gaps[0], 365)) if q else np.nan,
                  f"{side}_max_gap": math.log1p(min(max(gaps), 365))}
        rows.append(r)
        wl.update(g)
        if g.source != "legacy":
            for team in (g.blue, g.gold):
                for k in (_key(m, True) for m in wl._team(g, team, day)[0]):
                    n_games[k] += 1
    return pd.DataFrame(rows)


SIDE = ["mean", "sd", "q_mu", "q_sd", "d_top", "d_bot", "d_spread", "d_sd", "q_n", "min_n", "new", "q_gap", "max_gap"]


def design(df: pd.DataFrame, swap: bool = False) -> pd.DataFrame:
    a, b = ("gold", "blue") if swap else ("blue", "gold")
    s = -1.0 if swap else 1.0
    X = pd.DataFrame({"wl": s * df.wl})
    for f in SIDE:
        X[f"d_{f}"] = df[f"{a}_{f}"] - df[f"{b}_{f}"]
    for f in ("sd", "q_sd", "min_n", "new", "max_gap"):
        X[f"s_{f}"] = df[f"{a}_{f}"] + df[f"{b}_{f}"]
    X["abs_wl"] = df.wl.abs()
    X["tournament"] = (df.source == "tournament").astype(float)
    return X


def fit_predict(train: pd.DataFrame, test: pd.DataFrame):
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression

    tr = pd.concat([design(train), design(train, swap=True)], ignore_index=True)
    ytr = np.concatenate([train.y, 1 - train.y])
    te = design(test)
    out = {}

    rec = LogisticRegression(C=1e6, max_iter=1000).fit(tr[["wl"]], ytr)
    out["recalibrated"] = rec.predict_proba(te[["wl"]])[:, 1]

    # linear: logit = wl + w.x via a fixed-offset fit (sklearn has no offset, so learn
    # the wl coefficient too but standardize and fill NaN with 0 = "no difference")
    cols = [c for c in tr.columns]
    mu, sd = tr[cols].mean(), tr[cols].std().replace(0, 1)
    Z = lambda X: ((X[cols] - mu) / sd).fillna(0.0)  # noqa: E731
    best = None
    n = len(train)
    cut = int(n * 0.9)
    va_tr = pd.concat([design(train.iloc[:cut]), design(train.iloc[:cut], swap=True)], ignore_index=True)
    va_y = np.concatenate([train.y.iloc[:cut], 1 - train.y.iloc[:cut]])
    va = design(train.iloc[cut:])
    for C in (0.001, 0.01, 0.1, 1.0):
        m = LogisticRegression(C=C, max_iter=2000).fit(Z(va_tr), va_y)
        s = log_loss(m.predict_proba(Z(va))[:, 1], train.y.iloc[cut:].to_numpy()).mean()
        if best is None or s < best[0]:
            best = (s, C)
    lin = LogisticRegression(C=best[1], max_iter=2000).fit(Z(tr), ytr)
    out["linear"] = lin.predict_proba(Z(te))[:, 1]

    params = dict(objective="binary", learning_rate=0.02, num_leaves=7, max_depth=3, min_data_in_leaf=200,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=10.0, verbose=-1, seed=0)
    dtr = lgb.Dataset(va_tr, va_y, init_score=va_tr.wl.to_numpy())
    dva = lgb.Dataset(va, train.y.iloc[cut:].to_numpy(), init_score=va.wl.to_numpy(), reference=dtr)
    m = lgb.train(params, dtr, 2000, valid_sets=[dva], callbacks=[lgb.early_stopping(100, verbose=False)])
    rounds = max(m.best_iteration, 1)
    full = lgb.train(params, lgb.Dataset(tr, ytr, init_score=tr.wl.to_numpy()), rounds)
    z = te.wl.to_numpy() + full.predict(te, raw_score=True)
    out["LightGBM"] = 1 / (1 + np.exp(-z))
    imp = dict(zip(tr.columns, full.feature_importance("gain")))
    return out, {"C": best[1], "rounds": rounds}, imp


def main() -> None:
    games, _ = load_stream()
    df = collect(games)
    df = df[df.source != "legacy"].reset_index(drop=True)
    print(f"{len(df)} non-legacy games", flush=True)
    preds = {k: np.full(len(df), np.nan) for k in ("Weng-Lin", "recalibrated", "linear", "LightGBM")}
    preds["Weng-Lin"] = 1 / (1 + np.exp(-df.wl.to_numpy()))
    imps, settings = [], []
    for start, end in periods():
        tr, te = (df.t < start).to_numpy(), ((df.t >= start) & (df.t < end)).to_numpy()
        if not te.any():
            continue
        out, st, imp = fit_predict(df[tr], df[te])
        for k, v in out.items():
            preds[k][te] = v
        settings.append(f"{label(start)}: {st}")
        imps.append(imp)
        print(f"  {label(start)} {st}", flush=True)

    y, src, blocks = df.y.to_numpy(), df.source.to_numpy(), df.session.to_numpy()
    scored = ~np.isnan(preds["LightGBM"])
    ref = preds["Weng-Lin"]
    lines = ["# Boosted vs linear corrections on top of Weng-Lin (log loss in bits, 2023+)", "",
             "Each half-year predicted by models fit on all earlier non-legacy games. Δ vs Weng-Lin, "
             "95% bootstrap over cabinet-days.", "",
             "| Model | Games | n | LL | Δ vs Weng-Lin [95% CI] |", "|---|---|---|---|---|"]
    for name in ("recalibrated", "linear", "LightGBM"):
        for sname, m in (("all", scored), ("logged-in", scored & (src == "hm")),
                         ("tournament", scored & (src == "tournament"))):
            a, b = log_loss(preds[name][m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
            lines.append(f"| {name} | {sname} | {m.sum():,} | {a.mean():.4f} | {d:+.4f} [{lo:+.4f}, {hi:+.4f}] |")
    lines += ["", "Weng-Lin as is: " + ", ".join(
        f"{s} {log_loss(ref[m], y[m]).mean():.4f}" for s, m in
        (("all", scored), ("logged-in", scored & (src == "hm")), ("tournament", scored & (src == "tournament"))))]
    for a_, b_ in (("LightGBM", "linear"),):
        d, lo, hi = block_bootstrap_diff(log_loss(preds[a_][scored], y[scored]),
                                         log_loss(preds[b_][scored], y[scored]), blocks[scored])
        lines.append(f"\n{a_} vs {b_}, all scored games: {d:+.4f} [{lo:+.4f}, {hi:+.4f}]")
    imp = pd.DataFrame(imps).mean().sort_values(ascending=False)
    imp = imp / imp.sum()
    lines += ["", "Settings per half-year: " + "; ".join(settings), "",
              "LightGBM gain share (mean over half-years): " + ", ".join(f"{k} {v:.2f}" for k, v in imp.head(10).items())]
    Path("results/gbm_stack.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
