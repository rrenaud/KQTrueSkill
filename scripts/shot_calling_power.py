"""Could we see a saturating shot-calling effect if it were there? A planted-effect power check.

Plants a known effect in simulated results on the real games and lineups:
  - a random fraction of players are shot callers (unrelated to skill, the easiest case);
  - a team with at least one caller gets +delta log-odds; a second caller adds nothing,
    a team with none gets nothing (so lacking a caller hurts relative to having one);
  - results are drawn from sigmoid(real Weng-Lin logit + delta * (blue has caller - gold has caller)).
Weng-Lin is then re-run on the simulated results (so its ratings can soak up part of the effect,
as they would in real data), and the same online models as scripts/team_effects.py are scored on
games from 2024 on:
  control    Weng-Lin + an extra additive term per player (mean over the team)
  soft max   control + a learned per-player latent pooled by a soft maximum (tau = 0.15)
  oracle     control + the true "has a caller" difference as a feature (what labels would give)

Writes results/shot_calling_power.md.

    python scripts/shot_calling_power.py --deltas 0.3 --seeds 1    # smoke test
    python scripts/shot_calling_power.py
"""

from __future__ import annotations

import argparse
import dataclasses
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.grids import production_params  # noqa: E402
from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff  # noqa: E402
from kqtrueskill.raters import WengLin  # noqa: E402
from kqtrueskill.tournament import load_tournament_games  # noqa: E402
from team_effects import FEATURES, build_features, ll, logit, run  # noqa: E402

CONTROL = dict(lr_w=0.1, lr_c=0.4, lam=0.01)  # the settings team_effects.py chose for the control


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deltas", type=float, nargs="+", default=[0.0, 0.1, 0.2, 0.3, 0.5])
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--caller-share", type=float, default=0.13, help="share of players who are callers")
    ap.add_argument("--test-start", default="2024-01-01")
    args = ap.parse_args()

    params = production_params()
    hm = load_games()
    tourn, _ = load_tournament_games()
    ids = {g.id for g in hm}
    games = sorted(hm + [g for g in tourn if g.id not in ids], key=lambda g: (g.start, g.id))
    df = build_features()
    order = {gid: i for i, gid in enumerate(df.id)}
    assert len(order) == len(games) and all(g.id in order for g in games), "games.json is out of date"
    games = sorted(games, key=lambda g: order[g.id])
    real_logit = df.base.to_numpy()
    test_t = (pd.Timestamp(args.test_start, tz="UTC") - pd.Timestamp("1970-01-01", tz="UTC")).total_seconds() / 86400
    test = (df.t >= test_t).to_numpy()
    sessions = df.session.to_numpy()
    players = sorted({u for ids_ in df.blue.tolist() + df.gold.tolist() for u in ids_})

    lines = ["# Could we detect a saturating shot-calling effect?", "",
             f"{args.caller_share:.0%} of players are planted as callers at random; a team with one or more gets "
             "+delta log-odds and extra callers add nothing. Weng-Lin is re-run on the simulated results, then each "
             f"model is scored on the {test.sum()} games from {args.test_start}. Negative Δ means the model beats "
             "the additive control. 0.1 log-odds is about 2.5 points of win probability in an even game.", "",
             "The last columns look at matchups where exactly one team has a caller: how far the additive control's "
             "pregame prediction misses that team's actual win rate (percentage points; positive = the caller team "
             "wins more than predicted), and the weight the oracle learns for having a caller.", "",
             "| delta | seed | teams with a caller | with 2+ | soft max vs control [95% CI] | oracle (labels) vs control [95% CI] "
             "| control's miss, caller vs none | same for oracle | oracle's caller weight |",
             "|---|---|---|---|---|---|---|---|---|"]
    for delta in args.deltas:
        for seed in range(args.seeds):
            rng = np.random.default_rng(seed)
            callers = set(np.array(players)[rng.random(len(players)) < args.caller_share].tolist())
            nb = np.array([sum(u in callers for u in t) for t in df.blue])
            ng = np.array([sum(u in callers for u in t) for t in df.gold])
            has = (nb > 0).astype(float) - (ng > 0).astype(float)
            y = (rng.random(len(df)) < 1 / (1 + np.exp(-(real_logit + delta * has)))).astype(float)
            r = WengLin(**params)
            base = np.empty(len(games))
            for i, g in enumerate(games):
                g2 = dataclasses.replace(g, blue_won=bool(y[i]))
                base[i] = logit(r.predict(g2))
                r.update(g2)
            sim = df.assign(base=base, y=y, blue_caller=(nb > 0).astype(float), gold_caller=(ng > 0).astype(float))
            tune = ~test & (df.t >= df.t.quantile(0.05)).to_numpy()

            def tuned(taus_options):
                """Best of a small grid on the pre-test games, so every model is tuned the same way."""
                best = None
                for lr_c in (0.05, 0.15, 0.4):
                    for taus in taus_options:
                        p, w, _ = run(sim, FEATURES, lr_w=CONTROL["lr_w"], lr_c=lr_c, lam=CONTROL["lam"], taus=taus)
                        score = ll(p[tune], y[tune]).mean()
                        if best is None or score < best[0]:
                            best = (score, p, lr_c)
                return best[1], best[2]
            p_ctrl, ctrl_lr = tuned([(math.inf,)])
            p_soft, _ = tuned([(math.inf, 0.15), (math.inf, 0.5)])
            # the control plus the true labels, with the control's own settings
            p_orac, w_orac, _ = run(sim, FEATURES + ["caller"], taus=(math.inf,), lr_w=CONTROL["lr_w"], lr_c=ctrl_lr,
                                    lam=CONTROL["lam"])
            one = test & (np.abs(has) == 1)  # exactly one team has a caller

            def miss(p):
                yc = np.where(has[one] > 0, y[one], 1 - y[one])  # did the caller team win
                pc = np.where(has[one] > 0, p[one], 1 - p[one])
                return 100 * (yc - pc).mean()
            cells = []
            for p in (p_soft, p_orac):
                d, lo, hi = block_bootstrap_diff(ll(p[test], y[test]), ll(p_ctrl[test], y[test]), sessions[test])
                cells.append(f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}]")
            share = np.concatenate([nb, ng])
            lines.append(f"| {delta} | {seed} | {(share > 0).mean():.0%} | {(share > 1).mean():.0%} | {cells[0]} | {cells[1]} "
                         f"| {miss(p_ctrl):+.1f} (n={one.sum()}) | {miss(p_orac):+.1f} | {w_orac[-1]:+.3f} |")
            print(lines[-1], flush=True)
    Path("results/shot_calling_power.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
