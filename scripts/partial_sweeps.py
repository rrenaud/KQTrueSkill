"""Sweeps for the partial-login experiment (step 2 of docs/partial_logins_plan.md): one setting at a time
around a base config, scored by log loss on the stream's fully known games (the measure that decides; the
tuning year chooses, the years after it report) and on the partial games. Writes
results/partial_sweeps.{md,json}.

Sweeps:
  min_logins      3 / 4 / 5 / 6 (the anonymous-seats variant): do thinner games still help the stream?
  anonymous prior anon_sigma0 0.25 / 0.5 / 1, scope per cabinet / scene / global
  guesser         session_tau_min, w_cab, halflife_days, w_other, one at a time around the report's guesser
  set gap         1.5 / 2 / 3 min, with set fills and set unknowns

Each config's games differ (min_logins, set gap), but the stream's games are the same in every one, so the
stream columns are paired: differences against the base config come with 95% intervals over cabinet-day
sessions.

    python scripts/partial_sweeps.py                # all sweeps
    python scripts/partial_sweeps.py --only prior   # one group
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.grids import PRODUCTION  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.partial import (MixtureWengLin, Presence, SeatGuesser, cabinet_scenes, from_game,  # noqa: E402
                                 from_partial, load_partial_games, run_mix)
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TUNE = (pd.Timestamp("2023-01-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC"))
BASE_GUESSER = dict(w_cab=0.01, session_tau_min=20, w_other=0.5)  # "session + regulars" in partial_logins.py
BASE = dict(min_logins=5, gap=2.0, guesser=None, fills=False, set_anon=False, anon_scope="cabinet", rater={})


def configs(only: str | None) -> list[tuple[str, str, dict]]:
    out = []
    add = lambda group, label, **kw: out.append((group, label, {**BASE, **kw}))  # noqa: E731
    add("base", "anonymous seats, min 5 logins")
    for n in (3, 4, 6):
        add("min_logins", f"min {n} logins", min_logins=n)
    for s in (0.25, 1.0):
        add("prior", f"anon_sigma0 {s}", rater={"anon_sigma0": s})
    for scope in ("scene", "*"):
        add("prior", f"unknowns per {'scene' if scope == 'scene' else 'role only (global)'}", anon_scope=scope)
    add("guesser", "guesser base", guesser=BASE_GUESSER)
    for k, vals in (("session_tau_min", (10, 40)), ("w_cab", (0, 0.003, 0.03)), ("halflife_days", (30, 180)),
                    ("w_other", (2.0, 5.0))):
        for v in vals:
            add("guesser", f"guesser {k} {v}", guesser={**BASE_GUESSER, k: v})
    for gap in (1.5, 2.0, 3.0):
        add("set gap", f"set fills + set unknowns, gap {gap}", gap=gap, fills=True, set_anon=True)
    return [c for c in out if only is None or c[0] in ("base", only)]


_G: dict = {}
_FORK = multiprocessing.get_context("fork")


def _job(i: int) -> tuple[int, list, np.ndarray]:
    _, _, c = _G["configs"][i]
    partial = _G["partial"][(c["min_logins"], c["gap"])]
    pred = upd = None
    if c["guesser"]:
        pred = SeatGuesser(_G["pres"], two_sided=False, **c["guesser"])
        upd = SeatGuesser(_G["pres"], two_sided=True, **c["guesser"])
    mixed = [from_partial(g, pred, upd, anon_scope=c["anon_scope"], fills=c["fills"], set_anon=c["set_anon"],
                          scene_of=_G["scenes"]) for g in partial]
    games = sorted(_G["base"] + mixed, key=lambda g: (g.start, g.id))
    p = run_mix(MixtureWengLin(**{**PRODUCTION, **c["rater"]}), games)
    return i, [(g.id, g.source, g.start, g.session, g.blue_won) for g in games], p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["min_logins", "prior", "guesser", "set gap"])
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    args = ap.parse_args()
    t0 = time.time()
    cfgs = configs(args.only)
    stream, _ = load_stream(partial=False)  # the partial games are what these variants add
    scenes = cabinet_scenes()
    partial = {}
    for key in sorted({(c["min_logins"], c["gap"]) for _, _, c in cfgs}):
        partial[key] = load_partial_games(stream, key[0], max_gap_min=key[1])
        print(f"min {key[0]} logins, gap {key[1]}: {len(partial[key])} partial games ({time.time() - t0:.0f}s)",
              file=sys.stderr)
    _G.update(configs=cfgs, partial=partial, scenes=scenes, base=[from_game(g) for g in stream],
              pres=Presence.build(stream, scenes) if any(c["guesser"] for _, _, c in cfgs) else None)
    res = {}
    with ProcessPoolExecutor(min(args.workers, len(cfgs)), mp_context=_FORK) as ex:
        for i, rows, p in ex.map(_job, range(len(cfgs))):
            res[i] = (rows, p)
    print(f"rated {len(cfgs)} configs ({time.time() - t0:.0f}s)", file=sys.stderr)

    def frame(i):
        rows, p = res[i]
        d = pd.DataFrame(rows, columns=["id", "source", "start", "session", "blue_won"]).assign(p=p)
        d["ll"] = log_loss(d.p.to_numpy(), d.blue_won.to_numpy(float))
        return d
    base = frame(0)
    sm = (base.source != "partial") & (base.source != "legacy")
    base_s = base[sm].set_index("id")
    out = []
    for i, (group, label, c) in enumerate(cfgs):
        d = frame(i)
        era = d.source != "legacy"
        tune = era & (d.start >= TUNE[0]) & (d.start < TUNE[1])
        test = era & (d.start >= TUNE[1])
        s = d[(d.source != "partial") & era].set_index("id").loc[base_s.index]
        st = (s.start >= TUNE[1]).to_numpy()
        row = {"group": group, "label": label, "config": {k: v for k, v in c.items() if v != BASE[k]},
               "partial_games": int((d.source == "partial").sum()),
               "tune_stream": float(s.ll[~st & (s.start >= TUNE[0]).to_numpy()].mean()),
               "tune_all": float(d.ll[tune].mean()),
               "test_stream": float(s.ll[st].mean()),
               "test_partial": float(d.ll[test & (d.source == "partial")].mean())}
        if i:
            row["test_stream_vs_base"] = block_bootstrap_diff(s.ll[st].to_numpy(), base_s.ll[st].to_numpy(),
                                                              s.session[st].to_numpy())
        out.append(row)
    stem = ROOT / ("results/partial_sweeps" + (f"_{args.only.replace(' ', '_')}" if args.only else ""))
    stem.with_suffix(".json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    stem.with_suffix(".md").write_text(report(out))
    print(report(out))
    print(f"done ({time.time() - t0:.0f}s)", file=sys.stderr)


def report(out: list[dict]) -> str:
    L = ["# Partial-login sweeps", "",
         "Generated by `scripts/partial_sweeps.py` (step 2 of `docs/partial_logins_plan.md`). One setting at a time "
         "around the base config (every empty seat a per-cabinet unknown player, games with at least 5 seats "
         "known, production Weng-Lin settings). *Stream* is log loss in bits on the stream's fully known games, "
         f"the measure that decides: the tuning year ({TUNE[0].date()} to {TUNE[1].date()}) chooses, the years after "
         "it report, with the difference against the base (95% CI over cabinet-day sessions; negative is better). "
         "*Partial* is the partial games' own log loss after the tuning year; it isn't paired across configs whose "
         "games differ.", "",
         "| Group | Config | partial games | tune: stream | test: stream | vs base | test: partial |",
         "|---|---|---|---|---|---|---|"]
    for r in out:
        d = r.get("test_stream_vs_base")
        vs = f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]" if d else "-"
        L.append(f"| {r['group']} | {r['label']} | {r['partial_games']:,} | {r['tune_stream']:.4f} | "
                 f"{r['test_stream']:.4f} | {vs} | {r['test_partial']:.4f} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
