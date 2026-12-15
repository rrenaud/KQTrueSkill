"""Sets: runs of consecutive games on one cabinet played by the same lineup.

Players sit in the same seats for a whole set (a cabinet match, or a tournament match), then
reshuffle. In tournament matches 98% of logged-in players keep one seat throughout. HiveMind gives
casual games no match id, so sets are inferred per cabinet, in start order. A new set starts when:

  - the gap from the previous game's end to this game's start is over `max_gap_min`
  - the tournament match changes (games of one tournament match are always one set)
  - the logins disagree with the set so far: a seat signed in to by someone other than the set's
    user for it, or a set's user signed in to another seat
  - (optional, map_reset) the map goes back to Day after another map
  - (optional, sessions) a seat's login comes from another sign-in (HiveMind's play_session, API games
    only) than the set's for that seat: the player signed in again, so the lineup was redone

Within a set, an empty seat is probably the user logged in to that seat in the set's other games
(fill_from_sets), with a probability that depends on where those logins are (FILL_P): a login on
both sides is nearly certain, one only in an earlier game much less so (the player may have left).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def infer_sets(games: pd.DataFrame, seats: dict[int, dict[int, int]], max_gap_min: float = 2.0,
               map_reset: bool = False, use_tournament: bool = True,
               sessions: dict[int, dict[int, int]] | None = None) -> dict[int, int]:
    """Game id -> set id. `games`: id, cabinet_name, start_time, end_time, map_name, tournament_match_id
    (times as datetimes). `seats`: game id -> {position: user} of logged-in seats. `sessions`: game id ->
    {position: play_session} where known (play_sessions())."""
    sessions = sessions or {}
    g = games.sort_values(["cabinet_name", "start_time", "id"], kind="stable")
    out: dict[int, int] = {}
    sid = -1
    prev_cab = prev_end = prev_map = prev_tm = None
    by_pos: dict[int, int] = {}
    by_user: dict[int, int] = {}
    by_sess: dict[int, int] = {}
    for gid, cab, start, end, mp, tm in g[["id", "cabinet_name", "start_time", "end_time", "map_name",
                                          "tournament_match_id"]].itertuples(index=False):
        tm = None if pd.isna(tm) or not use_tournament else int(tm)
        s = seats.get(gid, {})
        ss = sessions.get(gid, {})
        if cab != prev_cab:
            new = True
        elif tm is not None and tm == prev_tm:  # one tournament match: one set, whatever else says
            new = False
        else:
            new = (tm != prev_tm
                   or (start - prev_end).total_seconds() > max_gap_min * 60
                   or any(by_pos.get(p, u) != u or by_user.get(u, p) != p for p, u in s.items())
                   or any(by_sess.get(p, x) != x for p, x in ss.items())
                   or (map_reset and mp == "map_day" and prev_map != "map_day"))
        if new:
            sid += 1
            by_pos, by_user, by_sess = {}, {}, {}
        for p, u in s.items():
            by_pos.setdefault(p, u)
            by_user.setdefault(u, p)
        for p, x in ss.items():
            by_sess.setdefault(p, x)
        out[int(gid)] = sid
        prev_cab, prev_end, prev_map, prev_tm = cab, end, mp, tm
    return out


def play_sessions() -> dict[int, dict[int, int]]:
    """{game id: {position: play_session}} from data/hivemind_api/play_session.csv (scripts/build_api_games.py);
    empty if it hasn't been built."""
    from .data import SUPPLEMENT_DIR
    f = SUPPLEMENT_DIR / "play_session.csv"
    if not f.exists():
        return {}
    d = pd.read_csv(f)
    return {int(g): dict(zip(x.position_id.astype(int), x.play_session.astype(int))) for g, x in d.groupby("game_id")}


# P(the filled user really sat there), by where the set's login for the seat is: in games both before
# and after, or only before / only after, and how many games away. From every year's tournament games
# (full export) with their match ids hidden, checked against the inferred lineups (themselves ~92% right
# on drones), so a little low; scripts/partial_logins.py reports the check again. "both" has few seats
# (64), so it keeps its earlier values.
FILL_P = {"both": (0.95, 0.95, 0.9), "later": (0.87, 0.67, 0.2), "earlier": (0.75, 0.56, 0.31)}


def fill_p(kind: str, dist: int) -> float:
    return FILL_P[kind][min(dist, 3) - 1]


def fill_from_sets(sets: dict[int, int], seats: dict[int, dict[int, int]],
                      order: list[int]) -> dict[int, dict[int, tuple[int, str, int, int | None]]]:
    """{game id: {position: (user, kind, distance, distance back)}} for empty seats whose position has a login in the
    set's other games, by a user not logged in elsewhere in this game. kind: "both" (logins before and
    after), "earlier" or "later" (only one side); distance: games to the nearest such login; distance
    back: to the nearest earlier one (None if none), for a prediction that may not look ahead. `order`:
    game ids in start order. Set inference splits on conflicting logins, so a position has one user per set."""
    members: dict[int, list[int]] = {}
    for gid in order:
        if gid in sets:
            members.setdefault(sets[gid], []).append(gid)
    filled: dict[int, dict[int, tuple[int, str, int, int | None]]] = {}
    for gids in members.values():
        if len(gids) < 2:
            continue
        for p in range(1, 11):
            at = [i for i, gid in enumerate(gids) if p in seats.get(gid, {})]
            if not at:
                continue
            users = {seats[gids[i]][p] for i in at}
            if len(users) != 1:
                continue
            u = users.pop()
            for i, gid in enumerate(gids):
                have = seats.get(gid, {})
                if p in have or u in have.values():
                    continue
                before = [i - j for j in at if j < i]
                after = [j - i for j in at if j > i]
                kind = "both" if before and after else "earlier" if before else "later"
                filled.setdefault(gid, {})[p] = (u, kind, min(before + after), min(before) if before else None)
    return filled


def boundary_scores(truth: dict[int, int], pred: dict[int, int], order: list[int]) -> dict:
    """Precision and recall of set starts in `order` (game ids, time-sorted per cabinet), against truth."""
    tp = fp = fn = 0
    for a, b in zip(order, order[1:]):
        t, p = truth[a] != truth[b], pred[a] != pred[b]
        tp += t and p
        fp += p and not t
        fn += t and not p
    return {"precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1), "boundaries": tp + fn}


def set_sizes(sets: dict[int, int]) -> np.ndarray:
    return np.bincount(np.fromiter(sets.values(), int))
