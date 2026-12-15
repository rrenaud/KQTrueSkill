"""The production rating stream: HiveMind 10-login games, inferred tournament games, HiveMind games
with 5-9 seats logged in (source "partial": each empty seat is the cabinet's unknown player,
data.load_partial_games), and (by default) pre-HiveMind games from the old spreadsheets, in time order. Games with an event
log carry who was each team's first speed warrior, and every HiveMind-era game its team roles.

Without the HiveMind export or its slim snapshot on disk (or with KQ_CORPUS=1), the stream comes
from the checked-in copy in data/corpus/ (kqtrueskill/corpus.py) instead."""

from __future__ import annotations

from .cache import disk_cached
from .corpus import read_corpus, use_corpus
from .data import DEFAULT_DATA_DIR, Game, load_games, load_partial_games
from .legacy import load_legacy_games
from .roles import with_first_sw, with_team_roles
from .tournament import InferenceStats, load_tournament_games


@disk_cached
def load_stream(legacy: bool = True, partial: bool = True) -> tuple[list[Game], InferenceStats]:
    if use_corpus(DEFAULT_DATA_DIR):
        games, stats = read_corpus()
        return [g for g in games if (legacy or g.source != "legacy") and (partial or g.source != "partial")], stats
    hm = load_games()
    tourn, stats = load_tournament_games()
    ids = {g.id for g in hm}
    games = hm + [g for g in tourn if g.id not in ids]
    games += load_partial_games({g.id for g in games}) if partial else []
    games += load_legacy_games() if legacy else []
    return sorted(with_team_roles(with_first_sw(games)), key=lambda g: (g.start, g.id)), stats
