"""HiveMind per-game stats: one request per game, cached, condensed into committed tables.

`/api/game/game/{id}/stats/` returns what HiveMind's game page shows, computed by HiveMind from
the game's event log: per-player totals (`by_player`: kills, deaths, queen and military kills,
bump assists, berries, snail, warrior uptimes, ...), team totals, and labelled timelines (win
probability after each event, queen deaths, warriors up and down, snail rides, gate uses). One
request replaces the ~20 pages of `/api/game/game-event/` (20 events a page) a game would need.

Raw responses are cached gzipped under <sheets>/cache/hivemind/game_stats/<id // 1000>/<id>.json.gz
(~6 KB a game), with the usual index line in cache/index.jsonl; HTTP failures are cached as
{"_error", "_status"} like every other cache file. Requests go through `Cache.read_url`, so
HiveMind sees at most 2 a second.

`condense` turns the cache into small tables under data/game_stats/ (committed, so a plain clone
has every stat without the cache):
  seats/            game_id, position (1-10), user_id (signed in, 0 if none), one int column
                    per by_player stat (0 when absent; uptimes and queen_time in ms)
  games/            game_id, start_time, length_s, map, win_condition, blue_won, berries_used,
                    human_players, team gate control seconds, total_berries, snail_track_width
  timeline/         game_id, t (s), kind (the label with seats replaced: "{a} killed by {b}"),
                    a, b (positions, 0 if none), y (the series' y value: win probability
                    (p_blue - 0.5) * 1000 for kind "winprob", snail position, warriors up, ...)
  failed.csv        game_id, status: games HiveMind answered with an error
Each table is a folder of shards, g<id // 100000>.parquet, so a batch rewrites (and commits)
only the shards it touches. Tables are merged with what is already committed, so the cache can be lost between sessions:
a game already in seats.parquet or failed.csv is not fetched again.
"""

from __future__ import annotations

import gzip
import json
import re
import urllib.error
from pathlib import Path
from typing import Callable, Iterable

from .kqcache import Cache, now_iso

API = "https://kqhivemind.com/api/game/game/{}/stats/"
OUT_DIR = Path(__file__).resolve().parents[2] / "data" / "game_stats"

SEAT_NAMES = {"Gold Queen": 1, "Blue Queen": 2, "Gold Stripes": 3, "Blue Stripes": 4, "Gold Abs": 5,
              "Blue Abs": 6, "Gold Skulls": 7, "Blue Skulls": 8, "Gold Checks": 9, "Blue Checks": 10}
SEAT_RE = re.compile(r"(Gold|Blue) (Queen|Stripes|Abs|Skulls|Checks)")
TIME_RE = re.compile(r" at \d+:\d\d$")
# labelled series in the response: (key, subkey or None)
SERIES = [("queen_death_data", "blue"), ("queen_death_data", "gold"), ("warrior_data", "blue"),
          ("warrior_data", "gold"), ("berry_data", "blue"), ("berry_data", "gold"),
          ("berries_remaining_data", None), ("snail_data", None)]

Log = Callable[[str], None]


def _log(msg: str) -> None:
    print(msg, flush=True)


def cache_path(c: Cache, gid: int) -> Path:
    return c.dir / "hivemind" / "game_stats" / str(gid // 1000) / f"{gid}.json.gz"


def load_cached(path: Path) -> dict | None:
    """The cached response (or {"_error", "_status"}), None if not cached."""
    if not path.exists():
        return None
    with gzip.open(path, "rt") as f:
        return json.load(f)


def fetch_one(c: Cache, gid: int) -> dict | None:
    """Fetch and cache one game's stats; None on network trouble (retried next run)."""
    path = cache_path(c, gid)
    url = API.format(gid)
    try:
        data = json.loads(c.read_url(url))
        status: int = 200
    except urllib.error.HTTPError as e:
        data, status = {"_error": str(e), "_status": e.code}, e.code
    except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
        print(f"  not cached, will retry later: {url}: {e}", flush=True)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt") as f:
        json.dump(data, f, separators=(",", ":"))
    tmp.replace(path)
    c.record(path, url, status, now_iso())
    return data


def fetch_games(c: Cache, ids: Iterable[int], skip: set[int], max_games: int | None = None,
                every: int = 0, on_batch: Callable[[], None] | None = None, log: Log = _log) -> int:
    """Fetch every id not cached and not in `skip`, in the order given. Calls `on_batch` every
    `every` fetches (to condense and commit progress), and once at the end."""
    todo = [g for g in ids if g not in skip and not cache_path(c, g).exists()]
    if max_games is not None:
        todo = todo[:max_games]
    log(f"game stats: {len(todo)} to fetch")
    n = 0
    for i, gid in enumerate(todo, 1):
        if fetch_one(c, gid) is not None:
            n += 1
        if i % 100 == 0:
            log(f"  {i}/{len(todo)} (game {gid})")
        if every and on_batch and i % every == 0:
            on_batch()
    if on_batch:
        on_batch()
    return n


# -- condensing ----------------------------------------------------------------------------------

def _seat(name: str) -> int:
    return SEAT_NAMES.get(name, 0)


def parse_label(text: str) -> tuple[str, int, int]:
    """'Gold Queen killed by Blue Abs at 1:32' -> ('{a} killed by {b}', 1, 6)."""
    seats = [m.group(0) for m in SEAT_RE.finditer(text)]
    kind = TIME_RE.sub("", text)
    for tag, s in zip("ab", seats):
        kind = kind.replace(s, "{" + tag + "}", 1)
    a = _seat(seats[0]) if seats else 0
    b = _seat(seats[1]) if len(seats) > 1 else 0
    return kind, a, b


def seat_rows(gid: int, d: dict) -> list[dict]:
    by = d.get("by_player") or {}
    signed = d.get("signed_in") or {}
    rows = []
    for pos in range(1, 11):
        user = signed.get(str(pos)) or {}
        r = {"game_id": gid, "position": pos, "user_id": int(user.get("id") or 0)}
        for stat, per in by.items():
            v = per.get(str(pos), 0) if isinstance(per, dict) else 0
            r[stat] = int(round(v)) if isinstance(v, (int, float)) else 0
        rows.append(r)
    return rows


def game_row(gid: int, d: dict) -> dict:
    gm = d.get("game_map") or {}
    gate = d.get("gate_control_sec") or {}
    speed = d.get("speed_gate_control_sec") or {}
    return {
        "game_id": gid, "start_time": d.get("start_time"), "length_s": d.get("length_sec"),
        "map": gm.get("name") or d.get("map"), "win_condition": d.get("win_condition"),
        "blue_won": d.get("winning_team") == "blue", "berries_used": d.get("berries_used"),
        "human_players": len(d.get("human_players") or []), "player_count": d.get("player_count"),
        "total_berries": gm.get("total_berries"), "snail_track_width": gm.get("snail_track_width"),
        "gate_blue_s": gate.get("blue"), "gate_gold_s": gate.get("gold"),
        "speed_gate_blue_s": speed.get("blue"), "speed_gate_gold_s": speed.get("gold"),
        "team_on_left": d.get("team_on_left"),
    }


def timeline_rows(gid: int, d: dict) -> list[dict]:
    rows = []
    for p in d.get("win_probability") or []:
        if "x" in p and "y" in p:
            rows.append({"game_id": gid, "t": p["x"], "kind": "winprob", "a": 0, "b": 0, "y": p["y"]})
    for key, sub in SERIES:
        series = d.get(key)
        if isinstance(series, dict):
            series = series.get(sub)
        if not series:
            continue
        # snail_data is a list of rides (lists of points); the rest are flat lists of points
        flat = [p for s in series for p in s] if series and isinstance(series[0], list) else series
        for p in flat:
            text = p.get("text") if isinstance(p, dict) else None
            if isinstance(text, list):  # "rode snail to goal" comes as a one-item list
                text = "; ".join(str(x) for x in text)
            if not text or text in ("End of game", "Start of game"):
                continue
            kind, a, b = parse_label(text)
            rows.append({"game_id": gid, "t": p.get("x"), "kind": kind, "a": a, "b": b, "y": p.get("y")})
    return rows


SHARD = 100_000  # games per table file: a batch rewrites only the shards it touches
TABLES = ("seats", "games", "timeline")
KEYS = {"seats": ["game_id", "position"], "games": ["game_id"], "timeline": ["game_id", "t", "kind", "a", "b"]}


def shard_name(gid: int) -> str:
    return f"g{gid // SHARD:03d}.parquet"


def _typed(name: str, df):
    import pandas as pd

    if name == "seats":
        stat_cols = [col for col in df.columns if col not in ("game_id", "position", "user_id")]
        df["user_id"] = df["user_id"].fillna(0).astype("int64")
        df[stat_cols] = df[stat_cols].fillna(0).astype("int32")
        df["position"] = df["position"].astype("int8")
    elif name == "timeline":
        df["t"] = pd.to_numeric(df["t"], errors="coerce").astype("float32")
        df["y"] = pd.to_numeric(df["y"], errors="coerce").astype("float32")
        df[["a", "b"]] = df[["a", "b"]].astype("int8")
        df["kind"] = df["kind"].astype(str)
    return df


def read_table(name: str, out_dir: Path = OUT_DIR, columns: list[str] | None = None):
    """One committed table, every shard."""
    import pandas as pd

    parts = [pd.read_parquet(p, columns=columns) for p in sorted((out_dir / name).glob("g*.parquet"))]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)


def condense(c: Cache, out_dir: Path = OUT_DIR, log: Log = _log) -> dict:
    """Merge cached responses not yet in the committed tables into them; returns counts."""
    import pandas as pd  # the fetch stage is otherwise standard library only

    have = done_ids(out_dir)
    rows: dict[str, list[dict]] = {name: [] for name in TABLES}
    failed = []
    root = c.dir / "hivemind" / "game_stats"
    for path in sorted(root.glob("*/*.json.gz")) if root.exists() else []:
        gid = int(path.name.split(".")[0])
        if gid in have:
            continue
        d = load_cached(path)
        if d is None:
            continue
        if "_error" in d:
            failed.append({"game_id": gid, "status": d.get("_status")})
            continue
        rows["seats"] += seat_rows(gid, d)
        rows["games"].append(game_row(gid, d))
        rows["timeline"] += timeline_rows(gid, d)

    for name in TABLES:
        if not rows[name]:
            continue
        new = pd.DataFrame(rows[name])
        new["_shard"] = new.game_id.map(shard_name)
        for shard, part in new.groupby("_shard"):
            path = out_dir / name / shard
            part = part.drop(columns="_shard")
            df = pd.concat([pd.read_parquet(path), part], ignore_index=True) if path.exists() else part
            df = _typed(name, df.drop_duplicates(KEYS[name], keep="last").sort_values(KEYS[name]).reset_index(drop=True))
            path.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(path, index=False, compression="zstd")

    failed_path = out_dir / "failed.csv"
    f = pd.concat([pd.read_csv(failed_path) if failed_path.exists() else pd.DataFrame(columns=["game_id", "status"]),
                   pd.DataFrame(failed, columns=["game_id", "status"])], ignore_index=True)
    f.drop_duplicates("game_id").sort_values("game_id").to_csv(failed_path, index=False)
    counts = {"games": len(read_table("games", out_dir, ["game_id"])), "failed": len(f.drop_duplicates("game_id")),
              "new": len(rows["games"])}
    log(f"condensed: {counts}")
    return counts


def done_ids(out_dir: Path = OUT_DIR) -> set[int]:
    """Games already in the committed tables (fetched before, maybe in another session)."""
    import pandas as pd

    ids = set(int(g) for g in read_table("games", out_dir, ["game_id"]).game_id)
    if (out_dir / "failed.csv").exists():
        ids |= set(int(g) for g in pd.read_csv(out_dir / "failed.csv").game_id)
    return ids
