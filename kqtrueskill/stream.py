"""The production rating stream: HiveMind 10-login games, inferred tournament games, HiveMind games
with 5-9 seats logged in (source "partial": each empty seat is the cabinet's unknown player,
data.load_partial_games), and (by default) pre-HiveMind games from the old spreadsheets, in time order. Games with an event
log carry who was each team's first speed warrior, and every HiveMind-era game its team roles.

Without the HiveMind export or its slim snapshot on disk (or with KQ_CORPUS=1), the stream comes
from the checked-in copy in data/corpus/ (kqtrueskill/corpus.py) instead.

Games in data/excluded_games.csv (warmups, forfeits, exhibitions; scripts/warmup_check.py) are left out."""

from __future__ import annotations

import csv
from pathlib import Path

from .cache import disk_cached
from .corpus import read_corpus, use_corpus
from .data import DEFAULT_DATA_DIR, Game, load_games, load_partial_games
from .legacy import load_legacy_games
from .roles import with_first_sw, with_team_roles
from .tournament import InferenceStats, load_tournament_games


ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = ROOT / "data/excluded_games.csv"  # written by scripts/warmup_check.py
EXCLUDED_MANUAL = ROOT / "data/excluded_games_manual.csv"  # hand-added lines it carries over


def excluded_games() -> set[int]:
    """Game ids kept out of the ratings (warmups, forfeits, exhibitions)."""
    if not EXCLUDED.exists():
        return set()
    with EXCLUDED.open(newline="") as f:
        return {int(r["game_id"]) for r in csv.DictReader(f)}


@disk_cached
def load_stream(legacy: bool = True, partial: bool = True) -> tuple[list[Game], InferenceStats]:
    if use_corpus(DEFAULT_DATA_DIR):
        games, stats = read_corpus()
        drop = excluded_games()
        return [g for g in games if (legacy or g.source != "legacy") and (partial or g.source != "partial")
                and g.id not in drop], stats
    hm = load_games()
    tourn, stats = load_tournament_games()
    ids = {g.id for g in hm}
    games = hm + [g for g in tourn if g.id not in ids]
    games += load_partial_games({g.id for g in games}) if partial else []
    games += load_legacy_games() if legacy else []
    drop = excluded_games()
    games = [g for g in games if g.id not in drop]
    return sorted(with_team_roles(with_first_sw(games)), key=lambda g: (g.start, g.id)), stats
