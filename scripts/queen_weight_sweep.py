"""Log loss vs Weng-Lin queen weight.

For each queen weight, every other setting of the production grid is re-tuned per
half-year exactly as in scripts/progressive.py (settings chosen on the previous 365 days),
and 2023+ games are scored. Writes results/queen_weight_sweep.json and .md.

    python scripts/queen_weight_sweep.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.grids import FULL  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import evaluate  # noqa: E402

WEIGHTS = [0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 14]
REF = 2


def main() -> None:
    grid = next(g for label, name, g in FULL if label == "Weng-Lin, queen/drone split")
    raters = [(f"qw={w}", "WengLin", {**grid, "queen_weight": [w]}) for w in WEIGHTS]
    games, _ = load_stream()
    rows, stitched = evaluate(games, raters)
    y = np.array([g.blue_won for g in games], float)
    src = np.array([g.source for g in games])
    blocks = np.array([g.session for g in games])
    ref = stitched[f"qw={REF}"]
    out = []
    for w in WEIGHTS:
        p = stitched[f"qw={w}"]
        rec = {"queen_weight": w}
        for s in ("hm", "tournament"):
            m = ~np.isnan(ref) & (src == s)
            a, b = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
            rec[s] = {"n": int(m.sum()), "ll": float(a.mean()), "d_vs_ref": d, "lo": lo, "hi": hi}
        out.append(rec)
    Path("results/queen_weight_sweep.json").write_text(json.dumps({"ref": REF, "rows": out}, indent=1))
    lines = ["# Log loss vs queen weight (bits, 2023+)", "",
             f"Every other Weng-Lin setting re-tuned per half-year. Δ is against queen weight {REF}, with a 95% "
             "bootstrap interval over cabinet-days.", "",
             "| Queen weight | Logged-in LL | Δ [95% CI] | Tournament LL | Δ [95% CI] |", "|---|---|---|---|---|"]
    for r in out:
        cells = [f"{r[s]['ll']:.4f} | {r[s]['d_vs_ref']:+.4f} [{r[s]['lo']:+.4f}, {r[s]['hi']:+.4f}]" for s in ("hm", "tournament")]
        lines.append(f"| {r['queen_weight']} | " + " | ".join(cells) + " |")
    Path("results/queen_weight_sweep.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
