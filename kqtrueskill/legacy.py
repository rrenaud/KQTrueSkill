"""Pre-HiveMind games (2016-2020) from the old KQTrueSkill spreadsheets, as rating-stream Games.

The spreadsheets (old/KQTrueSkill/datasets) give rosters and set scores only. Each game of
a set becomes a Game with source "legacy" and map "legacy" (so it gets its own side bias):
  - Team.queen = the queen from data/legacy_queens.csv (EM over listing position, the player's
    other old teams and later HiveMind seats; first-listed if the file has no row), drones =
    the next four listed. Game.blue_queen_p / gold_queen_p carry its probability; Weng-Lin
    rates low-confidence sides with one equal-weight rating per player (data.seats).
  - wins and losses alternate as far as the score allows, and each game's sides come from a
    hash, so blue wins about half (neither is recorded).
  - players linked to a HiveMind account (results/legacy_links.csv, written by
    scripts/legacy_import.py) use that account id; everyone else gets an id of their own
    below the anonymous range, so exports skip them like anonymous roster entries.
"""

from __future__ import annotations

import csv
import re
import zlib
from pathlib import Path

import pandas as pd

from .data import Game, Team
from .tournament import ANON_BASE

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "old/KQTrueSkill/datasets"
LINKS = ROOT / "results/legacy_links.csv"
QUEENS = ROOT / "data/legacy_queens.csv"  # scripts/legacy_queens.py; rows with source "manual" are hand-set
SCENE_ALIASES = {"NY": "NYC", "LA": "LAX", "BALT": "BMOR", "SLCF": "SLC"}
LEGACY_BASE = 2 * ANON_BASE  # ids for unlinked old players: LEGACY_BASE - i
GAME_MINUTES = 3


def scene_key(s: str) -> str:
    s = re.sub(r"\[.*?\]", "", str(s)).strip().upper()
    return SCENE_ALIASES.get(s, s)


def load_old() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    tours = pd.read_csv(ROOT / "data/legacy_tournaments.csv", dtype={"hivemind_tournament_id": "Int64"})
    rows = []
    for f in sorted(OLD.glob("*layers.csv")):  # "* players.csv" and "* Players.csv"
        team = None
        for i, r in enumerate(csv.reader(open(f, encoding="utf-8-sig"))):
            if i == 0 or len(r) < 3 or not r[2].strip():
                continue
            if r[1].strip():
                team = (r[0], r[1].strip())
            elif team is None or team[0] != r[0]:
                raise ValueError(f"{f.name}:{i + 1}: player before any team")
            rows.append({"code": r[0], "team": team[1], "player": r[2].strip(),
                         "scene": scene_key(r[3]) if len(r) > 3 else ""})
    rosters = pd.DataFrame(rows).drop_duplicates(["code", "team", "player"])

    sets = []
    for f in sorted(OLD.glob("*results.csv")):
        for r in csv.reader(open(f, encoding="utf-8-sig")):
            if r[0].lower() == "tournament":
                continue
            sets.append({"code": r[0], "bracket": r[1], "team1": r[2].strip(), "team2": r[3].strip(),
                         "w1": int(r[4]), "w2": int(r[5]), "time": pd.Timestamp(r[6])})
    sets = pd.DataFrame(sets)
    sets["date"] = sets.time.map(lambda t: t.date().isoformat())
    sets = sets.sort_values(["time", "code"], kind="stable").reset_index(drop=True)
    unknown = set(sets.code) - set(tours.code)
    if unknown:
        raise ValueError(f"tournament codes missing from data/legacy_tournaments.csv: {sorted(unknown)}")
    return tours, rosters, sets




def interleave(w1: int, w2: int) -> list[bool]:
    """Team-1 results for a w1-w2 set, alternating while both have games left."""
    out = []
    while w1 or w2:
        if w1 and (len(out) % 2 == 0 or not w2):
            out.append(True)
            w1 -= 1
        else:
            out.append(False)
            w2 -= 1
    return out


def legacy_ids(rosters: pd.DataFrame | None = None) -> dict[str, int]:
    """Old full name -> rating id: its linked HiveMind account (results/legacy_links.csv), else LEGACY_BASE - i."""
    if rosters is None:
        rosters = load_old()[1]
    links = pd.read_csv(LINKS) if LINKS.exists() else pd.DataFrame(columns=["old_name", "user_id"])
    link = {r.old_name: int(r.user_id) for r in links.itertuples() if pd.notna(r.user_id)}
    own: dict[str, int] = {}
    for p in sorted(set(rosters.player)):
        own[p] = link.get(p) or LEGACY_BASE - len(own)
    return own


def load_legacy_games() -> list[Game]:
    _, rosters, sets = load_old()
    own = legacy_ids(rosters)
    queens = {}
    if QUEENS.exists():
        queens = {(r.code, r.team): (r.queen, float(r.p_queen)) for r in pd.read_csv(QUEENS).itertuples()}
    teams, queen_p = {}, {}
    for k, g in rosters.groupby(["code", "team"], sort=False):
        if len(g) < 5:
            continue
        names = list(g.player)
        q, p = queens.get(k, (names[0], 0.0))
        rest = [x for x in names if x != q][:4]
        teams[k] = Team(own[q], tuple(own[x] for x in rest))
        queen_p[k] = p
    games, gid = [], 0
    for i, s in enumerate(sets.itertuples()):
        t1, t2 = teams.get((s.code, s.team1)), teams.get((s.code, s.team2))
        if t1 is None or t2 is None:
            continue
        start = s.time.tz_convert("UTC") if s.time.tzinfo else s.time.tz_localize("UTC")
        for k, won1 in enumerate(interleave(s.w1, s.w2)):
            gid += 1
            one_blue = zlib.crc32(f"{i}:{k}".encode()) % 2 == 0
            t0 = start + pd.Timedelta(minutes=GAME_MINUTES * k)
            games.append(Game(
                id=-gid, start=t0, end=t0 + pd.Timedelta(minutes=GAME_MINUTES), map="legacy", win_condition="",
                blue_won=won1 == one_blue, cabinet=f"legacy:{s.code}", tournament_match_id=None,
                blue=t1 if one_blue else t2, gold=t2 if one_blue else t1, source="legacy",
                blue_team_name=s.team1 if one_blue else s.team2, gold_team_name=s.team2 if one_blue else s.team1,
                blue_queen_p=queen_p[(s.code, s.team1 if one_blue else s.team2)],
                gold_queen_p=queen_p[(s.code, s.team2 if one_blue else s.team1)]))
    return games
