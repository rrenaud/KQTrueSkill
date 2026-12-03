"""Write the slim HiveMind snapshot (data/hivemind_slim/, see kqtrueskill/hivemind.py) from the full
export, so data prep can run without it (fast mode: KQ_HM=slim, or the export not on disk).

One pass over the export's game.csv and usergame.csv; results/seat_roles.parquet (scripts/seat_roles.py,
from the event logs) is cut to the kept games if present, and summarized into per-user drone profile
days (team roles) over every game. Rerun after a new export or seat_roles.

    python scripts/scan_hivemind.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import DEFAULT_DATA_DIR  # noqa: E402
from kqtrueskill.hivemind import scan, write_snapshot  # noqa: E402
from kqtrueskill.paths import HIVEMIND_SLIM_DIR  # noqa: E402
from kqtrueskill.roles import SEAT_ROLES, drone_days  # noqa: E402


def main() -> None:
    if not (DEFAULT_DATA_DIR / "game.csv").exists():
        sys.exit(f"no HiveMind export at {DEFAULT_DATA_DIR}")
    snap = scan(pd.read_csv(DEFAULT_DATA_DIR / "game.csv"), pd.read_csv(DEFAULT_DATA_DIR / "usergame.csv"))
    if not SEAT_ROLES.exists():
        print(f"warning: no {SEAT_ROLES}; the snapshot has no seat roles (first speed warriors)")
    write_snapshot(snap, pd.read_parquet(SEAT_ROLES) if SEAT_ROLES.exists() else None,
                   drone_days() if SEAT_ROLES.exists() else None)
    m = snap["manifest"]
    size = sum(f.stat().st_size for f in HIVEMIND_SLIM_DIR.iterdir()) / 1e6
    print(f"wrote {HIVEMIND_SLIM_DIR}: {m['kept_games']} of {m['games']} games, "
          f"export through game {m['last_game_id']} ({m['last_game_start'][:10]}), {size:.1f} MB")


if __name__ == "__main__":
    main()
