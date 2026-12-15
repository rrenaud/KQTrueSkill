"""Batched Elo and Weng-Lin grids through the Rust extension in fast/ (module `kqfast`).

The extension runs every config of a grid over one encoded copy of the game stream, in
parallel across configs, and reproduces raters.Elo / raters.WengLin bit for bit (see
tests/test_fast.py). raters.py stays the readable reference. Build it with

    cd fast && PATH=~/.cargo/bin:$PATH VIRTUAL_ENV=~/envs/pytorch ~/envs/pytorch/bin/maturin develop --release

Without it, harness.run_grid runs the Python raters in a process pool instead.
"""

from __future__ import annotations

import inspect
import warnings

import numpy as np

from .data import Game
from .raters import Elo, WengLin

try:
    import kqfast
except ImportError:
    kqfast = None

# kernel config columns, in the order fast/src/lib.rs reads them
_COLUMNS = {
    "WengLin": ("sigma0", "sigma0_queen", "tau", "tau_day", "queen_weight", "k_side", "split_roles",
                "legacy_queen_p", "sw_credit", "mu_halflife_days", "int_queen_var", "b_dwork", "b_dtime", "b_wtime",
                "partial_weight", "local_weight", "regional_weight", "major_weight"),
    "Elo": ("k_drone", "k_queen", "k_side", "split_roles"),
}
_CLASSES = {"WengLin": WengLin, "Elo": Elo}
TIERS = ("", "local", "regional", "major")  # Game.tier -> the kernel's tier code


def available(name: str) -> bool:
    """Whether `name`'s grids can run in the kernel; warns when only the build is missing."""
    if name in _COLUMNS and kqfast is None:
        warnings.warn(f"kqfast isn't built, so {name} grids run in Python (~100x slower); see kqtrueskill/fast.py")
    return kqfast is not None and name in _COLUMNS


def encode(games: list[Game]) -> dict[str, np.ndarray]:
    """The stream as arrays: per game day, map, outcome, legacy and partial flags, tier, queen confidence per
    side, team roles (Game.roles, NaN where unknown), and per seat (side, queen then drones) a dense
    user index and whether they were first speed warrior."""
    n = len(games)
    users: dict[int, int] = {}
    maps: dict[str, int] = {}
    user = np.empty((n, 2, 5), np.uint32)
    fsw = np.zeros((n, 2, 5), bool)
    for i, g in enumerate(games):
        for t, team in enumerate((g.blue, g.gold)):
            seat_users = (team.queen, *team.drones)
            if len(seat_users) != 5:
                raise ValueError(f"game {g.id}: a side needs 5 players, got {len(seat_users)}")
            for j, u in enumerate(seat_users):
                user[i, t, j] = users.setdefault(u, len(users))
                fsw[i, t, j] = u in g.first_sw
    return {
        "day": np.array([g.start.timestamp() / 86400.0 for g in games], float),
        "map": np.array([maps.setdefault(g.map, len(maps)) for g in games], np.uint32),
        "won": np.array([float(g.blue_won) for g in games], float),
        "legacy": np.array([g.source == "legacy" for g in games], bool),
        "partial": np.array([g.source == "partial" for g in games], bool),
        "tier": np.array([TIERS.index(g.tier) for g in games], np.uint8),
        "queen_p": np.array([(g.blue_queen_p, g.gold_queen_p) for g in games], float).reshape(n, 2),
        "user": user,
        "fsw": fsw,
        "roles": np.array([g.roles if g.roles else (np.nan,) * 6 for g in games], float).reshape(n, 6),
    }


def _config_rows(name: str, configs: list[dict]) -> np.ndarray:
    defaults = {k: p.default for k, p in inspect.signature(_CLASSES[name]).parameters.items()}
    cols = _COLUMNS[name]
    rows = []
    for c in configs:
        p = {**defaults, **c}
        if name == "WengLin":
            if p["sigma0_queen"] is None:
                p["sigma0_queen"] = p["sigma0"]
            # Python's sum() treats an int term differently from a float one (fast/src/lib.rs: Sum)
            p["int_queen_var"] = all(isinstance(p[k], int) for k in ("queen_weight", "sigma0_queen", "tau"))
        if set(p) != set(cols):
            raise ValueError(f"the {name} kernel doesn't handle parameters {sorted(set(p) ^ set(cols))}; "
                             "update fast/src/lib.rs and kqtrueskill/fast.py")
        rows.append([float(p[k]) for k in cols])
    return np.array(rows, float).reshape(len(configs), len(cols))


def run_grid(name: str, configs: list[dict], s: dict[str, np.ndarray]) -> np.ndarray:
    """Progressive P(blue wins) for every config over the encode()d games: shape [configs, games]."""
    out = np.empty((len(configs), len(s["day"])))
    kernel = {"WengLin": kqfast.wenglin_grid, "Elo": kqfast.elo_grid}[name]
    extra = {"roles": s["roles"], "partial": s["partial"], "tier": s["tier"]} if name == "WengLin" else {}
    kernel(s["day"], s["map"], s["won"], s["legacy"], s["queen_p"], s["user"], s["fsw"],
           _config_rows(name, configs), out, **extra)
    return out
