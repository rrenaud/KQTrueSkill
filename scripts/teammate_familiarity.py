"""Teammate familiarity and insularity: do players do worse with unfamiliar teammates, and more so
if they usually play with the same few people?

Every rated game starts from its production pregame probability (results/games.json). Team features
come from the whole stream (old spreadsheets included), counted in days played together strictly
before the game's day:

  new, new2    players on the team with < 3 / 3-9 earlier days played (a newcomer control)
  unfam        mean over players of the share of their teammates they have never played with
  q_unfam      the same for the queen alone
  insul        a player's insularity: share of their earlier teammate-days spent with their top 4
               partners, shrunk toward 0.25 (40 teammate-days of prior weight) and centered
  ixu          sum over players of insul * unfamiliar share (the hypothesis: insular players lose
               more with strangers, because their rating was earned with the same partners)
  q_ixu        the same for the queen alone

The correction z = a * logit(p) + w . (features_blue - features_gold) is refit before each
half-year from 2023 on, on all earlier rated games, and scored on that half-year. Deltas are
against calibration + newcomers, in bits, with 95% intervals from a bootstrap over cabinet-days.
A pooled fit over every rated game gives the coefficients' intervals. Writes
results/teammate_familiarity.{md,json}.

    KQ_CORPUS=1 python scripts/teammate_familiarity.py
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

PRIOR_SLOTS, INSUL_MEAN = 40, 0.25
STARTS = pd.date_range("2023-01-01", "2027-01-01", freq="6MS", tz="UTC")
NAMED = {247: "Sam Beckman", 1622: "Asher Toback"}


def day_of(g):
    return (g.start - pd.Timedelta(hours=10)).date()  # evening sessions stay on one day


def insularity(c: Counter) -> tuple[float, int]:
    """Raw top-4 share of teammate-days and the number of teammate-days it rests on."""
    tot = sum(c.values())
    return (sum(x for _, x in c.most_common(4)) / tot if tot else INSUL_MEAN), tot


def shrunk(top4: float, slots: int) -> float:
    return (top4 * slots + INSUL_MEAN * PRIOR_SLOTS) / (slots + PRIOR_SLOTS)


def build():
    games, _ = load_stream()
    p_blue = {x["id"]: x["p_blue"] for x in json.load(open("results/games.json"))}
    days: dict[int, int] = defaultdict(int)
    partners: dict[int, Counter] = defaultdict(Counter)
    today, lineups, rows = None, [], []

    def close_day():
        players, pairs = set(), set()
        for m in lineups:
            players.update(m)
            pairs.update((u, v) for u in m for v in m if u != v)
        for u in players:
            days[u] += 1
        for u, v in pairs:
            partners[u][v] += 1
        lineups.clear()

    for g in games:
        if day_of(g) != today:
            close_day()
            today = day_of(g)
        sides = []
        for team in (g.blue, g.gold):
            m = [u for u, _ in team.members()]
            sides.append([dict(u=u, days=days[u], known=sum(partners[u][v] > 0 for v in m if v != u),
                               insul=shrunk(*insularity(partners[u]))) for u in m])
            lineups.append(m)
        if g.source != "legacy":
            rows.append(dict(t=g.start, src=g.source, y=int(g.blue_won), p=p_blue[g.id], block=g.session,
                             blue=sides[0], gold=sides[1]))
    return rows, partners, days


def team_features(tm):
    unf = [1 - x["known"] / 4 for x in tm]
    ins = [x["insul"] - INSUL_MEAN for x in tm]
    return dict(new=sum(x["days"] < 3 for x in tm), new2=sum(3 <= x["days"] < 10 for x in tm),
                unfam=float(np.mean(unf)), q_unfam=unf[0],
                ixu=sum(i * u for i, u in zip(ins, unf)), q_ixu=ins[0] * unf[0])


def fit(X, y, lam):
    """L2 logistic regression by Newton; the first column (logit p) is pulled toward 1, the rest toward 0."""
    prior = np.r_[1.0, np.zeros(X.shape[1] - 1)]
    w = prior.copy()
    for _ in range(50):
        q = 1 / (1 + np.exp(-(X @ w)))
        step = np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + np.diag(lam), X.T @ (q - y) + lam * (w - prior))
        w -= step
        if np.abs(step).max() < 1e-9:
            break
    return w


def main():
    rows, partners, days = build()
    t = pd.DatetimeIndex([r["t"] for r in rows])
    y = np.array([r["y"] for r in rows], float)
    p = np.clip([r["p"] for r in rows], 1e-4, 1 - 1e-4)
    L0 = np.log(p / (1 - p))
    src = np.array([r["src"] for r in rows])
    blocks = np.array([r["block"] for r in rows])
    F = pd.DataFrame([team_features(r["blue"]) for r in rows]) - pd.DataFrame([team_features(r["gold"]) for r in rows])
    test = t >= STARTS[0]
    windows = {"logged-in": test & (src == "hm"), "tournament": test & (src == "tournament"), "all": test}

    def rolling(cols):
        X = np.c_[L0, F[cols].to_numpy()]
        lam = np.r_[1e-3, np.ones(len(cols))]
        pred, w = np.full(len(rows), np.nan), None
        for s, e in zip(STARTS[:-1], STARTS[1:]):
            tr, te = t < s, (t >= s) & (t < e)
            if te.any():
                w = fit(X[tr], y[tr], lam)
                pred[te] = 1 / (1 + np.exp(-(X[te] @ w)))
        return log_loss(pred, y), w

    def delta(a, b):
        return {k: [round(v, 4) for v in block_bootstrap_diff(a[m], b[m], blocks[m])] for k, m in windows.items()}

    prod = log_loss(p, y)
    calib, _ = rolling([])
    ref_cols = ["new", "new2"]
    ref, ref_w = rolling(ref_cols)
    models = {"calibration only (vs production)": (delta(calib, prod), None),
              "+ newcomers (vs calibration only)": (delta(ref, calib), dict(zip(ref_cols, ref_w[1:])))}
    for extra in (["unfam"], ["q_unfam"], ["ixu"], ["q_ixu"], ["unfam", "ixu"], ["q_unfam", "q_ixu"],
                  ["unfam", "q_unfam", "ixu", "q_ixu"]):
        cols = ref_cols + extra
        ll, w = rolling(cols)
        models["+ " + " + ".join(extra) + " (vs newcomers)"] = (delta(ll, ref), dict(zip(cols, w[1:])))

    # pooled coefficients with session-bootstrap intervals
    cols = ["new", "new2", "unfam", "q_unfam", "ixu", "q_ixu"]
    X = np.c_[L0, F[cols].to_numpy()]
    lam = np.full(X.shape[1], 1e-3)
    w = fit(X, y, lam)
    _, inv = np.unique(blocks, return_inverse=True)
    members = [np.flatnonzero(inv == b) for b in range(inv.max() + 1)]
    rng = np.random.default_rng(0)
    boots = np.array([fit(X[ii], y[ii], lam) for ii in
                      (np.concatenate([members[b] for b in rng.integers(0, len(members), len(members))]) for _ in range(200))])
    pooled = {c: [round(float(w[j]), 3), round(float(np.percentile(boots[:, j], 2.5)), 3), round(float(np.percentile(boots[:, j], 97.5)), 3)]
              for j, c in enumerate(["a"] + cols)}

    # residuals of established players (10+ days) by teammate familiarity and insularity tercile
    rec = []
    for r in rows:
        for side, s in (("blue", 1), ("gold", 0)):
            won = r["y"] if s else 1 - r["y"]
            pr = r["p"] if s else 1 - r["p"]
            for i, x in enumerate(r[side]):
                if x["days"] >= 10:
                    rec.append(dict(u=x["u"], role="queen" if i == 0 else "drone", res=won - pr, known=x["known"],
                                    insul=x["insul"]))
    D = pd.DataFrame(rec)
    D["teammates"] = np.select([D.known <= 1, D.known >= 3], ["0-1 known", "3-4 known"], "2 known")
    D["insularity"] = pd.qcut(D.insul, 3, labels=["broad", "middle", "insular"]).astype(str)
    cells = D.groupby(["role", "insularity", "teammates"]).res.agg(["mean", "count"]).reset_index()

    named = {}
    for u, nm in NAMED.items():
        top4, slots = insularity(partners[u])
        d = D[(D.u == u) & (D.role == "queen")]
        named[nm] = dict(days=days[u], partners=len(partners[u]), top4=round(top4, 3), slots=slots,
                         pct=round(float((D.groupby("u").insul.last() < shrunk(top4, slots)).mean()), 2),
                         queen=d.groupby("teammates").res.agg(["mean", "count"]).round(3).to_dict("index"))
    out = dict(models={k: dict(delta=v[0], weights=None if v[1] is None else {a: round(float(b), 3) for a, b in v[1].items()})
                       for k, v in models.items()},
               pooled=pooled, cells=cells.round(4).to_dict("records"), named=named,
               n={k: int(m.sum()) for k, m in windows.items()})
    json.dump(out, open("results/teammate_familiarity.json", "w"), indent=1, default=str)
    write_md(out)


def fmt(v):
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def write_md(o):
    L = ["# Teammate familiarity and insularity (`scripts/teammate_familiarity.py`)", "",
         "Generated; see the hand-written summary in `results/teammate_familiarity_summary.md`.", "",
         f"Test window 2023+: {o['n']['logged-in']} logged-in, {o['n']['tournament']} tournament games. "
         "Δ log loss in bits (negative = better), 95% CI over cabinet-days.", "",
         "| Model | Logged-in | Tournament | All | Last weights |", "|---|---|---|---|---|"]
    for k, v in o["models"].items():
        d = v["delta"]
        L.append(f"| {k} | {fmt(d['logged-in'])} | {fmt(d['tournament'])} | {fmt(d['all'])} | {v['weights'] or ''} |")
    L += ["", "Pooled fit over every rated game (log-odds per unit, 95% CI):", "", "| Term | Coef | CI |", "|---|---|---|"]
    L += [f"| {k} | {v[0]:+.3f} | [{v[1]:+.3f}, {v[2]:+.3f}] |" for k, v in o["pooled"].items()]
    L += ["", "Established players (10+ earlier days): mean residual (won − predicted) of their team:", "",
          "| Role | Insularity | 0-1 teammates known | 2 known | 3-4 known |", "|---|---|---|---|---|"]
    c = pd.DataFrame(o["cells"]).set_index(["role", "insularity", "teammates"])
    for role in ("queen", "drone"):
        for ins in ("broad", "middle", "insular"):
            cell = lambda tm: f"{c.loc[(role, ins, tm), 'mean']:+.3f} (n={int(c.loc[(role, ins, tm), 'count'])})"
            L.append(f"| {role} | {ins} | {cell('0-1 known')} | {cell('2 known')} | {cell('3-4 known')} |")
    L += ["", "| Player | Days | Partners | Top-4 share | Insularity percentile | As queen: residual by teammates known |",
          "|---|---|---|---|---|---|"]
    for nm, v in o["named"].items():
        q = "; ".join(f"{k}: {x['mean']:+.3f} (n={x['count']})" for k, x in v["queen"].items())
        L.append(f"| {nm} | {v['days']} | {v['partners']} | {v['top4']:.2f} | {v['pct']:.0%} | {q} |")
    Path("results/teammate_familiarity.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
