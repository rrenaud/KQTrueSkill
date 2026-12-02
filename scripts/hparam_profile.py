"""Evidence for the fixed production Weng-Lin settings and the pruned grid.

1. Profile: for each hyperparameter value of the wider (pre-pruning) Weng-Lin grid, force it, re-tune
   everything else per half-year on the previous 365 days (as scripts/progressive.py), and compare
   2023+ log loss with unrestricted tuning.
2. Fixed vs tuned: the PRODUCTION settings (and b_wtime 0-5 on top of them) frozen for every
   half-year, against two-stage tuning (the full grid, then REFINE) and the pruned grid.

Writes results/hparam_profile.{json,md}. About a minute on 32 cores with kqfast built.

    python scripts/hparam_profile.py
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.grids import FULL, PRODUCTION, REFINE  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss, run_grids  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import evaluate, periods  # noqa: E402

LABEL = "Weng-Lin, queen/drone split"
# the grid before pruning (2026-12-01); the profile shows which values were dropped and why
WIDE = {"sigma0": [0.25, 0.5, 1], "sigma0_queen": [0.25, 0.5, 1, 2], "tau": [0, 0.02, 0.05],
        "tau_day": [0, 0.01, 0.03], "queen_weight": [1, 2, 3, 4], "k_side": [0.0, 0.01],
        "split_roles": [True], "legacy_queen_p": [0.0, 0.8, 2.0], "mu_halflife_days": [math.inf, 2920, 1460]}
SOURCES = (("hm", "Logged-in"), ("tournament", "Tournament"))


def fmt(r: dict) -> str:
    return f"{r['d']:+.4f} [{r['lo']:+.4f}, {r['hi']:+.4f}]"


def main() -> None:
    games, _ = load_stream()
    y = np.array([g.blue_won for g in games], float)
    t = pd.DatetimeIndex([g.start for g in games])
    src = np.array([g.source for g in games])
    blocks = np.array([g.session for g in games])

    def compare(a: np.ndarray, ref: np.ndarray, scored: np.ndarray) -> dict:
        out = {}
        for s, _ in SOURCES:
            m = scored & (src == s)
            d, lo, hi = block_bootstrap_diff(a[m], ref[m], blocks[m])
            out[s] = {"ll": float(a[m].mean()), "d": d, "lo": lo, "hi": hi, "n": int(m.sum())}
        return out

    # ---- 1. profile over the wide grid (first stage only) ----
    (configs, preds), = run_grids([("WengLin", WIDE, games)])
    losses = np.stack([log_loss(p, y) for p in preds]).astype(np.float32)
    del preds
    wins = [((t >= s - pd.Timedelta(days=365)) & (t < s), (t >= s) & (t < e)) for s, e in periods()]
    wins = [(a, b) for a, b in wins if a.any() and b.any()]
    tune_ll = np.stack([losses[:, tu].mean(1) for tu, _ in wins])

    def stitch(idx: np.ndarray):
        out, picks = np.full(len(games), np.nan), []
        for k, (_, te) in enumerate(wins):
            b = idx[int(np.argmin(tune_ll[k, idx]))]
            out[te] = losses[b, te]
            picks.append(b)
        return out, picks

    ref, ref_picks = stitch(np.arange(len(configs)))
    scored = ~np.isnan(ref)
    profile = {}
    for h, vals in WIDE.items():
        if len(vals) < 2:
            continue
        rows = []
        for v in vals:
            a, _ = stitch(np.array([i for i, c in enumerate(configs) if c[h] == v]))
            rows.append({"value": v, "chosen": sum(configs[b][h] == v for b in ref_picks), **compare(a, ref, scored)})
        profile[h] = rows

    # ---- 2. fixed vs tuned (two-stage, as production used to) ----
    full = next(g for l, _, g in FULL if l == LABEL)
    one = {k: [v] for k, v in PRODUCTION.items()}
    raters = [("tuned, wide grid", "WengLin", WIDE), ("tuned, pruned grid", "WengLin", full),
              ("fixed (production)", "WengLin", one)]
    raters += [(f"fixed, b_wtime {b}", "WengLin", {**one, "b_wtime": [b]}) for b in range(6) if b != PRODUCTION["b_wtime"]]
    _, st = evaluate(games, raters, 365, {"tuned, wide grid": REFINE[LABEL], "tuned, pruned grid": REFINE[LABEL]})
    lls = {k: log_loss(p, y) for k, p in st.items()}
    scored2 = ~np.isnan(st["tuned, wide grid"])
    fixed = {k: compare(v, lls["tuned, wide grid"], scored2) for k, v in lls.items()}

    Path("results/hparam_profile.json").write_text(json.dumps(
        {"profile": profile, "fixed_vs_tuned": fixed, "production": PRODUCTION}, indent=1, default=str))

    lines = ["# Weng-Lin hyperparameters: profile and fixed settings (bits, 2023+)", "",
             "Log loss in bits; Δ < 0 is better. 95% intervals from a paired bootstrap over cabinet-day sessions.", "",
             "## Profile: force one value, re-tune the rest", "",
             "Each half-year is scored with the best settings over the previous 365 days, with one hyperparameter "
             "forced to the value shown. Δ is against unrestricted tuning over the wide grid. *Chosen* counts the "
             f"half-years (of {len(wins)}) whose unrestricted choice had that value.", "",
             "| Hyperparameter | Value | Chosen | Logged-in Δ | Tournament Δ |", "|---|---|---|---|---|"]
    for h, rows in profile.items():
        for r in rows:
            lines.append(f"| `{h}` | {r['value']} | {r['chosen']} | {fmt(r['hm'])} | {fmt(r['tournament'])} |")
    lines += ["", "## Fixed settings vs tuning", "",
              "Δ is against two-stage tuning over the wide grid (first stage, then `b_wtime` on top), re-chosen every "
              "half-year. Production settings: " + ", ".join(f"`{k}` {v}" for k, v in PRODUCTION.items()) + ".", "",
              "| Settings | Logged-in LL | Δ | Tournament LL | Δ |", "|---|---|---|---|---|"]
    for k, r in fixed.items():
        lines.append(f"| {k} | {r['hm']['ll']:.4f} | {fmt(r['hm'])} | {r['tournament']['ll']:.4f} | {fmt(r['tournament'])} |")
    Path("results/hparam_profile.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
