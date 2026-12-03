"""Progressive (predict-then-update) evaluation, tuning, and block-bootstrap comparison.

Games are split chronologically: [0, burn_in) warms ratings and is never scored;
[burn_in, tune_end) selects hyperparameters; [tune_end, 1] is the reported test
window. Ratings carry state continuously across all three.
"""

from __future__ import annotations

import itertools
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from . import fast
from .data import Game
from .raters import RATERS

EPS = 1e-6


def run(rater, games: list[Game]) -> np.ndarray:
    """P(blue wins) for every game, each predicted before that game's update."""
    preds = np.empty(len(games))
    for i, g in enumerate(games):
        preds[i] = rater.predict(g)
        rater.update(g)
    return preds


def log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Per-game log loss in bits (base 2): a coin flip scores exactly 1."""
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log2(p) + (1 - y) * np.log2(1 - p))


@dataclass(frozen=True)
class Split:
    burn_in: float = 0.2
    tune_end: float = 0.5

    def masks(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        i = np.arange(n)
        tune = (i >= int(self.burn_in * n)) & (i < int(self.tune_end * n))
        return tune, i >= int(self.tune_end * n)


def expand_grid(grid: dict[str, list]) -> list[dict]:
    keys = list(grid)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(grid[k] for k in keys))]


_STREAMS: list[list[Game]] = []


def _init(streams: list[list[Game]]) -> None:
    """Worker setup: one BLAS/OpenMP thread per process, since the pool already fills the cores."""
    global _STREAMS, _LIMITS
    try:  # installed with scikit-learn; only RollingLogistic's fits use BLAS threads
        from threadpoolctl import threadpool_limits
        _LIMITS = threadpool_limits(1)
    except ImportError:
        pass
    _STREAMS = streams


def _run_config(args: tuple[int, str, dict]) -> np.ndarray:
    stream, name, params = args
    return run(RATERS[name](**params), _STREAMS[stream])


def run_grids(jobs: list[tuple[str, dict[str, list], list[Game]]],
              workers: int | None = None) -> list[tuple[list[dict], np.ndarray]]:
    """Progressive predictions for every config of several (rater name, grid, games) jobs:
    per job, (configs, preds of shape [configs, games])."""
    return run_configs([(name, expand_grid(grid), games) for name, grid, games in jobs], workers)


def run_configs(jobs: list[tuple[str, list[dict], list[Game]]],
                workers: int | None = None) -> list[tuple[list[dict], np.ndarray]]:
    """run_grids for explicit config lists.

    Elo and Weng-Lin go through the Rust kernel (kqtrueskill/fast.py) when it is built. All
    other configs share one process pool, longest game stream first, running alongside the kernel."""
    configs = [c for _, c, _ in jobs]
    preds = [np.empty((len(c), len(games))) for c, (_, _, games) in zip(configs, jobs)]
    streams = list({id(games): games for _, _, games in jobs}.values())
    stream_of = {id(games): k for k, games in enumerate(streams)}
    slow = [(i, c) for i, (name, _, _) in enumerate(jobs) if not fast.available(name) for c in range(len(configs[i]))]
    slow.sort(key=lambda t: -len(jobs[t[0]][2]))
    workers = workers or os.cpu_count() or 1
    with ProcessPoolExecutor(max(1, min(workers, len(slow))), initializer=_init, initargs=(streams,)) as ex:
        # submitting first forks the workers before the kernel starts its threads
        results = ex.map(_run_config, [(stream_of[id(jobs[i][2])], jobs[i][0], configs[i][c]) for i, c in slow])
        encoded: dict[int, dict] = {}
        for i, (name, _, games) in enumerate(jobs):
            if fast.available(name):
                if id(games) not in encoded:
                    encoded[id(games)] = fast.encode(games)
                preds[i] = fast.run_grid(name, configs[i], encoded[id(games)])
        for (i, c), p in zip(slow, results):
            preds[i][c] = p
    return list(zip(configs, preds))


def run_grid(name: str, grid: dict[str, list], games: list[Game],
             workers: int | None = None) -> tuple[list[dict], np.ndarray]:
    """Progressive predictions for every config: (configs, preds of shape [configs, games])."""
    return run_grids([(name, grid, games)], workers)[0]


def grid_search(name: str, grid: dict[str, list], games: list[Game], split: Split,
                workers: int | None = None) -> tuple[dict, np.ndarray, list[tuple[dict, float]]]:
    """Best params by tune-window log loss; returns (params, all-game preds, all (params, tune LL))."""
    y = np.array([g.blue_won for g in games], float)
    tune, _ = split.masks(len(games))
    configs, all_preds = run_grid(name, grid, games, workers)
    scored = [(c, float(log_loss(p[tune], y[tune]).mean())) for c, p in zip(configs, all_preds)]
    best = int(np.argmin([s for _, s in scored]))
    return configs[best], all_preds[best], scored


def warm_mask(games: list[Game], min_prior: int) -> np.ndarray:
    """True where all ten (user, role) slots had at least `min_prior` earlier games in that role."""
    seen: Counter = Counter()
    out = np.empty(len(games), bool)
    for i, g in enumerate(games):
        ms = g.blue.members() + g.gold.members()
        out[i] = all(seen[m] >= min_prior for m in ms)
        seen.update(ms)
    return out


def block_bootstrap_diff(loss_a: np.ndarray, loss_b: np.ndarray, blocks: np.ndarray,
                         n_boot: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean of (loss_a - loss_b) and a 95% CI, resampling whole blocks (sessions)."""
    rng = np.random.default_rng(seed)
    uniq, inv = np.unique(blocks, return_inverse=True)
    d = loss_a - loss_b
    sums = np.bincount(inv, d, len(uniq))
    counts = np.bincount(inv, minlength=len(uniq))
    draws = rng.integers(0, len(uniq), (n_boot, len(uniq)))
    boot = sums[draws].sum(1) / counts[draws].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)


def calibration_error(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error with equal-width bins on P(blue)."""
    idx = np.minimum((p * bins).astype(int), bins - 1)
    ece = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            ece += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(ece)
