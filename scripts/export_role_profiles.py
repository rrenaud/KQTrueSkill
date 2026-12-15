"""Each player's drone profile and what it does in the production ratings, for player pages.

From kqtrueskill/roles.py: time not spent as a warrior, berries and snail per drone game (event logs,
shrunk toward the average with roles.PRIOR_GAMES pseudo-games). Production Weng-Lin adds
-b_wtime * (difference in the warriors' mean time not as a warrior) to a game's log-odds, where a
team's warriors are its three drones other than the one with the most drone work. So as one of
three warriors, a player shifts their team's log-odds by -b_wtime * (time - average) / 3;
warrior_points is that shift as win-chance points at an even game.

Writes results/role_profiles.json.

    python scripts/export_role_profiles.py      (after scripts/progressive.py)
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.grids import production_params  # noqa: E402
from kqtrueskill.roles import player_profiles  # noqa: E402


def main() -> None:
    prof, mean, last_day = player_profiles()
    b = float(production_params().get("b_wtime", 0.0))
    players = []
    for u, p in sorted(prof.items()):
        shift = -b * (p["time"] - mean["time"]) / 3
        players.append({"id": u, "n": p["n"], "time": round(p["time"], 4), "berries": round(p["berries"], 3),
                        "snail": round(p["snail"], 1), "work": round(p["work"], 3),
                        "warrior_points": round(100 * (1 / (1 + math.exp(-shift)) - 0.5), 2)})
    through = (date(1970, 1, 1) + timedelta(days=last_day)).isoformat() if last_day is not None else None
    Path("results/role_profiles.json").write_text(json.dumps(
        {"b_wtime": b, "means": {k: round(v, 4) for k, v in mean.items()}, "through": through, "players": players}, indent=0))
    print(f"wrote results/role_profiles.json: {len(players)} players, b_wtime={b}, event logs through {through}")


if __name__ == "__main__":
    main()
