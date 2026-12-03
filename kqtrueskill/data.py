"""Load fully logged-in Killer Queen games from HiveMind CSV exports.

Position ids (usergame.csv): odd = gold, even = blue; 1 = gold queen,
2 = blue queen, 3-10 = drones.

In fast mode (KQ_HM=slim, or the export isn't on disk) game and usergame come from the slim
snapshot instead (data/hivemind_slim/, kqtrueskill/hivemind.py): only the games the ratings can
use, with stale logins already removed.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .cache import disk_cached
from .paths import HIVEMIND_DIR, HIVEMIND_SLIM_DIR
from .stale import drop_stale

DEFAULT_DATA_DIR = HIVEMIND_DIR / "unfiltered_partitioned"
# games fetched from the HiveMind API after the export ends (scripts/build_api_games.py)
SUPPLEMENT_DIR = Path(__file__).resolve().parents[1] / "data" / "hivemind_api"


def slim_mode() -> bool:
    """Fast mode: read the slim snapshot instead of the HiveMind export (KQ_HM=slim, or no export)."""
    return os.environ.get("KQ_HM") == "slim" or not (DEFAULT_DATA_DIR / "game.csv").exists()


def slim_manifest() -> dict:
    """The snapshot's manifest: the export's last game id and start time, its usergame row count."""
    return json.loads((HIVEMIND_SLIM_DIR / "manifest.json").read_text())


def read_hivemind(name: str, data_dir: Path | None = None, usecols: list[str] | None = None) -> pd.DataFrame:
    """game.csv or usergame.csv: the HiveMind export (or in fast mode its slim snapshot) plus the
    API supplement, if built. Another `data_dir` reads just its CSV.

    Rows whose `id` is already in the export are dropped from the supplement.
    """
    data_dir = data_dir or DEFAULT_DATA_DIR
    if data_dir == DEFAULT_DATA_DIR and slim_mode():
        df = pd.read_parquet(HIVEMIND_SLIM_DIR / name.replace(".csv", ".parquet"))
        if usecols is not None:
            df = df[[c for c in df.columns if c in usecols]]
    else:
        df = pd.read_csv(data_dir / name, usecols=usecols)
    sup = SUPPLEMENT_DIR / name
    if data_dir == DEFAULT_DATA_DIR and sup.exists():
        extra = pd.read_csv(sup, usecols=usecols)
        if "id" in df.columns and "id" in extra.columns:
            extra = extra[~extra.id.isin(df.id)]
        df = pd.concat([df, extra], ignore_index=True)
    if "user_id" in df.columns:
        merges = account_merges()
        if merges:
            df["user_id"] = df.user_id.replace(merges)
    return df


ACCOUNT_MERGES = Path(__file__).resolve().parents[1] / "data" / "account_merges.csv"


def fresh_logins(usergame: pd.DataFrame, game: pd.DataFrame) -> pd.DataFrame:
    """`usergame` without logins left over from another team's match (stale.py). The snapshot's
    logins are already clean, so in fast mode only the games after it (the API supplement) are checked."""
    return drop_stale(usergame, game, after=slim_manifest()["last_game_id"] if slim_mode() else None)


def account_merges() -> dict[int, int]:
    """Second HiveMind accounts of one person (data/account_merges.csv): alias user id -> user id."""
    if not ACCOUNT_MERGES.exists():
        return {}
    m = pd.read_csv(ACCOUNT_MERGES)
    return dict(zip(m.alias_user_id.astype(int), m.user_id.astype(int)))

BLUE_QUEEN, GOLD_QUEEN = 2, 1
BLUE_DRONES = (4, 6, 8, 10)
GOLD_DRONES = (3, 5, 7, 9)


@dataclass(frozen=True)
class Team:
    queen: int
    drones: tuple[int, ...]

    def members(self) -> list[tuple[int, str]]:
        """(user_id, role) pairs; role is 'queen' or 'drone'."""
        return [(self.queen, "queen")] + [(d, "drone") for d in self.drones]


def seats(g: "Game", team: Team, legacy_queen_p: float = 0.0) -> list[tuple[int, str]]:
    """(user, role) pairs as the Weng-Lin rater sees them. Pre-HiveMind games don't record who
    queened: Team.queen is an inferred queen (data/legacy_queens.csv) with probability
    blue_queen_p / gold_queen_p. Below `legacy_queen_p` every player on that side is in the
    one role "legacy" (weight 1) instead."""
    if g.source == "legacy" and (g.blue_queen_p if team is g.blue else g.gold_queen_p) < legacy_queen_p:
        return [(team.queen, "legacy")] + [(d, "legacy") for d in team.drones]
    return team.members()


@dataclass(frozen=True)
class Game:
    id: int
    start: pd.Timestamp
    end: pd.Timestamp
    map: str
    win_condition: str
    blue_won: bool
    cabinet: str
    tournament_match_id: int | None
    blue: Team
    gold: Team
    source: str = "hm"  # "hm": all 10 seats logged in; "tournament": lineup inferred from rosters
    blue_team_name: str = ""  # tournament team names, when the game was part of a tournament match
    gold_team_name: str = ""
    blue_queen_p: float = 1.0  # confidence in Team.queen; below 1 only for inferred pre-HiveMind queens
    gold_queen_p: float = 1.0
    first_sw: frozenset[int] = frozenset()  # drones who were their team's first speed warrior (kqtrueskill/roles.py)
    # team roles from event-log profiles (kqtrueskill/roles.py): blue's then gold's designated drone's
    # work, its time not as a warrior, and the warriors' mean time not as a warrior; () when unknown
    roles: tuple[float, ...] = ()

    @property
    def duration_s(self) -> float:
        return (self.end - self.start).total_seconds()

    @property
    def session(self) -> str:
        """Cabinet + Pacific calendar day; the block unit for bootstrapping."""
        day = self.start.tz_convert("America/Los_Angeles").date()
        return f"{self.cabinet}:{day}"


@disk_cached
def load_games(data_dir: Path = DEFAULT_DATA_DIR, min_logins: int = 10) -> list[Game]:
    """Games with at least `min_logins` distinct logged-in positions, sorted by start time.

    Only min_logins=10 is supported for now: every slot must have a user_id.
    Games where one user occupies two positions are dropped, and so are logins left
    over from a previous tournament match on the cabinet (see stale.py).
    """
    if min_logins != 10:
        raise NotImplementedError("anonymous slots are not modelled yet")
    g = read_hivemind("game.csv", data_dir)
    ug = read_hivemind("usergame.csv", data_dir, usecols=["game_id", "position_id", "user_id"])
    ug = fresh_logins(ug.dropna(subset=["user_id"]), g)
    ug["user_id"] = ug["user_id"].astype(int)
    ug = ug.drop_duplicates(["game_id", "position_id"])
    per_game = ug.groupby("game_id").agg(n_pos=("position_id", "nunique"), n_users=("user_id", "nunique"))
    full = per_game.index[(per_game.n_pos == 10) & (per_game.n_users == 10)]

    g = g[g.id.isin(full) & g.winning_team.isin(["blue", "gold"])].copy()
    for col in ("start_time", "end_time"):
        g[col] = pd.to_datetime(g[col], utc=True, format="mixed")
    g = g.sort_values(["start_time", "id"])

    seats = ug[ug.game_id.isin(g.id)].set_index(["game_id", "position_id"]).user_id.to_dict()
    games = []
    for r in g.itertuples(index=False):
        s = lambda p: seats[(r.id, p)]  # noqa: E731
        games.append(Game(
            id=int(r.id),
            start=r.start_time,
            end=r.end_time,
            map=r.map_name,
            win_condition=r.win_condition,
            blue_won=r.winning_team == "blue",
            cabinet=r.cabinet_name,
            tournament_match_id=None if pd.isna(r.tournament_match_id) else int(r.tournament_match_id),
            blue=Team(s(BLUE_QUEEN), tuple(s(p) for p in BLUE_DRONES)),
            gold=Team(s(GOLD_QUEEN), tuple(s(p) for p in GOLD_DRONES)),
            blue_team_name="" if pd.isna(r.blue_team) else str(r.blue_team),
            gold_team_name="" if pd.isna(r.gold_team) else str(r.gold_team),
        ))
    return games
