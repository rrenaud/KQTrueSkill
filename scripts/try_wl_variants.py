"""Weng-Lin variants on the production stream, scored like scripts/progressive.py.

  base       production Weng-Lin (queen/drone split)
  +sw        the team's first speed warrior takes a larger share of each update (sw_credit)
  +decay     mu decays toward 0 with days off (mu_halflife_days)
  +both

Every variant re-tunes tau_day and legacy_queen_p per half-year alongside its own new
parameter; the other settings are fixed at the latest production choice. Each variant's
grid includes the base settings, so it can only win by choosing them less often.

    python scripts/try_wl_variants.py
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

INF = math.inf
SW = [0, 0.5, 1, 2, 3, 5]
HL = [INF, 2920, 1460, 730]


def main() -> None:
    prod = production_params()
    base = {k: [v] for k, v in prod.items()} | {"tau_day": [0, 0.01, 0.03], "legacy_queen_p": [0.0, 0.8, 2.0]}
    raters = [("base", "WengLin", base),
              ("+sw", "WengLin", base | {"sw_credit": SW}),
              ("+decay", "WengLin", base | {"mu_halflife_days": HL}),
              ("+both", "WengLin", base | {"sw_credit": SW, "mu_halflife_days": HL})]
    games, _ = load_stream()
    n_sw = sum(bool(g.first_sw) for g in games)
    print(f"{len(games)} games, {n_sw} with a known first speed warrior", flush=True)
    rows, stitched = evaluate(games, raters)

    y = np.array([g.blue_won for g in games], float)
    src = np.array([g.source for g in games])
    blocks = np.array([g.session for g in games])
    ref = stitched["base"]
    lines = ["# Weng–Lin variants: first-speed-warrior credit and skill decay", "",
             f"Production stream, {len(games):,} games; {n_sw:,} have a known first speed warrior "
             "(event logs through the end of the export, logged-in drones only). Each half-year 2023+ is scored "
             "with settings chosen on the previous 365 days. Fixed: "
             + ", ".join(f"{k}={v}" for k, v in prod.items() if k not in ("tau_day", "legacy_queen_p")) + ".", "",
             "| Variant | HM LL | Δ vs base [95% CI] | Tournament LL | Δ vs base [95% CI] |", "|---|---|---|---|---|"]
    for label, p in stitched.items():
        cells = []
        for s in ("hm", "tournament"):
            m = ~np.isnan(ref) & (src == s)
            lo_, lr = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(lo_, lr, blocks[m])
            cells += [f"{lo_.mean():.4f}", f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}]"]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    df = pd.DataFrame(rows)
    lines += ["", "## Settings chosen per half-year (tournament rows)", "",
              "| Variant | Period | sw_credit | mu half-life (days) | tau_day | legacy_queen_p |", "|---|---|---|---|---|---|"]
    for r in df[df.source == "tournament"].itertuples():
        pr = r.params
        lines.append(f"| {r.rater} | {r.period} | {pr.get('sw_credit', 0)} | {pr.get('mu_halflife_days', INF)} | "
                     f"{pr['tau_day']} | {pr['legacy_queen_p']} |")
    Path("results/wl_variants.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
