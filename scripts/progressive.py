"""Rolling-origin validation by half-year, scored separately on HM and inferred tournament games.

Every config of every rater runs once over the full time-ordered stream (ratings
carry state throughout). For each half-year test period, each rater's config is
chosen by log loss over all games in the preceding `--tune-days`, then scored on
the period. So every test number uses hyperparameters chosen from earlier data only.

Three streams are compared (only HiveMind-era games are scored):
  hm                    only games with all 10 players logged in
  hm+tourn              production: those plus tournament games whose lineups were inferred
                        from rosters, plus 2016-2020 games from the old spreadsheets (kqtrueskill/legacy.py)
  hm+tourn, no legacy   the same without the old games

    python scripts/progressive.py
    python scripts/progressive.py --quick --limit 1500    # smoke test
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.grids import FULL, PRODUCTION, PRODUCTION_LABEL, REFINE  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, expand_grid, log_loss, run_configs  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

FIRST_TEST = pd.Timestamp("2023-01-01", tz="UTC")
LAST_TEST = pd.Timestamp("2027-01-01", tz="UTC")  # 2026H2 runs through the latest API games


def periods():
    """Half-year [start, end) test periods."""
    starts = pd.date_range(FIRST_TEST, LAST_TEST, freq="6MS", tz="UTC")
    return list(zip(starts[:-1], starts[1:]))


def label(start: pd.Timestamp) -> str:
    return f"{start.year}H{1 if start.month < 7 else 2}"


CHUNK = 4000  # configs whose predictions are held in memory at once


def evaluate(games, raters, tune_days: int = 365, refine: dict | None = None):
    """Rolling-origin evaluation of each (label, rater name, grid) over one stream: (rows of
    per-period results, stitched selected preds per rater).

    Each half-year's config is the one with the lowest log loss over the preceding `tune_days`.
    Grids run CHUNK configs at a time, keeping only each config's mean tuning loss per period,
    so memory doesn't grow with the grid; the chosen configs are then rerun for their
    predictions. `refine` ({rater label: grid}) adds a second stage: each window's chosen config is
    retried with every refinement on top (zeros included), and the best of those is kept.
    Chunking can't change the choice: each config's mean loss comes from its own
    row, with the same 2-d reduction as over the whole grid (a 1-d mean rounds differently in the
    last bit and can flip near-ties), and ties go to the earliest config either way."""
    y = np.array([g.blue_won for g in games], float)
    t = pd.DatetimeIndex([g.start for g in games])
    src = np.array([g.source for g in games])
    windows = []
    for start, end in periods():
        tune = (t >= start - pd.Timedelta(days=tune_days)) & (t < start)
        test = (t >= start) & (t < end)
        if tune.any() and test.any():
            windows.append((start, tune, test))
    tune_masks = [w[1] for w in windows]
    best = {}
    for rlabel, name, grid in raters:
        configs = expand_grid(grid)
        means = np.empty((len(configs), len(windows)))
        for c0 in range(0, len(configs), CHUNK):
            (_, preds), = run_configs([(name, configs[c0:c0 + CHUNK], games)])
            losses = np.stack([log_loss(row, y) for row in preds])  # row by row stays in cache
            del preds
            for k, m in enumerate(tune_masks):  # the same 2-d reduction as over the whole grid, so ties break alike
                means[c0:c0 + len(losses), k] = losses[:, m].mean(1)
        chosen_configs = [configs[int(np.argmin(means[:, k]))] for k in range(len(windows))]
        extra = expand_grid((refine or {}).get(rlabel, {}))
        if extra:  # second stage: each window's choice with every refinement on top
            cands = [[{**c, **e} for e in extra] for c in chosen_configs]
            flat = list({json.dumps(c, sort_keys=True, default=str): c for cs in cands for c in cs}.values())
            (_, preds), = run_configs([(name, flat, games)])
            losses = np.stack([log_loss(row, y) for row in preds])
            row_of = {json.dumps(c, sort_keys=True, default=str): i for i, c in enumerate(flat)}
            for k, (m, cs) in enumerate(zip(tune_masks, cands)):
                rows_k = [row_of[json.dumps(c, sort_keys=True, default=str)] for c in cs]
                chosen_configs[k] = cs[int(np.argmin(losses[rows_k][:, m].mean(1)))]
        best[rlabel] = (name, chosen_configs)
    rows, stitched = [], {}
    for rlabel, (name, chosen_configs) in best.items():
        unique = list({json.dumps(c, sort_keys=True, default=str): c for c in chosen_configs}.values())
        (_, preds), = run_configs([(name, unique, games)])
        pred_of = {json.dumps(c, sort_keys=True, default=str): p for c, p in zip(unique, preds)}
        chosen = np.full(len(games), np.nan)
        for (start, _, test), cfg in zip(windows, chosen_configs):
            p = pred_of[json.dumps(cfg, sort_keys=True, default=str)]
            chosen[test] = p[test]
            loss = log_loss(p, y)
            for s_ in ("hm", "tournament"):
                m = test & (src == s_)
                if m.any():
                    rows.append({"rater": rlabel, "period": label(start), "source": s_, "n": int(m.sum()),
                                 "ll": float(loss[m].mean()), "params": cfg})
        stitched[rlabel] = chosen
    return rows, stitched


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--tune-days", type=int, default=365)
    ap.add_argument("--out", type=Path, default=Path("results/progressive"))
    args = ap.parse_args()

    raters = [(l, n, {k: v[:1] for k, v in g.items()}) if args.quick else (l, n, g) for l, n, g in FULL]
    raters = [r for r in raters if r[0] != "SideRate (per map)"]
    # the fixed settings the published ratings use, scored next to the tuned Weng-Lin
    raters.append((PRODUCTION_LABEL, "WengLin", {k: [v] for k, v in PRODUCTION.items()}))
    try:
        import sklearn  # noqa: F401
    except ImportError:  # the comparison-only RollingLogistic; the exported ratings use Weng-Lin
        print("scikit-learn isn't installed: leaving Rolling logistic out of the comparison", file=sys.stderr)
        raters = [r for r in raters if r[1] != "RollingLogistic"]
    combined, stats = load_stream()
    hm = [g for g in combined if g.source == "hm"]
    streams = {"hm": hm, "hm+tourn": combined, "hm+tourn, no legacy": [g for g in combined if g.source != "legacy"],
               "hm+tourn, no partial": [g for g in combined if g.source != "partial"]}
    if args.limit:
        cutoff = streams["hm+tourn, no legacy"][: args.limit][-1].start
        streams = {k: [g for g in v if g.start <= cutoff] for k, v in streams.items()}
    print(f"tournament inference: {stats}")

    for sname, games in streams.items():
        n_src = pd.Series([g.source for g in games]).value_counts().to_dict()
        print(f"  stream {sname}: {len(games)} games {n_src}", flush=True)
    all_rows, stitched_all = [], {}
    for sname, games in streams.items():
        t0 = time.time()
        rows, stitched = evaluate(games, raters, args.tune_days, REFINE)
        print(f"  {sname}: {sum(len(expand_grid(g)) for _, _, g in raters)} configs (+ refinements) in "
              f"{time.time() - t0:.0f}s", flush=True)
        for r in rows:
            r["stream"] = sname
        all_rows += rows
        stitched_all[sname] = (games, stitched)

    df = pd.DataFrame(all_rows)
    lines = [
        "# Rolling-origin validation by half-year", "",
        f"Each half-year from {FIRST_TEST:%Y-%m} to {LAST_TEST:%Y-%m} is scored with hyperparameters chosen by "
        f"log loss over the preceding {args.tune_days} days of the same stream. Ratings are updated "
        "continuously; every prediction uses only earlier games. Log loss is in bits: a coin flip scores 1, "
        "lower is better.", "",
        f"Tournament lineup inference: {stats.matched} of {stats.tournament_games} tournament games matched "
        f"to a HiveMind tournament; {stats.kept} with a complete lineup "
        f"(queens: {dict(stats.queen_source)}; drones: {dict(stats.drone_source)}).", "",
    ]
    # pooled over all test periods
    lines += ["## All test periods pooled", "",
              "Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over "
              "cabinet-day sessions.", "",
              "| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |",
              "|---|---|---|---|---|---|"]
    summary = []
    for sname, (games, stitched) in stitched_all.items():
        y = np.array([g.blue_won for g in games], float)
        src = np.array([g.source for g in games])
        blocks = np.array([g.session for g in games])
        ref = stitched["SideRate (global)"]
        scored = ~np.isnan(ref)
        for rlabel, p in stitched.items():
            cells = []
            for s in ("hm", "tournament"):
                m = scored & (src == s)
                if not m.any():
                    cells += ["–", "–"]
                    continue
                loss, rloss = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
                d, lo, hi = block_bootstrap_diff(loss, rloss, blocks[m])
                cells += [f"{loss.mean():.4f} (n={m.sum()})", f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}]"]
                summary.append({"stream": sname, "rater": rlabel, "source": s, "n": int(m.sum()),
                                "ll": float(loss.mean()), "delta": d, "lo": lo, "hi": hi})
            lines.append(f"| {sname} | {rlabel} | " + " | ".join(cells) + " |")

    lines += ["", "## By period", ""]
    for s in ("hm", "tournament"):
        sub = df[df.source == s]
        if sub.empty:
            continue
        piv = sub.pivot_table(index=["stream", "rater"], columns="period", values="ll")
        n = sub.drop_duplicates(["stream", "period"]).pivot_table(index="stream", columns="period", values="n")
        lines += [f"### {'HM (10-login)' if s == 'hm' else 'Inferred tournament'} games: log loss", "",
                  "| Stream | Rater | " + " | ".join(piv.columns) + " |",
                  "|---|---|" + "---|" * len(piv.columns)]
        for (sname, rlabel), r in piv.iterrows():
            lines.append(f"| {sname} | {rlabel} | " + " | ".join(f"{v:.3f}" for v in r.values) + " |")
        for sname, r in n.iterrows():
            lines.append(f"| {sname} | *games* | " + " | ".join(f"{int(v)}" if v == v else "–" for v in r.values) + " |")
        lines.append("")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{args.out}.md").write_text("\n".join(lines) + "\n")
    df.to_json(f"{args.out}_periods.json", orient="records", indent=1, default_handler=str)
    Path(f"{args.out}.json").write_text(json.dumps(summary, indent=1))
    for sname, (games, stitched) in stitched_all.items():
        np.savez(f"{args.out}_{re.sub(r'\W+', '_', sname)}_preds.npz", game_id=[g.id for g in games],
                 source=[g.source for g in games], y=[g.blue_won for g in games], **stitched)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
