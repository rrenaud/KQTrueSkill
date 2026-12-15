"""Throws and heroes per queen: games lost from a nearly-won position, and won from a nearly-lost one.

A side *reaches T* when its in-game win probability first gets to T or above (any point before the
final event, which is the result itself). If it then loses, its queen is charged a **throw** and the
other queen is credited a **hero**. Each such comeback is one throw and one hero.

Raw counts mostly measure how often a queen gets ahead (or behind), so each queen's count is set
against what was expected at the moment of reaching T:

- **raw**: E = P(comeback | reached T at probability p) from a league-wide calibration of the
  in-game model (logistic on logit p), so a miscalibrated model doesn't bias everyone.
- **skill-adjusted**: the same model plus the pregame production Weng-Lin probability
  (results/games.json `p_blue`, predicted before the game). Strong teams blow fewer leads because
  they are stronger; this asks whether a queen throws more or less than her team's ratings predict.

Per queen: opportunities n, observed O, expected E, excess (O - E) / n, and a shrunk excess
(empirical Bayes: the between-queen variance tau^2 of the true excess is estimated by method of
moments, and each queen's excess is scaled by tau^2 / (tau^2 + sampling variance)). tau^2 near zero
means the counts are mostly luck. Split-half reliability (random halves of each queen's games)
checks the same thing without a model.

The probability source is HiveMind's running win probability (data/game_stats/timeline, kind
"winprob", y = (p_blue - 0.5) * 1000). `--probs` takes KQuity's `export_predictions.py` output
instead ({game_id: [{t, p}]} with p = P(gold wins); `--probs-blue` if p is P(blue wins)), e.g.
out-of-fold predictions from a time-split or k-fold retrain.

    python scripts/clutch.py                       # thresholds 0.8 .. 0.97, report at --main
    python scripts/clutch.py --probs oof.json --tag kquity_oof

Writes results/clutch{_tag}.md and results/clutch_queens{_tag}.csv.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS = [0.80, 0.85, 0.90, 0.93, 0.95, 0.97]
MIN_POINTS = 4          # games whose timeline has fewer winprob points predate HiveMind's model
EPS = 1e-4


def logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p))


def load_probs(path: Path | None, blue: bool) -> pd.DataFrame:
    """Rows (game_id, t, p_blue), the final result point removed."""
    if path is None:
        t = pd.read_parquet(ROOT / "data/game_stats/timeline", columns=["game_id", "t", "kind", "y"])
        w = t[t.kind == "winprob"].sort_values(["game_id", "t"], kind="stable")
        w = w.assign(p_blue=w.y / 1000 + 0.5)[["game_id", "t", "p_blue"]]
        w = w[w.groupby("game_id").game_id.transform("size") >= MIN_POINTS]
        w = w[w.groupby("game_id").cumcount(ascending=False) > 0]      # drop the result point
    else:
        d = json.loads(path.read_text())
        rows = [(int(g), float(r["t"]), float(r["p"])) for g, pts in d.items() for r in pts]
        w = pd.DataFrame(rows, columns=["game_id", "t", "p"]).sort_values(["game_id", "t"], kind="stable")
        w["p_blue"] = w.p if blue else 1 - w.p
        w = w[["game_id", "t", "p_blue"]]
    return w.reset_index(drop=True)


def load_games() -> pd.DataFrame:
    rows = []
    for g in json.load(open(ROOT / "results/games.json")):
        rows.append({
            "game_id": g["id"], "start": g["start"], "source": g["source"], "event": g["event"],
            "blue_won": g["blue_won"], "pre_blue": g["p_blue"], "win_condition": g["win_condition"],
            "q_blue": g["blue"][0]["id"], "q_gold": g["gold"][0]["id"],
            "n_blue": g["blue"][0]["name"], "n_gold": g["gold"][0]["name"],
        })
    return pd.DataFrame(rows).set_index("game_id")


def opportunities(w: pd.DataFrame, games: pd.DataFrame, T: float) -> pd.DataFrame:
    """One row per (game, side that reached T): p at the first point at or above T, and the outcome."""
    out = []
    for side in ("blue", "gold"):
        p = w.p_blue if side == "blue" else 1 - w.p_blue
        hit = w[p >= T].assign(p_hit=p[p >= T]).groupby("game_id").agg(p_hit=("p_hit", "first"), t_hit=("t", "first"))
        hit["side"] = side
        out.append(hit)
    o = pd.concat(out).join(games, how="inner")
    blue = o.side == "blue"
    o["won"] = np.where(blue, o.blue_won, ~o.blue_won).astype(int)
    o["pre"] = np.where(blue, o.pre_blue, 1 - o.pre_blue)
    o["queen"] = np.where(blue, o.q_blue, o.q_gold)          # leading queen: may throw
    o["opp_queen"] = np.where(blue, o.q_gold, o.q_blue)      # trailing queen: may hero
    return o.reset_index()


def fit_logistic(X: np.ndarray, y: np.ndarray, iters: int = 50) -> np.ndarray:
    """Plain Newton logistic regression with intercept (tiny ridge for stability)."""
    X = np.column_stack([np.ones(len(X)), X])
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        z = X @ b
        p = 1 / (1 + np.exp(-z))
        g = X.T @ (y - p) - 1e-6 * b
        H = (X * (p * (1 - p))[:, None]).T @ X + 1e-6 * np.eye(len(b))
        step = np.linalg.solve(H, g)
        b += step
        if np.abs(step).max() < 1e-9:
            break
    return b


def predict(b: np.ndarray, X: np.ndarray) -> np.ndarray:
    return 1 / (1 + np.exp(-(b[0] + X @ b[1:])))


def expected(o: pd.DataFrame) -> pd.DataFrame:
    """Add e_raw, e_adj: probability that the leading side loses (= throw = hero)."""
    y = o.won.to_numpy()
    X1 = logit(o.p_hit.to_numpy())[:, None]
    X2 = np.column_stack([X1[:, 0], logit(o.pre.to_numpy())])
    b1, b2 = fit_logistic(X1, y), fit_logistic(X2, y)
    o = o.copy()
    o["e_raw"] = 1 - predict(b1, X1)
    o["e_adj"] = 1 - predict(b2, X2)
    o.attrs["coef_raw"], o.attrs["coef_adj"] = b1, b2
    return o


def per_queen(o: pd.DataFrame, kind: str, e: str) -> pd.DataFrame:
    """kind 'throw': rows grouped by leading queen; 'hero': by trailing queen. Outcome = comeback."""
    key = "queen" if kind == "throw" else "opp_queen"
    d = o.assign(obs=1 - o.won, var=o[e] * (1 - o[e]))
    q = d.groupby(key).agg(n=("obs", "size"), O=("obs", "sum"), E=(e, "sum"), V=("var", "sum"))
    q.index.name = "user_id"
    q["excess"] = (q.O - q.E) / q.n
    q["samp_var"] = q.V / q.n ** 2
    return q


def tau2(q: pd.DataFrame, min_n: int = 5) -> float:
    """Method-of-moments between-queen variance of the true excess rate (weighted by n)."""
    r = q[q.n >= min_n]
    if len(r) < 3:
        return float("nan")
    w = r.n / r.n.sum()
    return float(max(0.0, (w * (r.excess ** 2 - r.samp_var)).sum()))


def shrink(q: pd.DataFrame, t2: float) -> pd.DataFrame:
    q = q.copy()
    q["reliability"] = t2 / (t2 + q.samp_var) if t2 > 0 else 0.0
    q["shrunk"] = q.excess * q.reliability
    return q


def split_half(o: pd.DataFrame, kind: str, e: str, min_half: int = 10, reps: int = 50, seed: int = 0) -> float:
    """Mean over random splits of corr(excess in half A, excess in half B), Spearman-Brown stepped up."""
    key = "queen" if kind == "throw" else "opp_queen"
    rng = np.random.default_rng(seed)
    rs = []
    for _ in range(reps):
        half = rng.integers(0, 2, len(o))
        a = per_queen(o[half == 0], kind, e)
        b = per_queen(o[half == 1], kind, e)
        j = a.join(b, lsuffix="_a", rsuffix="_b", how="inner")
        j = j[(j.n_a >= min_half) & (j.n_b >= min_half)]
        if len(j) < 10:
            return float("nan")
        rs.append(np.corrcoef(j.excess_a, j.excess_b)[0, 1])
    r = float(np.mean(rs))
    return 2 * r / (1 + r) if r > -1 else float("nan")


def dispersion_test(o: pd.DataFrame, kind: str, e: str, min_n: int = 20, sims: int = 400, seed: int = 0):
    """Sum over queens (min_n+ opportunities) of (O - E)^2 / V, against outcomes simulated from E.

    Returns (observed / null mean, p-value). A ratio near 1 means queens differ no more than luck."""
    key = "queen" if kind == "throw" else "opp_queen"
    keep = o[key].map(o[key].value_counts()) >= min_n
    d = o[keep]
    codes = pd.factorize(d[key])[0]
    p = d[e].to_numpy()
    E = np.bincount(codes, p)
    V = np.bincount(codes, p * (1 - p))

    def stat(obs):
        return float((((np.bincount(codes, obs) - E) ** 2) / V).sum())

    rng = np.random.default_rng(seed)
    obs = stat(1 - d.won.to_numpy())
    null = np.array([stat((rng.random(len(p)) < p).astype(float)) for _ in range(sims)])
    return obs / null.mean(), float((null >= obs).mean())


def calibration_by_year(o: pd.DataFrame) -> pd.DataFrame:
    """Out-of-sample check on the model: comeback rate vs 1 - p_hit, by year."""
    d = o.assign(year=o.start.str[:4], obs=1 - o.won, naive=1 - o.p_hit)
    return d.groupby("year").agg(n=("obs", "size"), comebacks=("obs", "mean"), model_says=("naive", "mean"))


def names(games: pd.DataFrame) -> dict[int, str]:
    n = {}
    for col_id, col_n in (("q_blue", "n_blue"), ("q_gold", "n_gold")):
        n.update(dict(zip(games[col_id], games[col_n])))
    return n


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--probs", type=Path, help="KQuity export_predictions JSON instead of HiveMind's winprob")
    ap.add_argument("--probs-blue", action="store_true", help="--probs p is P(blue wins), not P(gold wins)")
    ap.add_argument("--main", type=float, default=0.90, help="threshold for the per-queen table")
    ap.add_argument("--min-n", type=int, default=20, help="opportunities a queen needs to be listed")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    games = load_games()
    w = load_probs(args.probs, args.probs_blue)
    w = w[w.game_id.isin(games.index)]
    g_cov = games.loc[games.index.isin(w.game_id.unique())]
    nm = names(games)
    lines = [f"# Throws and heroes per queen{' (' + args.tag + ')' if args.tag else ''}", "",
             "Generated by `scripts/clutch.py`. A side that reaches in-game win probability T and loses "
             "is a **throw** for its queen and a **hero** for the other queen. *Expected* comes from "
             "the probability at the moment T was reached (raw) plus the pregame rating odds "
             "(skill-adjusted). Excess = (observed - expected) per opportunity; shrunk excess is "
             "pulled toward 0 by how much of the spread between queens is luck.", "",
             f"Probability source: {'`' + str(args.probs) + '`' if args.probs else 'HiveMind running win probability'}. "
             f"Rated games with a usable timeline: {len(g_cov):,} of {len(games):,} "
             f"({g_cov.start.min()[:10]} to {g_cov.start.max()[:10]}).", ""]

    # --- threshold sweep ---
    lines += ["## Threshold sweep", "",
              "Games: share of games where some side reached T and lost. tau = sd of the true per-queen "
              "excess rate (method of moments; 0 = indistinguishable from luck). Split-half: correlation of "
              "a queen's excess between random halves of her games (stepped up to full length; queens "
              "with 10+ opportunities in each half). Dispersion: sum over queens with 20+ opportunities of "
              "(O-E)^2/Var, divided by its mean when outcomes are drawn from E (1 = queens differ no more than "
              "luck), with the share of simulations at least as dispersed (p).", "",
              "| T | opps | comebacks | comeback rate | 1-p at T (model) | games w/ comeback | "
              "tau throw raw | tau throw adj | tau hero raw | tau hero adj | split-half throw adj | split-half hero adj | "
              "dispersion throw raw | throw adj | hero raw | hero adj |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    sweep = {}
    sweep_json = []
    for T in THRESHOLDS:
        o = expected(opportunities(w, games, T))
        sweep[T] = o
        cb = 1 - o.won
        share_games = o[cb == 1].game_id.nunique() / len(g_cov)
        taus = []
        for kind in ("throw", "hero"):
            for e in ("e_raw", "e_adj"):
                taus.append(math.sqrt(tau2(per_queen(o, kind, e))))
        sh = [split_half(o, k, "e_adj") for k in ("throw", "hero")]
        disp = [dispersion_test(o, k, e) for k in ("throw", "hero") for e in ("e_raw", "e_adj")]
        sweep_json.append({"T": T, "opps": len(o), "comebacks": int(cb.sum()), "rate": round(cb.mean(), 4),
                           "model_rate": round(float((1 - o.p_hit).mean()), 4), "share_games": round(share_games, 4),
                           "disp": {f"{k}_{e[2:]}": [round(r, 3), round(pv, 3)] for (k, e), (r, pv) in
                                    zip([(k, e) for k in ("throw", "hero") for e in ("e_raw", "e_adj")], disp)}})
        lines.append(f"| {T:.2f} | {len(o):,} | {int(cb.sum()):,} | {cb.mean():.3f} | {(1 - o.p_hit).mean():.3f} | "
                     f"{share_games:.1%} | " + " | ".join(f"{x:.3f}" for x in taus) + " | "
                     + " | ".join(f"{x:+.2f}" for x in sh) + " | "
                     + " | ".join(f"{r:.2f} (p {pv:.2f})" for r, pv in disp) + " |")
    lines.append("")

    o = sweep[args.main]
    b1, b2 = o.attrs["coef_raw"], o.attrs["coef_adj"]
    lines += [f"## Model at T = {args.main:.2f}", "",
              f"P(leading side wins) = sigmoid({b1[0]:+.3f} {b1[1]:+.3f}·logit p_hit) raw; "
              f"sigmoid({b2[0]:+.3f} {b2[1]:+.3f}·logit p_hit {b2[2]:+.3f}·logit pregame) adjusted. "
              "A slope above 1 on logit p_hit means the in-game model is underconfident there.", "",
              "Calibration by year (if the in-game model had memorised its training games, the years it "
              "trained on would show fewer comebacks than it predicts, and later years more):", "",
              "| year | opps | comeback rate | 1-p at T |", "|---|---|---|---|"]
    for y, r in calibration_by_year(o).iterrows():
        lines.append(f"| {y} | {int(r.n):,} | {r.comebacks:.3f} | {r.model_says:.3f} |")
    lines.append("")

    # --- per-queen table at the main threshold ---
    tabs = {}
    for kind in ("throw", "hero"):
        for e in ("e_raw", "e_adj"):
            q = per_queen(o, kind, e)
            tabs[(kind, e)] = shrink(q, tau2(q))
    t_adj, h_adj = tabs[("throw", "e_adj")], tabs[("hero", "e_adj")]
    t_raw, h_raw = tabs[("throw", "e_raw")], tabs[("hero", "e_raw")]
    games_q = pd.concat([games.q_blue, games.q_gold]).loc[lambda s: s.index.isin(g_cov.index)].value_counts()
    tab = pd.DataFrame({
        "name": pd.Series(nm), "queen_games": games_q,
        "lead_opps": t_adj.n, "throws": t_adj.O, "throws_exp_raw": t_raw.E, "throws_exp_adj": t_adj.E,
        "throw_excess_adj": t_adj.excess, "throw_shrunk_adj": t_adj.shrunk, "throw_shrunk_raw": t_raw.shrunk,
        "trail_opps": h_adj.n, "heroes": h_adj.O, "heroes_exp_raw": h_raw.E, "heroes_exp_adj": h_adj.E,
        "hero_excess_adj": h_adj.excess, "hero_shrunk_adj": h_adj.shrunk, "hero_shrunk_raw": h_raw.shrunk,
    })
    tab.index.name = "user_id"
    tab = tab[tab.queen_games.notna()].fillna({"lead_opps": 0, "throws": 0, "trail_opps": 0, "heroes": 0})
    tab["clutch_adj"] = tab.hero_shrunk_adj.fillna(0) - tab.throw_shrunk_adj.fillna(0)
    out_csv = ROOT / f"results/clutch_queens{'_' + args.tag if args.tag else ''}.csv"
    tab.sort_values("queen_games", ascending=False).round(4).to_csv(out_csv)

    tt, th = math.sqrt(tau2(t_adj)), math.sqrt(tau2(h_adj))
    lines += [f"## Per queen at T = {args.main:.2f}", "",
              f"Between-queen sd of the true excess rate: throw {tt:.3f}, hero {th:.3f} (skill-adjusted). "
              f"Full table: `{out_csv.relative_to(ROOT)}` (every queen; rates per opportunity).", ""]

    def show(df: pd.DataFrame, kind: str, asc: bool, title: str, k: int = 15) -> None:
        n, O, E, ex, sh = (("lead_opps", "throws", "throws_exp_adj", "throw_excess_adj", "throw_shrunk_adj")
                           if kind == "throw" else
                           ("trail_opps", "heroes", "heroes_exp_adj", "hero_excess_adj", "hero_shrunk_adj"))
        d = df[df[n] >= args.min_n].sort_values(sh, ascending=asc).head(k)
        lines.extend([f"### {title}", "", f"| queen | queen games | opps | {kind}s | expected | excess | shrunk |",
                      "|---|---|---|---|---|---|---|"])
        for _, r in d.iterrows():
            lines.append(f"| {r['name']} | {int(r.queen_games)} | {int(r[n])} | {int(r[O])} | {r[E]:.1f} | "
                         f"{r[ex]:+.3f} | {r[sh]:+.3f} |")
        lines.append("")

    show(tab, "throw", False, f"Most likely to throw (skill-adjusted; {args.min_n}+ leads)")
    show(tab, "throw", True, f"Least likely to throw (skill-adjusted; {args.min_n}+ leads)")
    show(tab, "hero", False, f"Most likely to hero (skill-adjusted; {args.min_n}+ deficits)")
    show(tab, "hero", True, f"Least likely to hero (skill-adjusted; {args.min_n}+ deficits)")

    j = tab[(tab.lead_opps >= args.min_n) & (tab.trail_opps >= args.min_n)]
    lines += ["## Checks", "",
              f"- Queens with {args.min_n}+ of both: {len(j)}. corr(throw excess, hero excess), adjusted: "
              f"{np.corrcoef(j.throw_excess_adj, j.hero_excess_adj)[0, 1]:+.2f} "
              "(negative would mean one 'clutch' trait shows on both sides).",
              f"- corr(raw shrunk throw, adjusted shrunk throw): "
              f"{tab[['throw_shrunk_raw', 'throw_shrunk_adj']].dropna().corr().iloc[0, 1]:+.2f}.", ""]
    pts = {}
    for (kind, e), q in tabs.items():
        q = q[q.n >= args.min_n]
        pts[f"{kind}_{e[2:]}"] = [[int(u), nm.get(u, f"#{u}"), int(r.n), int(r.O), round(r.E, 2), round(r.V, 3)]
                                  for u, r in q.iterrows()]
    cal = calibration_by_year(o)
    doc = {"T": args.main, "games": len(g_cov), "first": g_cov.start.min()[:10], "last": g_cov.start.max()[:10],
           "min_n": args.min_n, "sweep": sweep_json,
           "calibration": [[y, int(r.n), round(r.comebacks, 4), round(r.model_says, 4)] for y, r in cal.iterrows()],
           "points": pts, "point_cols": ["user_id", "name", "n", "observed", "expected", "variance"]}
    (ROOT / f"results/clutch{'_' + args.tag if args.tag else ''}.json").write_text(json.dumps(doc, ensure_ascii=False))
    md = ROOT / f"results/clutch{'_' + args.tag if args.tag else ''}.md"
    md.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
