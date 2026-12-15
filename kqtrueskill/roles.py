"""Role facts from game event logs (results/seat_roles.parquet, written by scripts/seat_roles.py,
through the end of the event export; in fast mode without it, the slim snapshot's copies).

First speed warrior: who on each team first became a speed warrior (Game.first_sw).

Team roles (Game.roles): each player's drone profile is their running average, over every
earlier day's HiveMind games with event logs, of time not spent as a warrior, berries
(deposited or kicked in) and snail distance ridden, shrunk toward the all-seat average with
PRIOR_GAMES pseudo-games. Their work = berries and snail relative to the average seat (1 =
average). On each team the drone with the most work is the designated drone; the other three
are the warriors. The per-day profile table (drone_days) is computed from the event logs in full
mode and stored in the snapshot for fast mode, so both read the same numbers.

The first speed warrior is the drone seat that first held speed and wings at once. A seat
maps to a player only through a login at that position, so in inferred tournament games it
is known only when that drone signed in.
"""

from __future__ import annotations

import bisect
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from .data import Game, fresh_logins, read_hivemind, slim_mode
from .paths import HIVEMIND_SLIM_DIR
from .stale import GAME_COLUMNS

SEAT_ROLES = Path(__file__).resolve().parents[1] / "results/seat_roles.parquet"
PRIOR_GAMES = 10
MIN_GAME_S = 60  # shorter games say little about roles


def seat_roles_file() -> Path:
    """results/seat_roles.parquet, or in fast mode without it, the snapshot's copy."""
    return HIVEMIND_SLIM_DIR / "seat_roles.parquet" if slim_mode() and not SEAT_ROLES.exists() else SEAT_ROLES


def first_sw_users() -> dict[int, frozenset[int]]:
    """game id -> user ids of the first speed warrior(s), one per team at most (ties: both)."""
    if not seat_roles_file().exists():
        return {}
    sr = pd.read_parquet(seat_roles_file(), columns=["game_id", "position_id", "first_sw_s"]).dropna(subset=["first_sw_s"])
    sr["team"] = sr.position_id % 2
    sr = sr[sr.first_sw_s == sr.groupby(["game_id", "team"]).first_sw_s.transform("min")]
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"]).dropna(subset=["user_id"])
    ug = fresh_logins(ug, read_hivemind("game.csv", usecols=GAME_COLUMNS))  # a login left over from another match names nobody
    sr = sr.merge(ug.drop_duplicates(["game_id", "position_id"]), on=["game_id", "position_id"])
    return {int(g): frozenset(int(u) for u in d.user_id) for g, d in sr.groupby("game_id")}


def with_first_sw(games: list[Game]) -> list[Game]:
    """Games with Game.first_sw set where the event log names a first speed warrior on the drones."""
    fsw = first_sw_users()
    out = []
    for g in games:
        us = fsw.get(g.id)
        if us:
            us = frozenset(u for u in us if u in g.blue.drones or u in g.gold.drones)
        out.append(replace(g, first_sw=us) if us else g)
    return out


def utc_days(start: pd.Series) -> pd.Series:
    """UTC day numbers (days since 1970-01-01) of tz-aware datetimes, whatever their unit (pandas
    may store microseconds, so integer nanosecond arithmetic is wrong)."""
    return (start - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(days=1)


def drone_days() -> pd.DataFrame:
    """user_id, day (UTC day number), n, time, berries, snail: per user and day, the drone seats they
    played with an event log and the sums of time not as a warrior, berries and snail px."""
    if slim_mode():  # profiles need every game's event log, so fast mode always reads the snapshot's table
        f = HIVEMIND_SLIM_DIR / "drone_days.parquet"
        return pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["user_id", "day", "n", "time", "berries", "snail"])
    if not SEAT_ROLES.exists():
        return pd.DataFrame(columns=["user_id", "day", "n", "time", "berries", "snail"])
    sr = pd.read_parquet(SEAT_ROLES, columns=["game_id", "position_id", "sw_s", "vw_s", "game_s", "berries",
                                              "berries_kicked", "snail_px"])
    sr = sr[sr.game_s > MIN_GAME_S]
    sr = sr.assign(time=1 - (sr.sw_s + sr.vw_s) / sr.game_s, berries=sr.berries + sr.berries_kicked, snail=sr.snail_px)
    g = read_hivemind("game.csv", usecols=GAME_COLUMNS)
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"]).dropna(subset=["user_id"])
    ug = fresh_logins(ug, g).drop_duplicates(["game_id", "position_id"])
    day = utc_days(pd.to_datetime(g.set_index("id").start_time, utc=True, format="mixed"))
    m = sr.merge(ug, on=["game_id", "position_id"])
    m["day"] = m.game_id.map(day)
    m = m.dropna(subset=["day"]).astype({"user_id": int, "day": int})
    return m.groupby(["user_id", "day"]).agg(n=("time", "size"), time=("time", "sum"), berries=("berries", "sum"),
                                             snail=("snail", "sum")).reset_index()


def with_team_roles(games: list[Game]) -> list[Game]:
    """Games with Game.roles set (see the module docstring); pre-HiveMind games stay without."""
    dd = drone_days()
    if dd.empty:
        return games
    tot = dd[["n", "time", "berries", "snail"]].sum()
    mean = {k: float(tot[k] / tot["n"]) for k in ("time", "berries", "snail")}
    prof = {}
    for u, d in dd.sort_values(["user_id", "day"]).groupby("user_id"):
        prof[int(u)] = (d.day.to_numpy(), {k: np.concatenate([[0.0], np.cumsum(d[k].to_numpy(float))])
                                           for k in ("n", "time", "berries", "snail")})

    def player(u: int, day: int) -> tuple[float, float]:
        """(work, time) from days before `day`."""
        if u in prof:
            days, cs = prof[u]
            i = bisect.bisect_left(days, day)
            n = cs["n"][i] + PRIOR_GAMES
            v = {k: (cs[k][i] + PRIOR_GAMES * mean[k]) / n for k in mean}
        else:
            v = mean
        return v["berries"] / mean["berries"] + v["snail"] / mean["snail"], v["time"]

    out = []
    for g in games:
        if g.source == "legacy":
            out.append(g)
            continue
        day = int(g.start.timestamp() // 86400)
        roles = []
        for team in (g.blue, g.gold):
            ps = [player(u, day) for u in team.drones]
            i = max(range(len(ps)), key=lambda j: ps[j][0])
            rest = [ps[j][1] for j in range(len(ps)) if j != i]
            roles += [ps[i][0], ps[i][1], sum(rest) / len(rest)]
        out.append(replace(g, roles=tuple(float(x) for x in roles)))
    return out


def player_profiles() -> tuple[dict[int, dict], dict[str, float], int | None]:
    """Each player's drone profile over all their event-logged drone seats (shrunk like the game
    features), the all-seat averages, and the last profile day: ({user: {n, time, berries, snail,
    work}}, {time, berries, snail}, day)."""
    dd = drone_days()
    if dd.empty:
        return {}, {}, None
    tot = dd[["n", "time", "berries", "snail"]].sum()
    mean = {k: float(tot[k] / tot["n"]) for k in ("time", "berries", "snail")}
    out = {}
    for u, d in dd.groupby("user_id"):
        n = float(d.n.sum())
        v = {k: (float(d[k].sum()) + PRIOR_GAMES * mean[k]) / (n + PRIOR_GAMES) for k in mean}
        out[int(u)] = {"n": int(n), **v, "work": v["berries"] / mean["berries"] + v["snail"] / mean["snail"]}
    return out, mean, int(dd.day.max())
