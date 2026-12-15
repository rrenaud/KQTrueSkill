"""Rating systems that predict P(blue wins) before a game and update after it.

Every rater implements predict(game) -> float and update(game) -> None, and is
constructed from keyword hyperparameters so the harness can grid-search them.
All raters key skill by (user_id, role) so queen and drone are rated separately.
"""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from .data import Game, seats


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def _key(m: tuple[int, str], split_roles: bool) -> tuple[int, str]:
    """Rating key for a (user, role) seat; one shared rating per user when not splitting."""
    return m if split_roles else (m[0], "any")


class SideRate:
    """Baseline: running blue win rate, optionally per map shrunk toward the global rate."""

    def __init__(self, prior: float = 10.0, per_map: bool = False, map_prior: float = 50.0):
        self.prior, self.per_map, self.map_prior = prior, per_map, map_prior
        self.wins = self.n = 0
        self.map_wins: dict[str, int] = defaultdict(int)
        self.map_n: dict[str, int] = defaultdict(int)

    def predict(self, g: Game) -> float:
        p = (self.wins + 0.5 * self.prior) / (self.n + self.prior)
        if self.per_map:
            p = (self.map_wins[g.map] + self.map_prior * p) / (self.map_n[g.map] + self.map_prior)
        return p

    def update(self, g: Game) -> None:
        if g.source == "legacy":  # sides are made up in pre-HiveMind games
            return
        self.wins += g.blue_won
        self.n += 1
        self.map_wins[g.map] += g.blue_won
        self.map_n[g.map] += 1


class _OnlineSide:
    """Per-map blue-side logit, learned by SGD on the same residual as the skill model."""

    def __init__(self, lr: float):
        self.lr = lr
        self.bias: dict[str, float] = defaultdict(float)

    def __call__(self, g: Game) -> float:
        return self.bias[g.map]

    def step(self, g: Game, resid: float) -> None:
        self.bias[g.map] += self.lr * resid


class Elo:
    """Elo as online logistic regression on summed role ratings (natural-log units).

    logit P(blue) = sum(blue ratings) - sum(gold ratings) + side[map]
    Each player's role rating moves by k_role * (outcome - p).
    """

    def __init__(self, k_drone: float = 0.05, k_queen: float = 0.1, k_side: float = 0.01,
                 split_roles: bool = True):
        self.k = {"drone": k_drone, "queen": k_queen}
        self.split_roles = split_roles
        self.r: dict[tuple[int, str], float] = defaultdict(float)
        self.side = _OnlineSide(k_side)

    def _strength(self, team) -> float:
        return sum(self.r[_key(m, self.split_roles)] for m in team.members())

    def predict(self, g: Game) -> float:
        return sigmoid(self._strength(g.blue) - self._strength(g.gold) + self.side(g))

    def update(self, g: Game) -> None:
        resid = g.blue_won - self.predict(g)
        for sign, team in ((1, g.blue), (-1, g.gold)):
            for m in team.members():
                self.r[_key(m, self.split_roles)] += sign * self.k[m[1]] * resid
        self.side.step(g, resid)


class WengLin:
    """Weng-Lin Bradley-Terry (OpenSkill's BT-full) for two teams, with a queen weight.

    Team mean = queen_weight * mu_queen + sum(mu_drones); variances scale by weight^2.
    Uncertainty grows by tau^2 per game played and tau_day^2 per day of inactivity.
    The scale is fixed by beta = 1, so sigma0 and tau are in units of beta.

    Pre-HiveMind games (source "legacy") have only an inferred queen. A side whose queen
    probability is below legacy_queen_p is rated with one role, "legacy", weight 1 for all
    five; a player's first queen or drone rating starts from their legacy rating (mu carried
    over, variance reset to that role's sigma0^2). legacy_queen_p > 1 never trusts the guess.

    sw_credit: after a game, the team's first speed warrior (Game.first_sw, from event logs)
    takes a (1 + sw_credit) larger share of the team's mean update; predictions are unchanged.
    mu_halflife_days: mu decays toward 0 by half over that many days without a game.

    Team roles (Game.roles, from event-log profiles): the prediction's logit gains
    b_dwork * Δ(designated drone's work) - b_dtime * Δ(its time not as a warrior)
    - b_wtime * Δ(warriors' time not as a warrior), blue minus gold. A productive drone helps;
    a drone or warriors who spend more time off warrior than that needs hurt. Updates are unchanged.

    partial_weight: a game with empty seats (source "partial", data.load_partial_games) updates everyone
    that many times as much (omega, delta and the side bias), since its unknown seats make the result say
    less about the logged-in players (results/partial_buckets_mono.md). Predictions are unchanged.

    local_weight, regional_weight, major_weight: a tournament game (Game.tier, kqtrueskill/tiers.py) updates
    that many times as much, the same way, on top of partial_weight (scripts/tier_weights.py).
    """

    BETA = 1.0
    KAPPA = 1e-4

    def __init__(self, sigma0: float = 1.0, sigma0_queen: float | None = None, tau: float = 0.01,
                 tau_day: float = 0.0, queen_weight: float = 1.0, k_side: float = 0.01,
                 split_roles: bool = True, legacy_queen_p: float = 0.0, sw_credit: float = 0.0,
                 mu_halflife_days: float = math.inf, b_dwork: float = 0.0, b_dtime: float = 0.0,
                 b_wtime: float = 0.0, partial_weight: float = 1.0, local_weight: float = 1.0,
                 regional_weight: float = 1.0, major_weight: float = 1.0):
        self.split_roles = split_roles
        self.b_dwork, self.b_dtime, self.b_wtime = b_dwork, b_dtime, b_wtime
        self.partial_weight = partial_weight
        self.tier_weight = {"local": local_weight, "regional": regional_weight, "major": major_weight}
        self.legacy_queen_p = legacy_queen_p
        self.sw_credit, self.mu_halflife = sw_credit, mu_halflife_days
        self.sigma0 = {"drone": sigma0, "queen": sigma0 if sigma0_queen is None else sigma0_queen, "legacy": sigma0}
        self.tau2, self.tau_day2, self.w_q = tau * tau, tau_day * tau_day, queen_weight
        self.mu: dict[tuple[int, str], float] = {}
        self.var: dict[tuple[int, str], float] = {}
        self.last_seen: dict[tuple[int, str], float] = {}
        self.side = _OnlineSide(k_side)

    def _weight(self, role: str) -> float:
        return self.w_q if role == "queen" else 1.0

    def _prior(self, m: tuple[int, str], day: float) -> tuple[float, float]:
        """(mu, var) for m going into a game on `day`, including inactivity growth."""
        k = _key(m, self.split_roles)
        if k not in self.mu:
            return self.mu.get((m[0], "legacy"), 0.0), self.sigma0[m[1]] ** 2
        gap = max(0.0, day - self.last_seen[k])
        var = self.var[k] + self.tau_day2 * gap
        return self.mu[k] * 0.5 ** (gap / self.mu_halflife), var

    def _team(self, g: Game, team, day: float):
        ms = seats(g, team, self.legacy_queen_p)
        priors = [self._prior(m, day) for m in ms]
        mean = sum(self._weight(m[1]) * mu for m, (mu, _) in zip(ms, priors))
        var = sum(self._weight(m[1]) ** 2 * (v + self.tau2) for m, (_, v) in zip(ms, priors))
        return ms, priors, mean, var

    def _credit(self, g: Game, ms, priors, team_var: float) -> list[float]:
        """Per-member multipliers on the mean update: the team's first speed warrior gets
        1 + sw_credit, then all are rescaled so the team's total update is unchanged."""
        f = [1.0 + self.sw_credit if role == "drone" and u in g.first_sw else 1.0 for u, role in ms]
        if self.sw_credit == 0 or all(x == 1.0 for x in f):
            return f
        shares = [self._weight(m[1]) ** 2 * (v + self.tau2) / team_var for m, (_, v) in zip(ms, priors)]
        z = sum(shares) / sum(x * s for x, s in zip(f, shares))
        return [x * z for x in f]

    @staticmethod
    def _day(g: Game) -> float:
        return g.start.timestamp() / 86400.0

    def predict(self, g: Game) -> float:
        day = self._day(g)
        _, _, mb, vb = self._team(g, g.blue, day)
        _, _, mg, vg = self._team(g, g.gold, day)
        c = math.sqrt(vb + vg + 2 * self.BETA ** 2)
        x = (mb - mg) / c + self.side(g)
        r = g.roles
        if r and (self.b_dwork or self.b_dtime or self.b_wtime):
            x = x + (self.b_dwork * (r[0] - r[3]) - self.b_dtime * (r[1] - r[4]) - self.b_wtime * (r[2] - r[5]))
        return sigmoid(x)

    def update(self, g: Game) -> None:
        side_resid = float(g.blue_won) - self.predict(g)
        day = self._day(g)
        tb, tg = self._team(g, g.blue, day), self._team(g, g.gold, day)
        c = math.sqrt(tb[3] + tg[3] + 2 * self.BETA ** 2)
        p_blue = sigmoid((tb[2] - tg[2]) / c)  # skill-only, as in Weng-Lin
        pw = self.partial_weight if g.source == "partial" else 1.0
        if g.tier:
            pw = pw * self.tier_weight[g.tier]
        for (ms, priors, _, team_var), score, p in ((tb, float(g.blue_won), p_blue),
                                                     (tg, float(not g.blue_won), 1 - p_blue)):
            omega = team_var / c * (score - p)
            delta = math.sqrt(team_var) / c * team_var / c ** 2 * p * (1 - p)
            if pw != 1.0:
                omega, delta = omega * pw, delta * pw
            credit = self._credit(g, ms, priors, team_var)
            for m, (mu, v), f in zip(ms, priors, credit):
                w = self._weight(m[1])
                v = v + self.tau2
                share = w * w * v / team_var
                k = _key(m, self.split_roles)
                self.mu[k] = mu + f * share / w * omega if w else mu
                self.var[k] = v * max(1 - share * delta, self.KAPPA)
                self.last_seen[k] = day
        self.side.step(g, side_resid * pw if pw != 1.0 else side_resid)


class _Growable:
    """A 1-d numpy array that grows by appending; `view()` is the filled part."""

    def __init__(self, dtype, initial=()):
        self.a, self.n = np.empty(max(1024, len(initial)), dtype), 0
        self.extend(initial)

    def extend(self, xs) -> None:
        k = len(xs)
        if self.n + k > len(self.a):
            self.a = np.concatenate([self.a, np.empty(max(len(self.a), k), self.a.dtype)])
        self.a[self.n:self.n + k] = xs
        self.n += k

    def view(self) -> np.ndarray:
        return self.a[:self.n]


class RollingLogistic:
    """L2 logistic regression on +/-1 (user, role) indicators, refit every `refit_every` games.

    Queen columns use value `queen_scale` (a weaker effective prior on queen skill).
    Training rows are weighted exp(-age_days / halflife_days). Per-map side columns
    plus an intercept carry side advantage.
    """

    def __init__(self, C: float = 1.0, queen_scale: float = 1.0, halflife_days: float = math.inf,
                 refit_every: int = 10):
        self.C, self.q, self.halflife, self.refit_every = C, queen_scale, halflife_days, refit_every
        self.cols: dict = {}
        # training rows as CSR pieces, kept as growing arrays so a refit doesn't rebuild them
        self.idx, self.val, self.indptr = _Growable(int), _Growable(float), _Growable(int, [0])
        self.y, self.days = _Growable(int), _Growable(float)
        self.wins = 0
        self.coef: np.ndarray | None = None
        self.intercept = 0.0

    def _col(self, key, create: bool) -> int | None:
        if key not in self.cols:
            if not create:
                return None
            self.cols[key] = len(self.cols)
        return self.cols[key]

    def _features(self, g: Game, create: bool) -> list[tuple[int, float]]:
        feats = []
        for sign, team in ((1.0, g.blue), (-1.0, g.gold)):
            for m in team.members():
                j = self._col(m, create)
                if j is not None:
                    feats.append((j, sign * (self.q if m[1] == "queen" else 1.0)))
        j = self._col(("map", g.map), create)
        if j is not None:
            feats.append((j, 1.0))
        return feats

    def predict(self, g: Game) -> float:
        if self.coef is None:
            return 0.5
        z = self.intercept + sum(self.coef[j] * v for j, v in self._features(g, False) if j < len(self.coef))
        return sigmoid(z)

    def update(self, g: Game) -> None:
        feats = self._features(g, True)
        self.idx.extend([j for j, _ in feats])
        self.val.extend([v for _, v in feats])
        self.indptr.extend([self.idx.n])
        self.y.extend([int(g.blue_won)])
        self.wins += int(g.blue_won)
        self.days.extend([g.start.timestamp() / 86400.0])
        n = self.y.n
        if n % self.refit_every == 0 and 0 < self.wins < n:  # both outcomes seen
            self._fit()

    def _fit(self) -> None:
        # imported here so data prep and the Weng-Lin / Elo fits need only numpy and pandas
        from scipy import sparse
        from sklearn.linear_model import LogisticRegression

        n, d = self.y.n, len(self.cols)
        X = sparse.csr_matrix((self.val.view(), self.idx.view(), self.indptr.view()), shape=(n, d))
        days = self.days.view()
        age = days[-1] - days
        w = np.exp(-age / self.halflife) if math.isfinite(self.halflife) else np.ones(n)
        model = LogisticRegression(C=self.C, max_iter=2000)
        model.fit(X, self.y.view(), sample_weight=w * n / w.sum())
        self.coef, self.intercept = model.coef_[0], float(model.intercept_[0])


RATERS = {
    "SideRate": SideRate,
    "Elo": Elo,
    "WengLin": WengLin,
    "RollingLogistic": RollingLogistic,
}
