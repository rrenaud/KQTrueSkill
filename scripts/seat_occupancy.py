"""Who was in each seat: a person, a bot, or nobody, from game events.

Reads the logged-in game event shards (every game with at least one login; the export, through
2026-01-15). Every life starts with a `spawn` event {position, is_bot}: newer cabinet firmware fills
an unjoined drone seat with a bot (is_bot True), and a seat with no spawn at all had nobody in it.
A seat can change mid-game (a player joins over a bot, or leaves), so the counts are per life. Also
counted, as a check: the seat's own actions (carrying or depositing a berry, a gate, the snail, a kill
made, a glance), which an empty seat can't have.

Writes results/seat_occupancy.parquet: game_id, position_id (1-10), human_spawns, bot_spawns, actions.
A position missing from a game's rows had no spawn and no action. Games without events (after the
export, or never logged in) aren't in it.

    python scripts/seat_occupancy.py --limit 1      # smoke test on one shard
    python scripts/seat_occupancy.py                # all shards, one process per core
"""

from __future__ import annotations

import argparse
import csv
import gzip
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.paths import HIVEMIND_DIR  # noqa: E402

SHARDS = HIVEMIND_DIR / "logged_in_games"
# event -> index of the acting position in its values
ACTOR = {"carryFood": 0, "berryDeposit": 2, "berryKickIn": 2, "reserveMaiden": 2, "useMaiden": 3, "getOnSnail": 2,
         "playerKill": 2}


def shard(path: Path) -> list[tuple]:
    acc: dict = defaultdict(lambda: [0, 0, 0])  # (game, position) -> [human spawns, bot spawns, actions]
    with gzip.open(path, "rt", newline="") as f:
        r = csv.reader(f)
        next(r)
        for row in r:
            if len(row) < 5:
                continue
            kind = row[2]
            if kind != "spawn" and kind != "glance" and kind not in ACTOR:
                continue
            v = row[3].strip("{}").split(",")
            try:
                gid = int(row[4])
                if kind == "spawn":
                    acc[gid, int(v[0])][1 if v[1] == "True" else 0] += 1
                elif kind == "glance":
                    acc[gid, int(v[2])][2] += 1
                    acc[gid, int(v[3])][2] += 1
                else:
                    acc[gid, int(v[ACTOR[kind]])][2] += 1
            except (ValueError, IndexError):
                continue
    return [(g, p, *c) for (g, p), c in acc.items() if 1 <= p <= 10]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", type=Path, default=Path("results/seat_occupancy.parquet"))
    args = ap.parse_args()
    paths = sorted(SHARDS.glob("gameevents_*.csv.gz"))[: args.limit]
    rows = []
    with ProcessPoolExecutor(min(args.workers, len(paths))) as ex:
        for i, part in enumerate(ex.map(shard, paths), 1):
            rows += part
            if i % 50 == 0 or i == len(paths):
                print(f"  {i}/{len(paths)} shards", flush=True)
    df = pd.DataFrame(rows, columns=["game_id", "position_id", "human_spawns", "bot_spawns", "actions"])
    df = df.astype({"position_id": "int8", "human_spawns": "int16", "bot_spawns": "int16", "actions": "int32"})
    args.out.parent.mkdir(exist_ok=True)
    df.sort_values(["game_id", "position_id"]).to_parquet(args.out, index=False)
    n = df.game_id.nunique()
    spawned = df[(df.human_spawns + df.bot_spawns) > 0]
    print(f"wrote {args.out}: {n} games; seats spawned {len(spawned) / n:.2f} per game, "
          f"{(spawned.bot_spawns > 0).mean():.1%} of them with a bot life")


if __name__ == "__main__":
    sys.exit(main())
