"""The Rust Elo / Weng-Lin kernels (kqtrueskill/fast.py) match the Python raters exactly."""

import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from kqtrueskill import fast
from kqtrueskill.data import Game, Team
from kqtrueskill.harness import expand_grid, run
from kqtrueskill.raters import Elo, WengLin

pytestmark = pytest.mark.skipif(fast.kqfast is None, reason="kqfast extension not built (see kqtrueskill/fast.py)")


def synthetic_stream(n=400, n_users=40, seed=0) -> list[Game]:
    """Random games over a small pool: repeat players, uneven gaps, three maps, legacy games
    with uncertain queens, first speed warriors, team roles (missing on some games), the
    occasional player on both sides, partial games whose empty seats share one unknown-player id, and
    tournament tiers (on partial games too)."""
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2018-01-01", tz="UTC")
    day, games = 0.0, []
    for i in range(n):
        day += float(rng.exponential(3.0)) if rng.random() < 0.3 else float(rng.random() * 0.01)
        ids = [int(u) for u in rng.choice(n_users, 10, replace=False)]
        if rng.random() < 0.02:
            ids[7] = ids[2]  # same user on both sides
        legacy = i < n // 3 and rng.random() < 0.8
        partial = not legacy and rng.random() < 0.3
        if partial:  # a cabinet's unknown player in 1-5 seats, maybe on both sides
            for j in rng.choice(10, int(rng.integers(1, 6)), replace=False):
                ids[j] = 10_000
        start = t0 + pd.Timedelta(days=day)
        fsw = frozenset(int(u) for u in rng.choice(ids[1:5] + ids[6:], int(rng.integers(0, 3)), replace=False))
        games.append(Game(
            i, start, start + pd.Timedelta(minutes=3), str(rng.choice(["day", "night", "dusk"])), "military",
            bool(rng.random() < 0.55), "cab", None, Team(ids[0], tuple(ids[1:5])), Team(ids[5], tuple(ids[6:])),
            source="legacy" if legacy else "partial" if partial else "hm",
            blue_queen_p=float(rng.random()) if legacy else 1.0,
            gold_queen_p=float(rng.random()) if legacy else 1.0,
            first_sw=frozenset() if legacy else fsw,
            tier="" if legacy else str(rng.choice(["", "", "local", "regional", "major"])),
            roles=() if legacy or rng.random() < 0.1 else tuple(float(x) for x in rng.random(6) * [4, 1, 1, 4, 1, 1])))
    return games


WL_GRID = {
    "sigma0": [0.5, 1], "sigma0_queen": [None, 2], "tau": [0, 0.03], "tau_day": [0, 0.02],
    "queen_weight": [1, 2.5, 0], "k_side": [0.0, 0.02], "split_roles": [True, False],
    "legacy_queen_p": [0.0, 0.6, 2.0], "sw_credit": [0.0, 0.7], "mu_halflife_days": [math.inf, 40],
    "b_dwork": [0, 0.2], "b_dtime": [0.0, 2], "b_wtime": [0, 3.0], "partial_weight": [1.0, 0.5, 0.3],
    "local_weight": [1, 1.5], "regional_weight": [1.0, 2], "major_weight": [1, 0.7, 3.0],
}
ELO_GRID = {"k_drone": [0.03, 0.1], "k_queen": [0.05, 0.3], "k_side": [0.0, 0.02], "split_roles": [True, False]}


@pytest.mark.parametrize("name, cls, grid", [("WengLin", WengLin, WL_GRID), ("Elo", Elo, ELO_GRID)])
def test_kernel_matches_python(name, cls, grid):
    games = synthetic_stream()
    configs = expand_grid(grid)
    configs = [configs[i] for i in np.random.default_rng(1).choice(len(configs), min(300, len(configs)), replace=False)]
    preds = fast.run_grid(name, configs, fast.encode(games))
    for c, p in zip(configs, preds):
        np.testing.assert_array_equal(p, run(cls(**c), games), err_msg=str(c))


def test_kernel_handles_defaults_and_rejects_unknown_params():
    games = synthetic_stream(n=50)
    np.testing.assert_array_equal(fast.run_grid("WengLin", [{}], fast.encode(games))[0], run(WengLin(), games))
    with pytest.raises(ValueError):
        fast.run_grid("WengLin", [{"no_such_param": 1}], fast.encode(games))
    with pytest.raises(ValueError):
        fast.encode([replace(games[0], blue=Team(1, (2, 3)))])
