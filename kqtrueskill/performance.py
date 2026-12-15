"""Performance ratings: "played like X", from a seat's stat line and the 9 other ratings.

docs/performance_rating_plan.md has the design. In short:

1. `pregame` runs the production Weng-Lin over the rating stream and records every rated seat's
   (mu, sigma) going into each game, so a game never informs its own label, and the rating
   just after it (for `rating_at`, which rates the seats of unrated games).
2. `seat_table` joins those to HiveMind's per-seat stats (data/game_stats/, scripts/fetch_game_stats.py).
   Queens are placed by side (position 1 gold, 2 blue). A drone is placed only through a login at
   its position that matches a drone of the rated lineup on that side; the context features
   (teammates and opponents) come from the rated lineup, which is always complete.
   Each drone seat gets a job for the game: the drone with the most work (berries, kicks, snail,
   each relative to the average drone seat) is its team's "runner"; the other three are "warrior".
   `wpa` adds each seat's win probability added (HiveMind's own win model, credited to the
   players in the event at that moment).
   `unrated_seats` builds the same table for games with stats but no rated lineup, rating each
   logged-in player at that date (missing seats take the population mean): extra training seats.
3. `fit` fits, per job and stat, a quasi-Poisson regression of the stat on the seat's own rating,
   its context and the map, with the game's length as exposure (log offset). Quasi-Poisson takes
   counts and non-negative amounts (seconds of uptime) alike; each stat's dispersion phi scales its
   log-likelihood. WPA, which can be negative, gets a Gaussian model instead.
4. `curves` holds the 9 other ratings fixed and scores a grid of own ratings (one grid per role)
   by the stat line's tempered quasi-log-likelihood. `invert` adds the role's prior and summarizes
   one game; `aggregate` sums the curves of a player's games in a set, night or tournament first.
   Output: the performance rating (posterior mean), an 80% interval, per-stat expected values at
   the seat's own rating, and the score and information at the own rating (a one-step estimate
   of how far the stats put the player from their rating, for the predictive check).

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
ROLE = {"queen": "queen", "runner": "drone", "warrior": "drone"}
# stats modelled per job (seconds for uptimes); a stat nobody in a job records is dropped by `fit`
STATS = {
    "queen": ["kills", "deaths", "queen_kills", "military_kills", "bump_assists", "wpa"],
    "runner": ["berries", "berries_kicked", "snail_meters", "deaths", "eaten_by_snail", "kills",
               "warrior_uptime_s", "bump_assists", "wpa"],
    "warrior": ["kills", "deaths", "queen_kills", "military_kills", "military_deaths", "bump_assists",
                "warrior_uptime_s", "speed_warrior_uptime_s", "berries", "snail_meters", "wpa"],
}
GAUSSIAN = {"wpa"}  # can be negative: a Gaussian model instead of quasi-Poisson
CONTEXT = {
    "queen": ["mu", "team_drones", "opp_queen", "opp_drones"],
    "runner": ["mu", "own_queen", "team_drones", "opp_queen", "opp_drones"],
    "warrior": ["mu", "own_queen", "team_drones", "opp_queen", "opp_drones"],
}
MAPS = ["map_day", "map_dusk", "map_night", "map_twilight"]  # anything else shares the baseline
# timeline kinds that are not a player's action (winprob is the series credited to the others)
NOT_ACTIONS = {"winprob", "Estimated position at end of game", "Berries respawn"}
SESSION_SHIFT = pd.Timedelta(hours=10)  # a "night" is the UTC day of start - 10h (evening play stays together)


# -- 1. ratings around each game --------------------------------------------------------------

def pregame(games) -> pd.DataFrame:
    """One row per seat of every rated HiveMind game: game_id, start, side, user_id, role, mu, sigma
    (going in), n (the player's earlier rated games in that role), mu_after, sigma_after."""
    r = WengLin(**production_params())
    count: dict[tuple[int, str], int] = {}
    rows = []
    for g in games:
        rated = g.id > 0 and g.source != "legacy"
        day = r._day(g)
        mine = []
        if rated:
            for side, team in (("blue", g.blue), ("gold", g.gold)):
                for m in team.members():
                    mu, var = r._prior(m, day)
                    mine.append(m)
                    rows.append([g.id, g.start, side, m[0], m[1], mu, math.sqrt(var), count.get(m, 0)])
        for team in (g.blue, g.gold):
            for m in team.members():
                count[m] = count.get(m, 0) + 1
        r.update(g)
        for row, m in zip(rows[len(rows) - len(mine):], mine):
            mu, var = r._prior(m, day)
            row += [mu, math.sqrt(var)]
    df = pd.DataFrame(rows, columns=["game_id", "start", "side", "user_id", "role", "mu", "sigma", "n",
                                     "mu_after", "sigma_after"])
    df["start"] = pd.to_datetime(df.start, utc=True)
    return df


def rating_at(pre: pd.DataFrame, users: pd.DataFrame) -> pd.DataFrame:
    """users: rows with user_id, role, start_time. Adds mu, sigma, n: the player's rating after their
    last rated game in that role before start_time (NaN if none)."""
    users = users.copy()
    users["_i"] = np.arange(len(users))
    users["start_time"] = pd.to_datetime(users.start_time, utc=True)
    hist = pre[["user_id", "role", "start", "mu_after", "sigma_after", "n"]].rename(
        columns={"start": "start_time", "mu_after": "mu", "sigma_after": "sigma"})
    hist = hist.assign(n=hist.n + 1).sort_values("start_time")
    m = pd.merge_asof(users.sort_values("start_time"), hist, on="start_time", by=["user_id", "role"],
                      allow_exact_matches=False)
    return m.sort_values("_i").drop(columns="_i").set_index(users.index)


# -- 2. seats with stats and context ----------------------------------------------------------

def wpa(timeline: pd.DataFrame) -> pd.DataFrame:
    """Win probability added per (game_id, position), in percentage points of the seat's side.

    HiveMind's "winprob" series is (p_blue - 0.5) * 1000 after each event. Every change that lands
    at the same moment as labelled events (kills, gates, berries, snail) is credited in full to each
    player named in them, from their own side's view: a killer gains what the victim loses. Changes
    with no labelled event at that moment (positions drifting) are not credited."""
    tl = timeline.sort_values(["game_id", "t"], kind="stable")
    wp = tl[tl.kind == "winprob"]
    last = wp.groupby(["game_id", "t"]).y.last().reset_index()
    last["d"] = last.groupby("game_id").y.diff().fillna(last.y)
    ev = tl[~tl.kind.isin(NOT_ACTIONS)]
    who = pd.concat([ev[["game_id", "t", "a"]].rename(columns={"a": "position"}),
                     ev[["game_id", "t", "b"]].rename(columns={"b": "position"})])
    who = who[who.position > 0].drop_duplicates()
    who = who.merge(last[["game_id", "t", "d"]], on=["game_id", "t"])
    sign = np.where(who.position % 2 == 0, 1.0, -1.0)  # even positions are blue
    who["wpa"] = sign * who.d / 10.0
    return who.groupby(["game_id", "position"]).wpa.sum().reset_index()


def _stats(stats_dir: Path) -> pd.DataFrame:
    """Every seat with stats, with its game's facts, derived stats, WPA and job."""
    seats = read_table("seats", stats_dir)
    games = read_table("games", stats_dir)
    if seats.empty:
        return pd.DataFrame()
    games = games[games.length_s > 0]
    seats = seats.merge(games[["game_id", "length_s", "map", "start_time", "blue_won", "win_condition"]], on="game_id")
    seats["side"] = np.where(seats.position % 2 == 0, "blue", "gold")
    seats["warrior_uptime_s"] = seats.warrior_uptime / 1000.0
    seats["speed_warrior_uptime_s"] = seats.speed_warrior_uptime / 1000.0
    tl = read_table("timeline", stats_dir)
    seats = seats.merge(wpa(tl), on=["game_id", "position"], how="left") if not tl.empty else seats.assign(wpa=0.0)
    seats["wpa"] = seats.wpa.fillna(0.0)
    seats["start_time"] = pd.to_datetime(seats.start_time, format="ISO8601", utc=True)

    # jobs: the drone with the most work on each team runs, the rest fight
    drones = seats.position > 2
    work = sum(seats[c] / max(seats.loc[drones, c].mean(), 1e-9) for c in ("berries", "berries_kicked", "snail_meters"))
    seats["work"] = np.where(drones, work, np.nan)
    top = seats[drones].sort_values("work", ascending=False).drop_duplicates(["game_id", "side"])
    seats["job"] = np.where(~drones, "queen", "warrior")
    seats.loc[top.index, "job"] = "runner"
    seats["role"] = np.where(drones, "drone", "queen")
    return seats


def seat_table(pre: pd.DataFrame, stats_dir: Path = STATS_DIR, seats: pd.DataFrame | None = None) -> pd.DataFrame:
    """Seats of rated games: stats, job, own rating (mu, sigma, n; NaN for a drone nobody logged in
    as) and context from the rated lineup."""
    seats = _stats(stats_dir) if seats is None else seats
    if seats.empty:
        return seats
    pre = pre[pre.game_id.isin(seats.game_id)]
    q = pre[pre.role == "queen"].set_index(["game_id", "side"])
    d = pre[pre.role == "drone"]
    dsum = d.groupby(["game_id", "side"]).mu.agg(["sum", "count"])
    other = {"blue": "gold", "gold": "blue"}
    seats = seats[seats.game_id.isin(q.index.get_level_values(0))].copy()
    key = list(zip(seats.game_id, seats.side))
    okey = [(g, other[s]) for g, s in key]
    seats["own_queen"] = q.mu.reindex(key).to_numpy()
    seats["opp_queen"] = q.mu.reindex(okey).to_numpy()
    seats["opp_drones"] = (dsum["sum"] / dsum["count"]).reindex(okey).to_numpy()
    team_sum, team_n = dsum["sum"].reindex(key).to_numpy(), dsum["count"].reindex(key).to_numpy()

    # the seat's own player: the side's queen; a drone only through a login matching the lineup
    seats["user"] = np.where(seats.position <= 2, q.user_id.reindex(key).to_numpy(), seats.user_id)
    own = pre.set_index(["game_id", "side", "user_id", "role"])[["mu", "sigma", "n"]]
    own = own[~own.index.duplicated()]
    ix = list(zip(seats.game_id, seats.side, seats.user, seats.role))
    found = own.reindex(ix)
    seats["mu"], seats["sigma"], seats["n"] = found.mu.to_numpy(), found.sigma.to_numpy(), found.n.to_numpy()
    seats.loc[seats.mu.isna(), "user"] = np.nan  # a login that isn't in the lineup isn't the seat's player
    # teammates' drones, without the seat itself when it is one of them
    is_drone = seats.position > 2
    mine = is_drone & seats.mu.notna()
    seats["team_drones"] = (team_sum - np.where(mine, seats.mu, 0.0)) / (team_n - mine)
    seats["rated"] = True
    return seats.reset_index(drop=True)


def unrated_seats(pre: pd.DataFrame, stats_dir: Path = STATS_DIR, seats: pd.DataFrame | None = None,
                  fill: dict[str, float] | None = None) -> pd.DataFrame:
    """Seats of games with stats but no rated lineup (HiveMind games with 8-9 logins): each logged-in
    player rated at that date (`rating_at`); a seat with no rating counts as `fill[role]` (the
    population mean) in its teammates' and opponents' context. Training seats only. Games the stream
    leaves out (warmups, forfeits; data/excluded_games.csv) are left out here too."""
    from .stream import excluded_games

    seats = _stats(stats_dir) if seats is None else seats
    if seats.empty:
        return seats
    seats = seats[~seats.game_id.isin(pre.game_id) & ~seats.game_id.isin(excluded_games())].copy()
    users = seats[["user_id", "role", "start_time"]].copy()
    r = rating_at(pre, users)
    seats["mu"], seats["sigma"], seats["n"] = r.mu.to_numpy(), r.sigma.to_numpy(), r.n.to_numpy()
    seats.loc[seats.user_id <= 0, ["mu", "sigma", "n"]] = np.nan
    fill = fill or {"queen": float(pre[pre.role == "queen"].mu.mean()), "drone": float(pre[pre.role == "drone"].mu.mean())}
    ctx = seats.mu.fillna(seats.role.map(fill))
    seats["_ctx"] = ctx
    q = seats[seats.role == "queen"].set_index(["game_id", "side"])._ctx
    q = q[~q.index.duplicated()]
    dsum = seats[seats.role == "drone"].groupby(["game_id", "side"])._ctx.agg(["sum", "count"])
    other = {"blue": "gold", "gold": "blue"}
    key = list(zip(seats.game_id, seats.side))
    okey = [(g, other[s]) for g, s in key]
    seats["own_queen"] = q.reindex(key).to_numpy()
    seats["opp_queen"] = q.reindex(okey).to_numpy()
    seats["opp_drones"] = (dsum["sum"] / dsum["count"]).reindex(okey).to_numpy()
    is_drone = (seats.position > 2).to_numpy()
    seats["team_drones"] = (dsum["sum"].reindex(key).to_numpy() - np.where(is_drone, ctx, 0.0)) / \
        (dsum["count"].reindex(key).to_numpy() - is_drone)
    seats["user"] = np.where(seats.mu.notna(), seats.user_id, np.nan)
    seats["rated"] = False
    return seats.drop(columns="_ctx").reset_index(drop=True)


def session_day(start: pd.Series) -> pd.Series:
    return (pd.to_datetime(start, utc=True) - SESSION_SHIFT).dt.strftime("%Y-%m-%d")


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


def _wls(X: np.ndarray, y: np.ndarray, w: np.ndarray, ridge: float = 1e-3) -> np.ndarray:
    pen = ridge * np.eye(X.shape[1])
    pen[0, 0] = 0
    return np.linalg.solve(X.T @ (X * w[:, None]) + pen, X.T @ (w * y))


@dataclass
class StatModel:
    beta: np.ndarray
    phi: float          # quasi-Poisson dispersion, or the Gaussian variance
    gaussian: bool = False


@dataclass
class Model:
    stats: dict[str, dict[str, StatModel]] = field(default_factory=dict)
    prior: dict[str, tuple[float, float]] = field(default_factory=dict)  # role -> (mean, sd) of mu
    temper: dict[str, float] = field(default_factory=lambda: {"queen": 1.0, "drone": 1.0})
    label: str = "mu"   # the own-rating regressor the stat models were fitted on
    tau: dict[str, float] = field(default_factory=dict)  # role -> event form spread (`estimate_tau`)

    def grid(self, role: str) -> np.ndarray:
        pm, ps = self.prior[role]
        return np.linspace(pm - GRID_HALFWIDTH * ps, pm + GRID_HALFWIDTH * ps, GRID_N)


def train_weights(df: pd.DataFrame, sigma_col: str = "sigma") -> np.ndarray:
    """Seats whose rating is better known count more: 1 / (sigma^2 + 0.05^2)."""
    return 1.0 / (df[sigma_col].to_numpy() ** 2 + 0.05 ** 2)


def fit(seats: pd.DataFrame, max_sigma: float | None = None, label: str = "mu",
        stats: dict[str, list[str]] | None = None) -> Model:
    """Stat models per job. max_sigma: train only on seats whose rating is that sure (less
    attenuation from a noisy label). label="later_mu": regress on the player's later rating
    instead of the one going in (needs later_mu, later_sigma); the inversion still asks for a
    rating on the same scale."""
    stats = stats or STATS
    m = Model(label=label)
    sig = "sigma" if label == "mu" else "later_sigma"
    for job in JOBS:
        df = seats[(seats.job == job) & seats[label].notna()].dropna(subset=CONTEXT[job])
        if max_sigma is not None:
            df = df[df[sig] <= max_sigma]
        if len(df) < 50:
            continue
        X = _design(df.assign(mu=df[label]), job)
        off, w = np.log(df.length_s.to_numpy() / 60.0), train_weights(df, sig)
        w = w / w.mean()
        m.stats[job] = {}
        for s in stats[job]:
            y = df[s].to_numpy(float)
            if s in GAUSSIAN:
                beta = _wls(X, y, w)
                var = float((w * (y - X @ beta) ** 2).sum() / max(w.sum() - X.shape[1], 1))
                m.stats[job][s] = StatModel(beta, max(var, 1e-6), True)
                continue
            if (w * y).sum() <= 0:
                continue
            beta = _poisson_irls(X, y, off, w)
            lam = np.exp(np.clip(X @ beta + off, -30, 30))
            phi = float((w * (y - lam) ** 2 / lam).sum() / max(w.sum() - X.shape[1], 1))
            m.stats[job][s] = StatModel(beta, max(phi, 1e-3))
    # the prior is the population of rated seats in the role, unweighted: weighting by 1/sigma^2
    # would centre it on established (better) players and pull everyone up
    for role in ("queen", "drone"):
        mu = seats[(seats.role == role) & seats.mu.notna() & seats.get("rated", True)].mu.to_numpy()
        if len(mu) >= 20:
            m.prior[role] = (float(mu.mean()), float(mu.std()))
    return m


# -- 4. inversion and aggregation -------------------------------------------------------------

GRID_HALFWIDTH = 4.0  # prior sds on each side of the role's mean
GRID_N = 241


@dataclass
class Curves:
    """Per role: the seats' row labels (index into the seat table) and their tempered stat
    log-likelihood on the role's grid (no prior). `extra` has, per seat, exp_<stat> (expected value
    at the own rating), score and info (first derivative and negative second derivative of the
    tempered log-likelihood at the own rating)."""
    index: dict[str, np.ndarray] = field(default_factory=dict)
    ll: dict[str, np.ndarray] = field(default_factory=dict)
    extra: pd.DataFrame = field(default_factory=pd.DataFrame)


def curves(model: Model, seats: pd.DataFrame, temper: dict[str, float] | float | None = None) -> Curves:
    if temper is None:
        temper = model.temper
    elif not isinstance(temper, dict):
        temper = {"queen": temper, "drone": temper}
    out = Curves()
    extras = []
    for role in ("queen", "drone"):
        if role not in model.prior:
            continue
        grid = model.grid(role)
        idx, lls = [], []
        for job, sm in model.stats.items():
            if ROLE[job] != role:
                continue
            df = seats[seats.job == job].dropna(subset=[c for c in CONTEXT[job] if c != "mu"])
            if df.empty:
                continue
            t = temper[role]
            X = _design(df.assign(mu=0.0), job)  # own-mu column zeroed: added per grid point below
            off = np.log(df.length_s.to_numpy() / 60.0)
            own = df.mu.fillna(model.prior[role][0]).to_numpy() if "mu" in df else np.full(len(df), model.prior[role][0])
            ll = np.zeros((len(df), GRID_N))
            ex = pd.DataFrame(index=df.index)
            score, info = np.zeros(len(df)), np.zeros(len(df))
            for s, st in sm.items():
                y = df[s].to_numpy(float)
                b = st.beta[1]
                if st.gaussian:
                    base = X @ st.beta
                    mean = base[:, None] + b * grid[None, :]
                    ll += -t * (y[:, None] - mean) ** 2 / (2 * st.phi)
                    at = base + b * own
                    score += t * b * (y - at) / st.phi
                    info += t * b * b / st.phi
                else:
                    base = X @ st.beta + off  # log rate at own mu = 0
                    eta = base[:, None] + b * grid[None, :]
                    ll += t * (y[:, None] * eta - np.exp(np.clip(eta, -30, 30))) / st.phi
                    at = np.exp(np.clip(base + b * own, -30, 30))
                    score += t * b * (y - at) / st.phi
                    info += t * b * b * at / st.phi
                ex[f"exp_{s}"] = at
            ex["score"], ex["info"] = score, info
            idx.append(df.index.to_numpy())
            lls.append(ll)
            extras.append(ex)
        if idx:
            out.index[role] = np.concatenate(idx)
            out.ll[role] = np.vstack(lls)
    out.extra = pd.concat(extras).sort_index() if extras else pd.DataFrame()
    return out


def _summarize(model: Model, role: str, ll: np.ndarray, pm=None, ps=None, name: str = "perf") -> pd.DataFrame:
    """Posterior summaries of rows of summed log-likelihood: with the role's prior, or with a normal
    prior per row (pm, ps arrays)."""
    grid = model.grid(role)
    if pm is None:
        pm, ps = model.prior[role]
    pm, ps = np.broadcast_to(pm, (len(ll),))[:, None], np.broadcast_to(ps, (len(ll),))[:, None]
    lp = ll - 0.5 * ((grid[None, :] - pm) / ps) ** 2
    lp -= lp.max(axis=1, keepdims=True)
    p = np.exp(lp)
    p /= p.sum(axis=1, keepdims=True)
    cdf = np.cumsum(p, axis=1)
    mean = p @ grid
    return pd.DataFrame({
        name: mean,
        f"{name}_lo": grid[(cdf < 0.1).sum(axis=1)],
        f"{name}_hi": grid[np.minimum((cdf < 0.9).sum(axis=1), GRID_N - 1)],
        f"{name}_sd": np.sqrt(np.maximum(p @ grid ** 2 - mean ** 2, 0)),
    })


def _log_marginal(model: Model, role: str, ll: np.ndarray, pm: np.ndarray, ps: np.ndarray) -> np.ndarray:
    """log of the integral of exp(ll) under N(pm, ps^2), per row, on the role's grid."""
    grid = model.grid(role)
    dx = grid[1] - grid[0]
    lp = ll - 0.5 * ((grid[None, :] - pm[:, None]) / ps[:, None]) ** 2 - np.log(ps[:, None] * math.sqrt(2 * math.pi))
    mx = lp.max(axis=1, keepdims=True)
    return (mx + np.log(np.exp(lp - mx).sum(axis=1, keepdims=True) * dx))[:, 0]


def invert(model: Model, seats: pd.DataFrame, temper=None, cv: Curves | None = None) -> pd.DataFrame:
    """Performance rating per seat (rows needing context; own mu may be missing): perf, perf_lo,
    perf_hi (80%), perf_sd, exp_<stat>, score, info; indexed like `seats`."""
    cv = cv or curves(model, seats, temper)
    out = []
    for role, ll in cv.ll.items():
        s = _summarize(model, role, ll)
        s.index = cv.index[role]
        out.append(s)
    if not out:
        return pd.DataFrame()
    return pd.concat(out).sort_index().join(cv.extra)


def _grouped(seats: pd.DataFrame, cv: Curves, role: str, by: list[str]):
    df = seats.loc[cv.index[role]].assign(_row=np.arange(len(cv.index[role])))
    df = df[df.user.notna() & df.mu.notna()].dropna(subset=by).sort_values(["start_time", "game_id"])
    if df.empty:
        return None
    codes, keys = pd.factorize(pd.MultiIndex.from_frame(df[by]))
    summed = np.zeros((len(keys), GRID_N))
    np.add.at(summed, codes, cv.ll[role][df._row.to_numpy()])
    g = df.assign(_g=codes).groupby("_g")
    kf = keys.to_frame(index=False)
    kf.columns = by
    info = kf.assign(games=g.size().to_numpy(), mu=g.mu.mean().to_numpy(), mu_first=g.mu.first().to_numpy(),
                     sigma_first=g.sigma.first().to_numpy(), first=g.start_time.min().to_numpy(),
                     last=g.start_time.max().to_numpy(), last_game=g.game_id.last().to_numpy())
    return info, summed


def aggregate(model: Model, seats: pd.DataFrame, cv: Curves, by: list[str]) -> pd.DataFrame:
    """One performance per group of a player's seats (e.g. by=["user", "role", "event"]): the games'
    likelihoods multiplied, then a prior. Seats need a user with a rating. Returns the group keys,
    games, the group's mean mu, mu_first and sigma_first (going into its first game), and

      perf, perf_lo, perf_hi, perf_sd   with the role's population prior: what the stats say on
                                        their own, shrunk toward the average seat;
      form, form_lo, form_hi, form_sd   (when model.tau is set) with the prior N(mu_first,
                                        sigma_first^2 + tau^2): the player's level over the group,
                                        starting from their rating and moving as far as the stats
                                        support. Unbiased against the rating, so form - mu_first
                                        doesn't favour low-rated players the way perf - mu does."""
    out = []
    for role in cv.ll:
        gr = _grouped(seats, cv, role, by)
        if gr is None:
            continue
        info, summed = gr
        parts = [info, _summarize(model, role, summed)]
        if role in model.tau:
            ps = np.sqrt(info.sigma_first.to_numpy() ** 2 + model.tau[role] ** 2)
            parts.append(_summarize(model, role, summed, info.mu_first.to_numpy(), ps, "form"))
        out.append(pd.concat(parts, axis=1))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


TAUS = [0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0]


def estimate_tau(model: Model, seats: pd.DataFrame, cv: Curves, by: list[str]) -> tuple[dict[str, float], dict]:
    """Per role, the form spread tau (event level around the rating) that maximizes the summed
    marginal likelihood of the groups' stat lines under N(mu_first, sigma_first^2 + tau^2)."""
    best, table = {}, {}
    for role in cv.ll:
        gr = _grouped(seats, cv, role, by)
        if gr is None:
            continue
        info, summed = gr
        mu, sg = info.mu_first.to_numpy(), info.sigma_first.to_numpy()
        table[role] = {t: float(_log_marginal(model, role, summed, mu, np.sqrt(sg ** 2 + t ** 2)).sum()) for t in TAUS}
        best[role] = max(TAUS, key=table[role].get)
    return best, table
