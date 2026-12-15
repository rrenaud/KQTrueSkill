import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

pytest.importorskip("scipy")
from kqtrueskill.data import Game, Team  # noqa: E402
from alias_suspects import name_score, norm, scan  # noqa: E402


def make_game(gid, blue, gold, day):
    t = pd.Timestamp("2025-01-01", tz="UTC") + pd.Timedelta(days=day)
    return Game(gid, t, t + pd.Timedelta(minutes=2), "map_day", "military", True, "cab", None,
                Team(blue[0], tuple(blue[1:])), Team(gold[0], tuple(gold[1:])))


def test_name_score():
    assert name_score(norm("Chrisk"), norm("Chris k")) == 1.0
    assert name_score(norm("Jasmine"), norm("Jasmine Deng")) == 0.9
    assert name_score(norm("Mel"), norm("Mellie")) < 0.85  # a short stem running on is another name
    assert name_score(norm("Alyssa 🎀"), norm("alyssa")) == 1.0


def test_two_accounts_of_one_player_are_flagged_but_not_teammates_who_share_a_game():
    # 1 plays with 2-5 for ten days, then as account 11 with the same teammates; 6-10 are the opponents
    games = [make_game(d, [1, 2, 3, 4, 5], [6, 7, 8, 9, 10], d) for d in range(10)]
    games += [make_game(100 + d, [11, 2, 3, 4, 5], [6, 7, 8, 9, 10], 20 + d) for d in range(10)]
    names = {1: {"Sam"}, 11: {"Sam 🦑"}, 2: {"Samantha"}}
    df = scan(games, names, {u: next(iter(n)) for u, n in names.items()})
    pairs = {(r.a, r.b) for r in df.itertuples()}
    assert (1, 11) in pairs
    assert (1, 2) not in pairs and (2, 11) not in pairs  # in the same games: two people
