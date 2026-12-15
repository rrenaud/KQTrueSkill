"""Infer lineups for HiveMind tournament games from tournament team rosters.

A game.csv row with a tournament_match_id carries the two team *names*. We match
them to teams of the tournament that HiveMind match belongs to (the cached match lists),
or, for a match no cached list has, of a single tournament held within a few days of the game,
then fill each side's queen and drones from, in priority order:

1. logins on that game (usergame.csv),
1b. a hand-entered queen for that team (data/known_queens.csv),
2. the team's queen in its other logged-in games at that tournament, on the same map first,
   when one player has 80%+ of those queen logins (teams that rotate queens get none),
3. elimination: the one roster member never seen logged in at a drone seat there,
4. a crown marker next to the player on the tournament's signup sheet,
5. the roster member who mostly plays queen, when every teammate logs in enough
   to rule themselves out,
then fill drones from the remaining roster (or, for a team and day listed in
data/known_lineups.csv, from the players listed there instead): directly when it has exactly the
seats still unknown, by most logins for that team when it has extra subs, and
with up to `max_anon` anonymous seats when it is short. Anonymous seats get a
unique id per game, so raters treat them as never-seen players.

Roster players linked to a HiveMind user keep that user id, so their ratings are
shared with logged-in games. Unlinked roster players map to a user id when their
name matches exactly one HiveMind user, otherwise to a pseudo id (-player_id)
that is distinct for each tournament entry.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .cache import disk_cached
from .paths import SHEETS_DIR
from .role_history import RoleHistory
from .data import (BLUE_DRONES, BLUE_QUEEN, DEFAULT_DATA_DIR, GOLD_DRONES, GOLD_QUEEN, Game, Team, account_merges,
                   fresh_logins, read_hivemind)
from .hivemind import login_counters, login_plays, most_common, user_tables
from .scenes import HOST_SCENE, Play, scene_on, scene_timeline

DEFAULT_SHEETS_DIR = SHEETS_DIR
KNOWN_QUEENS = Path(__file__).resolve().parents[1] / "data" / "known_queens.csv"
ROSTER_ADDITIONS = Path(__file__).resolve().parents[1] / "data" / "roster_additions.csv"
KNOWN_LINEUPS = Path(__file__).resolve().parents[1] / "data" / "known_lineups.csv"
PLAYER_ALIASES = Path(__file__).resolve().parents[1] / "data" / "player_aliases.csv"


def hivemind_players(sheets_dir: Path = DEFAULT_SHEETS_DIR) -> list[dict]:
    """HiveMind roster entries (hivemind/raw/player.json), each linked account (`user`) after the
    account merges (data/account_merges.csv), as the login tables have them."""
    players = json.load(open(sheets_dir / "hivemind/raw/player.json"))
    merges = account_merges()
    for p in players:
        if p["user"] and int(p["user"]) in merges:
            p["user"] = merges[int(p["user"])]
    return players
MATCH_WINDOW_DAYS = (-3, 4)  # game day minus tournament start date, for games whose match isn't in a cached list
CROWN = "\U0001F451"


def norm_name(s: str) -> str:
    """Case-, accent- and emoji-insensitive name key."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN" or c == " ")
    return re.sub(r"\s+", " ", s).strip().lower()


@dataclass
class InferenceStats:
    tournament_games: int = 0
    matched: int = 0
    ambiguous_match: int = 0
    unmatched: int = 0
    queen_source: Counter = field(default_factory=Counter)
    drone_source: Counter = field(default_factory=Counter)
    dropped: Counter = field(default_factory=Counter)
    login_rosters: int = 0  # teams with no HiveMind roster that got one from logins
    stray_logins: int = 0   # sign-ins dropped as noise: a player's 1-2 games on a second team
    teams_of: dict[int, tuple[int, int]] = field(default_factory=dict)  # gid -> (blue team id, gold team id)
    tournament_of: dict[int, int] = field(default_factory=dict)  # gid -> HiveMind tournament id, every matched game
    dropped_games: dict[int, list[tuple[int, str]]] = field(default_factory=dict)  # gid -> [(team id, reason)]
    kept: int = 0


@dataclass
class Rosters:
    """HiveMind tournament teams, rosters, and per-team queen evidence."""
    team_ids: dict[tuple[int, str], int]            # (tournament, norm team name) -> team id
    by_name: dict[str, list[tuple[int, int]]]       # norm team name -> [(tournament, team id)]
    tour_date: dict[int, pd.Timestamp]
    roster: dict[int, list[int]]                    # team id -> member ids
    sheet_queens: dict[int, int]                    # team id -> member id marked with a crown
    known_queens: dict[int, dict[str | None, int]] = field(default_factory=dict)  # team -> {date or None: queen}
    entry_user: dict[int, int] = field(default_factory=dict)  # HiveMind roster entry (player) id -> user id it counts as
    name_linked: set[tuple[int, int]] = field(default_factory=set)  # (team, user) tied by name alone, not an account link or alias
    entry_name: dict[tuple[int, int], str] = field(default_factory=dict)  # (team, member) -> its roster name, normalized
    names_of: dict[int, set[str]] = field(default_factory=dict)  # user -> every normalized name they're known by
    relinked: list = field(default_factory=list)  # (team, old member, user): roster entries replaced by who logged in
    entry_pid: dict[tuple[int, int], int] = field(default_factory=dict)  # (team, member) -> a HiveMind roster entry id
    unlinked: list = field(default_factory=list)  # (team, user): name-only links undone, the user played for another team
    known_lineups: dict[int, dict[str | None, list[int]]] = field(default_factory=dict)  # team -> {date or None: players}


SCENE_LINKS = True   # an unlinked roster name goes to the matching account from the team's scene then (_load_rosters)
LOGIN_LINKS = True   # ... or to whoever logged in for the team under a name that fits it (tournament_context)
RELINK_MIN_LOGINS = 2


class _ScenesOn(dict):
    """user -> scene on `day` (the latest scene when the day is unknown), looked up lazily."""
    def __init__(self, timeline, day):
        super().__init__()
        self.timeline, self.day = timeline, day

    def __missing__(self, u):
        line = self.timeline.get(u)
        return (scene_on(self.timeline, u, self.day) if self.day else line[-1][1]) if line else None

    def get(self, u, default=None):
        sc = self[u]
        return default if sc is None else sc

    def __contains__(self, u):
        return self[u] is not None


def _scene_timeline(players: list[dict]):
    """Each user's scene over time (kqtrueskill.scenes.scene_timeline) from where they log in to play, their
    HiveMind scene, and, for users with neither, the scene codes they picked at tournament sign-ups (2+ agreeing)."""
    regs: dict[int, list[str]] = defaultdict(list)
    for p in players:
        if p["user"] and p.get("scene"):
            regs[int(p["user"])].append(str(p["scene"]))
    hm = most_common(user_tables()["user_scenes"], "scene")
    return scene_timeline([Play(*x) for x in login_plays()], hm, registrations=regs)


def _relink_by_logins(rosters: Rosters, matched, seat: dict[int, dict[int, int]]) -> None:
    """First, a roster entry tied to an account by its name alone is undone when that account logged in for
    another team at the tournament and never for this one. Then a player who logged in for a team (RELINK_MIN_LOGINS+ games) but isn't on its roster takes the place of
    the one roster entry not tied to an account (unlinked, or linked by its name alone) whose name fits
    theirs: the unlinked "Rob" on Rob Neuhaus's team is Rob Neuhaus, not the only other account named Rob."""
    logins: dict[int, Counter] = defaultdict(Counter)
    played_for: dict[tuple[int, int], set[int]] = defaultdict(set)  # (tournament, user) -> teams logged in for
    for r, tour, bt, gt in matched:
        s = seat.get(int(r.id), {})
        for team, positions in ((bt, (BLUE_QUEEN, *BLUE_DRONES)), (gt, (GOLD_QUEEN, *GOLD_DRONES))):
            for pos in positions:
                if pos in s:
                    logins[team][s[pos]] += 1
                    played_for[(tour, s[pos])].add(team)
    tour_of = {team: tour for _, tour, bt, gt in matched for team in (bt, gt)}
    # a name-only link to someone who logged in for another team at this tournament, never this one, is wrong
    for team, u in sorted(rosters.name_linked):
        roster = rosters.roster.get(team)
        if roster and u in roster and not logins[team][u] and played_for.get((tour_of.get(team), u), set()) - {team}:
            x = -rosters.entry_pid[(team, u)]
            roster[roster.index(u)] = x
            rosters.name_linked.discard((team, u))
            rosters.entry_name[(team, x)] = rosters.entry_name.get((team, u), "")
            rosters.entry_pid[(team, x)] = -x
            for pid, v in list(rosters.entry_user.items()):
                if v == u and pid == -x:
                    rosters.entry_user[pid] = x
            rosters.unlinked.append((team, u))
    for team, counts in logins.items():
        roster = rosters.roster.get(team)
        if not roster:
            continue
        loose = [u for u in roster if u < 0 or (team, u) in rosters.name_linked]
        for u, n in counts.most_common():
            if n < RELINK_MIN_LOGINS or u in roster or u < 0:
                continue
            fits = [x for x in loose if _loose_name_match(rosters.entry_name.get((team, x), ""), rosters.names_of.get(u, set()))]
            if len(fits) == 1:
                x = fits[0]
                roster[roster.index(x)] = u
                loose.remove(x)
                rosters.name_linked.discard((team, x))
                rosters.entry_name[(team, u)] = rosters.entry_name.get((team, x), "")
                rosters.entry_pid[(team, u)] = rosters.entry_pid.get((team, x), 0)
                pid = rosters.entry_pid[(team, u)]
                if pid in rosters.entry_user:
                    rosters.entry_user[pid] = u
                rosters.relinked.append((team, x, u))


def _load_rosters(sheets_dir: Path = DEFAULT_SHEETS_DIR) -> Rosters:
    players = hivemind_players(sheets_dir)
    teams = json.load(open(sheets_dir / "hivemind/raw/team.json"))
    tours = pd.read_csv(sheets_dir / "hivemind/tournaments.csv")
    tour_date = {int(r.tournament_id): pd.Timestamp(r.date) for r in tours.itertuples()
                 if re.match(r"^(19|20)\d\d-", str(r.date))}

    users_by_name: dict[str, set[int]] = defaultdict(set)
    crown_handle: set[int] = set()  # users with a crown in a login name: theirs is decoration, not a queen mark
    for uid, name in user_tables()["user_names"][["user_id", "name"]].itertuples(index=False):  # every login name
        users_by_name[norm_name(name)].add(int(uid))
        if CROWN in str(name):
            crown_handle.add(int(uid))
    for p in players:  # linked roster entries name users who may never have logged in to a game
        if p["user"] and p["name"]:
            users_by_name[norm_name(p["name"])].add(int(p["user"]))

    aliases = _player_aliases()
    names_of: dict[int, set[str]] = defaultdict(set)  # user id -> every name they're known by
    for key, uids in users_by_name.items():
        for u in uids:
            names_of[u].add(key)
    for (key, _), u in aliases.items():
        names_of[u].add(key)
    users_by_first: dict[str, set[int]] = defaultdict(set)  # first word of any name -> users
    for u, ns in names_of.items():
        for n in ns:
            if n:
                users_by_first[n.split()[0]].add(u)
    timeline = _scene_timeline(players)
    host = {int(r.tournament_id): HOST_SCENE.get(str(r.scene)) for r in tours.itertuples()}
    scene_of: dict[int, str] = {}  # user -> scene at the tournament being read (set per team below)

    def team_scene(entries) -> str | None:
        """Most of the team's account-linked players' scene (2+ of them, a majority), else the host's scene."""
        sc = Counter(scene_of[int(p["user"])] for p in entries if p["user"] and int(p["user"]) in scene_of)
        if sc:
            top, n = sc.most_common(1)[0]
            if n >= 2 and n > sum(sc.values()) / 2:
                return top
        return host.get(int(entries[0]["tournament"])) if entries and entries[0]["tournament"] is not None else None

    def identity(p, scene: str | None) -> tuple[int, bool]:
        """(user id, tied by name alone) for a roster entry; an unlinked entry no name or alias settles is -player id.

        A name several accounts share, or one account from another scene, goes to the one
        candidate from the team's scene, looking first at exact names, then (for a one-word
        name like "Ian") at accounts with a name starting with it ("Ian Von Doom"). A name only
        one account in all of HiveMind starts with ("Asher") still links across scenes."""
        if p["user"]:
            return int(p["user"]), False
        key = norm_name(p["name"])
        a = aliases.get((key, int(p["tournament"]))) or aliases.get((key, None))
        if a is not None:
            return a, False
        cands = users_by_name.get(key, set())
        if SCENE_LINKS and scene:
            here = [u for u in cands if scene_of.get(u) == scene]
            if not here and key and " " not in key:
                here = [u for u in users_by_first.get(key, ()) if scene_of.get(u) == scene]
            if len(here) == 1:
                return here[0], True
            common = key and len(users_by_first.get(key.split()[0], ())) > 1  # "Rob", "Ian": not "Asher"
            if here or (common and len(cands) == 1 and scene_of.get(next(iter(cands))) not in (None, scene)):
                return -int(p["id"]), False  # several here, or a common name whose only exact match plays elsewhere
        return (next(iter(cands)), True) if len(cands) == 1 else (-int(p["id"]), False)

    # HiveMind often lists one person twice on a team, once linked to their account and
    # once not. Within a team, entries with the same name are one person, and a linked
    # entry's id wins.
    by_team: dict[int, list[dict]] = defaultdict(list)
    for p in players:
        if p["team"] is not None:
            by_team[int(p["team"])].append(p)
    roster: dict[int, list[int]] = defaultdict(list)
    crowned: dict[int, list[int]] = defaultdict(list)
    ident: dict[int, int] = {}
    name_linked: set[tuple[int, int]] = set()
    entry_name: dict[tuple[int, int], str] = {}
    entry_pid: dict[tuple[int, int], int] = {}
    tour_day = {t: d.date() for t, d in tour_date.items()}
    for team, entries in by_team.items():
        name_id: dict[str, int] = {}
        day = tour_day.get(int(entries[0]["tournament"])) if entries[0]["tournament"] is not None else None
        scene_of = _ScenesOn(timeline, day)  # everyone's scene as it stood at this tournament
        scene = team_scene(entries)
        for p in sorted(entries, key=lambda p: not p["user"]):
            key = norm_name(p["name"])
            if key in name_id:
                uid, by_name = name_id[key], False
            else:
                uid, by_name = identity(p, scene)
            name_id.setdefault(key, uid)
            ident[int(p["id"])] = uid
            if uid not in roster[team]:
                roster[team].append(uid)
                entry_name[(team, uid)] = key
                entry_pid[(team, uid)] = int(p["id"])
                if by_name:
                    name_linked.add((team, uid))
            if CROWN in (p["name"] or "") and uid not in crowned[team] and uid not in crown_handle:
                crowned[team].append(uid)

    team_ids, by_name = {}, defaultdict(list)
    for t in teams:
        key = (int(t["tournament"]), norm_name(t["name"]))
        team_ids[key] = int(t["id"])
        by_name[key[1]].append((key[0], int(t["id"])))

    # a crown in the HiveMind player name counts like a sheet crown
    sheet_queens = _sheet_queens(sheets_dir, players, ident, names_of,
                                 {int(t["id"]): norm_name(t["name"]) for t in teams})
    sheet_queens.update({tid: q[0] for tid, q in crowned.items() if len(q) == 1})
    anon_names = {uid: norm_name(p["name"]) for p in players for uid in [ident.get(int(p["id"]))]
                  if uid is not None and uid < 0}
    _add_roster_members(roster, team_ids, anon_names=anon_names)
    return Rosters(team_ids, by_name, tour_date, dict(roster), sheet_queens, _known_queens(team_ids), ident,
                   name_linked, entry_name, dict(names_of), entry_pid=entry_pid,
                   known_lineups=_known_lineups(team_ids))


def _player_aliases(path: Path | None = None) -> dict[tuple[str, int | None], int]:
    """(normalized name, tournament id or None) -> user id, for unlinked roster entries.

    data/player_aliases.csv names people whose roster entries aren't linked to their
    HiveMind account and whose name alone is ambiguous ("Alyssa", "Hogan"). A row with a
    tournament id applies only there.
    """
    path = path or PLAYER_ALIASES
    if not path.exists():
        return {}
    out = {}
    for r in pd.read_csv(path, dtype={"tournament_id": "Int64"}).itertuples():
        out[(norm_name(r.name), None if pd.isna(r.tournament_id) else int(r.tournament_id))] = int(r.user_id)
    return out


def same_person_name(a: str, b: str) -> bool:
    """Normalized names that read as one person: equal, or one a prefix of the other (3+ letters)."""
    if not a or not b:
        return False
    a, b = a.replace(" ", ""), b.replace(" ", "")
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))


def _add_roster_members(roster: dict[int, list[int]], team_ids: dict[tuple[int, str], int],
                        path: Path = ROSTER_ADDITIONS, anon_names: dict[int, str] | None = None) -> None:
    """Add players HiveMind's roster left off a team (e.g. from a signup sheet), in place.

    When the team lists the same name unlinked (an anonymous member, see `anon_names`),
    that entry is the same person: it is replaced, so the roster doesn't count them twice.
    "Same name" is equal normalized names, or one a prefix of the other (3+ letters, as
    "Katie" and "KatieDFW"), when exactly one unlinked entry fits.
    """
    if not path.exists():
        return
    anon_names = anon_names or {}
    for r in pd.read_csv(path).itertuples():
        team = team_ids.get((int(r.tournament_id), norm_name(r.team)))
        if team is None:
            print(f"roster_additions.csv: no team {r.team!r} in tournament {r.tournament_id}")
            continue
        uid, members = int(r.user_id), roster[team]
        if uid in members:
            continue
        same = [i for i, m in enumerate(members) if m < 0 and same_person_name(anon_names.get(m, ""), norm_name(r.player))]
        if len(same) == 1:
            members[same[0]] = uid
        else:
            members.append(uid)


def _known_queens(team_ids: dict[tuple[int, str], int],
                  path: Path = KNOWN_QUEENS) -> dict[int, dict[str | None, int]]:
    """team id -> {date or None: queen user id} from the hand-maintained known_queens.csv.

    Rows name a tournament id and team name (matched like game.csv team names), and
    optionally a Pacific date when the team changed queens between days. A dated row
    beats an undated one on its day. A row that matches no team is reported.
    """
    if not path.exists():
        return {}
    out: dict[int, dict[str | None, int]] = defaultdict(dict)
    for r in pd.read_csv(path, dtype={"date": str}).itertuples():
        team = team_ids.get((int(r.tournament_id), norm_name(r.team)))
        if team is None:
            print(f"known_queens.csv: no team {r.team!r} in tournament {r.tournament_id}")
            continue
        out[team][None if pd.isna(r.date) else r.date] = int(r.queen_user_id)
    return dict(out)


def _known_lineups(team_ids: dict[tuple[int, str], int],
                   path: Path = KNOWN_LINEUPS) -> dict[int, dict[str | None, list[int]]]:
    """team id -> {date or None: the players who played} from the hand-maintained known_lineups.csv.

    One row per player. A team's rows for a day (Pacific date; blank for every day) replace its
    roster in those games, for when the roster lists subs who didn't play or misses someone who did."""
    if not path.exists():
        return {}
    out: dict[int, dict[str | None, list[int]]] = defaultdict(lambda: defaultdict(list))
    for r in pd.read_csv(path, dtype={"date": str}).itertuples():
        team = team_ids.get((int(r.tournament_id), norm_name(r.team)))
        if team is None:
            print(f"known_lineups.csv: no team {r.team!r} in tournament {r.tournament_id}")
            continue
        out[team][None if pd.isna(r.date) else r.date].append(int(r.user_id))
    return {t: dict(d) for t, d in out.items()}


def team_members(rosters: Rosters, team: int, day: str | None) -> list[int]:
    """Who could have played for `team` on `day`: its known lineup that day, else its roster."""
    by_day = rosters.known_lineups.get(team) or {}
    return list(dict.fromkeys(by_day.get(day, by_day.get(None)) or rosters.roster.get(team, [])))


def known_queen(rosters: Rosters, team: int, day: str | None) -> int | None:
    """The hand-entered queen for this team on `day` (YYYY-MM-DD, Pacific), if any."""
    by_day = rosters.known_queens.get(team) or {}
    return by_day.get(day, by_day.get(None))


SHEET_NEAR_ROWS = 6   # a crowned cell's teammates are looked for this many rows up and down its column
SHEET_NEAR_COLS = 6   # ... and this many columns either side in its row
SHEET_ROLE_WORDS = {"queen", "queens", "captain", "drone", "role", "position"}


def _loose_name_match(text: str, names: set[str]) -> bool:
    """A crowned sheet name that is shorter or longer than the roster name: "josh" for "joshb",
    "rob" for "rob neuhaus", "chris" for "blue chris", "charlie" for "charlie dfw". Both are norm_name keys."""
    if not text:
        return False
    tw = text.split()
    for n in names:
        if not n:
            continue
        nw = n.split()
        if text == n or tw[0] == nw[0] or text in nw or n in tw:
            return True
        a, b = text.replace(" ", ""), n.replace(" ", "")
        if min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)):
            return True
    return False


def _sheet_queens(sheets_dir: Path, players: list[dict], ident: dict[int, int],
                  names_of: dict[int, set[str]] | None = None, team_names: dict[int, str] | None = None
                  ) -> dict[int, int]:
    """team id -> queen id from crown-marked names on the Google signup sheets.

    Sheets are hand-made with no fixed layout, so this scans every cell of each
    linked tournament's sheet for a crown. Candidates are the rostered players at that
    tournament whose name matches the crowned name exactly or loosely (a first name, a
    prefix like "Josh" for "JoshB", one word of the name, or another name the player is
    known by in `names_of`: login names, other roster names, aliases). The candidate whose
    teammates or team the cells near the crown name (its column a few rows up and down, and
    its row) clearly more than any other's wins, so "👑 Josh" in STONEDRONE's block is JoshB
    there, not the "Josh" on another team. With no such layout evidence, a crowned name that
    is exactly one rostered player's name still counts. A team whose crowns
    (across its sheet's tabs, ignoring "..._old" tabs) name different players gets none.
    """
    names_of, team_names = names_of or {}, team_names or {}
    index = pd.read_csv(sheets_dir / "sheets_index.csv")
    by_tour: dict[int, dict[str, list[tuple[int, int]]]] = defaultdict(lambda: defaultdict(list))
    members: dict[int, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))  # team -> member id -> names
    tour_teams: dict[int, set[int]] = defaultdict(set)
    for p in players:
        if p["team"] is not None and p["tournament"] is not None:
            key, team, pid = norm_name(p["name"]), int(p["team"]), int(p["id"])
            by_tour[int(p["tournament"])][key].append((team, pid))
            uid = ident.get(pid, -pid)
            members[team][pid] |= {key} | names_of.get(uid, set())
            tour_teams[int(p["tournament"])].add(team)
    crowned: dict[int, set[int]] = defaultdict(set)
    for r in index.dropna(subset=["hivemind_tournament_id"]).itertuples():
        tour = int(r.hivemind_tournament_id)
        names = by_tour[tour]
        tabs = sorted((sheets_dir / "sheets" / f"{r.year}-{r.tournament}").glob("*.csv"))
        current = [f for f in tabs if not f.stem.lower().endswith("_old")]
        for f in current or tabs:  # an outdated "..._old" tab only counts when it's all there is
            grid = pd.read_csv(f, header=None, dtype=str, keep_default_na=False).values
            keys = [[norm_name(c) if c else "" for c in row] for row in grid]
            for i, j in zip(*np.nonzero(np.char.find(grid.astype(str), CROWN) >= 0)):
                text = norm_name(grid[i, j].replace(CROWN, ""))
                if not text or set(text.split()) <= SHEET_ROLE_WORDS:  # a "Queen 👑" column label, not a name
                    continue
                hits = names.get(text, [])
                cands = list(dict.fromkeys(hits + [(team, pid) for team in tour_teams[tour]
                                                   for pid, ns in members[team].items() if _loose_name_match(text, ns)]))
                if not cands:
                    continue
                near = {keys[a][j] for a in range(max(0, i - SHEET_NEAR_ROWS), min(len(keys), i + SHEET_NEAR_ROWS + 1))
                        if a != i and keys[a][j]}
                near |= {keys[i][b] for b in range(max(0, j - SHEET_NEAR_COLS), min(len(keys[i]), j + SHEET_NEAR_COLS + 1))
                         if b != j and keys[i][b]}

                def team_score(team):  # teammates (anyone but this cell's own candidates) and team name near the crown
                    mine = {q for t, q in cands if t == team}
                    return (sum(1 for q, ns in members[team].items() if q not in mine and any(n in near for n in ns))
                            + 2 * (team_names.get(team, "") in near))
                scores = sorted(((team_score(t), t) for t in {t for t, _ in cands}), reverse=True)
                (best, team), rival = scores[0], (scores[1][0] if len(scores) > 1 else 0)
                if best >= 2 and best >= rival + 2:
                    exact = [q for t, q in hits if t == team]
                    mine = list(dict.fromkeys(ident[q] for q in (exact or [q for t, q in cands if t == team])))
                    if len(mine) == 1:
                        crowned[team].add(mine[0])
                elif len(hits) == 1 and best < 2:  # no layout evidence either way: a unique exact name stands
                    crowned[hits[0][0]].add(ident[hits[0][1]])
    return {team: q.pop() for team, q in crowned.items() if len(q) == 1}


ANON_BASE = -10**12
SOLID_QUEEN_SOURCES = {"known queen", "map vote", "team vote", "elimination", "sheet crown"}


def display_names(sheets_dir: Path = DEFAULT_SHEETS_DIR) -> tuple[dict[int, str], dict[int, str]]:
    """Display name and scene per user id: the most common login name (scene), else the
    HiveMind roster name (scene). Unlinked roster entries get the id -player_id."""
    t = user_tables()
    name, scene = most_common(t["user_names"], "name"), most_common(t["user_scenes"], "scene")
    for p in hivemind_players(sheets_dir):
        ident = int(p["user"]) if p["user"] else -int(p["id"])
        name.setdefault(ident, p["name"])
        if p.get("scene"):
            scene.setdefault(ident, p["scene"])
    return name, scene


def is_anonymous(uid: int) -> bool:
    return uid <= ANON_BASE


@dataclass
class TournamentContext:
    """Everything lineup inference decides from, for load_tournament_games and scripts/debug_tournament.py."""
    tagged: pd.DataFrame          # every game.csv row with a tournament_match_id, unfiltered
    rosters: Rosters
    seat: dict[int, dict[int, int]]                 # gid -> position -> user id, after stray logins are dropped
    matched: list                                   # [(game row, tournament, blue team id, gold team id)]
    match_failures: dict[int, tuple[str, list]]     # gid -> (reason, [(tournament, days from its start)]) for games not matched
    stray: list[tuple[int, int, int]]               # (gid, position, user id) sign-ins dropped as noise
    login_roster_teams: set[int]                    # teams whose roster came from logins
    votes: dict[int, Counter]                       # team -> queen logins at its event
    map_votes: dict[tuple[int, str], Counter]       # (team, map) -> queen logins
    appear: dict[int, Counter]                      # team -> logins in any seat
    drone_seen: dict[int, Counter]                  # team -> logins at a drone seat
    queen_games: Counter                            # pass-2 role history: HiveMind logins plus solid inferred queens
    login_games: Counter
    hide_logins_for: set[int] = frozenset()
    max_anon: int = 1
    # gid -> position -> user: an empty seat's player from the same team's other games in the match (match_fill)
    fill: dict[int, dict[int, int]] = field(default_factory=dict)
    history: RoleHistory | None = None  # dated roles for the queen- and pair-history rules (role_history.py)


def match_tournaments(sheets_dir: Path = DEFAULT_SHEETS_DIR) -> dict[int, int]:
    """HiveMind match id -> tournament id, from the cached match lists (cache/hivemind/matches_by_tournament).

    This places league games, played weeks after the league's start date, without a date window."""
    out = {}
    for f in (sheets_dir / "cache/hivemind/matches_by_tournament").glob("*.json"):
        try:
            ms = json.load(open(f))
        except ValueError:
            continue
        if isinstance(ms, list):
            out.update((int(m["id"]), int(f.stem)) for m in ms if isinstance(m, dict) and "id" in m)
    return out


def _match_failure(rosters: Rosters, day: pd.Timestamp, bn: str, gn: str, cands: list,
                   known: int | None = None) -> tuple[str, list]:
    """Why a tagged game's two team names don't pick out exactly one tournament (`cands`: the fits found;
    `known`: the tournament the game's match belongs to, when a cached match list has it)."""
    if len(cands) > 1:
        tours = sorted({t for t, _, _ in cands})
        if len(tours) == 1:
            return "ambiguous: two teams at the tournament share one of these names", [(tours[0], (day - rosters.tour_date[tours[0]]).days)]
        return "ambiguous: both names fit several tournaments in the date window", [(t, (day - rosters.tour_date[t]).days) for t in tours]
    blue, gold = dict(rosters.by_name.get(bn, [])), dict(rosters.by_name.get(gn, []))
    if not blue or not gold:
        which = [s for s, t in (("blue", blue), ("gold", gold)) if not t]
        return f"{' and '.join(which)} team name on no HiveMind tournament roster", []
    both = sorted(set(blue) & set(gold))
    if not both:
        return "the two team names never appear at the same tournament", sorted(set(blue) | set(gold))
    dated = [(t, (day - rosters.tour_date[t]).days) for t in both if t in rosters.tour_date]
    if known is not None and dated:
        return "the two team names aren't both on the roster of the match's tournament", [(known, None)] + dated
    if not dated:
        return "both names are at a tournament with no valid date", [(t, None) for t in both]
    return (f"both names are at a tournament, but the game is outside its "
            f"{MATCH_WINDOW_DAYS[0]}..+{MATCH_WINDOW_DAYS[1]} day window"), dated


def tournament_context(data_dir: Path = DEFAULT_DATA_DIR, sheets_dir: Path = DEFAULT_SHEETS_DIR,
                       hide_logins_for: set[int] = frozenset(), max_anon: int = 1,
                       login_rosters: bool = True, match_fill: bool = True) -> TournamentContext:
    """Match tournament games to HiveMind teams and gather the login evidence inference uses."""
    ug = read_hivemind("usergame.csv", data_dir, usecols=["game_id", "position_id", "user_id"])
    rosters = _load_rosters(sheets_dir)
    g = read_hivemind("game.csv", data_dir)
    logins = fresh_logins(ug.dropna(subset=["user_id"]).drop_duplicates(["game_id", "position_id"]), g)
    seat = defaultdict(dict)
    for gid, pos, uid in logins[["game_id", "position_id", "user_id"]].itertuples(index=False):
        seat[int(gid)][int(pos)] = int(uid)

    history = _role_history(g, logins)

    tagged = g[g.tournament_match_id.notna()].copy()
    for col in ("start_time", "end_time"):
        tagged[col] = pd.to_datetime(tagged[col], utc=True, format="mixed")
    g = tagged[tagged.blue_team.notna() & tagged.gold_team.notna() & tagged.winning_team.isin(["blue", "gold"])]
    g = g.sort_values(["start_time", "id"])

    # 1. match each game to (tournament, blue team id, gold team id)
    #    the match's own tournament when a cached match list has it, else by the date window
    match_tour = match_tournaments(sheets_dir)
    matched, failures = [], {}
    for r in g.itertuples(index=False):
        day = r.start_time.tz_convert(None).normalize()
        bn, gn = norm_name(r.blue_team), norm_name(r.gold_team)
        gold_teams = dict(rosters.by_name.get(gn, []))
        known = match_tour.get(int(r.tournament_match_id))
        cands = [(tour, bt, gold_teams[tour]) for tour, bt in rosters.by_name.get(bn, [])
                 if tour in gold_teams and tour in rosters.tour_date
                 and (tour == known if known is not None
                      else MATCH_WINDOW_DAYS[0] <= (day - rosters.tour_date[tour]).days <= MATCH_WINDOW_DAYS[1])]
        if len(cands) == 1:
            matched.append((r, *cands[0]))
        else:
            failures[int(r.id)] = _match_failure(rosters, day, bn, gn, cands, known)

    # 1. (cont.) an unlinked roster name goes to whoever logged in for the team under a name that fits it
    if LOGIN_LINKS:
        _relink_by_logins(rosters, matched, seat)

    # 1a. noisy sign-ins: a player with 3+ games for one team who shows up for at most
    #     STRAY_MAX games on another team at the same tournament, and isn't on that team's
    #     HiveMind roster (teams without one are skipped), is a leftover or mistaken login. Drop it; inference fills the seat.
    stray = []
    for gid, pos in _stray_logins(matched, seat, rosters):
        stray.append((gid, pos, seat[gid].pop(pos)))

    # 1b. a team HiveMind has no roster for (common for drafts and BYOTs) gets one from
    #     the users who logged in on its side at that tournament
    login_roster_teams = set()
    if login_rosters:
        seen_on: dict[int, list[int]] = defaultdict(list)
        for r, _, bt, gt in matched:
            for team, positions in ((bt, (BLUE_QUEEN, *BLUE_DRONES)), (gt, (GOLD_QUEEN, *GOLD_DRONES))):
                if not rosters.roster.get(team):
                    seen_on[team] += [seat[int(r.id)][p] for p in positions if p in seat.get(int(r.id), {})]
        for team, users in seen_on.items():
            rosters.roster[team] = list(dict.fromkeys(users))
            login_roster_teams.add(team)

    # 2. lineup evidence from logins: per team, queen votes and appearances in any seat;
    #    per user, queen games across all of HiveMind (hivemind.user_tables, not just the games read here)
    votes: dict[int, Counter] = defaultdict(Counter)
    map_votes: dict[tuple[int, str], Counter] = defaultdict(Counter)  # (team, map) -> queen logins
    appear: dict[int, Counter] = defaultdict(Counter)
    drone_seen: dict[int, Counter] = defaultdict(Counter)
    for r, _, bt, gt in matched:
        s = seat.get(int(r.id), {})
        for team, qpos, dpos in ((bt, BLUE_QUEEN, BLUE_DRONES), (gt, GOLD_QUEEN, GOLD_DRONES)):
            if qpos in s:
                votes[team][s[qpos]] += 1
                map_votes[(team, r.map_name)][s[qpos]] += 1
            for p in (qpos, *dpos):
                if p in s:
                    appear[team][s[p]] += 1
            for p in dpos:
                if p in s:
                    drone_seen[team][s[p]] += 1
    queen_games, login_games = login_counters()
    ctx = TournamentContext(tagged, rosters, seat, matched, failures, stray, login_roster_teams, votes, map_votes,
                            appear, drone_seen, queen_games, login_games, hide_logins_for, max_anon,
                            _match_fill(matched, seat) if match_fill else {}, history)

    # Pass 1 uses login history only. Sides whose queen came from solid evidence at the
    # event (team vote, elimination, sheet crown) then count as role history for pass 2,
    # so a queen who never logs in can still be recognized at other events.
    inferred_queen, inferred_games = Counter(), Counter()
    for r, sides in resolve_games(ctx, InferenceStats()):
        own = set(seat.get(int(r.id), {}).values())
        for _team, side, _why, qsrc, _trace in sides:
            if side is not None and qsrc in SOLID_QUEEN_SOURCES:
                inferred_queen[side.queen] += 1
                for u in (side.queen, *side.drones):
                    if not is_anonymous(u):
                        inferred_games[u] += 1
                drones = [u for u in side.drones if not is_anonymous(u)]
                history.add_side(_epoch_day(r.start_time), side.queen, drones,
                                 count={u for u in (side.queen, *drones) if u not in own})
    ctx.queen_games, ctx.login_games = queen_games + inferred_queen, login_games + inferred_games
    return ctx


def side_evidence(ctx: TournamentContext, r, team: int, qpos: int, dpos: tuple[int, ...]):
    """(this game's seats, queen votes, appearances, drone sightings, map votes) for one side,
    leaving out the game's own logins when it is in ctx.hide_logins_for."""
    gid = int(r.id)
    own = ctx.seat.get(gid, {})
    fill = ctx.fill.get(gid, {})
    # the match fill takes seats nobody signed into (every seat when the game's logins are hidden), once per user
    open_seats = [p for p in (qpos, *dpos) if p in fill and (gid in ctx.hide_logins_for or p not in own)]
    taken = set() if gid in ctx.hide_logins_for else set(own.values())
    fill_side = {}
    for p in open_seats:
        if fill[p] not in taken:
            fill_side[p] = fill[p]
            taken.add(fill[p])
    v, a, ds = Counter(ctx.votes[team]), Counter(ctx.appear[team]), Counter(ctx.drone_seen[team])
    mv = Counter(ctx.map_votes[(team, r.map_name)])
    if gid not in ctx.hide_logins_for:
        return {**fill_side, **own}, v, a, ds, mv
    if qpos in own:  # forget this game's own logins
        v[own[qpos]] -= 1
        mv[own[qpos]] -= 1
    for p in (qpos, *dpos):
        if p in own:
            a[own[p]] -= 1
    for p in dpos:
        if p in own:
            ds[own[p]] -= 1
    return fill_side, v, a, ds, mv


def _match_fill(matched, seat: dict[int, dict[int, int]]) -> dict[int, dict[int, int]]:
    """gid -> position -> the one user the team's other games in the same HiveMind match had in that seat, for every
    seat with such agreement (side_evidence uses it where this game has no login there). Seats are counted by role, not colour (queen, then drone slots 1-4: positions
    3/4, 5/6, 7/8, 9/10), since teams swap sides between games but rarely seats: in 96% of matches with 2+ fully
    logged games a team's drones sit in the same seats throughout. Computed from the other games alone, so a game
    in hide_logins_for can be checked against its own logins."""
    slot_of = {BLUE_QUEEN: 0, GOLD_QUEEN: 0, **{p: (p - 1) // 2 for p in (*BLUE_DRONES, *GOLD_DRONES)}}
    seen: dict[tuple[int, int, int], dict[int, int]] = defaultdict(dict)  # (match, team, slot) -> gid -> user
    sides = []
    for r, _, bt, gt in matched:
        gid, mid = int(r.id), int(r.tournament_match_id)
        s = seat.get(gid, {})
        for team, positions in ((bt, (BLUE_QUEEN, *BLUE_DRONES)), (gt, (GOLD_QUEEN, *GOLD_DRONES))):
            sides.append((gid, mid, team, positions))
            for p in positions:
                if p in s:
                    seen[(mid, team, slot_of[p])][gid] = s[p]
    out: dict[int, dict[int, int]] = defaultdict(dict)
    for gid, mid, team, positions in sides:
        for p in positions:
            others = {u for g, u in seen.get((mid, team, slot_of[p]), {}).items() if g != gid}
            if len(others) == 1:
                out[gid][p] = others.pop()
    return dict(out)


def resolve_games(ctx: TournamentContext, stats: InferenceStats, only: set[int] | None = None, trace: bool = False):
    """Per matched game (or those in `only`), both sides' (team id, Team or None, drop reason, queen source, trace).

    With `trace`, each side's trace lists every queen rule tried: (rule, proposed user or None, outcome).
    """
    out = []
    for r, _tour, bt, gt in ctx.matched:
        gid = int(r.id)
        if only is not None and gid not in only:
            continue
        sides = []
        for team, qpos, dpos in ((bt, BLUE_QUEEN, BLUE_DRONES), (gt, GOLD_QUEEN, GOLD_DRONES)):
            s, v, a, ds, mv = side_evidence(ctx, r, team, qpos, dpos)
            anon = [ANON_BASE - gid * 10 - p for p in dpos]
            day = r.start_time.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d")
            tr = [] if trace else None
            own = {} if gid in ctx.hide_logins_for else ctx.seat.get(gid, {})
            filled = frozenset(p for p in s if p not in own)
            side, why, qsrc = _resolve_side(ctx.rosters, team, s, qpos, dpos, v, a, ds, ctx.queen_games,
                                            ctx.login_games, anon, ctx.max_anon, stats, day, mv, tr, filled,
                                            ctx.history, _epoch_day(r.start_time))
            sides.append((team, side, why, qsrc, tr))
        out.append((r, sides))
    return out


@disk_cached
def load_tournament_games(data_dir: Path = DEFAULT_DATA_DIR, sheets_dir: Path = DEFAULT_SHEETS_DIR,
                          hide_logins_for: set[int] = frozenset(), max_anon: int = 1,
                          login_rosters: bool = True, match_fill: bool = True,
                          ) -> tuple[list[Game], InferenceStats]:
    """Tournament games with fully inferred lineups, sorted by start time.

    Games in `hide_logins_for` are inferred without their own logins (and without
    counting their own queen login in the team vote), for validating inference.
    Game.source is "tournament" for every returned game.
    """
    ctx = tournament_context(data_dir, sheets_dir, hide_logins_for, max_anon, login_rosters, match_fill)
    n_tagged = int((ctx.tagged.blue_team.notna() & ctx.tagged.gold_team.notna()
                    & ctx.tagged.winning_team.isin(["blue", "gold"])).sum())
    stats = InferenceStats(tournament_games=n_tagged, matched=len(ctx.matched),
                           stray_logins=len(ctx.stray), login_rosters=len(ctx.login_roster_teams))
    stats.ambiguous_match = sum(why.startswith("ambiguous") for why, _ in ctx.match_failures.values())
    stats.unmatched = len(ctx.match_failures) - stats.ambiguous_match
    stats.tournament_of = {int(r.id): tour for r, tour, _, _ in ctx.matched}
    stats.teams_of = {int(r.id): (bt, gt) for r, _, bt, gt in ctx.matched}

    games = []
    for r, sides in resolve_games(ctx, stats):
        gid = int(r.id)
        failed = [(team, why) for team, side, why, _, _ in sides if side is None]
        if failed:
            for _, why in failed:
                stats.dropped[why] += 1
            stats.dropped_games[gid] = failed
            continue
        games.append(Game(
            id=gid, start=r.start_time, end=r.end_time, map=r.map_name,
            win_condition=r.win_condition, blue_won=r.winning_team == "blue",
            cabinet=r.cabinet_name, tournament_match_id=int(r.tournament_match_id),
            blue=sides[0][1], gold=sides[1][1], source="tournament",
            blue_team_name=str(r.blue_team), gold_team_name=str(r.gold_team)))
    stats.kept = len(games)
    return games, stats


STRAY_MAX, MAIN_MIN = 2, 3


def _stray_logins(matched, seat: dict[int, dict[int, int]], rosters: Rosters) -> list[tuple[int, int]]:
    """(game id, position) of sign-ins on a team the player only touched briefly at a
    tournament where they mostly played for another team."""
    games_on: dict[tuple[int, int], Counter] = defaultdict(Counter)  # (tour, user) -> team -> games
    where: dict[tuple[int, int, int], list[tuple[int, int]]] = defaultdict(list)
    for r, tour, bt, gt in matched:
        gid = int(r.id)
        s = seat.get(gid, {})
        for team, positions in ((bt, (BLUE_QUEEN, *BLUE_DRONES)), (gt, (GOLD_QUEEN, *GOLD_DRONES))):
            for p in positions:
                if p in s:
                    games_on[(tour, s[p])][team] += 1
                    where[(tour, s[p], team)].append((gid, p))
    out = []
    for (tour, u), teams in games_on.items():
        if len(teams) < 2 or max(teams.values()) < MAIN_MIN:
            continue
        for team, n in teams.items():
            roster = rosters.roster.get(team)
            # only teams with a HiveMind roster: at open hive nights and BYOTs (no rosters)
            # players really do move between teams
            if n <= STRAY_MAX and roster and u not in roster:
                out += where[(tour, u, team)]
    return out


def _clear_winner(counts: dict[int, int], candidates: list[int], k: int = 1) -> list[int] | None:
    """Top-k candidates by count when the k-th has at least 2x the (k+1)-th and is positive."""
    ranked = sorted(candidates, key=lambda u: -counts.get(u, 0))
    top = ranked[:k]
    if len(top) < k or counts.get(top[-1], 0) <= 0:
        return None
    if len(ranked) > k and counts.get(top[-1], 0) < 2 * counts.get(ranked[k], 0):
        return None
    return top


def _never_a_drone(members: list[int], drone_seen: Counter, s: dict[int, int],
                   dpos: tuple[int, ...]) -> int | None:
    """The one roster member not seen in a drone seat, this game or in the team's others.

    Works for a queen who never logs in, as long as her teammates do. Needs every
    other member seen at drone, so a five-player roster needs four of them seen.
    """
    seen = {u for u, c in drone_seen.items() if c > 0} | {s[p] for p in dpos if p in s}
    unseen = [u for u in members if u not in seen]
    if len(unseen) == 1 and len(members) - 1 <= len(seen & set(members)):
        return unseen[0]
    return None


def _eliminated(members: list[int], drone_seen: Counter, s: dict[int, int], dpos: tuple[int, ...],
                votes: Counter) -> int | None:
    """Elimination, but only where it can be trusted.

    If the team has queen logins at this event, its queens log in, so the member
    never seen at drone is just someone who doesn't log in (a drone, as with a
    team rotating queens). Then elimination may only pick someone who has
    logged in at queen there.
    """
    q = _never_a_drone(members, drone_seen, s, dpos)
    if q is None:
        return None
    if any(c > 0 for c in votes.values()) and votes.get(q, 0) <= 0:
        return None
    return q


def queen_share(u: int, queen_games: Counter, login_games: Counter, history: RoleHistory | None = None,
                day: float | None = None) -> float:
    """How much `u` queens: their queen share weighted toward `day` (role_history.py) when they have dated
    games away from it, else their career share."""
    if history is not None and day is not None:
        s = history.share(u, day)
        if s is not None:
            return s
    return queen_games[u] / login_games[u] if login_games[u] else 0.0


def _usual_queen(members: list[int], queen_games: Counter, login_games: Counter,
                 min_logins: int = 10, ruled_out: set[int] = frozenset(),
                 history: RoleHistory | None = None, day: float | None = None) -> int | None:
    """The roster member who mostly plays queen, when every teammate is known not to.

    The candidate needs 3+ queen games, and to queen at least half the time. Every
    other member needs `min_logins` logins and to queen under a quarter of the time: a teammate
    who rarely logs in could be the real queen, so their team is left unresolved.
    Members in `ruled_out` (seen at a drone seat for this team at this event) are
    neither candidates nor blockers, however often they queen elsewhere. With a `history`,
    "of the time" is the share weighted toward `day` (queen_share), so a player who used to
    queen and now drones counts as a drone; game counts stay career totals.
    """
    def frac(u: int) -> float:
        return queen_share(u, queen_games, login_games, history, day)
    open_members = [u for u in members if u not in ruled_out]
    cands = [u for u in open_members if queen_games[u] >= 3 and frac(u) >= 0.5]
    if len(cands) != 1:
        return None
    others = [u for u in open_members if u != cands[0]]
    if all(login_games[u] >= min_logins and frac(u) < 0.25 for u in others):
        return cands[0]
    return None


def _pair_queen(members: list[int], queen_games: Counter, login_games: Counter,
                min_logins: int = 10, ruled_out: set[int] = frozenset(),
                history: RoleHistory | None = None, day: float | None = None) -> int | None:
    """The queen of a team with more than one player who queens, from who took queen when they shared a side.
    A hint for people checking the data (scripts/export_data_check.py), not an inference rule: on teams whose
    queen is clear from sign-ins it is right only about 3 times in 4 (teams with two queens do switch), against
    95%+ for the rules in _resolve_side.

    Candidates queen at least a quarter of the time (queen_share) with 3+ queen games. The one who took queen
    over every other candidate in their shared games elsewhere (RoleHistory.dominates: 3+ games, 4 in 5) is
    the queen, provided each other open member is a candidate it dominates, a known non-queen (as in
    _usual_queen), or someone it queened over the same way.
    """
    if history is None or day is None:
        return None
    open_members = [u for u in members if u not in ruled_out]
    share = {u: queen_share(u, queen_games, login_games, history, day) for u in open_members}
    cands = [u for u in open_members if queen_games[u] >= 3 and share[u] >= 0.25]
    winners = [c for c in cands if all(history.dominates(c, o, day) for o in cands if o != c)]
    if len(cands) < 2 or len(winners) != 1:
        return None
    c = winners[0]
    if all(u == c or u in cands or (login_games[u] >= min_logins and share[u] < 0.25)
           or history.dominates(c, u, day) for u in open_members):
        return c
    return None


def _role_history(game: pd.DataFrame, logins: pd.DataFrame) -> RoleHistory:
    """Every sign-in in a game the slim snapshot keeps (a tournament match, or 5+ logged-in seats), so fast and
    full mode read the same history."""
    n = logins.groupby("game_id").size()
    keep = set(game.id[game.tournament_match_id.notna()]) | set(n.index[n >= 5])
    day = dict(zip(game.id, pd.to_datetime(game.start_time, utc=True, format="mixed").map(_epoch_day)))
    h = RoleHistory()
    lg = logins[logins.game_id.isin(keep)]
    for gid, rows in lg.groupby("game_id"):
        s = dict(zip(rows.position_id.astype(int), rows.user_id.astype(int)))
        for qpos, dpos in ((BLUE_QUEEN, BLUE_DRONES), (GOLD_QUEEN, GOLD_DRONES)):
            h.add_side(day[gid], s.get(qpos), [s[p] for p in dpos if p in s])
    return h


def team_day(ctx: TournamentContext, team: int) -> float | None:
    """The epoch day (noon) of `team`'s tournament, for the role history."""
    tour = next((t for (t, _), tm in ctx.rosters.team_ids.items() if tm == team), None)
    return _epoch_day(ctx.rosters.tour_date[tour]) + 0.5 if tour in ctx.rosters.tour_date else None


def _epoch_day(t) -> float:
    return pd.Timestamp(t).timestamp() / 86400.0


def _dominant(votes: Counter, share: float = 0.8) -> int | None:
    """The queen with at least `share` of the team's queen logins, if one has.

    Teams that rotate queens (by map, by round) split their logins, and then no
    single queen should be assumed for the games nobody logged in at queen.
    """
    pos = {u: c for u, c in votes.items() if c > 0}
    total = sum(pos.values())
    if not total:
        return None
    top, n = max(pos.items(), key=lambda kv: kv[1])
    return top if n / total >= share else None


def _resolve_side(rosters: Rosters, team: int, s: dict[int, int], qpos: int, dpos: tuple[int, ...],
                  votes: Counter, appear: Counter, drone_seen: Counter, queen_games: Counter,
                  login_games: Counter, anon: list[int], max_anon: int,
                  stats: InferenceStats, day: str | None = None,
                  map_votes: Counter | None = None, trace: list | None = None,
                  filled: frozenset[int] = frozenset(), history: RoleHistory | None = None,
                  hday: float | None = None) -> tuple[Team | None, str, str]:
    """(Team, "", queen source) for a resolved side, else (None, drop reason, "").

    A `trace` list gets one (rule, proposed user or None, outcome) per queen rule tried.
    `filled`: positions of `s` that come from the match fill, not this game's logins (queen source "match seat").

    Without a queen login, each rule below proposes a queen in priority order; a
    proposal who is logged in at a drone seat this game is skipped, since that
    proves they weren't queening.
    """
    members = team_members(rosters, team, day)
    drones = [s[p] for p in dpos if p in s]
    note = trace.append if trace is not None else (lambda _: None)
    if qpos in s:
        queen, qsrc = s[qpos], "match seat" if qpos in filled else "login"
        note((qsrc, queen, "chosen"))
    else:
        proposals = (
            ("known queen", lambda: known_queen(rosters, team, day)),
            ("map vote", lambda: _dominant(map_votes or Counter())),
            ("team vote", lambda: _dominant(votes)),
            ("elimination", lambda: _eliminated(members, drone_seen, s, dpos, votes)),
            ("sheet crown", lambda: rosters.sheet_queens.get(team)),
            ("queen history", lambda: _usual_queen(
                members, queen_games, login_games,
                ruled_out={u for u, c in drone_seen.items() if c > 0} | set(drones), history=history, day=hday)),
        )
        queen = qsrc = None
        contradicted = False
        for src, propose in proposals:
            q = propose()
            if q is None:
                note((src, None, "no proposal"))
                continue
            if q in drones:
                note((src, q, "logged in at a drone seat this game"))
                contradicted = True
                continue
            queen, qsrc = q, src
            note((src, q, "chosen"))
            break
        if queen is None:
            return None, "queen also logged in as drone" if contradicted else "queen unknown", ""
    if queen in drones:
        return None, "queen also logged in as drone", ""
    rest = [m for m in members if m != queen and m not in drones]
    need = 4 - len(drones)
    if len(rest) > need:
        rest = _clear_winner(appear, rest, need) if need else []
        if rest is None:
            return None, "roster has extra subs", ""
        dsrc = "subs by appearances"
    elif len(rest) < need:
        if need - len(rest) > max_anon:
            return None, "roster too small", ""
        rest = rest + anon[: need - len(rest)]
        dsrc = "anonymous filler"
    else:
        dsrc = "exact roster"
    stats.queen_source[qsrc] += 1
    stats.drone_source[dsrc] += 1
    return Team(queen, tuple(drones + rest)), "", qsrc


def scene_plays(games, stats: InferenceStats, sheets_dir: Path = DEFAULT_SHEETS_DIR) -> list[Play]:
    """What kqtrueskill.scenes reads to place players: every rated game (tournaments at their host's scene)
    plus every logged-in HiveMind game (hivemind.login_plays), old-spreadsheet games left out."""
    t = pd.read_csv(sheets_dir / "hivemind/tournaments.csv").set_index("tournament_id")
    tours, host = t.name.to_dict(), t.scene.fillna("").to_dict()
    plays = []
    for g in games:
        if g.source != "legacy":
            tour = stats.tournament_of.get(g.id)
            ids = [u for tm in (g.blue, g.gold) for u in (tm.queen, *tm.drones) if not is_anonymous(u)]
            plays.append(Play(g.start.tz_convert("America/Los_Angeles").date(), ids, g.cabinet,
                              tours.get(tour, "") if tour else "", host.get(tour, "") if tour else ""))
    return plays + [Play(*x) for x in login_plays()]

