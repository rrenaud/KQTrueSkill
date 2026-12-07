import math

import numpy as np
import pandas as pd
import pytest

from kqtrueskill.data import Game, Team
from kqtrueskill.grids import PRODUCTION
from kqtrueskill.harness import run
from kqtrueskill.partial import (MixtureWengLin, PartialGame, Presence, SeatGuesser, from_game, from_partial,
                                 play_day, run_mix)
from kqtrueskill.raters import WengLin

T0 = pd.Timestamp("2025-03-01 03:00", tz="UTC")


def make_game(gid, blue, gold, blue_won, minutes=0, cab="cab"):
    t = T0 + pd.Timedelta(float(minutes), "min")
    return Game(gid, t, t + pd.Timedelta(2.0, "min"), "map_day", "military", blue_won, cab, None,
                Team(blue[0], tuple(blue[1:])), Team(gold[0], tuple(gold[1:])))


def random_games(n, players=16, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        ids = [int(x) for x in rng.permutation(players)[:10] + 1]
        out.append(make_game(i, ids[:5], ids[5:], bool(rng.integers(2)), minutes=600 * i))
    return out


def test_mixture_reproduces_wenglin_on_known_seats():
    games = random_games(200)
    a = run(WengLin(**PRODUCTION), games)
    b = run_mix(MixtureWengLin(**PRODUCTION), [from_game(g) for g in games])
    np.testing.assert_allclose(a, b, rtol=0, atol=1e-12)


def test_mixture_seat_moments_and_soft_update():
    r = MixtureWengLin(**{**PRODUCTION, "k_side": 0})
    r.mu[(1, "drone")], r.var[(1, "drone")], r.last[(1, "drone")] = 1.0, 0.1, 0.0
    r.mu[(2, "drone")], r.var[(2, "drone")], r.last[(2, "drone")] = -1.0, 0.1, 0.0
    seat = ("drone", (((1, "drone"), 0.5), ((2, "drone"), 0.5)))
    members, mean, var = r._team((seat,), 0.0)
    assert mean == pytest.approx(0.0)
    assert var == pytest.approx(0.1 + 1.0)  # mixture variance: within + between
    # a known stronger seat vs the mixture: the mixture's candidates move in proportion to p * alpha
    r.alpha = 0.5
    from kqtrueskill.partial import MixGame
    g = MixGame(1, T0, "map_day", False, "partial", "s", (seat,), (("drone", (((3, "drone"), 1.0),)),))
    r.update(g)
    assert r.mu[(1, "drone")] < 1.0 and r.mu[(2, "drone")] < -1.0
    assert (1.0 - r.mu[(1, "drone")]) == pytest.approx(-1.0 - r.mu[(2, "drone")])


def partial(gid, seats, minutes, cab="cab"):
    return PartialGame(gid, T0 + pd.Timedelta(float(minutes), "min"), "map_day", cab, True,
                       tuple((p, seats.get(p)) for p in range(1, 11)))


def presence_of(games):
    """A Presence built from in-memory games (Game lineups) instead of HiveMind logins."""
    p = Presence()
    from collections import Counter, defaultdict
    cab = defaultdict(list)
    usr = defaultdict(list)
    for g in games:
        t = int(g.start.timestamp())
        who = {u: r for team in (g.blue, g.gold) for u, r in team.members()}
        cab[g.cabinet].append((t, frozenset(who)))
        for u in who:
            usr[u].append((t, g.cabinet))
    for c, v in cab.items():
        p.cab_t[c] = np.array([t for t, _ in v])
        p.cab_users[c] = [w for _, w in v]
        days = defaultdict(Counter)
        for t, w in v:
            days[play_day(t)].update(w)
        p.cab_days[c] = (np.array(sorted(days)), [days[d] for d in sorted(days)])
        p.scene_cabs[c] = [c]
    for u, v in usr.items():
        p.user_t[u] = np.array([t for t, _ in v])
        p.user_cab[u] = [c for _, c in v]
    return p


def test_guesser_uses_session_and_excludes_known_and_elsewhere():
    before = [make_game(1, [1, 2, 3, 4, 5], [6, 7, 8, 9, 10], True, minutes=-20),
              make_game(2, [11, 12, 13, 14, 15], [16, 17, 18, 19, 20], True, minutes=-15, cab="other")]
    pres = presence_of(before)
    g = SeatGuesser(pres, w_cab=0, two_sided=False, w_other=0.5)
    (cand, other), = g.guess("cab", (T0).timestamp(), known={1, 2, 3, 4}, roles=["drone"])
    users = [u for u, _ in cand]
    assert set(users) == {5, 6, 7, 8, 9, 10}  # 1-4 are known in other seats, 11-20 were at another cabinet
    assert sum(p for _, p in cand) + other == pytest.approx(1.0)
    # one-sided: a later game of the session is not looked at
    later = before + [make_game(3, [21, 22, 23, 24, 25], [26, 27, 28, 29, 30], True, minutes=10)]
    (cand, _), = SeatGuesser(presence_of(later), w_cab=0, two_sided=False).guess("cab", T0.timestamp(), set(), ["drone"])
    assert not {u for u, _ in cand} & set(range(21, 31))
    (cand, _), = SeatGuesser(presence_of(later), w_cab=0, two_sided=True, top_k=30).guess("cab", T0.timestamp(), set(), ["drone"])
    assert set(range(21, 31)) <= {u for u, _ in cand}


def test_from_partial_without_guesser_is_anonymous():
    pg = partial(5, {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7}, 0)
    m = from_partial(pg, None)
    assert m.n_guessed == 3
    empty = [s for s in m.blue + m.gold if len(s[1]) == 1 and s[1][0][0][0] == "anon"]
    assert len(empty) == 3 and all(s[1][0][1] == 1.0 for s in empty)
    assert math.isfinite(MixtureWengLin(**PRODUCTION).predict(m))
