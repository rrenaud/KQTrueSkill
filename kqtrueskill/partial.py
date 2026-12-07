"""Games with some seats not logged in: guess who sat there, and rate with the guess.

The production stream (stream.py) has only games where every seat is known: all 10 logged in, or
a tournament lineup inferred from rosters. Most HiveMind games have some seats empty. This module
adds them as an experiment (scripts/partial_logins.py), in three parts:

load_partial_games  every HiveMind game outside the stream with at least `min_logins` logged-in seats
                    (fast mode: pre-2026 games with 8-9 logins from the slim snapshot, and every
                    2026 game from the API supplement), as PartialGame.
SeatGuesser         for an empty seat at cabinet c and time t, a distribution over who sat there:
                    the people seen at c in the same session (logged in to games within a few
                    hours, weighted by a kernel on the time gap), plus the cabinet's regulars (an
                    exponential moving average of earlier days' presence at c) and the scene's
                    regulars (the same over every cabinet of c's scene), times how often the
                    person plays the seat's role, plus a mass for "someone else" (a guest, or a
                    player never seen at c). People known to be in another seat of the game, or
                    seen at another cabinet within the hour, are left out.
MixtureWengLin      Weng-Lin (raters.WengLin's math) where a seat is a mixture: its mean and
                    variance are the candidates' mixture moments, and after the game each
                    candidate's rating moves by its probability times the usual update. "Someone
                    else" is a per-cabinet anonymous rating (one per role), learned the same way.
                    On a stream of fully known games it reproduces WengLin exactly.

Presence comes from every known lineup: HiveMind logins on any game read_hivemind has, and the
stream's lineups (inferred tournament games included).
"""

from __future__ import annotations

import bisect
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data import BLUE_DRONES, BLUE_QUEEN, GOLD_DRONES, GOLD_QUEEN, Game, fresh_logins, read_hivemind, seats
from .raters import _OnlineSide, sigmoid
from .sets import fill_from_sets, fill_p, infer_sets
from .tournament import DEFAULT_SHEETS_DIR

POSITIONS = {"blue": (BLUE_QUEEN,) + BLUE_DRONES, "gold": (GOLD_QUEEN,) + GOLD_DRONES}
QUEENS = (BLUE_QUEEN, GOLD_QUEEN)


def role_of(pos: int) -> str:
    return "queen" if pos in QUEENS else "drone"


@dataclass(frozen=True)
class PartialGame:
    id: int
    start: pd.Timestamp
    map: str
    cabinet: str
    blue_won: bool
    seats: tuple  # ((position, user id or None), ...) for positions 1-10
    tournament: bool = False
    source: str = "partial"
    set_id: int = -1  # inferred set (sets.py), -1 when not inferred
    # empty seats the set's logins fill: ((position, user, P for the update, P for the prediction), ...);
    # the prediction's P looks only at the set's earlier games
    fills: tuple = ()

    @property
    def n_logins(self) -> int:
        return sum(u is not None for _, u in self.seats)

    @property
    def session(self) -> str:
        return f"{self.cabinet}:{self.start.tz_convert('America/Los_Angeles').date()}"


def _logins() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(game, logins): every game read_hivemind has and its fresh logins, one user per seat."""
    g = read_hivemind("game.csv")
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"])
    ug = fresh_logins(ug.dropna(subset=["user_id"]), g).drop_duplicates(["game_id", "position_id"], keep="last")
    ug = ug[ug.position_id.between(1, 10)].astype({"user_id": int, "position_id": int})
    g = g.assign(t=pd.to_datetime(g.start_time, utc=True, format="mixed"))
    return g, ug


def load_partial_games(stream: list[Game], min_logins: int = 5, sets: bool = True,
                       max_gap_min: float = 2.0) -> list[PartialGame]:
    """HiveMind games outside `stream` with a winner and at least min_logins seats known: logged in, or
    (with `sets`) expected from the set's logins (each filled seat counting its probability). A user
    logged in to two seats keeps the first. Sorted by start."""
    g, ug = _logins()
    g = g.drop_duplicates("id")
    ug = ug[~ug.duplicated(["game_id", "user_id"], keep="first")]  # one seat per user and game
    seat_of = {gid: dict(zip(d.position_id, d.user_id)) for gid, d in ug.groupby("game_id")}
    set_of, fills = {}, {}
    if sets:
        gs = g.assign(start_time=g.t, end_time=pd.to_datetime(g.end_time, utc=True, format="mixed"))
        set_of = infer_sets(gs, seat_of, max_gap_min=max_gap_min)
        fills = fill_from_sets(set_of, seat_of, gs.sort_values(["t", "id"]).id.tolist())
    have = {x.id for x in stream}
    known = {gid: len(seat_of.get(gid, {})) + sum(fill_p(k, d) for _, k, d, _ in fills.get(gid, {}).values())
             for gid in set(seat_of) | set(fills)}
    keep = [gid for gid, n in known.items() if n >= min_logins and gid not in have]
    g = g[g.id.isin(keep) & g.winning_team.isin(["blue", "gold"])].sort_values(["t", "id"])
    out = []
    for r in g.itertuples(index=False):
        s = seat_of.get(r.id, {})
        f = tuple((p, u, fill_p(k, d), fill_p("earlier", db) if db else 0.0)
                  for p, (u, k, d, db) in sorted(fills.get(r.id, {}).items()))
        out.append(PartialGame(
            id=int(r.id), start=r.t, map=r.map_name, cabinet=str(r.cabinet_name), blue_won=r.winning_team == "blue",
            seats=tuple((p, s.get(p)) for p in range(1, 11)), tournament=pd.notna(r.tournament_match_id),
            set_id=set_of.get(r.id, -1), fills=f))
    return out


def cabinet_scenes() -> dict[str, str]:
    """Cabinet name -> scene name, from the HiveMind API game pages cached in the sheets repo."""
    out = {}
    for f in sorted((DEFAULT_SHEETS_DIR / "cache/hivemind/games_page").glob("*.json")):
        d = json.loads(f.read_text())
        for x in (d.get("results") or []) if isinstance(d, dict) else []:
            cab, sc = x.get("cabinet") or {}, x.get("scene") or {}
            if cab.get("name") and sc.get("name"):
                out[str(cab["name"])] = str(sc["name"])
    return out


@dataclass
class Presence:
    """Every known seat occupant, indexed for SeatGuesser: per cabinet, its games' times and lineups;
    per user, the times and cabinets they were seen at; per (user, role), seat-count timelines."""
    cab_t: dict = field(default_factory=dict)       # cabinet -> sorted np.array of epoch seconds
    cab_users: dict = field(default_factory=dict)   # cabinet -> list of frozenset(user) per game
    user_t: dict = field(default_factory=dict)      # user -> sorted np.array of epoch seconds
    user_cab: dict = field(default_factory=dict)    # user -> list of cabinet per time
    user_queen_t: dict = field(default_factory=dict)  # user -> sorted np.array of times seen as queen
    cab_days: dict = field(default_factory=dict)    # cabinet -> (sorted np.array of play days, [Counter(user: games)])
    scene_of: dict = field(default_factory=dict)    # cabinet -> scene
    scene_cabs: dict = field(default_factory=dict)  # scene -> list of cabinets

    @classmethod
    def build(cls, stream: list[Game], scene_of: dict[str, str] | None = None) -> "Presence":
        g, ug = _logins()
        rows = {}  # game id -> (t, cabinet, {user: role})
        t_of = dict(zip(g.id, g.t.astype("int64") // 10**9))
        cab_of = dict(zip(g.id, g.cabinet_name.astype(str)))
        for gid, d in ug.groupby("game_id"):
            if gid in t_of:
                rows[gid] = (t_of[gid], cab_of[gid], {u: role_of(p) for p, u in zip(d.position_id, d.user_id)})
        for x in stream:
            if x.source != "legacy":
                rows[x.id] = (int(x.start.timestamp()), str(x.cabinet),
                              {u: r for team in (x.blue, x.gold) for u, r in team.members()})
        p = cls(scene_of=scene_of or {})
        cab, usr, qn = defaultdict(list), defaultdict(list), defaultdict(list)
        for t, c, who in sorted(rows.values(), key=lambda r: r[0]):
            cab[c].append((t, frozenset(who)))
            for u, r in who.items():
                usr[u].append((t, c))
                if r == "queen":
                    qn[u].append(t)
        for c, v in cab.items():
            p.cab_t[c] = np.array([t for t, _ in v], np.int64)
            p.cab_users[c] = [w for _, w in v]
            days: dict[int, Counter] = defaultdict(Counter)
            for t, w in v:
                days[play_day(t)].update(w)
            p.cab_days[c] = (np.array(sorted(days), np.int64), [days[d] for d in sorted(days)])
        for u, v in usr.items():
            p.user_t[u] = np.array([t for t, _ in v], np.int64)
            p.user_cab[u] = [c for _, c in v]
        p.user_queen_t = {u: np.array(v, np.int64) for u, v in qn.items()}
        for c in p.cab_t:
            p.scene_cabs.setdefault(p.scene_of.get(c, c), []).append(c)
        return p


DAY = 86400.0


def play_day(t: float) -> int:
    """Day number of epoch second t, with days turning over at 10:00 UTC (2-3 am Pacific), so a
    night's play anywhere in the US is one day."""
    return int((t - 10 * 3600) // DAY)


class SeatGuesser:
    """P(who sat in an empty seat), from presence at the cabinet. See the module docstring.

    score(u) = w_sess * sum over the cabinet's games within session_hours of t (both directions, or
               only earlier ones if not two_sided) of exp(-|dt| / session_tau_min), u seen in them
             + w_cab * sum over earlier play days' games at the cabinet of 0.5 ** (age_days / halflife_days)
             + w_scene * the same over every cabinet of the scene
    then times P(role | u)^role_gamma (a smoothed share of u's earlier seats in that role), and
    normalized together with w_other, the mass on someone else."""

    def __init__(self, presence: Presence, w_sess: float = 1.0, session_tau_min: float = 60.0,
                 session_hours: float = 4.0, two_sided: bool = True, w_cab: float = 0.05,
                 halflife_days: float = 60.0, w_scene: float = 0.0, role_gamma: float = 1.0,
                 w_other: float = 0.5, elsewhere_min: float = 60.0, top_k: int = 12):
        self.p = presence
        self.w_sess, self.tau, self.win, self.two_sided = w_sess, session_tau_min * 60, session_hours * 3600, two_sided
        self.w_cab, self.hl_days, self.w_scene = w_cab, halflife_days, w_scene
        self._ema_cache: dict = {}
        self.role_gamma, self.w_other, self.elsewhere, self.top_k = role_gamma, w_other, elsewhere_min * 60, top_k

    def _ema(self, cab: str, day: int) -> dict:
        """sum over the cabinet's play days before `day` (up to 6 half-lives back) of
        games played there * 0.5 ** (age in days / halflife_days), per user; cached."""
        key = (cab, day)
        if key not in self._ema_cache:
            out: Counter = Counter()
            days, counts = self.p.cab_days.get(cab, ((), ()))
            hi = bisect.bisect_left(days, day)
            lo = bisect.bisect_left(days, day - 6 * self.hl_days)
            for k in range(lo, hi):
                x = 0.5 ** ((day - days[k]) / self.hl_days)
                for u, n in counts[k].items():
                    out[u] += n * x
            self._ema_cache[key] = out
        return self._ema_cache[key]

    def scores(self, cab: str, t: float, known: set[int], hide: int | None = None) -> Counter:
        """Presence scores at `cab` around t, people in `known` left out. `hide`: a user left out of the
        session term (hidden_seat_eval's night-hidden test)."""
        sc: Counter = Counter()
        ts, us = self.p.cab_t.get(cab), self.p.cab_users.get(cab)
        if ts is not None and self.w_sess:
            lo = bisect.bisect_left(ts, t - self.win)
            hi = bisect.bisect_right(ts, t + self.win if self.two_sided else t - 1)
            for k in range(lo, hi):
                dt = abs(float(ts[k]) - t)
                if dt < 1:  # this game itself
                    continue
                x = self.w_sess * math.exp(-dt / self.tau)
                for u in us[k]:
                    sc[u] += x
            if hide is not None:
                sc.pop(hide, None)
        day = play_day(t)
        if self.w_cab:
            for u, x in self._ema(cab, day).items():
                sc[u] += self.w_cab * x
        if self.w_scene:
            for c in self.p.scene_cabs.get(self.p.scene_of.get(cab, cab), [cab]):
                for u, x in self._ema(c, day).items():
                    sc[u] += self.w_scene * x
        for u in known:
            sc.pop(u, None)
        return sc

    def _elsewhere(self, u: int, cab: str, t: float) -> bool:
        """u was seen at another cabinet within elsewhere_min of t."""
        ts = self.p.user_t[u]
        lo = bisect.bisect_left(ts, t - self.elsewhere)
        hi = bisect.bisect_right(ts, t + self.elsewhere)
        cabs = self.p.user_cab[u]
        return any(cabs[k] != cab for k in range(lo, hi))

    def role_share(self, u: int, role: str, t: float) -> float:
        """Smoothed share of u's seats before t in `role` (prior 1 queen : 4 drone seats)."""
        n = bisect.bisect_left(self.p.user_t[u], t)
        qt = self.p.user_queen_t.get(u)
        q = bisect.bisect_left(qt, t) if qt is not None else 0
        share_q = (q + 0.2) / (n + 1.0)
        return share_q if role == "queen" else 1 - share_q

    def guess(self, cab: str, t: float, known: set[int], roles: list[str],
              hide: int | None = None) -> list[tuple[list[tuple[int, float]], float]]:
        """Per empty seat (its role in `roles`): ([(user, p), ...], p_other), the top_k candidates by
        presence score times role fit, people seen at another cabinet meanwhile left out. Seats are
        guessed independently (one person may be a candidate for two empty seats)."""
        sc = self.scores(cab, t, known, hide)
        ranked = sorted(sc.items(), key=lambda x: -x[1])
        out, away = [], {}
        for role in roles:
            cand = []
            # role fit is at most 1, so once a raw score falls below the k-th best fitted score, stop
            for u, s in ranked:
                if len(cand) >= self.top_k and s <= cand[-1][1]:
                    break
                if u not in away:
                    away[u] = self._elsewhere(u, cab, t)
                if away[u]:
                    continue
                cand.append((u, s * self.role_share(u, role, t) ** self.role_gamma))
                cand.sort(key=lambda x: -x[1])
                cand = cand[:self.top_k]
            z = sum(s for _, s in cand) + self.w_other
            out.append(([(u, s / z) for u, s in cand], self.w_other / z))
        return out


def hidden_seat_eval(games: list[PartialGame], guesser: SeatGuesser, max_games: int | None = None,
                     seed: int = 0, night: bool = False) -> dict:
    """Hide each logged-in seat of `games` in turn and score the guess: mean log2 P(true user) (a miss
    scores log2 of 1e-4), the share where the true user is the top candidate, and in the list.
    Optimistic for real empty seats: a login carries over to the cabinet's next games, so a hidden
    player is usually logged in nearby. night=True also hides them from the session term, as if they
    never logged in that night, which leaves only the regulars terms to find them."""
    rng = np.random.default_rng(seed)
    idx = np.arange(len(games))
    if max_games and len(games) > max_games:
        idx = np.sort(rng.choice(len(games), max_games, replace=False))
    ll, top1, inlist, n = 0.0, 0, 0, 0
    for i in idx:
        g = games[i]
        t = g.start.timestamp()
        known = {u for _, u in g.seats if u is not None}
        for pos, u in g.seats:
            if u is None:
                continue
            (cand, _), = guesser.guess(g.cabinet, t, known - {u}, [role_of(pos)], hide=u if night else None)
            p = dict(cand).get(u, 0.0)
            ll += math.log2(max(p, 1e-4))
            top1 += bool(cand) and cand[0][0] == u
            inlist += p > 0
            n += 1
    return {"seats": n, "bits": -ll / max(n, 1), "top1": top1 / max(n, 1), "in_list": inlist / max(n, 1)}
# --- rating with mixture seats ------------------------------------------------------------------------

@dataclass(frozen=True)
class MixGame:
    """A game as MixtureWengLin sees it. blue/gold: per seat (role, ((key, p), ...)) with key a
    rating key (user, role) or ("anon", cabinet, role)."""
    id: int
    start: pd.Timestamp
    map: str
    blue_won: bool
    source: str
    session: str
    blue: tuple
    gold: tuple
    roles: tuple = ()
    n_guessed: int = 0  # empty seats in the game
    blue_upd: tuple | None = None  # seats for the update, when they differ from the prediction's
    gold_upd: tuple | None = None


def from_game(g: Game, legacy_queen_p: float = 0.8) -> MixGame:
    def team(t):
        return tuple((r, (((u, r), 1.0),)) for u, r in seats(g, t, legacy_queen_p))
    return MixGame(g.id, g.start, g.map, g.blue_won, g.source, g.session, team(g.blue), team(g.gold), g.roles)


def from_partial(g: PartialGame, guesser: SeatGuesser | None, upd_guesser: SeatGuesser | None = None,
                 anon_scope: str = "cabinet", fills: bool = True, set_anon: bool = False) -> MixGame:
    """Known seats as themselves; an empty seat as a mixture: the set's login for it (`fills`, with its fill
    probability q), else (1 - q) the guesser's candidates and its "someone else" share, which goes to an
    anonymous rating (per cabinet or global, per role). Without a guesser, "someone else" takes all of 1 - q.
    set_anon: "someone else" in a seat is one rating for the whole set (sets.py), starting from the cabinet's
    anonymous rating: the same unknown player all set. `upd_guesser` (if given) guesses again for the update,
    and the update uses fills from the set's later games too; the prediction may not look ahead (who stays
    on after a game depends on who won it)."""
    t = g.start.timestamp()
    known = {u for _, u in g.seats if u is not None}
    empty = [p for p, u in g.seats if u is None]
    anon = g.cabinet if anon_scope == "cabinet" else "*"
    s = dict(g.seats)
    fill = {p: (u, q_upd, q_pred) for p, u, q_upd, q_pred in g.fills} if fills else {}

    def teams(gs, upd):
        sure = known | {u for u, qu, qp in fill.values() if (qu if upd else qp) >= 0.5}
        guesses = dict(zip(empty, gs.guess(g.cabinet, t, sure, [role_of(p) for p in empty]))) if gs else {}

        def seat(pos, u):
            r = role_of(pos)
            if u is not None:
                return r, (((u, r), 1.0),)
            cand, other = guesses.get(pos, ([], 1.0))
            fu, qu, qp = fill.get(pos, (None, 0.0, 0.0))
            q = qu if upd else qp
            a_key = ("set", g.set_id, pos, anon, r) if set_anon and g.set_id >= 0 else ("anon", anon, r)
            comps = [((c, r), (1 - q) * p) for c, p in cand if c != fu] + [(a_key, (1 - q) * other)]
            if q > 0:
                comps.insert(0, ((fu, r), q))
            z = sum(p for _, p in comps)
            return r, tuple((k, p / z) for k, p in comps)
        return tuple(tuple(seat(p, s[p]) for p in POSITIONS[side]) for side in ("blue", "gold"))

    blue, gold = teams(guesser, False)
    bu, gu = teams(upd_guesser or guesser, True)
    return MixGame(g.id, g.start, g.map, g.blue_won, "partial", g.session, blue, gold,
                   n_guessed=len(empty), blue_upd=bu, gold_upd=gu)


class MixtureWengLin:
    """WengLin (raters.py) over MixGame seats. A seat's mean is sum p_j mu_j and its variance the mixture's,
    sum p_j (var_j + mu_j^2) - mean^2. After the game, candidate j's mean moves by alpha * p_j times the
    update it would get alone in the seat (alpha = 1 for the anonymous rating), its variance shrinks
    likewise. anon_mu0 / anon_sigma0: the anonymous ratings' prior. Settings as WengLin; mu decay
    and first-speed-warrior credit are left out (production doesn't use them)."""

    BETA, KAPPA = 1.0, 1e-4

    def __init__(self, sigma0=0.5, sigma0_queen=0.5, tau=0.0, tau_day=0.0, queen_weight=2.0, k_side=0.01,
                 b_wtime=0.0, alpha=1.0, anon_mu0=0.0, anon_sigma0=0.5, **_ignored):
        self.sigma0 = {"drone": sigma0, "queen": sigma0_queen, "legacy": sigma0}
        self.tau2, self.tau_day2, self.w_q, self.b_wtime = tau * tau, tau_day * tau_day, queen_weight, b_wtime
        self.alpha, self.anon_mu0, self.anon_var0 = alpha, anon_mu0, anon_sigma0 ** 2
        self.mu, self.var, self.last = {}, {}, {}
        self.side = _OnlineSide(k_side)

    def _w(self, role):
        return self.w_q if role == "queen" else 1.0

    def _prior(self, k, day):
        if k not in self.mu:
            if k[0] == "set":  # a set's unknown player starts as the cabinet's anonymous rating
                return self._prior(("anon", k[3], k[4]), day)
            if k[0] == "anon":
                return self.anon_mu0, self.anon_var0
            return self.mu.get((k[0], "legacy"), 0.0), self.sigma0[k[1]] ** 2
        return self.mu[k], self.var[k] + self.tau_day2 * max(0.0, day - self.last[k])

    def _team(self, seats_, day):
        out, mean, var = [], 0.0, 0.0
        for role, comps in seats_:
            w = self._w(role)
            pri = [self._prior(k, day) for k, _ in comps]
            if len(comps) == 1:  # a known player: exactly WengLin's sums
                m, v = pri[0][0], pri[0][1] + self.tau2
            else:
                m = sum(p * mu for (_, p), (mu, _) in zip(comps, pri))
                v = sum(p * (vv + self.tau2 + mu * mu) for (_, p), (mu, vv) in zip(comps, pri)) - m * m
            mean += w * m
            var += w * w * max(v, 0.0)
            out.append((w, comps, pri))
        return out, mean, var

    def predict(self, g: MixGame) -> float:
        day = g.start.timestamp() / 86400.0
        _, mb, vb = self._team(g.blue, day)
        _, mg, vg = self._team(g.gold, day)
        x = (mb - mg) / math.sqrt(vb + vg + 2 * self.BETA ** 2) + self.side.bias[g.map]
        if g.roles and self.b_wtime:
            x -= self.b_wtime * (g.roles[2] - g.roles[5])
        return sigmoid(x)

    def update(self, g: MixGame) -> None:
        side_resid = float(g.blue_won) - self.predict(g)
        day = g.start.timestamp() / 86400.0
        tb = self._team(g.blue if g.blue_upd is None else g.blue_upd, day)
        tg = self._team(g.gold if g.gold_upd is None else g.gold_upd, day)
        c = math.sqrt(tb[2] + tg[2] + 2 * self.BETA ** 2)
        p_blue = sigmoid((tb[1] - tg[1]) / c)
        for (members, _, team_var), score, p in ((tb, float(g.blue_won), p_blue), (tg, float(not g.blue_won), 1 - p_blue)):
            omega = team_var / c * (score - p)
            delta = math.sqrt(team_var) / c * team_var / c ** 2 * p * (1 - p)
            for w, comps, pri in members:
                for (k, pj), (mu, v) in zip(comps, pri):
                    a = pj if (pj == 1.0 or k[0] in ("anon", "set")) else self.alpha * pj
                    if a <= 0:
                        continue
                    if k[0] == "set" and k not in self.mu:  # the cabinet's anonymous rating learns from a set's first game
                        ak = ("anon", k[3], k[4])
                        amu, av = self._prior(ak, day)
                        av = av + self.tau2
                        ashare = w * w * av / team_var
                        self.mu[ak] = amu + a * ashare / w * omega
                        self.var[ak] = av * max(1 - a * ashare * delta, self.KAPPA)
                        self.last[ak] = day
                    v = v + self.tau2
                    share = w * w * v / team_var
                    self.mu[k] = mu + a * share / w * omega
                    self.var[k] = v * max(1 - a * share * delta, self.KAPPA)
                    self.last[k] = day
        self.side.bias[g.map] += self.side.lr * side_resid


def run_mix(rater: MixtureWengLin, games: list[MixGame], learn=None) -> np.ndarray:
    """P(blue) for every game before its update; `learn` (bools) skips the update where False."""
    out = np.empty(len(games))
    for i, g in enumerate(games):
        out[i] = rater.predict(g)
        if learn is None or learn[i]:
            rater.update(g)
    return out
