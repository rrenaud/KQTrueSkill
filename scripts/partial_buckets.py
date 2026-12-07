"""Weight partial games by quality decile, fitted from how much each decile helps.

The partial games production learns from (5+ logins, data.load_partial_games) are bucketed by KQuity's game
quality score q: ten deciles, plus a bucket for games without a score (no event log: mostly 2026). Then:

  leave one out   rerun production Weng-Lin with each bucket dropped; delta_b = log loss without it minus with
                  everything (positive: the bucket helps), on the tune window, with a 95% CI over sessions
  from deltas     weights w_b = clip(delta_b / max delta, 0, 1) ("proportional"), or 1 if delta_b > 0 else 0
                  ("drop the harmful")
  fitted          coordinate descent on the tune window's log loss, w_b in {0, .25, .5, .75, 1}, two passes

A bucket's weight scales its games' updates (WeightedWengLin, mode "step"). Everything is fitted on the tune
window (2022-2023 fully known games, tournament and logged-in pooled) and tested on 2024+, against production
(every weight 1) and the simple weights q and q x (n/10) of results/partial_weights.md. Writes
results/partial_buckets.{md,json}.

    python scripts/partial_buckets.py           # deciles: leave one out, coordinate descent
    python scripts/partial_buckets.py --mono    # threshold + 5 monotone quintile weights, exhaustive

--mono: games below a quality threshold t are dropped; the rest fall in five buckets at their own quintiles,
weighted w1 <= ... <= w5 = 1 from {0, .25, .5, .75, 1} (70 shapes), games without a score at .5 or 1.
Every combination is run; the best on the tune window is tested, along with the top 10's spread and the
mean shape of the top 10. Writes results/partial_buckets_mono.{md,json}.
"""

from __future__ import annotations

import itertools
import json
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.data import anon_cabinet, load_partial_games  # noqa: E402
from kqtrueskill.grids import PRODUCTION  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.roles import with_first_sw, with_team_roles  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from partial_quality import SCORES, WeightedWengLin  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TUNE = ("2022-01-01", "2024-01-01")
TEST = ("2024-01-01", "2100-01-01")
GRID = (0.0, 0.25, 0.5, 0.75, 1.0)
NB = 11  # ten deciles + no score
_G: dict = {}


def _run(wb: tuple) -> np.ndarray:
    """P(blue) on the known games with bucket weights wb (a weight 0 drops the bucket's games)."""
    if wb in _G["extra"]:  # a simple weight (q, q x n/10) rather than bucket weights
        keep, weight = _G["partial"], _G["extra"][wb]
    else:
        keep = [g for g in _G["partial"] if wb[_G["bucket"][g.id]] > 0]
        weight = {g.id: wb[_G["bucket"][g.id]] for g in keep if wb[_G["bucket"][g.id]] != 1.0}
    games = sorted(_G["base"] + keep, key=lambda g: (g.start, g.id))
    r = WeightedWengLin(weight, "step", **PRODUCTION)
    pred = {}
    for g in games:
        pred[g.id] = r.predict(g)
        r.update(g)
    return np.array([pred[g.id] for g in _G["known"]])


def _run_mono(cfg: tuple) -> np.ndarray:
    """cfg = (threshold, (w1..w5), w_missing): P(blue) on the known games."""
    t, ws, wm = cfg
    q, edges = _G["q"], _G["edges"][t]
    weight, keep = {}, []
    for g in _G["partial"]:
        x = q.get(g.id)
        w = wm if x is None else (0.0 if x < t else ws[int(np.searchsorted(edges, x, side="right"))])
        if w > 0:
            keep.append(g)
            if w != 1.0:
                weight[g.id] = w
    games = sorted(_G["base"] + keep, key=lambda g: (g.start, g.id))
    r = WeightedWengLin(weight, "step", **PRODUCTION)
    pred = {}
    for g in games:
        pred[g.id] = r.predict(g)
        r.update(g)
    return np.array([pred[g.id] for g in _G["known"]])


def main_mono() -> None:
    base, _ = load_stream(partial=False)
    partial = with_team_roles(with_first_sw(load_partial_games({g.id for g in base})))
    q = pd.read_parquet(SCORES).set_index("game_id").quality_score.to_dict()
    scored = np.array([q[g.id] for g in partial if g.id in q])
    thresholds = (0.0, 0.3643, 0.4256, 0.6057)
    edges = {t: np.quantile(scored[scored >= t], [0.2, 0.4, 0.6, 0.8]) for t in thresholds}
    known = [g for g in base if g.source in ("hm", "tournament")]
    y = np.array([g.blue_won for g in known], float)
    tt = pd.DatetimeIndex([g.start for g in known])
    sess = np.array([g.session for g in known])
    src = np.array([g.source for g in known])
    win = lambda a, b: (tt >= pd.Timestamp(a, tz="UTC")) & (tt < pd.Timestamp(b, tz="UTC"))  # noqa: E731
    tune, test = win(*TUNE), win(*TEST)
    shapes = [s + (1.0,) for s in itertools.combinations_with_replacement(GRID, 4)]  # non-decreasing, w5 = 1
    cfgs = [(t, s, wm) for t in thresholds for s in shapes for wm in (0.5, 1.0)]
    _G.update(partial=partial, q=q, edges=edges, base=base, known=known)
    prod = (0.0, (1.0,) * 5, 1.0)
    with ProcessPoolExecutor(min(16, os.cpu_count()), mp_context=multiprocessing.get_context("fork")) as ex:
        ll = {c: log_loss(p, y) for c, p in zip([prod] + cfgs, ex.map(_run_mono, [prod] + cfgs, chunksize=4))}
    print(f"{len(cfgs)} configs run", file=sys.stderr)
    base_ll = ll[prod]
    tune_score = {c: float(ll[c][tune].mean()) for c in cfgs}
    ranked = sorted(cfgs, key=lambda c: tune_score[c])

    def row(name, c, lls=None):
        x = lls if lls is not None else ll[c]
        r = {"config": name, "threshold": c[0] if c else None, "weights": list(c[1]) if c else None,
             "no_score_weight": c[2] if c else None}
        for wname, m in (("tune", tune), ("2024+ tournament", test & (src == "tournament")), ("2024+ hm", test & (src == "hm"))):
            r[wname] = {"ll": float(x[m].mean()), "vs_production": block_bootstrap_diff(x[m], base_ll[m], sess[m])}
        return r
    top = ranked[:10]
    # the top 10's mean shape, at the top config's threshold and missing weight, rounded to the grid
    mean_shape = tuple(float(min(GRID, key=lambda g: abs(g - v))) for v in np.mean([c[1] for c in top], axis=0))
    mean_cfg = (top[0][0], tuple(sorted(mean_shape[:4])) + (1.0,), top[0][2])
    if mean_cfg not in ll:
        with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("fork")) as ex:
            ll[mean_cfg] = log_loss(next(ex.map(_run_mono, [mean_cfg])), y)
    res = [row(f"top {k + 1} on tune", c) for k, c in enumerate(top)]
    res.append(row("mean shape of the top 10", mean_cfg))
    for t in thresholds:  # the best shape per threshold
        c = min((c for c in cfgs if c[0] == t), key=lambda c: tune_score[c])
        res.append(row(f"best with threshold {t:.2f}", c))
    for t in thresholds[1:]:  # threshold alone, all weights 1
        res.append(row(f"threshold {t:.2f} only", (t, (1.0,) * 5, 1.0)))
    test_t = test & (src == "tournament")
    spread = [float((ll[c][test_t].mean() - base_ll[test_t].mean())) for c in ranked[:50]]
    out = {"tune": TUNE, "test": TEST, "edges": {str(t): [float(x) for x in e] for t, e in edges.items()},
           "configs": len(cfgs), "results": res,
           "top50_test_tournament_vs_production": {"mean": float(np.mean(spread)), "min": float(np.min(spread)),
                                                   "max": float(np.max(spread))},
           "production": {"tune": float(base_ll[tune].mean()), "2024+ tournament": float(base_ll[test_t].mean())}}
    (ROOT / "results/partial_buckets_mono.json").write_text(json.dumps(out, indent=1) + "\n")
    text = report_mono(out)
    (ROOT / "results/partial_buckets_mono.md").write_text(text)
    print(text)


def report_mono(out: dict) -> str:
    f = lambda d: f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]"  # noqa: E731
    s = out["top50_test_tournament_vs_production"]
    L = ["# Partial games: quality threshold + monotone quintile weights", "",
         "Generated by `scripts/partial_buckets.py --mono`. Partial games (5+ logins) below a quality threshold are "
         "dropped; the rest fall in five buckets at their own quintiles, with non-decreasing weights (w5 = 1) from "
         f"{{0, .25, .5, .75, 1}}; games without a score get .5 or 1. All {out['configs']} combinations were run with "
         "production Weng-Lin; chosen on 2022-2023 (fully known games), tested on 2024+, against production "
         "(every weight 1). 95% CIs over cabinet-day sessions.", "",
         f"Across the 50 best configs on the tune window, 2024+ tournament log loss vs production ranges "
         f"{s['min']:+.4f} to {s['max']:+.4f} (mean {s['mean']:+.4f}).", "",
         "| Config | threshold | weights (low to high q) | no score | tune | 2024+ tournament | 2024+ logged-in |",
         "|---|---|---|---|---|---|---|"]
    for r in out["results"]:
        L.append(f"| {r['config']} | {r['threshold']:.2f} | {' '.join(f'{x:g}' for x in r['weights'])} | "
                 f"{r['no_score_weight']:g} | " + " | ".join(f"{r[k]['ll']:.4f}<br>{f(r[k]['vs_production'])}"
                                                           for k in ("tune", "2024+ tournament", "2024+ hm")) + " |")
    return "\n".join(L) + "\n"


def main() -> None:
    if "--mono" in sys.argv:
        return main_mono()
    base, _ = load_stream(partial=False)
    partial = with_team_roles(with_first_sw(load_partial_games({g.id for g in base})))
    q = pd.read_parquet(SCORES).set_index("game_id").quality_score.to_dict()
    scored = np.array([q[g.id] for g in partial if g.id in q])
    edges = np.quantile(scored, np.linspace(0, 1, 11)[1:-1])
    bucket = {g.id: int(np.searchsorted(edges, q[g.id], side="right")) if g.id in q else NB - 1 for g in partial}
    n = {g.id: 10 - sum(anon_cabinet(u) is not None for t in (g.blue, g.gold) for u in (t.queen, *t.drones))
         for g in partial}
    known = [g for g in base if g.source in ("hm", "tournament")]
    y = np.array([g.blue_won for g in known], float)
    t = pd.DatetimeIndex([g.start for g in known])
    sess = np.array([g.session for g in known])
    win = lambda a, b: (t >= pd.Timestamp(a, tz="UTC")) & (t < pd.Timestamp(b, tz="UTC"))  # noqa: E731
    tune, test = win(*TUNE), win(*TEST)
    src = np.array([g.source for g in known])
    # the simple weights, as special keys
    extra = {("q",): {g.id: q[g.id] for g in partial if g.id in q},
             ("q x n/10",): {g.id: q.get(g.id, 1.0) * n[g.id] / 10 for g in partial}}
    _G.update(partial=partial, bucket=bucket, base=base, known=known, extra=extra)
    pool = ProcessPoolExecutor(min(12, os.cpu_count()), mp_context=multiprocessing.get_context("fork"))
    cache: dict = {}

    def runs(wbs):
        todo = [w for w in dict.fromkeys(wbs) if w not in cache]
        for w, p in zip(todo, pool.map(_run, todo)):
            cache[w] = log_loss(p, y)
        return [cache[w] for w in wbs]

    ones = (1.0,) * NB
    drops = [tuple(0.0 if i == b else 1.0 for i in range(NB)) for b in range(NB)]
    ll1, *lld = runs([ones] + drops)
    sizes = np.bincount([bucket[g.id] for g in partial], minlength=NB)
    lo = [0.0, *edges]
    hi = [*edges, 1.0]
    loo = []
    for b in range(NB):
        row = {"bucket": b, "label": "no score" if b == NB - 1 else f"q {lo[b]:.2f}-{hi[b]:.2f}",
               "games": int(sizes[b]),
               "mean_logins": float(np.mean([n[g.id] for g in partial if bucket[g.id] == b]))}
        for name, m in (("tune", tune), ("test", test)):
            row[name] = block_bootstrap_diff(lld[b][m], ll1[m], sess[m])  # positive: dropping it hurts
        loo.append(row)
    print("leave-one-out done", file=sys.stderr)

    d = np.array([r["tune"][0] for r in loo])
    prop = tuple(float(x) for x in np.clip(d / d.max(), 0, 1)) if d.max() > 0 else ones
    binary = tuple(1.0 if x > 0 else 0.0 for x in d)
    # coordinate descent from all ones
    w = list(ones)
    path = []
    for sweep in range(2):
        for b in range(NB):
            cands = [tuple(w[:b] + [v] + w[b + 1:]) for v in GRID]
            scores = [x[tune].mean() for x in runs(cands)]
            w[b] = GRID[int(np.argmin(scores))]
            path.append({"sweep": sweep, "bucket": b, "weight": w[b], "tune_ll": float(min(scores))})
        print(f"coordinate descent pass {sweep + 1}: {w}", file=sys.stderr)
    fitted = tuple(w)

    finals = {"production (all 1)": ones, "weights from deltas, proportional": prop,
              "weights from deltas, drop the harmful": binary, "fitted (coordinate descent)": fitted,
              "q (partial_weights.md)": ("q",), "q x n/10 (partial_weights.md)": ("q x n/10",)}
    lls = dict(zip(finals, runs(list(finals.values()))))
    res = []
    for name, wb in finals.items():
        row = {"config": name, "weights": list(wb) if wb[0] != "q" and not isinstance(wb[0], str) else wb[0]}
        for wname, m in (("tune", tune), ("2024+ tournament", test & (src == "tournament")),
                         ("2024+ hm", test & (src == "hm"))):
            row[wname] = {"ll": float(lls[name][m].mean()),
                          "vs_production": block_bootstrap_diff(lls[name][m], ll1[m], sess[m]) if wb != ones else None}
        res.append(row)
    pool.shutdown()
    out = {"tune": TUNE, "test": TEST, "edges": [float(x) for x in edges], "leave_one_out": loo,
           "descent": path, "results": res}
    (ROOT / "results/partial_buckets.json").write_text(json.dumps(out, indent=1) + "\n")
    text = report(out)
    (ROOT / "results/partial_buckets.md").write_text(text)
    print(text)


def report(out: dict) -> str:
    f = lambda d: f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]" if d else "-"  # noqa: E731
    L = ["# Weighting partial games by quality decile", "",
         "Generated by `scripts/partial_buckets.py`. The partial games production learns from (5+ logins) in ten "
         "deciles of KQuity's quality score, plus the games without one. Production Weng-Lin; a bucket's weight "
         "scales its games' updates (0 drops them). Fitted on "
         f"{out['tune'][0][:4]}-{int(out['tune'][1][:4]) - 1} (fully known games, tournament and logged-in pooled), "
         "tested on 2024+. 95% CIs over cabinet-day sessions.", "",
         "## Leave one bucket out", "",
         "How much log loss rises (bits) when the bucket's games are left out; positive means the bucket helps. The "
         "test column is shown to see whether the tune window's ranking holds, not used.", "",
         "| Bucket | games | mean logins | drop it: tune | drop it: 2024+ |", "|---|---|---|---|---|"]
    for r in out["leave_one_out"]:
        L.append(f"| {r['label']} | {r['games']:,} | {r['mean_logins']:.1f} | {f(r['tune'])} | {f(r['test'])} |")
    L += ["", "## Weights and results", "",
          "| Config | weights (deciles low to high, then no score) | tune | 2024+ tournament | 2024+ logged-in |",
          "|---|---|---|---|---|"]
    for r in out["results"]:
        w = r["weights"] if isinstance(r["weights"], str) else " ".join(f"{x:.2g}" for x in r["weights"])
        cells = [f"{r[k]['ll']:.4f}<br>{f(r[k]['vs_production'])}" for k in ("tune", "2024+ tournament", "2024+ hm")]
        L.append(f"| {r['config']} | {w} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
