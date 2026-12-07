"""Fit, check and export performance ratings ("played like X") from the game stats fetched so far.

Reads the rating stream (the committed corpus is enough: KQ_CORPUS=1), results/games.json and
results/ratings.json (for the seat-win scale), and data/game_stats/ (scripts/fetch_game_stats.py).
Splits the games with stats by time into fit (50%), tune (20%) and test (30%):

- each variant of the stat models (docs/performance_rating_plan.md, next steps 2-3) is fitted on
  the fit split, and its likelihood tempering (one per role) is chosen on the tune split by the
  log score of each player's later rating, given their performance over a night;
- the variant with the best tune score is refitted on fit + tune and checked on the test split;
- the site's numbers come from the chosen variant refitted on every game.

Writes
  results/performance_rating.md     the checks
  results/performance.json          for the site: per tournament and per player, each player's
                                    performance over the event vs their rating going in
  results/game_performance.parquet  per seat: game_id, position, job, user, mu, sigma, perf,
                                    perf_lo, perf_hi, perf_sd, exp_<stat> (git-ignored)

    KQ_CORPUS=1 python scripts/performance.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill import performance as perf  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPLITS = (0.5, 0.7)   # fit < 50% of games with stats <= tune < 70% <= test
LATER = 20            # "later rating": the player's rating this many role games on
TEMPERS = [0.01, 0.02, 0.03, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.7, 1.0]
TRAIL = 10            # games in the trailing performance of the predictive check
TIE = 0.005           # nats: a variant must beat the simplest by this much on tune to be chosen
SITE_MIN_GAMES = 3    # performances over fewer games aren't shown on the site


def later_rating(pre: pd.DataFrame) -> pd.DataFrame:
    """Per (game, user, role): the player's rating going into their game LATER role games on."""
    pre = pre.sort_values(["user_id", "role", "n"]).copy()
    g = pre.groupby(["user_id", "role"])
    pre["later_mu"], pre["later_sigma"] = g.mu.shift(-LATER), g.sigma.shift(-LATER)
    return pre[["game_id", "user_id", "role", "later_mu", "later_sigma"]].rename(columns={"user_id": "user"})


def fmt(x, d: int = 3) -> str:
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def scaled(cv: perf.Curves, t: dict[str, float]) -> perf.Curves:
    """Curves computed at temper 1, rescaled to tempers t (the log-likelihood is linear in it)."""
    ex = cv.extra.copy()
    if not ex.empty:
        f = np.ones(len(ex))
        for role, idx in cv.index.items():
            f[ex.index.get_indexer(idx)] = t[role]
        ex["score"] *= f
        ex["info"] *= f
    return perf.Curves(cv.index, {r: ll * t[r] for r, ll in cv.ll.items()}, ex)


def lognorm(x, m, v):
    return -0.5 * (np.log(2 * np.pi * v) + (x - m) ** 2 / v)


def later_check(model: perf.Model, seats: pd.DataFrame, cv: perf.Curves, by: list[str]) -> pd.DataFrame:
    """Per group (a player's night, tournament, or game): performance vs the later rating after the
    group's last game. gain = log score of the later rating under the performance minus under the
    prior alone (nats); z = standardized error, sd 1 when the intervals are right."""
    a = perf.aggregate(model, seats, cv, by)
    if a.empty:
        return a
    lat = seats.drop_duplicates(["game_id", "user", "role"]).set_index(["game_id", "user", "role"])[["later_mu", "later_sigma"]]
    k = list(zip(a.last_game, a.user, a.role))
    a["later_mu"], a["later_sigma"] = lat.later_mu.reindex(k).to_numpy(), lat.later_sigma.reindex(k).to_numpy()
    a = a[a.later_mu.notna()].copy()
    pm = a.role.map(lambda r: model.prior[r][0])
    ps = a.role.map(lambda r: model.prior[r][1])
    v = a.perf_sd ** 2 + a.later_sigma ** 2
    a["gain"] = lognorm(a.later_mu, a.perf, v) - lognorm(a.later_mu, pm, ps ** 2 + a.later_sigma ** 2)
    a["z"] = (a.later_mu - a.perf) / np.sqrt(v)
    a["covered"] = (a.perf_lo <= a.later_mu) & (a.later_mu <= a.perf_hi)
    return a


NIGHT = ["user", "role", "day"]


def tune_temper(model: perf.Model, tune: pd.DataFrame) -> tuple[dict[str, float], dict]:
    cv = perf.curves(model, tune, 1.0)
    table = {}
    for t in TEMPERS:
        a = later_check(model, tune, scaled(cv, {"queen": t, "drone": t}), NIGHT)
        table[t] = a.groupby("role").gain.mean().to_dict()
    best = {r: max(TEMPERS, key=lambda t: table[t].get(r, -9)) for r in ("queen", "drone")}
    return best, table


def trailing(seats: pd.DataFrame, res: pd.DataFrame, model: perf.Model) -> pd.DataFrame:
    """Per game and side: the mean over its queen / its drones of each player's trailing performance
    step: summed score / (summed info + prior precision) over their previous TRAIL scored games, a
    one-step estimate of how far their stats put them from their rating (in mu)."""
    s = seats.join(res[["score", "info"]]).dropna(subset=["user", "mu", "score"])
    s = s.sort_values(["start_time", "game_id"])
    g = s.groupby(["user", "role"])
    for c in ("score", "info"):
        s[f"t_{c}"] = g[c].transform(lambda x: x.shift(1).rolling(TRAIL, min_periods=3).sum())
    prec = s.role.map(lambda r: 1 / model.prior[r][1] ** 2)
    s["step"] = s.t_score / (s.t_info + prec)
    return s.groupby(["game_id", "side", "role"]).step.mean().unstack(["side", "role"])


def predictive_check(team: pd.DataFrame, games_json: list[dict], fit_ids: set, test_ids: set) -> list[str]:
    p = {g["id"]: g["p_blue"] for g in games_json}
    won = {g["id"]: g["blue_won"] for g in games_json}
    day = {g["id"]: g["start"][:10] for g in games_json}

    def frame(ids):
        rows = []
        for gid, r in team.iterrows():
            if gid in ids and gid in p:
                rows.append((gid, p[gid], won[gid], day[gid],
                             r.get(("blue", "queen"), np.nan) - r.get(("gold", "queen"), np.nan),
                             r.get(("blue", "drone"), np.nan) - r.get(("gold", "drone"), np.nan)))
        return pd.DataFrame(rows, columns=["game_id", "p", "won", "day", "dq", "dd"]).fillna({"dq": 0.0, "dd": 0.0})

    a, b = frame(fit_ids), frame(test_ids)
    if len(a) < 200 or len(b) < 200:
        return [f"Too few games with trailing performance ({len(a)} to fit, {len(b)} to test) for the check."]

    def feats(d):
        pc = d.p.clip(1e-4, 1 - 1e-4)
        return np.column_stack([np.log(pc / (1 - pc)), d.dq, d.dd])

    X, y = feats(a), a.won.to_numpy(float)
    w = np.array([1.0, 0.0, 0.0])
    for _ in range(50):
        z = 1 / (1 + np.exp(-(X @ w)))
        H = X.T @ (X * (z * (1 - z))[:, None]) + 1e-3 * np.eye(3)
        w += np.linalg.solve(H, X.T @ (y - z))

    def bits(pred, yy):
        pred = np.clip(pred, 1e-6, 1 - 1e-6)
        return -(yy * np.log2(pred) + (1 - yy) * np.log2(1 - pred))

    yb = b.won.to_numpy(float)
    base = bits(b.p.to_numpy(), yb)
    new = bits(1 / (1 + np.exp(-(feats(b) @ w))), yb)
    d, lo, hi = block_bootstrap_diff(new, base, b.day.to_numpy())
    return [f"Logistic fit on the tune split's {len(a):,} games: logit(p_WL) × {w[0]:.3f}, "
            f"queen trailing step × {w[1]:.3f}, drone trailing step × {w[2]:.3f}.",
            f"Test split, {len(b):,} games: Weng-Lin {base.mean():.4f} bits, with trailing performance "
            f"{new.mean():.4f}; difference {d:+.4f} (95% CI {lo:+.4f} to {hi:+.4f}, resampling days). "
            + ("A clear gain: worth trying event stats as extra observations in the rater."
               if hi < 0 else "No clear gain over Weng-Lin.")]


def seat_win_scale(ratings_doc: dict) -> tuple[float, dict]:
    """The leaderboards' seat-win scale (as in build_site.model_scale): seat_win = logistic(w * mu / c)."""
    w = {"queen": ratings_doc["params"].get("queen_weight", 1.0), "drone": 1.0}
    cs = sorted(w[p["role"]] * p["mu"] / math.log(p["seat_win"] / (1 - p["seat_win"]))
                for p in ratings_doc["players"] if abs(p["mu"]) > 0.2 and 0 < p["seat_win"] < 1)
    return cs[len(cs) // 2], w


def main() -> None:
    games, tstats = load_stream()
    gj = json.load(open(ROOT / "results/games.json"))
    pre = perf.pregame(games)
    raw = perf._stats(perf.STATS_DIR)
    if raw.empty:
        print("no game stats yet: run scripts/fetch_game_stats.py")
        return
    seats = perf.seat_table(pre, seats=raw)
    extra = perf.unrated_seats(pre, seats=raw)
    lat = later_rating(pre)
    seats = seats.merge(lat, on=["game_id", "user", "role"], how="left")
    seats["day"] = perf.session_day(seats.start_time)
    info = {g.id: g for g in games if g.id > 0}
    ev = {g["id"]: g for g in gj}
    seats["tournament_id"] = seats.game_id.map(tstats.tournament_of)
    seats["cabinet"] = seats.game_id.map(lambda i: info[i].cabinet if i in info else "")
    # the site's event: the HiveMind tournament, else the night at the cabinet
    seats["event"] = np.where(seats.tournament_id.notna(), "t" + seats.tournament_id.fillna(0).astype(int).astype(str),
                              "n" + seats.day + "@" + seats.cabinet)

    order = seats[["game_id", "start_time"]].drop_duplicates().sort_values(["start_time", "game_id"])
    cuts = [order.start_time.iloc[int(len(order) * s)] for s in SPLITS]
    split = np.select([seats.start_time < cuts[0], seats.start_time < cuts[1]], ["fit", "tune"], "test")
    seats["split"] = split
    fit_rows, tune, test = (seats[seats.split == s] for s in ("fit", "tune", "test"))
    extra_fit = extra[extra.start_time < cuts[0]]

    # -- variants: fitted on fit, tempered and scored on tune ---------------------------------
    no_wpa = {j: [s for s in v if s != "wpa"] for j, v in perf.STATS.items()}
    variants = {
        "base": lambda d: perf.fit(d),
        "no WPA": lambda d: perf.fit(d, stats=no_wpa),
        "sigma ≤ 0.3": lambda d: perf.fit(d, max_sigma=0.3),
        "later rating as label": lambda d: perf.fit(d, label="later_mu"),
    }
    if extra_fit.mu.notna().sum() >= 500:
        variants["+ unrated games"] = "extra"
    vres = {}
    for name, how in variants.items():
        if how == "extra":
            m = perf.fit(pd.concat([fit_rows, extra_fit.reindex(columns=fit_rows.columns)], ignore_index=True))
        else:
            m = how(fit_rows)
        if not {"queen", "drone"} <= set(m.prior):
            continue
        m.temper, table = tune_temper(m, tune)
        a = later_check(m, tune, perf.curves(m, tune), NIGHT)
        vres[name] = (m, table, a.groupby("role").gain.mean().to_dict())
    if not vres:
        print("too few seats to fit")
        return
    score = {n: np.mean(list(v[2].values())) for n, v in vres.items()}
    chosen = "base" if "base" in vres else next(iter(vres))
    best = max(score, key=score.get)
    if score[best] > score[chosen] + TIE:
        chosen = best
    tempers = vres[chosen][0].temper
    taus, tau_table = perf.estimate_tau(vres[chosen][0], tune, perf.curves(vres[chosen][0], tune), NIGHT)

    def fit_chosen(rows, extra_rows):
        if variants[chosen] == "extra":
            m = perf.fit(pd.concat([rows, extra_rows.reindex(columns=rows.columns)], ignore_index=True))
        else:
            m = variants[chosen](rows)
        m.temper, m.tau = dict(tempers), dict(taus)
        return m

    # -- report model: fit + tune, checked on test ---------------------------------------------
    model = fit_chosen(seats[seats.split != "test"], extra[extra.start_time < cuts[1]])
    cv = perf.curves(model, seats)
    res = perf.invert(model, seats, cv=cv)
    scored = seats.join(res)

    # -- site model: every game ----------------------------------------------------------------
    site_model = fit_chosen(seats, extra)
    site_cv = perf.curves(site_model, seats)
    site_res = perf.invert(site_model, seats, cv=site_cv)
    out_cols = ["game_id", "position", "job", "user", "mu", "sigma", "perf", "perf_lo", "perf_hi", "perf_sd"] + \
        sorted(c for c in site_res.columns if c.startswith("exp_"))
    seats.join(site_res)[out_cols].astype({"user": "Int64"}).to_parquet(ROOT / "results/game_performance.parquet", index=False)
    export_site(site_model, seats, site_cv, ev, gj)

    # -- report --------------------------------------------------------------------------------
    L = ["# Performance ratings (\"played like X\"): checks", "",
         "Generated by `scripts/performance.py`; design in `docs/performance_rating_plan.md`. "
         "Ratings are production Weng-Lin mu in the seat's role (queen or drone) scale.", "",
         "## Data", "",
         f"- Games with HiveMind stats and a rated lineup: {seats.game_id.nunique():,} "
         f"({seats.start_time.min():%Y-%m-%d} to {seats.start_time.max():%Y-%m-%d}).",
         f"- Splits by time: fit before {cuts[0]:%Y-%m-%d} ({fit_rows.game_id.nunique():,} games), "
         f"tune to {cuts[1]:%Y-%m-%d} ({tune.game_id.nunique():,}), test after ({test.game_id.nunique():,}).",
         f"- Unrated games with stats (extra training seats, 8-9 logins): {extra.game_id.nunique():,}, "
         f"{int(extra.mu.notna().sum()):,} seats with a rating at the time.", ""]
    L += ["| Job | Seats | With own rating | Fit seats |", "|---|---|---|---|"]
    for job in perf.JOBS:
        j = seats[seats.job == job]
        L.append(f"| {job} | {len(j):,} | {j.mu.notna().sum():,} | {((fit_rows.job == job) & fit_rows.mu.notna()).sum():,} |")
    L += ["", "Priors (rated seats in the role): " + ", ".join(
        f"{r} mean {fmt(model.prior[r][0])}, sd {fmt(model.prior[r][1])}" for r in model.prior) + ".", ""]

    L += ["## Variants", "",
          "Each is fitted on the fit split; its tempering is chosen on the tune split. The score is the "
          "mean gain in log score (nats) of each player's rating 20 role games later, given their "
          "performance over a night, over the prior alone. Higher is better; the simplest variant within "
          f"{TIE} nats of the best is chosen.", "",
          "| Variant | Temper queen / drone | Gain queen | Gain drone | Chosen |", "|---|---|---|---|---|"]
    for n, (m, _, g) in vres.items():
        L.append(f"| {n} | {m.temper['queen']} / {m.temper['drone']} | {fmt(g.get('queen'))} | "
                 f"{fmt(g.get('drone'))} | {'**yes**' if n == chosen else ''} |")
    L += ["", "Tempering of the chosen variant (night gain on the tune split):", "",
          "| temper | " + " | ".join(str(t) for t in TEMPERS) + " |", "|---" * (len(TEMPERS) + 1) + "|"]
    table = vres[chosen][1]
    for r in ("queen", "drone"):
        L.append(f"| {r} | " + " | ".join(fmt(table[t].get(r)) for t in TEMPERS) + " |")

    L += ["", "Form spread tau (how far a player's level over a night strays from their rating), by the "
          "marginal likelihood of the tune split's nights; it sets the prior of the site's *played like*, "
          "N(rating going in, sigma² + tau²):", "",
          "| tau | " + " | ".join(str(t) for t in perf.TAUS) + " |", "|---" * (len(perf.TAUS) + 1) + "|"]
    for r in ("queen", "drone"):
        if r in tau_table:
            best_ll = max(tau_table[r].values())
            L.append(f"| {r} (Δ log-lik) | " + " | ".join(fmt(tau_table[r][t] - best_ll, 1) for t in perf.TAUS) + " |")
    L += ["", f"Chosen: " + ", ".join(f"{r} {taus[r]}" for r in taus) + ".", ""]
    L += ["", "## Stat models (chosen variant, fit + tune)", "",
          "Quasi-Poisson per job and stat, game length as exposure; `own +0.1` is the multiplier on the "
          "stat's rate for +0.1 own rating, `opp queen +0.1` likewise for the opposing queen. WPA "
          "(win probability added, percentage points) is Gaussian, so its columns are additive. "
          "phi is the dispersion (1 = Poisson; for WPA, the variance).", "",
          "| Job | Stat | Mean / game | own +0.1 | opp queen +0.1 | phi |", "|---|---|---|---|---|---|"]
    fitted = seats[seats.split != "test"]
    for job, sm in model.stats.items():
        j = fitted[fitted.job == job]
        iq = perf.CONTEXT[job].index("opp_queen") + 1
        for s, st in sm.items():
            if st.gaussian:
                L.append(f"| {job} | {s} | {j[s].mean():.2f} | {0.1 * st.beta[1]:+.3f} | {0.1 * st.beta[iq]:+.3f} | {st.phi:.1f} |")
            else:
                L.append(f"| {job} | {s} | {j[s].mean():.2f} | {math.exp(0.1 * st.beta[1]):.3f} | "
                         f"{math.exp(0.1 * st.beta[iq]):.3f} | {st.phi:.2f} |")

    L += ["", "## Test split", "",
          "Performance vs the player's rating 20 role games later. `z sd` is the spread of "
          "(later rating − performance) / sqrt(performance sd² + later sigma²): 1 when the intervals are "
          "right, above 1 when they are too narrow. Coverage is of the 80% interval, which ignores the "
          "later rating's own uncertainty, so it runs below 80% even when z sd is 1.", "",
          "| Grouping | Role | Groups | Mean games | Gain (nats) | z sd | Coverage | corr(perf, later) | corr(mu, later) |",
          "|---|---|---|---|---|---|---|---|---|"]
    t = scored[scored.split == "test"]
    tcv = perf.curves(model, t)
    for label, by in (("game", ["user", "role", "game_id"]), ("night", NIGHT), ("event", ["user", "role", "event"])):
        a = later_check(model, t, tcv, by)
        for r in ("queen", "drone"):
            x = a[a.role == r]
            if len(x) < 20:
                continue
            L.append(f"| {label} | {r} | {len(x):,} | {x.games.mean():.1f} | {fmt(x.gain.mean())} | {fmt(x.z.std(), 2)} | "
                     f"{fmt(x.covered.mean(), 2)} | {fmt(x.perf.corr(x.later_mu), 2)} | {fmt(x.mu.corr(x.later_mu), 2)} |")
    L += ["", "Per game and job:", "",
          "| Job | Seats | corr(perf, mu) | corr(perf, later mu) | Mean perf − mu | Mean 80% width |", "|---|---|---|---|---|---|"]
    for job in perf.JOBS:
        j = t[(t.job == job) & t.mu.notna()]
        if len(j) < 20:
            continue
        lm = j.later_mu.notna()
        L.append(f"| {job} | {len(j):,} | {fmt(j.perf.corr(j.mu), 2)} | {fmt(j[lm].perf.corr(j[lm].later_mu), 2)} | "
                 f"{fmt((j.perf - j.mu).mean())} | {fmt((j.perf_hi - j.perf_lo).mean())} |")
    agg = perf.aggregate(model, t, tcv, ["user", "role"])
    agg = agg[agg.games >= 10]
    L += ["", "Players with 10+ test seats, performance over all of them vs mean rating going in:", ""]
    for r in ("queen", "drone"):
        a = agg[agg.role == r]
        if len(a) >= 5:
            L.append(f"- {r}: {len(a)} players, corr {a.perf.corr(a.mu):.2f}, slope of perf on mu {np.polyfit(a.mu, a.perf, 1)[0]:.2f}")

    L += ["", "## Does recent performance predict the next games?", "",
          "Each player's trailing step (stat score over their previous 10 scored games, divided by the "
          "information plus the prior's precision: a one-step estimate of rating minus truth) averaged "
          "over the team's queen and drones, blue minus gold, added to the Weng-Lin logit.", ""]
    pm = vres[chosen][0]
    team = trailing(seats, perf.invert(pm, seats), pm)
    L += ["- " + x for x in predictive_check(team, gj, set(tune.game_id), set(test.game_id))]

    L += ["", "## Example: the latest game", ""]
    last = scored[scored.game_id == scored.game_id.max()].sort_values("position")
    L += ["| Pos | Job | Player | Rating | Played like (80%) | WPA |", "|---|---|---|---|---|---|"]
    for _, r in last.iterrows():
        L.append(f"| {r.position} | {r.job} | {'' if pd.isna(r.user) else int(r.user)} | {fmt(r.mu, 2)} | "
                 f"{fmt(r.perf, 2)} ({fmt(r.perf_lo, 2)} to {fmt(r.perf_hi, 2)}) | {r.wpa:+.1f} |")
    (ROOT / "results/performance_rating.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


def export_site(model: perf.Model, seats: pd.DataFrame, cv: perf.Curves, ev: dict, gj: list[dict]) -> None:
    """results/performance.json: each player's performance over each event (tournament, or a night
    at a cabinet) with SITE_MIN_GAMES+ scored games, vs their rating going in, also on the
    leaderboards' seat-win scale."""
    rd = json.load(open(ROOT / "results/ratings.json"))
    c, w = seat_win_scale(rd)

    def sw(role, mu):
        return round(1 / (1 + math.exp(-w[role] * mu / c)), 4)

    a = perf.aggregate(model, seats, cv, ["user", "role", "event"])
    a = a[a.games >= SITE_MIN_GAMES]
    tour_name = {}
    for g in gj:
        if g.get("event"):
            tour_name.setdefault(g["id"], g["event"])
    first_game = seats.groupby("event").game_id.min()
    rows_by_player, rows_by_tour = {}, {}
    for r in a.itertuples(index=False):
        gid = int(first_game[r.event])
        g = ev.get(gid, {})
        row = {"id": int(r.user), "role": r.role, "games": int(r.games),
               "form": round(r.form, 3), "lo": round(r.form_lo, 3), "hi": round(r.form_hi, 3),
               "mu": round(r.mu_first, 3), "stats_only": round(r.perf, 3),
               "sw": sw(r.role, r.form), "sw_lo": sw(r.role, r.form_lo), "sw_hi": sw(r.role, r.form_hi),
               "sw_in": sw(r.role, r.mu_first)}
        if r.event.startswith("t"):
            rows_by_tour.setdefault(r.event[1:], []).append(row)
            what = {"tournament_id": int(r.event[1:]), "event": g.get("event", "")}
        else:
            what = {"cabinet": g.get("cabinet", ""), "event": ""}
        rows_by_player.setdefault(str(int(r.user)), []).append(
            {**{k: v for k, v in row.items() if k != "id"}, **what, "date": g.get("start", "")[:10]})
    for v in rows_by_tour.values():
        v.sort(key=lambda x: -(x["form"] - x["mu"]))
    for v in rows_by_player.values():
        v.sort(key=lambda x: x["date"], reverse=True)
    doc = {"model": {"temper": model.temper, "prior": model.prior, "label": model.label, "tau": model.tau,
                     "games": int(seats.game_id.nunique()), "first": f"{seats.start_time.min():%Y-%m-%d}",
                     "last": f"{seats.start_time.max():%Y-%m-%d}", "min_games": SITE_MIN_GAMES},
           "tournaments": rows_by_tour, "players": rows_by_player}
    (ROOT / "results/performance.json").write_text(json.dumps(doc, separators=(",", ":")))


if __name__ == "__main__":
    main()
