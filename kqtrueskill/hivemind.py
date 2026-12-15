"""The slim HiveMind snapshot (data/hivemind_slim/), so data prep runs without the 1.7 GB export,
and the per-user tables that every login in HiveMind feeds.

scripts/scan_hivemind.py writes the snapshot in one pass over the export (no event logs needed):
  game.parquet, usergame.parquet   export columns, only the games the ratings can use: every game
                                   with a tournament_match_id (lineup inference reads the logins on
                                   all of them) and every game with 5+ logged-in seats (load_games
                                   needs 10); stale logins (stale.py) already removed
  user_counts.parquet              user_id, queen_games, login_games over every clean login
  user_names.parquet               user_id, name, count, first: each login name a user signed in
                                   under, how often, and the export row of the first time (ties in
                                   "most common name" go to the earlier one)
  user_scenes.parquet              the same for scenes
  seat_roles.parquet               results/seat_roles.parquet (scripts/seat_roles.py) for the kept games
  drone_days.parquet               per user and day, drone seats with event logs and their sums of time
                                   not as a warrior, berries and snail (roles.drone_days), over every game
  manifest.json                    the export's last game id and start time, its row counts
User ids are as exported; account merges (data/account_merges.csv) apply when the tables are read.

Fast mode (KQ_HM=slim, or the export not on disk) reads game and usergame from here
(data.read_hivemind) and the user tables below from here. Full mode computes the same tables from
the export, so both modes go through user_tables().
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .cache import disk_cached
from .data import (BLUE_QUEEN, DEFAULT_DATA_DIR, GOLD_QUEEN, account_merges, fresh_logins, read_hivemind,
                   slim_manifest, slim_mode)
from .paths import HIVEMIND_SLIM_DIR
from .stale import GAME_COLUMNS, drop_stale

USER_TABLES = {"user_counts": ["user_id"], "user_names": ["user_id", "name"], "user_scenes": ["user_id", "scene"]}
MIN_SEATS = 5  # logged-in seats for a game without a tournament match to be kept (data.MIN_PARTIAL_LOGINS)


def login_counts(logins: pd.DataFrame) -> pd.DataFrame:
    """user_id, queen_games, login_games from sign-ins (one per game and seat)."""
    d = logins.dropna(subset=["user_id"]).drop_duplicates(["game_id", "position_id"])
    d = d.assign(queen=d.position_id.isin([BLUE_QUEEN, GOLD_QUEEN]))
    return d.groupby("user_id").agg(queen_games=("queen", "sum"), login_games=("queen", "size")).reset_index()


def value_counts(usergame: pd.DataFrame, col: str, first_row: int = 0) -> pd.DataFrame:
    """user_id, `col`, count, first: how often each user signed in with each name (or scene), and the
    row number of the first time, counting rows from `first_row`."""
    d = usergame.assign(first=np.arange(len(usergame)) + first_row).dropna(subset=["user_id", col])
    return d.groupby(["user_id", col]).agg(count=("first", "size"), first=("first", "min")).reset_index()


def scan(game: pd.DataFrame, usergame: pd.DataFrame) -> dict:
    """The snapshot of the export's game.csv and usergame.csv: {table name: DataFrame, "manifest": dict}."""
    ug = usergame.dropna(subset=["user_id"])
    merges = account_merges()  # stale runs follow the person, as when read_hivemind merges ids first
    merged = ug.assign(user_id=ug.user_id.replace(merges)) if merges else ug
    clean = ug.loc[drop_stale(merged, game).index]
    seats = clean.groupby("game_id").position_id.nunique()
    kept = game[game.tournament_match_id.notna() | game.id.isin(seats.index[seats >= MIN_SEATS])]
    last = game.loc[game.id.idxmax()]
    return {
        "game": kept,
        "usergame": clean[clean.game_id.isin(kept.id)],
        "user_counts": login_counts(clean),
        "user_names": value_counts(usergame, "name"),
        "user_scenes": value_counts(usergame, "scene"),
        "manifest": {"last_game_id": int(last.id), "last_game_start": str(last.start_time),
                     "games": len(game), "usergame_rows": len(usergame),
                     "kept_games": len(kept), "kept_usergame_rows": int(clean.game_id.isin(kept.id).sum())},
    }


def _merge_accounts(t: pd.DataFrame) -> pd.DataFrame:
    merges = account_merges()
    return t.assign(user_id=t.user_id.replace(merges)) if merges else t


@disk_cached
def user_tables() -> dict[str, pd.DataFrame]:
    """user_counts, user_names, user_scenes (as in the snapshot) over every HiveMind sign-in: the
    export plus the API supplement, with account merges applied. In fast mode the export's part comes
    from the snapshot and only the supplement is counted here."""
    g, ug = read_hivemind("game.csv", usecols=GAME_COLUMNS), read_hivemind("usergame.csv")
    logins = fresh_logins(ug.dropna(subset=["user_id"]).drop_duplicates(["game_id", "position_id"]), g)
    base, first_row = {k: [] for k in USER_TABLES}, 0
    if slim_mode():
        last, first_row = slim_manifest()["last_game_id"], slim_manifest()["usergame_rows"]
        base = {k: [_merge_accounts(pd.read_parquet(HIVEMIND_SLIM_DIR / f"{k}.parquet"))] for k in USER_TABLES}
        ug, logins = ug[ug.game_id > last], logins[logins.game_id > last]
    parts = {"user_counts": login_counts(logins), "user_names": value_counts(ug, "name", first_row),
             "user_scenes": value_counts(ug, "scene", first_row)}
    out = {}
    for k, new in parts.items():
        d = pd.concat(base[k] + [new], ignore_index=True).astype({"user_id": int})
        how = {c: "min" if c == "first" else "sum" for c in d.columns if c not in USER_TABLES[k]}
        out[k] = d.groupby(USER_TABLES[k]).agg(how).reset_index()
    return out


def most_common(table: pd.DataFrame, col: str) -> dict[int, str]:
    """user id -> the `col` value (name or scene) they signed in with most; ties go to the earlier."""
    t = table.sort_values(["count", "first"], ascending=[False, True], kind="stable").drop_duplicates("user_id")
    return dict(zip(t.user_id.astype(int), t[col]))


def login_counters() -> tuple[Counter, Counter]:
    """(queen games, login games) per user over every clean HiveMind sign-in."""
    c = user_tables()["user_counts"]
    return (Counter({int(u): int(n) for u, n in zip(c.user_id, c.queen_games) if n > 0}),
            Counter({int(u): int(n) for u, n in zip(c.user_id, c.login_games) if n > 0}))


def export_names() -> tuple[int, dict[int, str]]:
    """The export's last game id, and each exported user's most common login name in it (raw ids,
    no supplement or merges)."""
    if slim_mode():
        return slim_manifest()["last_game_id"], most_common(pd.read_parquet(HIVEMIND_SLIM_DIR / "user_names.parquet"), "name")
    g = pd.read_csv(DEFAULT_DATA_DIR / "game.csv", usecols=["id"])
    ug = pd.read_csv(DEFAULT_DATA_DIR / "usergame.csv", usecols=["user_id", "name"])
    return int(g.id.max()), most_common(value_counts(ug, "name"), "name")


def write_snapshot(snap: dict, seat_roles: pd.DataFrame | None, drone_days: pd.DataFrame | None,
                   out: Path | None = None) -> None:
    """Write scan()'s tables as parquet (in HIVEMIND_SLIM_DIR by default), with seat_roles cut to the kept
    games, the per-user drone profile days (roles.drone_days, over every game), and the manifest."""
    out = out or HIVEMIND_SLIM_DIR
    out.mkdir(parents=True, exist_ok=True)
    for k, df in snap.items():
        if k != "manifest":
            df.to_parquet(out / f"{k}.parquet", index=False, compression="zstd")
    if seat_roles is not None:
        seat_roles[seat_roles.game_id.isin(snap["game"].id)].to_parquet(out / "seat_roles.parquet", index=False,
                                                                       compression="zstd")
    else:
        (out / "seat_roles.parquet").unlink(missing_ok=True)
    if drone_days is not None and len(drone_days):
        drone_days.to_parquet(out / "drone_days.parquet", index=False, compression="zstd")
    else:
        (out / "drone_days.parquet").unlink(missing_ok=True)
    (out / "manifest.json").write_text(json.dumps(snap["manifest"], indent=1) + "\n")


@disk_cached
def login_plays() -> list[tuple]:
    """Every HiveMind game someone logged in to (the export, or its snapshot, plus the API supplement), as
    scenes.Play fields (day, logged-in user ids, cabinet, event, host), for scene_timeline. A tournament-tagged
    game's event is its cabinet and day (one event per cabinet-day, so a major's field reads as travel); its host
    is unknown here, so it is placed at its cabinet's scene."""
    g = read_hivemind("game.csv", usecols=["id", "start_time", "cabinet_name", "tournament_match_id"])
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"])
    logins = fresh_logins(ug.dropna(subset=["user_id"]).drop_duplicates(["game_id", "position_id"]),
                          read_hivemind("game.csv", usecols=GAME_COLUMNS))
    g = g[g.id.isin(logins.game_id)].copy()
    g["day"] = pd.to_datetime(g.start_time, utc=True, format="mixed").dt.tz_convert("America/Los_Angeles").dt.date
    ids = logins.groupby("game_id").user_id.agg(lambda s: sorted({int(u) for u in s}))
    out = []
    for gid, day, cab, tm in g[["id", "day", "cabinet_name", "tournament_match_id"]].itertuples(index=False):
        cab = str(cab) if isinstance(cab, str) else ""
        out.append((day, ids[gid], cab, f"{cab}:{day}" if pd.notna(tm) else "", ""))
    return out
