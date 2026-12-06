"""Performance ratings: "played like X", from a seat's stat line and the 9 other ratings.

docs/performance_rating_plan.md has the design. In short:

1. `pregame` runs the production Weng-Lin over the rating stream and records every rated seat's
   (mu, sigma) going into each game, so a game never informs its own label.
2. `seat_table` joins those to HiveMind's per-seat stats (data/game_stats/, scripts/fetch_game_stats.py).
   Queens are placed by side (position 1 gold, 2 blue). A drone is placed only through a login at
   its position that matches a drone of the rated lineup on that side; the context features
   (teammates and opponents) come from the rated lineup, which is always complete.
   Each drone seat gets a job for the game: the drone with the most work (berries, kicks, snail,
   each relative to the average drone seat) is its team's "runner"; the other three are "warrior".
3. `fit` fits, per job and stat, a quasi-Poisson regression of the stat on the seat's own rating,
   its context and the map, with the game's length as exposure (log offset). Quasi-Poisson takes
   counts and non-negative amounts (seconds of uptime) alike; each stat's dispersion phi scales its
   log-likelihood.
4. `invert` holds the 9 other ratings fixed and scores a grid of own ratings by the stat line's
   tempered quasi-log-likelihood plus a normal prior for the job; the posterior gives the
   performance rating (mean), an 80% interval, and per-stat expected values at the seat's own rating.

All ratings are in the production mu scale of the seat's role (queen or drone).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .fetch.game_stats import OUT_DIR as STATS_DIR, read_table
from .grids import production_params
from .raters import WengLin

JOBS = ("queen", "runner", "warrior")
# stats modelled per job (seconds for uptimes); a stat nobody in a job records is dropped by `fit`
STATS = {
    "queen": ["kills", "deaths", "queen_kills", "military_kills", "bump_assists"],
    "runner": ["berries", "berries_kicked", "snail_meters", "deaths", "eaten_by_snail", "kills",
               "warrior_uptime_s", "bump_assists"],
    "warrior": ["kills", "deaths", "queen_kills", "military_kills", "military_deaths", "bump_assists",
                "warrior_uptime_s", "speed_warrior_uptime_s", "berries", "snail_meters"],
}
CONTEXT = {
    "queen": ["mu", "team_drones", "opp_queen", "opp_drones"],
    "runner": ["mu", "own_queen", "team_drones", "opp_queen", "opp_drones"],
    "warrior": ["mu", "own_queen", "team_drones", "opp_queen", "opp_drones"],
}
MAPS = ["map_day", "map_dusk", "map_night", "map_twilight"]  # anything else shares the baseline


# -- 1. before-game ratings -------------------------------------------------------------------

def pregame(games) -> pd.DataFrame:
    """One row per seat of every rated HiveMind game: game_id, side, user_id, role, mu, sigma, n
    (the player's earlier rated games in that role)."""
    r = WengLin(**production_params())
    count: dict[tuple[int, str], int] = {}
    rows = []
    for g in games:
        if g.id > 0 and g.source != "legacy":
            day = r._day(g)
            for side, team in (("blue", g.blue), ("gold", g.gold)):
                for m in team.members():
                    mu, var = r._prior(m, day)
                    rows.append((g.id, side, m[0], m[1], mu, math.sqrt(var), count.get(m, 0)))
        for team in (g.blue, g.gold):
            for m in team.members():
                count[m] = count.get(m, 0) + 1
        r.update(g)
    return pd.DataFrame(rows, columns=["game_id", "side", "user_id", "role", "mu", "sigma", "n"])


# -- 2. seats with stats and context ----------------------------------------------------------

def seat_table(pre: pd.DataFrame, stats_dir: Path = STATS_DIR) -> pd.DataFrame:
    seats = read_table("seats", stats_dir)
    games = read_table("games", stats_dir)
    if seats.empty:
        return pd.DataFrame()
    games = games[games.length_s > 0]
    seats = seats.merge(games[["game_id", "length_s", "map", "start_time", "blue_won", "win_condition"]], on="game_id")
    seats["side"] = np.where(seats.position % 2 == 0, "blue", "gold")
    seats["warrior_uptime_s"] = seats.warrior_uptime / 1000.0
    seats["speed_warrior_uptime_s"] = seats.speed_warrior_uptime / 1000.0

    # jobs: the drone with the most work on each team runs, the rest fight
    drones = seats.position > 2
    work = sum(seats[c] / max(seats.loc[drones, c].mean(), 1e-9) for c in ("berries", "berries_kicked", "snail_meters"))
    seats["work"] = np.where(drones, work, np.nan)
    top = seats[drones].sort_values("work", ascending=False).drop_duplicates(["game_id", "side"])
    seats["job"] = np.where(~drones, "queen", "warrior")
    seats.loc[top.index, "job"] = "runner"

    # context from the rated lineup
    pre = pre[pre.game_id.isin(seats.game_id)]
    q = pre[pre.role == "queen"].set_index(["game_id", "side"])
    d = pre[pre.role == "drone"]
    dsum = d.groupby(["game_id", "side"]).mu.agg(["sum", "count"])
    other = {"blue": "gold", "gold": "blue"}
    key = list(zip(seats.game_id, seats.side))
    okey = [(g, other[s]) for g, s in key]
    rated = seats.game_id.isin(q.index.get_level_values(0))
    seats = seats[rated].copy()
    key = [k for k, ok in zip(key, rated) if ok]
    okey = [k for k, ok in zip(okey, rated) if ok]
    seats["own_queen"] = q.mu.reindex(key).to_numpy()
    seats["opp_queen"] = q.mu.reindex(okey).to_numpy()
    seats["opp_drones"] = (dsum["sum"] / dsum["count"]).reindex(okey).to_numpy()
    team_sum, team_n = dsum["sum"].reindex(key).to_numpy(), dsum["count"].reindex(key).to_numpy()

    # the seat's own player: the side's queen; a drone only through a login matching the lineup
    seats["user"] = np.where(seats.position <= 2, q.user_id.reindex(key).to_numpy(), seats.user_id)
    own = pre.set_index(["game_id", "side", "user_id", "role"])[["mu", "sigma", "n"]]
    own = own[~own.index.duplicated()]
    role = np.where(seats.position <= 2, "queen", "drone")
    ix = list(zip(seats.game_id, seats.side, seats.user, role))
    found = own.reindex(ix)
    seats["mu"], seats["sigma"], seats["n"] = found.mu.to_numpy(), found.sigma.to_numpy(), found.n.to_numpy()
    # teammates' drones, without the seat itself when it is one of them
    is_drone = seats.position > 2
    own_mu = np.where(is_drone & seats.mu.notna(), seats.mu, 0.0)
    seats["team_drones"] = (team_sum - own_mu) / (team_n - (is_drone & seats.mu.notna()))
    seats["start_time"] = pd.to_datetime(seats.start_time, format="ISO8601")
    return seats.reset_index(drop=True)


# -- 3. forward models ------------------------------------------------------------------------

def _design(df: pd.DataFrame, job: str) -> np.ndarray:
    cols = [np.ones(len(df))] + [df[c].to_numpy(float) for c in CONTEXT[job]]
    cols += [(df["map"] == m).to_numpy(float) for m in MAPS[1:]]
    return np.column_stack(cols)


def _poisson_irls(X: np.ndarray, y: np.ndarray, offset: np.ndarray, w: np.ndarray,
                  ridge: float = 1e-3, iters: int = 50) -> np.ndarray:
    beta = np.zeros(X.shape[1])
    beta[0] = math.log(max((w * y).sum(), 1e-9) / (w * np.exp(offset)).sum())
    pen = ridge * np.eye(X.shape[1])
    pen[0, 0] = 0
    for _ in range(iters):
        eta = np.clip(X @ beta + offset, -30, 30)
        lam = np.exp(eta)
        H = X.T @ (X * (w * lam)[:, None]) + pen
        g = X.T @ (w * (y - lam)) - pen @ beta
        step = np.linalg.solve(H, g)
        beta += step
        if np.abs(step).max() < 1e-8:
            break
    return beta


@dataclass
class StatModel:
    beta: np.ndarray
    phi: float


@dataclass
class Model:
    stats: dict[str, dict[str, StatModel]] = field(default_factory=dict)
    prior: dict[str, tuple[float, float]] = field(default_factory=dict)  # job -> (mean, sd) of mu
    temper: float = 1.0  # scales every stat's log-likelihood (stats are correlated)


def train_weights(df: pd.DataFrame) -> np.ndarray:
    """Seats whose rating is better known count more: 1 / (sigma^2 + 0.05^2), up to a cap."""
    return 1.0 / (df.sigma.to_numpy() ** 2 + 0.05 ** 2)


def fit(seats: pd.DataFrame) -> Model:
    m = Model()
    for job in JOBS:
        df = seats[(seats.job == job) & seats.mu.notna()].dropna(subset=CONTEXT[job])
        if len(df) < 50:
            continue
        X, off, w = _design(df, job), np.log(df.length_s.to_numpy() / 60.0), train_weights(df)
        w = w / w.mean()
        m.stats[job] = {}
        for s in STATS[job]:
            y = df[s].to_numpy(float)
            if (w * y).sum() <= 0:
                continue
            beta = _poisson_irls(X, y, off, w)
            lam = np.exp(np.clip(X @ beta + off, -30, 30))
            phi = float((w * (y - lam) ** 2 / lam).sum() / max(w.sum() - X.shape[1], 1))
            m.stats[job][s] = StatModel(beta, max(phi, 1e-3))
        # the prior is the population of seats in the job, unweighted: weighting by 1/sigma^2
        # would centre it on established (better) players and pull everyone up
        mu = df.mu.to_numpy()
        m.prior[job] = (float(mu.mean()), float(mu.std()))
    return m


# -- 4. inversion -----------------------------------------------------------------------------

GRID_HALFWIDTH = 4.0  # prior sds on each side of the job's mean
GRID_N = 241


def invert(model: Model, seats: pd.DataFrame, temper: float | None = None) -> pd.DataFrame:
    """Performance rating per seat (rows needing context; own mu may be missing)."""
    temper = model.temper if temper is None else temper
    out = []
    for job, sm in model.stats.items():
        df = seats[seats.job == job].dropna(subset=[c for c in CONTEXT[job] if c != "mu"])
        if df.empty:
            continue
        pm, ps = model.prior[job]
        grid = np.linspace(pm - GRID_HALFWIDTH * ps, pm + GRID_HALFWIDTH * ps, GRID_N)
        X = _design(df.assign(mu=0.0), job)  # own-mu column zeroed: added per grid point below
        off = np.log(df.length_s.to_numpy() / 60.0)
        ll = -0.5 * ((grid[None, :] - pm) / ps) ** 2 * np.ones((len(df), 1))
        expected = {}
        for s, st in sm.items():
            base = X @ st.beta + off                  # log rate at own mu = 0
            eta = base[:, None] + st.beta[1] * grid[None, :]
            lam = np.exp(np.clip(eta, -30, 30))
            y = df[s].to_numpy(float)[:, None]
            ll += temper * (y * eta - lam) / st.phi
            if "mu" in df:
                own = df.mu.fillna(pm).to_numpy()
                expected[s] = np.exp(np.clip(base + st.beta[1] * own, -30, 30))
        ll -= ll.max(axis=1, keepdims=True)
        p = np.exp(ll)
        p /= p.sum(axis=1, keepdims=True)
        cdf = np.cumsum(p, axis=1)
        res = pd.DataFrame({
            "game_id": df.game_id.to_numpy(), "position": df.position.to_numpy(), "job": job,
            "perf": p @ grid,
            "perf_lo": grid[(cdf < 0.1).sum(axis=1)], "perf_hi": grid[np.minimum((cdf < 0.9).sum(axis=1), GRID_N - 1)],
        }, index=df.index)
        res["perf_sd"] = np.sqrt(np.maximum(p @ grid ** 2 - res.perf.to_numpy() ** 2, 0))
        for s, e in expected.items():
            res[f"exp_{s}"] = e
        out.append(res)
    return pd.concat(out).sort_index() if out else pd.DataFrame()
