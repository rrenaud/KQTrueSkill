"""A player's scene from where they play at home, to catch stale HiveMind scenes.

HiveMind's scene is whatever the player picked on their profile, and people move without
changing it. Where they play week to week is better evidence. Travel is left out: an event
whose players come from TRAVEL_SCENES+ scenes (a major, roughly) says nothing about home.
The rest is placed by scene: a tournament at its host's scene, a casual game at its cabinet's
scene (the scene most of the cabinet's casual players claim, by distinct player-days).

People move, so scene_timeline tracks each player's home quarter by quarter over the trailing
year, and is slow to change: a new home must be clear (MIN_DAYS+ days, MIN_SHARE+ of them) for
CONFIRM quarters in a row, so a summer away or a few odd days move nobody. Today's scene
(play_scenes) is the timeline's last; it replaces a HiveMind scene it disagrees with, and fills
in a missing one. Google signup-sheet scene columns are never read: people put joke scenes there.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

# HiveMind tournament scene (the host's URL slug) -> the player scene code
HOST_SCENE = {"kqpdx": "PDX", "fpkql": "DFW", "dfw": "DFW", "nyc": "NYC", "bmore": "BMOR", "mpls": "MPLS",
              "sf": "SF", "slc": "SLC", "chi": "CHI", "sea": "SEA", "cha": "CHA", "sfl": "SFL", "indy": "INDY",
              "phil": "PHL", "jax": "JAX", "mke": "MKE", "dc": "DC", "clt": "CLT", "stl": "STL"}
TRAVEL_SCENES = 5   # an event drawing players from this many scenes is travel, not home play
MIN_DAYS = 10       # a home needs this many distinct days of home play in the window...
MIN_SHARE = 0.6     # ...and this share of their home-play days
MIN_CAB_DAYS = 20   # a cabinet needs this many casual player-days with a claimed scene to get one


@dataclass
class Play:
    day: date
    ids: list[int]
    cabinet: str
    event: str = ""  # tournament name, "" for casual play
    host: str = ""   # tournament host's HiveMind slug


TIMELINE_WINDOW = 365  # a scene timeline judges each quarter by the trailing year of home play
CONFIRM = 2            # quarters in a row a new home must hold before a player counts as moved
STALE_DAYS = 730       # a home not confirmed for this long gives way to the HiveMind scene, if that differs
REGISTRATIONS = 2      # roster scenes alone place a player with no home play only when this many agree


def _quarter_ends(first: date, last: date) -> list[date]:
    """Every quarter's last day from first's quarter on, before `last`, then `last`."""
    out, y, q = [], first.year, (first.month - 1) // 3
    while True:
        d = date(y, 3 * q + 4, 1) - timedelta(days=1) if q < 3 else date(y, 12, 31)
        if d >= last:
            return out + [last]
        out.append(d)
        y, q = (y + 1, 0) if q == 3 else (y, q + 1)


def home_play(games: list[Play], hm_scene: dict[int, str]) -> dict[int, dict[str, set[date]]]:
    """player -> scene -> days they played there at home: casual games at the cabinet's scene (the
    scene most of its casual players claim), tournaments at the host's scene, travel left out."""
    field = defaultdict(set)
    for g in games:
        if g.event:
            field[g.event] |= {hm_scene[u] for u in g.ids if hm_scene.get(u)}
    travel = {ev for ev, sc in field.items() if len(sc) >= TRAVEL_SCENES}

    votes: dict[str, Counter] = defaultdict(Counter)
    seen = set()
    for g in games:
        if not g.event:
            for u in g.ids:
                if hm_scene.get(u) and (u, g.cabinet, g.day) not in seen:
                    seen.add((u, g.cabinet, g.day))
                    votes[g.cabinet][hm_scene[u]] += 1
    cab_scene = {c: v.most_common(1)[0][0] for c, v in votes.items() if sum(v.values()) >= MIN_CAB_DAYS}

    days: dict = defaultdict(lambda: defaultdict(set))
    for g in games:
        if g.event in travel:
            continue
        where = HOST_SCENE.get(g.host) if g.event and g.host else cab_scene.get(g.cabinet)
        if where:
            for u in g.ids:
                days[u][where].add(g.day)
    return days


def _clear_home(by: dict[str, set[date]], lo: date, hi: date) -> str | None:
    """The scene with MIN_DAYS+ days in (lo, hi] and MIN_SHARE+ of the player's home-play days there."""
    n = {s: sum(1 for d in ds if lo < d <= hi) for s, ds in by.items()}
    total = len({d for ds in by.values() for d in ds if lo < d <= hi})
    if not total:
        return None
    home, k = max(n.items(), key=lambda x: x[1])
    return home if k >= MIN_DAYS and k >= MIN_SHARE * total else None


def scene_timeline(games: Iterable[Play], hm_scene: dict[int, str], end: date | None = None,
                   registrations: dict[int, list[str]] | None = None) -> dict[int, list[tuple[date, str]]]:
    """Each player's scene over time, as [(from date, scene), ...] (the first from date.min).

    Moves are slow on purpose: each quarter's end (and `end`) looks at the trailing TIMELINE_WINDOW
    days of home play (home_play), and a new scene must be a clear home (MIN_DAYS+ days, MIN_SHARE+
    of them) at CONFIRM checkpoints in a row before the player counts as moved (one, when it is the scene
    the player picked on HiveMind: two signals agreeing), dated from their
    first day there in the window that first showed it. Checkpoints with no clear home change nothing,
    until a home has gone STALE_DAYS unconfirmed: then the HiveMind scene (where the player says they
    are now) takes over, if it differs. A player's first clear home applies back to their start. With no clear home ever: the HiveMind
    scene, else a roster scene from `registrations` (scene codes picked at tournament sign-ups) that
    REGISTRATIONS+ of them agree on, since one odd pick says little."""
    games = [g for g in games if g.cabinet and not g.cabinet.startswith("legacy:")]
    out: dict[int, list[tuple[date, str]]] = {}
    if games:
        end = end or max(g.day for g in games)
        for u, by in home_play(games, hm_scene).items():
            first = min(d for ds in by.values() for d in ds)
            line, pending, confirmed = [], None, None  # pending: (scene, checkpoints held, from date)
            for t in _quarter_ends(first, end):
                lo = t - timedelta(days=TIMELINE_WINDOW)
                home = _clear_home(by, lo, t)
                cur = line[-1][1] if line else None
                if home is not None and home == cur:
                    pending, confirmed = None, t
                    continue
                if home is None:
                    hm = hm_scene.get(u)
                    if cur and hm and hm != cur and confirmed and (t - confirmed).days >= STALE_DAYS:
                        line.append((confirmed + timedelta(days=1), hm))  # evidence for the old home ran out
                    continue
                if not line:
                    line.append((date.min, home))
                    confirmed = t
                    continue
                if pending and pending[0] == home:
                    pending = (home, pending[1] + 1, pending[2])
                else:
                    pending = (home, 1, min(d for d in by[home] if lo < d <= t))
                if pending[1] >= (1 if home == hm_scene.get(u) else CONFIRM):  # the profile scene agreeing counts as one
                    line.append((pending[2], home))
                    pending, confirmed = None, t
            if line:
                out[u] = line
    for u, sc in hm_scene.items():
        if sc and u not in out:
            out[u] = [(date.min, sc)]
    for u, picks in (registrations or {}).items():
        if u not in out and picks:
            sc, k = Counter(picks).most_common(1)[0]
            if k >= REGISTRATIONS:
                out[u] = [(date.min, sc)]
    return out


def scene_on(timeline: dict[int, list[tuple[date, str]]], u: int, d: date) -> str | None:
    """A player's scene on day d from scene_timeline (None if unknown)."""
    sc = None
    for start, s in timeline.get(u, ()):
        if start > d:
            break
        sc = s
    return sc


def play_scenes(games: Iterable[Play], hm_scene: dict[int, str], end: date | None = None
                ) -> tuple[dict[int, str], dict[int, dict]]:
    """Returns (scene per player id today, from scene_timeline; why, per player whose scene differs from
    their HiveMind scene: hivemind scene, home, days there in the past TIMELINE_WINDOW, home-play days then,
    and since when)."""
    games = [g for g in games if g.cabinet and not g.cabinet.startswith("legacy:")]
    if not games:
        return dict(hm_scene), {}
    end = end or max(g.day for g in games)
    line = scene_timeline(games, hm_scene, end)
    days = home_play(games, hm_scene)
    scene, why = dict(hm_scene), {}
    lo = end - timedelta(days=TIMELINE_WINDOW)
    for u, segs in line.items():
        since, home = segs[-1]
        scene[u] = home
        if home != hm_scene.get(u):
            by = days.get(u, {})
            why[u] = {"hivemind": hm_scene.get(u, ""), "home": home,
                      "days": sum(1 for d in by.get(home, ()) if lo < d <= end),
                      "home_play_days": len({d for ds in by.values() for d in ds if lo < d <= end}),
                      "since": "" if since == date.min else since.isoformat()}
    return scene, why
