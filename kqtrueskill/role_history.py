"""Dated role history for the queen rules (kqtrueskill/tournament.py): who queened when, and with whom.

Players change roles over the years (a queen who now drones, a drone who took up queen), so the queen rules
judge a player's role by a queen share weighted toward the event's date (half-life HALF_LIFE_DAYS, before and
after), not by career totals. And when two teammates both queen, the one who took queen when the two shared a
side before is the likely queen (pair history).

The history is every sign-in in a game the snapshot keeps (a tournament match, or 5+ logged-in seats; about
two thirds of a regular's sign-ins), the same set in fast and full mode, plus the lineups the first pass of
inference resolved from solid evidence. Games within EVENT_DAYS of the day asked about are left out, so an
event's own sign-ins (which the event-level rules already read) don't decide it twice, and so the history can
be checked on events whose queen is known.

On 2,061 teams whose queen is clear from sign-ins, the queen-history rule with the weighted share names a
queen for 617 (585 right) instead of 517 (493 right) with career shares. Pair history alone is right only
about 3 times in 4, so it is a hint for people checking the data, not an inference rule.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

HALF_LIFE_DAYS = 365.0
EVENT_DAYS = 3.0


class RoleHistory:
    """Build with add_side, then ask share / over / dominates (adding more later is fine)."""

    def __init__(self):
        self._days: dict[int, list[float]] = defaultdict(list)
        self._queen: dict[int, list[bool]] = defaultdict(list)
        self._over: dict[tuple[int, int], list[float]] = defaultdict(list)  # (queen, drone) -> days on one side
        self._arr: dict = {}

    def add_side(self, day: float, queen: int | None, drones, count=None) -> None:
        """One side of one game: its queen (None if unknown) and its known drones. With `count`, only those
        users' own games are added, and a queen-drone pair only when one of the two is in it (the rest of the
        side was already added from sign-ins)."""
        if queen is not None and (count is None or queen in count):
            self._days[queen].append(day)
            self._queen[queen].append(True)
            self._arr.pop(queen, None)
        for u in drones:
            if count is None or u in count:
                self._days[u].append(day)
                self._queen[u].append(False)
                self._arr.pop(u, None)
            if queen is not None and (count is None or queen in count or u in count):
                self._over[(queen, u)].append(day)
                self._arr.pop((queen, u), None)

    def _get(self, key):
        if key not in self._arr:
            if isinstance(key, tuple):
                self._arr[key] = (np.array(self._over.get(key, ()), float), None)
            else:
                self._arr[key] = (np.array(self._days.get(key, ()), float), np.array(self._queen.get(key, ()), float))
        return self._arr[key]

    def share(self, user: int, day: float) -> float | None:
        """Queen share of `user`'s games weighted by 0.5 ** (|days from `day`| / HALF_LIFE_DAYS), leaving out
        games within EVENT_DAYS; None without such games."""
        d, q = self._get(user)
        keep = np.abs(d - day) > EVENT_DAYS
        if not keep.any():
            return None
        w = 0.5 ** (np.abs(d[keep] - day) / HALF_LIFE_DAYS)
        return float(w @ q[keep] / w.sum())

    def over(self, queen: int, drone: int, day: float) -> int:
        """Games (outside EVENT_DAYS of `day`) where `queen` queened with `drone` at a drone seat on the same side."""
        d, _ = self._get((queen, drone))
        return int((np.abs(d - day) > EVENT_DAYS).sum())

    def dominates(self, a: int, b: int, day: float, min_games: int = 3) -> bool:
        """`a` took queen over `b` in `min_games`+ shared games and in at least 4 of every 5."""
        ab, ba = self.over(a, b, day), self.over(b, a, day)
        return ab >= min_games and 4 * ba <= ab

    def by_year(self, user: int, day_to_year) -> dict[int, tuple[int, float]]:
        """year -> (dated games, queen share) for `user`; `day_to_year` maps an epoch day to its year."""
        d, q = self._get(user)
        out: dict[int, list] = defaultdict(lambda: [0, 0.0])
        for x, y in zip(d, q):
            r = out[day_to_year(x)]
            r[0] += 1
            r[1] += y
        return {y: (n, qs / n) for y, (n, qs) in sorted(out.items())}

    def partners(self, user: int, others, day: float) -> list[tuple[int, int, int]]:
        """(other, games `user` queened with them, games they queened with `user`) for each of `others` the two
        shared a side with, outside EVENT_DAYS of `day`."""
        out = []
        for o in others:
            if o != user:
                a, b = self.over(user, o, day), self.over(o, user, day)
                if a + b:
                    out.append((o, a, b))
        return out


def _year(day: float) -> int:
    return datetime.fromtimestamp(day * 86400, timezone.utc).year


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def player_note(h: RoleHistory, user: int, teammates, day: float, name) -> str:
    """One line on `user` for whoever labels a team's queen (data check, queen worklist): how much they queen
    around `day`, by year (years with 5+ dated games, the last five), and who took queen when they shared a side
    with each of `teammates`. `name(user)` gives display names."""
    years = [(y, n, q) for y, (n, q) in h.by_year(user, _year).items() if n >= 5]
    share = h.share(user, day)
    if share is None and not years:
        return "no signed-in games away from this event"
    parts = []
    if share is not None:
        parts.append(f"queens {_pct(share)} of the time around this date")
    if years:
        parts.append("by year " + ", ".join(f"{y}: {_pct(q)} of {n}" for y, n, q in years[-5:]))
    for o, a, b in sorted(h.partners(user, teammates, day), key=lambda x: -(x[1] + x[2])):
        if a > b:
            parts.append(f"queened with {name(o)} on drone in {a} of their {a + b} shared games")
        elif b > a:
            parts.append(f"droned while {name(o)} queened in {b} of their {a + b} shared games")
    return "; ".join(parts)

