"""Fit and check performance ratings ("played like X") on the game stats fetched so far.

Reads the rating stream (the committed corpus is enough: KQ_CORPUS=1) and data/game_stats/
(scripts/fetch_game_stats.py), fits the per-job stat models on the earliest FIT_SHARE of the
games with stats, picks the likelihood tempering on them, and scores every seat. Writes
  results/performance_rating.md     the checks (coverage, coefficients, validation)
  results/game_performance.parquet  per seat: game_id, position, job, user, mu, sigma, perf,
                                    perf_lo, perf_hi, perf_sd, and the expected value of each
                                    stat at the seat's own rating (exp_<stat>)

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
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIT_SHARE = 0.6
LATER = 20          # "later rating": the player's rating this many role games on
TEMPERS = [0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0]


def later_rating(pre: pd.DataFrame) -> pd.DataFrame:
    """Per (game, user, role): the player's mu LATER games on in that role (NaN if not yet)."""
    pre = pre.sort_values(["user_id", "role", "n"]).copy()
    pre["later_mu"] = pre.groupby(["user_id", "role"]).mu.shift(-LATER)
    return pre[["game_id", "user_id", "role", "later_mu"]]


def coverage(res: pd.DataFrame) -> float:
    ok = res.later_mu.notna()
    r = res[ok]
    return float(((r.perf_lo <= r.later_mu) & (r.later_mu <= r.perf_hi)).mean()) if ok.any() else float("nan")


def fmt(x: float, d: int = 3) -> str:
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def trailing_check(scored: pd.DataFrame, games_json: list[dict], test_ids: set[int]) -> list[str]:
    """Does a team's trailing performance (each player's mean perf over their previous 10 scored
    games, minus their rating then) predict the next games beyond the Weng-Lin probability?"""
    s = scored.dropna(subset=["user", "mu"]).sort_values(["start_time", "game_id"])
    s["resid"] = s.perf - s.mu
    s["trail"] = s.groupby(["user", "job_role"]).resid.transform(lambda x: x.shift(1).rolling(10, min_periods=3).mean())
    team = s.groupby(["game_id", "side", "job_role"]).trail.mean().unstack(["side", "job_role"])
    p = {g["id"]: g["p_blue"] for g in games_json}
    won = {g["id"]: g["blue_won"] for g in games_json}
    rows = []
    for gid, r in team.iterrows():
        if gid not in p or gid not in test_ids:
            continue
        dq = r.get(("blue", "queen"), np.nan) - r.get(("gold", "queen"), np.nan)
        dd = r.get(("blue", "drone"), np.nan) - r.get(("gold", "drone"), np.nan)
        rows.append((gid, p[gid], won[gid], dq, dd))
    df = pd.DataFrame(rows, columns=["game_id", "p", "won", "dq", "dd"]).fillna({"dq": 0.0, "dd": 0.0})
    if len(df) < 200:
        return [f"Too few test games with trailing performance ({len(df)}) for the check."]
    df = df.sort_values("game_id")
    half = len(df) // 2
    a, b = df.iloc[:half], df.iloc[half:]

    def feats(d):
        pc = d.p.clip(1e-4, 1 - 1e-4)
        return np.column_stack([np.log(pc / (1 - pc)), d.dq, d.dd])

    # logistic fit by Newton on the first half: logit = c0*logit(p) + c1*dq + c2*dd
    X, y = feats(a), a.won.to_numpy(float)
    w = np.array([1.0, 0.0, 0.0])
    for _ in range(50):
        z = 1 / (1 + np.exp(-(X @ w)))
        H = X.T @ (X * (z * (1 - z))[:, None]) + 1e-3 * np.eye(3)
        w += np.linalg.solve(H, X.T @ (y - z))

    def bits(pred, yy):
        pred = np.clip(pred, 1e-6, 1 - 1e-6)
        return -np.mean(yy * np.log2(pred) + (1 - yy) * np.log2(1 - pred))

    yb = b.won.to_numpy(float)
    base = bits(b.p.to_numpy(), yb)
    new = bits(1 / (1 + np.exp(-(feats(b) @ w))), yb)
    return [f"Test games with trailing performance: {len(df)} (fit on the first {half}, scored on the rest).",
            f"Coefficients: logit(p_WL) {w[0]:.3f}, queen trailing residual {w[1]:.3f}, drone trailing residual {w[2]:.3f}.",
            f"Log loss on the second half: Weng-Lin {base:.4f} bits, with trailing performance {new:.4f} "
            f"(difference {new - base:+.4f}; no confidence interval yet)."]


def main() -> None:
    games, _ = load_stream()
    pre = perf.pregame(games)
    seats = perf.seat_table(pre)
    if seats.empty:
        print("no game stats yet: run scripts/fetch_game_stats.py")
        return
    seats["job_role"] = np.where(seats.position <= 2, "queen", "drone")
    lat = later_rating(pre).rename(columns={"user_id": "user", "role": "job_role"})
    seats = seats.merge(lat, on=["game_id", "user", "job_role"], how="left")

    order = seats[["game_id", "start_time"]].drop_duplicates().sort_values("start_time")
    cut = order.game_id.iloc[int(len(order) * FIT_SHARE)] if len(order) > 10 else order.game_id.iloc[-1]
    cut_time = order.set_index("game_id").start_time[cut]
    fit_rows = seats[seats.start_time < cut_time]
    test_rows = seats[seats.start_time >= cut_time]
    model = perf.fit(fit_rows)

    # tempering: the 80% interval should hold the player's later rating 80% of the time (fit split)
    known = fit_rows[fit_rows.mu.notna()]
    cov = {}
    for t in TEMPERS:
        r = perf.invert(model, known, t).join(known[["later_mu"]])
        cov[t] = coverage(r)
    model.temper = min(TEMPERS, key=lambda t: abs(cov[t] - 0.8) if not math.isnan(cov[t]) else 9)

    res = perf.invert(model, seats)
    scored = seats.join(res[[c for c in res.columns if c not in ("game_id", "position", "job")]])
    out_cols = ["game_id", "position", "job", "user", "mu", "sigma", "perf", "perf_lo", "perf_hi", "perf_sd"] + \
        sorted(c for c in scored.columns if c.startswith("exp_"))
    scored[out_cols].astype({"user": "Int64"}).to_parquet(ROOT / "results/game_performance.parquet", index=False)

    # -- report ------------------------------------------------------------------------------
    L = ["# Performance ratings (\"played like X\"): first checks", "",
         "Generated by `scripts/performance.py`; design in `docs/performance_rating_plan.md`. "
         "Ratings are production Weng-Lin mu in the seat's role (queen or drone) scale.", "",
         "## Data", "",
         f"- Games with HiveMind stats and a rated lineup: {seats.game_id.nunique():,} "
         f"({seats.start_time.min():%Y-%m-%d} to {seats.start_time.max():%Y-%m-%d}).",
         f"- Fit split: games before {cut_time:%Y-%m-%d} ({fit_rows.game_id.nunique():,} games); "
         f"test: {test_rows.game_id.nunique():,} games.", ""]
    L += ["| Job | Seats | With own rating | Fit seats | Prior mean | Prior sd |", "|---|---|---|---|---|---|"]
    for job in perf.JOBS:
        j = seats[seats.job == job]
        pm, ps = model.prior.get(job, (float("nan"), float("nan")))
        L.append(f"| {job} | {len(j):,} | {j.mu.notna().sum():,} | {(fit_rows.job == job).sum():,} | {fmt(pm)} | {fmt(ps)} |")
    L += ["", "## Stat models", "",
          "Quasi-Poisson, per job and stat, game length as exposure. `own` is the multiplier on the stat's "
          "rate for +0.1 own rating (the drone scale's sd is about 0.2, the queen's about 0.6); `opp queen` "
          "likewise for the opposing queen. phi is the dispersion (1 = Poisson).", "",
          "| Job | Stat | Mean / game | own +0.1 | opp queen +0.1 | phi |", "|---|---|---|---|---|---|"]
    for job, sm in model.stats.items():
        j = fit_rows[fit_rows.job == job]
        for s, st in sm.items():
            iq = perf.CONTEXT[job].index("opp_queen") + 1
            L.append(f"| {job} | {s} | {j[s].mean():.2f} | {math.exp(0.1 * st.beta[1]):.3f} | "
                     f"{math.exp(0.1 * st.beta[iq]):.3f} | {st.phi:.2f} |")
    L += ["", "## Tempering", "",
          f"Stats overlap (kills and military kills, uptime and kills), so their log-likelihoods are summed "
          f"with weight `temper`. Chosen on the fit split so the 80% interval holds the player's rating "
          f"{LATER} games later in that role 80% of the time: **temper = {model.temper}**.", "",
          "| temper | " + " | ".join(str(t) for t in TEMPERS) + " |", "|---" * (len(TEMPERS) + 1) + "|",
          "| coverage | " + " | ".join(fmt(cov[t], 2) for t in TEMPERS) + " |", ""]

    t = scored[(scored.start_time >= cut_time) & scored.mu.notna()]
    L += ["## Test split checks", "",
          "| Job | Seats | Coverage of later rating | corr(perf, mu) | corr(perf, later mu) | Mean perf - mu | Mean interval width |",
          "|---|---|---|---|---|---|---|"]
    for job in perf.JOBS:
        j = t[t.job == job]
        if len(j) < 20:
            continue
        lm = j.later_mu.notna()
        L.append(f"| {job} | {len(j):,} | {fmt(coverage(j), 2)} | {fmt(j.perf.corr(j.mu), 2)} | "
                 f"{fmt(j[lm].perf.corr(j[lm].later_mu), 2)} | {fmt((j.perf - j.mu).mean())} | "
                 f"{fmt((j.perf_hi - j.perf_lo).mean())} |")
    # players: average performance vs rating
    agg = t.groupby(["user", "job_role"]).agg(n=("perf", "size"), perf=("perf", "mean"), mu=("mu", "mean"))
    agg = agg[agg.n >= 10]
    L += ["", "Players with 10+ test seats, mean performance vs mean rating going in:", ""]
    for role in ("queen", "drone"):
        a = agg.xs(role, level="job_role") if role in agg.index.get_level_values(1) else pd.DataFrame()
        if len(a) >= 5:
            slope = np.polyfit(a.mu, a.perf, 1)[0]
            L.append(f"- {role}: {len(a)} players, corr {a.perf.corr(a.mu):.2f}, slope of perf on mu {slope:.2f}")
    L += ["", "## Does recent performance predict the next games?", ""]
    gj = json.load(open(ROOT / "results/games.json"))
    L += ["- " + x for x in trailing_check(scored, gj, set(t.game_id))]
    L += ["", "## Example: the latest game", ""]
    last = scored[scored.game_id == scored.game_id.max()].sort_values("position")
    L += ["| Pos | Job | Player | Rating | Played like (80%) |", "|---|---|---|---|---|"]
    for _, r in last.iterrows():
        L.append(f"| {r.position} | {r.job} | {'' if pd.isna(r.user) else int(r.user)} | {fmt(r.mu, 2)} | "
                 f"{fmt(r.perf, 2)} ({fmt(r.perf_lo, 2)} to {fmt(r.perf_hi, 2)}) |")
    (ROOT / "results/performance_rating.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
