"""Sweep Weng-Lin's mu half-life (days without games), each value held fixed for all periods.

Production stream, scored on 2023+ like scripts/progressive.py; tau_day and legacy_queen_p are
re-tuned per half-year for every half-life, everything else is fixed at the latest production
choice. Writes results/decay_sweep.md.

    python scripts/decay_sweep.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.grids import production_params  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import evaluate  # noqa: E402

HALF_LIVES = [math.inf, 5840, 2920, 1460, 1095, 730, 547, 365, 180, 90]


def main() -> None:
    prod = production_params()
    base = {k: [v] for k, v in prod.items()} | {"tau_day": [0, 0.01, 0.03], "legacy_queen_p": [0.0, 0.8, 2.0]}
    raters = [(str(h), "WengLin", base | {"mu_halflife_days": [h]}) for h in HALF_LIVES]
    games, _ = load_stream()
    rows, stitched = evaluate(games, raters)
    y = np.array([g.blue_won for g in games], float)
    src = np.array([g.source for g in games])
    blocks = np.array([g.session for g in games])
    ref = stitched[str(math.inf)]
    lines = ["# Skill decay sweep (Weng–Lin mu half-life over days without games)", "",
             "Each half-life is fixed for every period; tau_day and legacy_queen_p are re-tuned per half-year. "
             "Fixed: " + ", ".join(f"{k}={v}" for k, v in prod.items() if k not in ("tau_day", "legacy_queen_p")) + ".", "",
             "| Half-life | HM LL | Δ vs none [95% CI] | Tournament LL | Δ vs none [95% CI] | tau_day chosen |",
             "|---|---|---|---|---|---|"]
    df = pd.DataFrame(rows)
    for h in HALF_LIVES:
        p = stitched[str(h)]
        cells = []
        for s in ("hm", "tournament"):
            m = ~np.isnan(ref) & (src == s)
            a, b = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
            cells += [f"{a.mean():.4f}", f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}]"]
        taus = df[(df.rater == str(h)) & (df.source == "tournament")].params.map(lambda x: x["tau_day"])
        label = "none" if math.isinf(h) else f"{h} d ({h / 365:.1f} y)"
        lines.append(f"| {label} | " + " | ".join(cells) + f" | {' '.join(map(str, taus))} |")
    Path("results/decay_sweep.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
