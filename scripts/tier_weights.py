"""Do tournament games deserve bigger rating updates, scaled by tier? (Asher's idea)

Production Weng-Lin (grids.PRODUCTION) with each tournament game's update (omega, delta and the side step,
like partial_weight) times a weight for its tier: local, regional or major (kqtrueskill/tiers.py). Casual
games and the pre-HiveMind games keep weight 1; a partial tournament game gets both weights.

Rolling origin, as in scripts/progressive.py: for each half-year from 2023 on, the weights are chosen by
log loss on the regional and major games (logged-in and inferred tournament games; partial games aren't
scored) of the preceding 365 days, then scored on the next half-year's regional and major games. That is
compared with production (every weight 1) on the same games, pooled over the half-years, with a 95%
bootstrap CI over cabinet-day sessions. The other scored games (local tournaments, casual logged-in play)
are reported too, since the weights change everyone's ratings.

A second table fixes each weight triple over all of 2023+ (no selection), to show the shape of the surface;
picking its best row after the fact is optimistic.

A third check scales only the mean step (the variance step keeps weight 1), in case faster-shrinking
uncertainty is what hurts: Python rater, a few fixed weights, about 10 s.

--joint also re-chooses the production rater's other settings (the queen/drone split grid in grids.FULL,
plus b_wtime 2 and partial_weight 0.5 as in production) jointly with a coarser weight grid, against the same
search with weights fixed at 1. It takes a few minutes.

    python scripts/tier_weights.py            # writes results/tier_weights.{md,json}
    python scripts/tier_weights.py --joint
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill import fast  # noqa: E402
from kqtrueskill.grids import FULL, PRODUCTION  # noqa: E402
from concurrent.futures import ProcessPoolExecutor  # noqa: E402

from kqtrueskill.harness import block_bootstrap_diff, expand_grid, log_loss, run  # noqa: E402
from kqtrueskill.raters import WengLin, _key, sigmoid  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tiers import MAJOR_SCENES, MAJOR_TEAMS, MIN_SCENE_PLAYERS, tournament_tiers, with_tiers  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIRST_TEST, LAST_TEST = pd.Timestamp("2023-01-01", tz="UTC"), pd.Timestamp("2027-01-01", tz="UTC")
TUNE_DAYS = 365
WEIGHTS = {"local_weight": [0.5, 0.75, 1, 1.5, 2, 3], "regional_weight": [0.75, 1, 1.5, 2, 3, 4],
           "major_weight": [0.75, 1, 1.5, 2, 3, 4, 6]}
JOINT_WEIGHTS = {"local_weight": [1, 2], "regional_weight": [1, 2, 3], "major_weight": [1, 2, 3, 4]}
ONE = {"local_weight": 1, "regional_weight": 1, "major_weight": 1}
CHUNK = 4000
MEAN_ONLY = [{"major": 1.5}, {"major": 2}, {"regional": 1.5, "major": 1.5}, {"regional": 2, "major": 2},
             {"local": 1.5, "regional": 1.5, "major": 1.5}]


class MeanOnlyWengLin(WengLin):
    """Production Weng-Lin whose tier weights (mean_w: tier -> weight) scale only the mean and side steps."""

    def __init__(self, mean_w: dict, **kw):
        super().__init__(**kw)
        self.mean_w = mean_w

    def update(self, g) -> None:
        w = self.mean_w.get(g.tier, 1.0)
        if w == 1.0:
            return super().update(g)
        side_resid = float(g.blue_won) - self.predict(g)
        day = self._day(g)
        tb, tg = self._team(g, g.blue, day), self._team(g, g.gold, day)
        c = math.sqrt(tb[3] + tg[3] + 2 * self.BETA ** 2)
        p_blue = sigmoid((tb[2] - tg[2]) / c)
        pw = self.partial_weight if g.source == "partial" else 1.0
        for (ms, priors, _, team_var), score, p in ((tb, float(g.blue_won), p_blue), (tg, float(not g.blue_won), 1 - p_blue)):
            omega = team_var / c * (score - p) * pw * w
            delta = math.sqrt(team_var) / c * team_var / c ** 2 * p * (1 - p) * pw
            for m, (mu, v) in zip(ms, priors):
                wt = self._weight(m[1])
                v = v + self.tau2
                share = wt * wt * v / team_var
                k = _key(m, self.split_roles)
                self.mu[k] = mu + share / wt * omega
                self.var[k] = v * max(1 - share * delta, self.KAPPA)
                self.last_seen[k] = day
        self.side.step(g, side_resid * pw * w)


_GAMES: list = []


def _mean_only(mean_w: dict):
    return run(MeanOnlyWengLin(mean_w, **PRODUCTION), _GAMES)


def periods():
    starts = pd.date_range(FIRST_TEST, LAST_TEST, freq="6MS", tz="UTC")
    return [(a, b, f"{a.year}H{1 if a.month < 7 else 2}") for a, b in zip(starts[:-1], starts[1:])]


def key(c: dict) -> str:
    return json.dumps(c, sort_keys=True, default=str)


def mean_losses(configs: list[dict], s: dict, y: np.ndarray, masks: list[np.ndarray]) -> np.ndarray:
    """[configs, masks] mean log loss, CHUNK configs at a time."""
    out = np.empty((len(configs), len(masks)))
    for c0 in range(0, len(configs), CHUNK):
        preds = fast.run_grid("WengLin", configs[c0:c0 + CHUNK], s)
        losses = np.stack([log_loss(row, y) for row in preds])
        for k, m in enumerate(masks):
            out[c0:c0 + len(losses), k] = losses[:, m].mean(1)
    return out


def rolling(configs: list[dict], s, y, t, target) -> tuple[list[dict], list]:
    """Each half-year's config: lowest log loss on `target` games over the preceding TUNE_DAYS."""
    windows = []
    for start, end, lab in periods():
        tune = target & (t >= start - pd.Timedelta(days=TUNE_DAYS)) & (t < start)
        test = (t >= start) & (t < end)
        if tune.any() and (test & target).any():
            windows.append((lab, tune, test))
    means = mean_losses(configs, s, y, [w[1] for w in windows])
    return [configs[int(np.argmin(means[:, k]))] for k in range(len(windows))], windows


def stitch(chosen: list[dict], windows, s) -> np.ndarray:
    unique = list({key(c): c for c in chosen}.values())
    pred_of = dict(zip(map(key, unique), fast.run_grid("WengLin", unique, s)))
    out = np.full(len(s["day"]), np.nan)
    for c, (_, _, test) in zip(chosen, windows):
        out[test] = pred_of[key(c)][test]
    return out


def compare(p, ref, y, blocks, mask) -> dict:
    m = mask & ~np.isnan(p) & ~np.isnan(ref)
    a, b = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
    d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
    return {"n": int(m.sum()), "ll": float(a.mean()), "ll_ref": float(b.mean()), "delta": d, "lo": lo, "hi": hi}


def fmt(r: dict) -> str:
    return f"{r['ll']:.4f} | {r['ll_ref']:.4f} | {r['delta']:+.4f} [{r['lo']:+.4f}, {r['hi']:+.4f}]"


def short(c: dict) -> str:
    return f"{c['local_weight']:g} / {c['regional_weight']:g} / {c['major_weight']:g}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--joint", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "results/tier_weights")
    args = ap.parse_args()
    if fast.kqfast is None:
        sys.exit("needs the kqfast kernel (see kqtrueskill/fast.py)")

    t0 = time.time()
    games, stats = load_stream()
    games = with_tiers(games, stats)
    s = fast.encode(games)
    y = np.array([g.blue_won for g in games], float)
    t = pd.DatetimeIndex([g.start for g in games])
    src = np.array([g.source for g in games])
    tier = np.array([g.tier for g in games])
    blocks = np.array([g.session for g in games])
    scored = np.isin(src, ["hm", "tournament"]) & (t >= FIRST_TEST)
    target = np.isin(src, ["hm", "tournament"]) & np.isin(tier, ["regional", "major"])
    subsets = {
        "regional + major": target,
        "major": np.isin(src, ["hm", "tournament"]) & (tier == "major"),
        "regional": np.isin(src, ["hm", "tournament"]) & (tier == "regional"),
        "local tournaments": np.isin(src, ["hm", "tournament"]) & (tier == "local"),
        "casual (logged-in, no tournament)": (src == "hm") & (tier == ""),
    }
    tours = tournament_tiers(games, stats)
    n_tours = pd.Series([v["tier"] for v in tours.values()]).value_counts().to_dict()
    n_games = {k: int((m & scored).sum()) for k, m in subsets.items()}

    base = {k: v for k, v in PRODUCTION.items()}
    configs = [{**base, **w} for w in expand_grid(WEIGHTS)]
    chosen, windows = rolling(configs, s, y, t, target)
    p_tier = stitch(chosen, windows, s)
    p_prod = fast.run_grid("WengLin", [{**base, **ONE}], s)[0]
    p_prod = np.where(np.isnan(p_tier), np.nan, p_prod)
    rows = {k: compare(p_tier, p_prod, y, blocks, m & scored) for k, m in subsets.items()}
    per_period = []
    for c, (lab, _, test) in zip(chosen, windows):
        r = compare(p_tier, p_prod, y, blocks, test & target)
        per_period.append({"period": lab, "weights": short(c), **r})

    # fixed weights over all of 2023+ (no selection)
    fixed_masks = [target & scored, subsets["local tournaments"] & scored, subsets["casual (logged-in, no tournament)"] & scored]
    fixed = mean_losses(configs, s, y, fixed_masks)
    i_one = next(i for i, c in enumerate(configs) if all(c[k] == 1 for k in ONE))
    order = np.argsort(fixed[:, 0])
    marg = {}
    for k in ONE:  # vary one weight, the others at 1
        marg[k] = [(c[k], float(fixed[i, 0] - fixed[i_one, 0])) for i, c in enumerate(configs)
                   if all(c[o] == 1 for o in ONE if o != k)]
    out = {"tournaments": n_tours, "games_2023plus": n_games, "pooled": rows, "per_period": per_period,
           "fixed_top": [{"weights": short(configs[i]), "rm": float(fixed[i, 0]), "local": float(fixed[i, 1]),
                          "casual": float(fixed[i, 2])} for i in order[:15]],
           "fixed_one": {"rm": float(fixed[i_one, 0]), "local": float(fixed[i_one, 1]), "casual": float(fixed[i_one, 2])},
           "marginal": marg}

    lines = [
        "# Tier-weighted tournament updates", "",
        "Asher's idea: tournament games count more in rating updates, scaled by tier. Production Weng-Lin "
        "(`grids.PRODUCTION`) with each tournament game's update (mean and variance steps and the side step, "
        "like `partial_weight`) times its tier's weight; casual and pre-HiveMind games keep weight 1. "
        "Weights are written local / regional / major. Log loss in bits, lower is better. "
        "Made by `scripts/tier_weights.py`.", "",
        f"Tiers (`kqtrueskill/tiers.py`): **major** = {MAJOR_TEAMS}+ teams with rated games and {MAJOR_SCENES}+ "
        f"scenes, each sending {MIN_SCENE_PLAYERS}+ rated players; **regional** = 2+ such scenes; **local** = one "
        f"(leagues included). Tournaments: {n_tours}. Scored games from 2023 on: "
        + ", ".join(f"{k} {v:,}" for k, v in n_games.items()) + ".", "",
        "## Weights chosen per half-year", "",
        f"Each half-year's weights are the best of {len(configs)} triples "
        f"(local {WEIGHTS['local_weight']}, regional {WEIGHTS['regional_weight']}, major {WEIGHTS['major_weight']}) "
        f"by log loss on the regional and major games of the preceding {TUNE_DAYS} days; then scored on the "
        "next half-year. Δ = tiered minus production on the same games, 95% CI over cabinet-day sessions.", "",
        "| Games (2023+) | n | Tiered LL | Production LL | Δ [95% CI] |", "|---|---|---|---|---|",
    ]
    lines += [f"| {k} | {r['n']:,} | {fmt(r)} |" for k, r in rows.items()]
    lines += ["", "| Half-year | Weights chosen | Regional + major n | Tiered LL | Production LL | Δ [95% CI] |",
              "|---|---|---|---|---|---|"]
    lines += [f"| {r['period']} | {r['weights']} | {r['n']:,} | {fmt(r)} |" for r in per_period]
    lines += ["", "## Fixed weights over 2023+ (no selection)", "",
              "The best 15 triples by regional + major log loss over all of 2023+, with what they do to local "
              "tournament and casual games. Chosen with hindsight, so optimistic.", "",
              "| Weights | Regional + major | Local tourn. | Casual |", "|---|---|---|---|",
              f"| 1 / 1 / 1 (production) | {out['fixed_one']['rm']:.4f} | {out['fixed_one']['local']:.4f} | "
              f"{out['fixed_one']['casual']:.4f} |"]
    lines += [f"| {r['weights']} | {r['rm']:.4f} | {r['local']:.4f} | {r['casual']:.4f} |" for r in out["fixed_top"]
              if r["weights"] != "1 / 1 / 1"]
    lines += ["", "One weight at a time (the others 1): change in regional + major log loss over 2023+ vs production.", "",
              "| Tier | weight: Δ |", "|---|---|"]
    for k, vals in marg.items():
        lines.append(f"| {k.replace('_weight', '')} | " + ", ".join(f"{v:g}: {d:+.4f}" for v, d in vals) + " |")

    global _GAMES
    _GAMES = games
    with ProcessPoolExecutor() as ex:  # forked workers share the stream
        mo = list(ex.map(_mean_only, MEAN_ONLY))
    rm, lo = target & scored, subsets["local tournaments"] & scored
    out["mean_only"] = [{"weights": w, "rm": float(log_loss(p[rm], y[rm]).mean()), "local": float(log_loss(p[lo], y[lo]).mean())}
                        for w, p in zip(MEAN_ONLY, mo)]
    lines += ["", "## Scaling only the mean step", "",
              "The same weights on the mean and side steps only, the variance step unweighted (fixed weights, 2023+). "
              "Production scores " f"{out['fixed_one']['rm']:.4f} on regional + major, {out['fixed_one']['local']:.4f} on local.", "",
              "| Weights | Regional + major | Local tourn. |", "|---|---|---|"]
    lines += [f"| {', '.join(f'{k} {v:g}' for k, v in r['weights'].items())} | {r['rm']:.4f} | {r['local']:.4f} |"
              for r in out["mean_only"]]

    if args.joint:
        wl = dict(next(g for label, _, g in FULL if label == "Weng-Lin, queen/drone split"))
        wl.update({"b_wtime": [PRODUCTION["b_wtime"]], "partial_weight": [PRODUCTION["partial_weight"]]})
        plain = expand_grid(wl)
        joint = [{**c, **w} for c in plain for w in expand_grid(JOINT_WEIGHTS)]
        plain = [{**c, **ONE} for c in plain]
        t1 = time.time()
        ch_j, win_j = rolling(joint, s, y, t, target)
        ch_p, win_p = rolling(plain, s, y, t, target)
        pj, pp = stitch(ch_j, win_j, s), stitch(ch_p, win_p, s)
        jrows = {k: compare(pj, pp, y, blocks, m & scored) for k, m in subsets.items()}
        out["joint"] = {"configs": len(joint), "pooled": jrows,
                        "chosen": [{"period": w[0], "weights": short(c)} for c, w in zip(ch_j, win_j)]}
        lines += ["", "## Re-choosing the other settings too (--joint)", "",
                  f"The queen/drone grid from `grids.FULL` ({len(plain)} settings) times {len(expand_grid(JOINT_WEIGHTS))} "
                  f"weight triples ({len(joint):,} configs, {time.time() - t1:.0f}s), against the same {len(plain)} "
                  "with weights 1, both chosen per half-year on the preceding year's regional + major games.", "",
                  "| Games (2023+) | n | Tiered LL | Untiered LL | Δ [95% CI] |", "|---|---|---|---|---|"]
        lines += [f"| {k} | {r['n']:,} | {fmt(r)} |" for k, r in jrows.items()]
        lines += ["", "Weights chosen: " + ", ".join(f"{c['period']} {c['weights']}" for c in out["joint"]["chosen"]) + "."]

    lines.append("")
    args.out.with_suffix(".md").write_text("\n".join(lines))
    args.out.with_suffix(".json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    print("\n".join(lines))
    print(f"\n{time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main()
