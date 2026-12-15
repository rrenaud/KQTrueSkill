"""Per-seat role time from game events: how long each drone seat was a speed warrior.

Reads the logged-in game event shards (every game with at least one login) and,
for each game and drone position (3-10), tracks each life from spawn to death:
`useMaiden` with maiden_speed gives speed, with maiden_wings makes a warrior, and
`playerKill` of that position ends the life. Time is split into:
  sw_s  warrior with speed      vw_s  warrior without speed
and kills made in each state (kills_sw, kills_vw, queen_kills_sw). first_sw_s, first_w_s and
first_speed_s are the seconds into the game the seat first became a speed warrior / any
warrior / took a speed gate at all (null if never). Drone work: berries deposited
(`berryDeposit`), berries kicked in for the seat's own team (`berryKickIn` flagged True), and
snail distance ridden in screen pixels (`getOnSnail` to `getOffSnail`, or to where the rider
was killed).

Writes results/seat_roles.parquet: game_id, position_id, sw_s, vw_s, kills_sw,
kills_vw, queen_kills_sw, first_sw_s, first_w_s, first_speed_s, berries, berries_kicked,
snail_px, game_s.

    python scripts/seat_roles.py --limit 1      # smoke test on one shard
    python scripts/seat_roles.py                # all shards, one process per core
"""

from __future__ import annotations

import argparse
import csv
import gzip
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.paths import HIVEMIND_DIR  # noqa: E402

SHARDS = HIVEMIND_DIR / "logged_in_games"
DRONES = range(3, 11)
KEEP = {"gamestart", "victory", "useMaiden", "playerKill", "berryDeposit", "berryKickIn", "getOnSnail", "getOffSnail"}


def ts(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def game_seats(gid: int, events: list[tuple[float, int, str, list[str]]]) -> list[dict]:
    events.sort(key=lambda e: (e[0], e[1]))
    start = next((t for t, _, k, _ in events if k == "gamestart"), None)
    if start is None:
        return []
    end = next((t for t, _, k, _ in reversed(events) if k == "victory"), events[-1][0])
    state = {p: [False, False, start] for p in DRONES}  # speed, wings, since
    acc = {p: {"sw_s": 0.0, "vw_s": 0.0, "kills_sw": 0, "kills_vw": 0, "queen_kills_sw": 0,
               "first_sw_s": None, "first_w_s": None, "first_speed_s": None,
               "berries": 0, "berries_kicked": 0, "snail_px": 0} for p in DRONES}
    on_snail: dict[int, int] = {}  # position -> x where it got on

    def close(p: int, t: float) -> None:
        speed, wings, since = state[p]
        if wings and t > since:
            acc[p]["sw_s" if speed else "vw_s"] += t - since
        state[p][2] = t

    for t, _, kind, v in events:
        if t < start or t > end:
            continue
        try:
            if kind == "useMaiden":
                p = int(v[3])
                if p in state:
                    close(p, t)
                    if v[2] == "maiden_speed":
                        state[p][0] = True
                        if acc[p]["first_speed_s"] is None:
                            acc[p]["first_speed_s"] = round(t - start, 1)
                    elif v[2] == "maiden_wings":
                        state[p][1] = True
                    if state[p][1] and acc[p]["first_w_s"] is None:
                        acc[p]["first_w_s"] = round(t - start, 1)
                    if state[p][0] and state[p][1] and acc[p]["first_sw_s"] is None:
                        acc[p]["first_sw_s"] = round(t - start, 1)
            elif kind == "berryDeposit":
                p = int(v[2])
                if p in acc:
                    acc[p]["berries"] += 1
            elif kind == "berryKickIn":
                p = int(v[2])
                if p in acc and v[3] == "True":
                    acc[p]["berries_kicked"] += 1
            elif kind == "getOnSnail":
                on_snail[int(v[2])] = int(v[0])
            elif kind == "getOffSnail":
                p = int(v[3])
                if p in on_snail and p in acc:
                    acc[p]["snail_px"] += abs(int(v[0]) - on_snail.pop(p))
            elif kind == "playerKill":
                killer, victim, vtype = int(v[2]), int(v[3]), v[4]
                if victim in on_snail and victim in acc:  # killed while riding
                    acc[victim]["snail_px"] += abs(int(v[0]) - on_snail.pop(victim))
                if killer in state and state[killer][1]:
                    sw = state[killer][0]
                    acc[killer]["kills_sw" if sw else "kills_vw"] += 1
                    if sw and vtype == "Queen":
                        acc[killer]["queen_kills_sw"] += 1
                if victim in state:
                    close(victim, t)
                    state[victim][0] = state[victim][1] = False
        except (ValueError, IndexError):
            continue
    for p in DRONES:
        close(p, end)
    return [{"game_id": gid, "position_id": p, "game_s": round(end - start, 1),
             **{k: round(v, 1) if isinstance(v, float) else v for k, v in acc[p].items()}} for p in DRONES]


def shard(path: Path) -> list[dict]:
    games: dict[int, list] = {}
    with gzip.open(path, "rt", newline="") as f:
        r = csv.reader(f)
        next(r)
        for row in r:
            if len(row) < 5 or row[2] not in KEEP:
                continue
            vals = row[3].strip("{}").split(",")
            games.setdefault(int(row[4]), []).append((ts(row[1]), int(row[0]), row[2], vals))
    out = []
    for gid, evs in games.items():
        out += game_seats(gid, evs)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", type=Path, default=Path("results/seat_roles.parquet"))
    args = ap.parse_args()
    paths = sorted(SHARDS.glob("gameevents_*.csv.gz"))[: args.limit]
    rows = []
    with ProcessPoolExecutor(min(args.workers, len(paths))) as ex:
        for i, part in enumerate(ex.map(shard, paths), 1):
            rows += part
            if i % 20 == 0 or i == len(paths):
                print(f"  {i}/{len(paths)} shards, {len(rows) // 8} games", flush=True)
    df = pd.DataFrame(rows)
    args.out.parent.mkdir(exist_ok=True)
    df.to_parquet(args.out, index=False)
    sw = df[df.sw_s > 0]
    print(f"wrote {args.out}: {df.game_id.nunique()} games; {len(sw)} seats with speed-warrior time "
          f"(median {sw.sw_s.median():.0f}s)")


if __name__ == "__main__":
    sys.exit(main())
