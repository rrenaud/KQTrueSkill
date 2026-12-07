"""Which partial games should the ratings learn from: by login count, and by KQuity's game quality score.

Production learns from HiveMind games with 5-9 seats logged in, each empty seat its cabinet's unknown
player (data.load_partial_games). Here, with production Weng-Lin and the same unknown players:

  logins       min_logins 3-7, no quality filter
  threshold    drop partial games whose quality score is below t (KQuity's game_quality_classifier,
               ../KQuity/quality_cache/game_scores.parquet: P(a competitive game) from the event stream
               alone, no login metadata), at min_logins 3, 4, 5
  weight       every partial game learns, its update (omega and delta) scaled by q or q^2

Games without a score (no event log: 2026 API games, early 2022) count as passing / weight 1. Scored on
the stream's fully known games (tournament, logged-in), paired against production (min 5, no quality),
95% CI over cabinet-day sessions. Writes results/partial_quality.{md,json}.

    python scripts/partial_quality.py                    # thresholds -> results/partial_quality.md
    python scripts/partial_quality.py --sweep weights    # weight shapes -> results/partial_weights.md
"""

from __future__ import annotations

import json
import math
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import anon_cabinet, load_partial_games, seats  # noqa: E402
from kqtrueskill.grids import PRODUCTION  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.paths import KQUITY_DIR  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.roles import with_first_sw, with_team_roles  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCORES = KQUITY_DIR / "quality_cache/game_scores.parquet"
KQUITY_CUT = 0.3643  # KQuity's quality_filtered threshold
# production with every partial game at weight 1: the baseline these weights are measured against (production
# itself now uses partial_weight 0.5, this experiment's outcome)
X1 = {**PRODUCTION, "partial_weight": 1.0}
WINDOWS = {"2023": ("2023-01-01", "2024-01-01"), "2024+": ("2024-01-01", "2100-01-01")}


class WeightedWengLin(WengLin):
    """WengLin whose update for game id i is discounted by weight[i] (w = 1 is WengLin exactly; predictions
    are unchanged). mode: how the weight enters
      step   omega and delta times w: the mean moves and the variance shrinks w times as much
      mean   omega times w only: the variance shrinks as usual
      var    delta times w only: the mean moves as usual
      noise  the game's performance noise is beta^2 / w: a less trustworthy result is a noisier one, so
             the update's c grows (and its p moves toward 1/2), Bayesian-style
    The side bias learns w times as fast in every mode.

    pop: a cabinet's unknown player is its mean plus a person drawn with spread pop, so each unknown seat
    carries an extra pop^2 of variance in the game (its stored variance, the mean's, shrinks as usual). A game
    with more unknown seats then moves everyone less, with no weight."""

    def __init__(self, weight: dict[int, float], mode: str = "step", pop: float = 0.0, **kw):
        super().__init__(**kw)
        self.weight, self.mode, self.pop2 = weight, mode, pop * pop

    def _prior(self, m, day):
        mu, v = super()._prior(m, day)
        return (mu, v + self.pop2) if self.pop2 and anon_cabinet(m[0]) is not None else (mu, v)

    def update(self, g) -> None:
        if not self.pop2:
            return self._update(g)
        anon = {(u, r) for t in (g.blue, g.gold) for u, r in seats(g, t, self.legacy_queen_p) if anon_cabinet(u) is not None}
        stored = {k: self.var[k] for k in anon if k in self.var}
        before = {k: stored.get(k, self.sigma0[k[1]] ** 2) for k in anon}
        self._update(g)
        for k in anon:  # the game shrank mean + person; shrink the mean's own variance by the same factor
            total = before[k] + self.pop2 + self.tau2
            self.var[k] = (before[k] + self.tau2) * self.var[k] / total

    def _update(self, g) -> None:
        wt = self.weight.get(g.id, 1.0)
        if wt == 1.0:
            return super().update(g)
        side_resid = float(g.blue_won) - self.predict(g)
        day = self._day(g)
        tb, tg = self._team(g, g.blue, day), self._team(g, g.gold, day)
        noise = 2 * self.BETA ** 2 / (wt if self.mode == "noise" else 1.0)
        c = math.sqrt(tb[3] + tg[3] + noise)
        p_blue = sigmoid((tb[2] - tg[2]) / c)
        wo = wt if self.mode in ("step", "mean") else 1.0
        wd = wt if self.mode in ("step", "var") else 1.0
        for (ms, priors, _, team_var), score, p in ((tb, float(g.blue_won), p_blue), (tg, float(not g.blue_won), 1 - p_blue)):
            omega = wo * team_var / c * (score - p)
            delta = wd * math.sqrt(team_var) / c * team_var / c ** 2 * p * (1 - p)
            for m, (mu, v), f in zip(ms, priors, self._credit(g, ms, priors, team_var)):
                w = self._weight(m[1])
                v = v + self.tau2
                share = w * w * v / team_var
                k = (m[0], m[1]) if self.split_roles else (m[0], "all")
                self.mu[k] = mu + f * share / w * omega if w else mu
                self.var[k] = v * max(1 - share * delta, self.KAPPA)
                self.last_seen[k] = day
        self.side.bias[g.map] += self.side.lr * wt * side_resid


def sig(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def weight_configs() -> list[tuple[str, str, dict]]:
    """Weight shapes over q (quality score) and n (logged-in seats); each config: min logins, w(q, n),
    the update mode, and what a game without a score gets (q = 1, or the mean q of its login count)."""
    out = [("base", "production (min 5, no weight)", {"min": 5}),
           ("base", "min 5, update x q", {"min": 5, "w": lambda q, n: q})]
    add = lambda grp, label, **c: out.append((grp, label, {"min": 5, **c}))  # noqa: E731
    for pw in (0.5, 3, 4):
        add("power", f"q^{pw}", w=lambda q, n, pw=pw: q ** pw)
    for t in (0.5, 0.6, 0.7, 0.8):
        for sc in (0.05, 0.1):
            add("soft threshold", f"sigmoid((q - {t}) / {sc})", w=lambda q, n, t=t, sc=sc: sig((q - t) / sc))
    for f in (0.25, 0.5):
        add("floor", f"{f} + {1 - f} q", w=lambda q, n, f=f: f + (1 - f) * q)
    for pw in (1, 2, 4):
        add("logins", f"(n/10)^{pw}", w=lambda q, n, pw=pw: (n / 10) ** pw)
    for a, b in ((1, 1), (1, 2), (2, 2)):
        add("quality x logins", f"q^{a} (n/10)^{b}", w=lambda q, n, a=a, b=b: q ** a * (n / 10) ** b)
    for k in (3, 4):
        for a, b in ((1, 2), (2, 4)):
            add("thin games back in", f"min {k}, q^{a} (n/10)^{b}", min=k, w=lambda q, n, a=a, b=b: q ** a * (n / 10) ** b)
    for mode in ("noise", "mean", "var"):
        add("update mode", f"q, mode {mode}", w=lambda q, n: q, mode=mode)
        add("update mode", f"q^2, mode {mode}", w=lambda q, n: q * q, mode=mode)
    add("missing score", "q, missing = mean q of its login count", w=lambda q, n: q, missing="mean")
    add("missing score", "q^2, missing = mean q of its login count", w=lambda q, n: q * q, missing="mean")
    add("10-login games too", "q, also 10-login casual games", w=lambda q, n: q, full=True)
    for pop in (0.25, 0.5, 0.75, 1.0):
        add("unknown-seat spread", f"pop {pop}, no weight", pop=pop)
    for pop in (0.5, 1.0):
        add("unknown-seat spread", f"pop {pop}, x q", pop=pop, w=lambda q, n: q)
        add("unknown-seat spread", f"min 3, pop {pop}, x q", pop=pop, min=3, w=lambda q, n: q)
        add("unknown-seat spread", f"min 3, pop {pop}, no weight", pop=pop, min=3)
    return out


def configs() -> list[tuple[str, str, dict]]:
    out = [("logins", f"min {k} logins", {"min": k}) for k in (5, 3, 4, 6, 7)]
    out.append(("logins", "no partial games", {"min": 10}))
    for k in (3, 4, 5):
        for t in (KQUITY_CUT, 0.4256, 0.6057, 0.75):
            out.append(("threshold", f"min {k}, quality >= {t:.2f}", {"min": k, "cut": t}))
    for k in (3, 5):
        for pw in (1, 2):
            out.append(("weight", f"min {k}, update x q{'^2' if pw == 2 else ''}", {"min": k, "pow": pw}))
    return out


_G: dict = {}


def _run(i: int) -> tuple[int, int, np.ndarray]:
    _, _, c = _G["configs"][i]
    q, n = _G["q"], _G["logins"]
    keep = [g for g in _G["partial"] if n[g.id] >= c["min"]
            and ("cut" not in c or q.get(g.id, 1.0) >= c["cut"])]
    if "pow" in c:
        c = {**c, "w": lambda x, _n, pw=c["pow"]: x ** pw}
    weight = {}
    if "w" in c:
        qm = _G["q_by_n"]
        for g in keep:  # no score: q = 1 (pass), or the mean score of games with its login count
            x = q.get(g.id, qm[n[g.id]] if c.get("missing") == "mean" else 1.0)
            weight[g.id] = c["w"](x, n[g.id])
        if c.get("full"):
            weight.update({g.id: c["w"](q[g.id], 10) for g in _G["base"] if g.source == "hm" and g.id in q})
    games = sorted(_G["base"] + keep, key=lambda g: (g.start, g.id))
    pred = dict(zip((g.id for g in games), _G["rate"](weight, games, c.get("mode", "step"), c.get("pop", 0.0))))
    return i, len(keep), np.array([pred[g.id] for g in _G["known"]])


def _rate(weight, games, mode="step", pop=0.0):
    r = WeightedWengLin(weight, mode, pop, **X1)
    out = np.empty(len(games))
    for j, g in enumerate(games):
        out[j] = r.predict(g)
        r.update(g)
    return out


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sweep", choices=["filter", "weights"], default="filter",
                    help="filter: login and quality thresholds, q weights (partial_quality); "
                         "weights: weight shapes and update modes (partial_weights)")
    args = ap.parse_args()
    base, _ = load_stream(partial=False)
    partial = with_team_roles(with_first_sw(load_partial_games({g.id for g in base}, min_logins=3)))
    logins = {g.id: 10 - sum(anon_cabinet(u) is not None for t in (g.blue, g.gold) for u in (t.queen, *t.drones))
              for g in partial}
    q = pd.read_parquet(SCORES).set_index("game_id").quality_score.to_dict()
    known = [g for g in base if g.source in ("hm", "tournament")]
    cfgs = configs() if args.sweep == "filter" else weight_configs()
    qs = pd.Series({g.id: q.get(g.id) for g in partial}).dropna()
    q_by_n = pd.Series(qs.values).groupby([logins[i] for i in qs.index]).mean().to_dict()
    _G.update(configs=cfgs, partial=partial, logins=logins, q=q, q_by_n=q_by_n, base=base, known=known, rate=_rate)
    print(f"{len(base)} stream games, {len(partial)} partial games (3+ logins), "
          f"{sum(g.id in q for g in partial)} with a quality score", file=sys.stderr)
    res = {}
    with ProcessPoolExecutor(min(len(cfgs), os.cpu_count(), 12), mp_context=multiprocessing.get_context("fork")) as ex:
        for i, n, p in ex.map(_run, range(len(cfgs))):
            res[i] = (n, p)
    y = np.array([g.blue_won for g in known], float)
    t = pd.DatetimeIndex([g.start for g in known])
    src = np.array([g.source for g in known])
    sess = np.array([g.session for g in known])
    ll = {i: log_loss(p, y) for i, (_, p) in res.items()}
    masks = {f"{w} {s}": (t >= pd.Timestamp(a, tz="UTC")) & (t < pd.Timestamp(b, tz="UTC")) & (src == s)
             for w, (a, b) in WINDOWS.items() for s in ("tournament", "hm")}
    out = []
    for i, (group, label, c) in enumerate(cfgs):
        row = {"group": group, "label": label, "config": {k: v for k, v in c.items() if k != "w"},
               "partial_games": res[i][0], "sets": {}}
        for name, m in masks.items():
            x = {"games": int(m.sum()), "ll": float(ll[i][m].mean())}
            if i:
                x["vs_production"] = block_bootstrap_diff(ll[i][m], ll[0][m], sess[m])
            row["sets"][name] = x
        out.append(row)
    stem = ROOT / ("results/partial_quality" if args.sweep == "filter" else "results/partial_weights")
    if args.sweep == "weights":  # choose on 2023 (both kinds pooled), test on 2024+
        m23 = masks["2023 tournament"] | masks["2023 hm"]
        for i, row in enumerate(out):
            row["tune_2023"] = float(ll[i][m23].mean())
            if i:
                row["tune_vs_production"] = block_bootstrap_diff(ll[i][m23], ll[0][m23], sess[m23])
        text = report(out, ranked=True)
    else:
        text = report(out)
    stem.with_suffix(".json").write_text(json.dumps(out, indent=1) + "\n")
    stem.with_suffix(".md").write_text(text)
    print(text)


def report(out: list[dict], ranked: bool = False) -> str:
    cols = ["2024+ tournament", "2024+ hm", "2023 tournament", "2023 hm"]
    n = {c: out[0]["sets"][c]["games"] for c in cols}
    if ranked:
        return report_ranked(out, cols, n)
    L = ["# Which partial games to learn from: login count and game quality", "",
         "Generated by `scripts/partial_quality.py`. Production Weng-Lin, each empty seat its cabinet's unknown "
         "player (as production). *Quality* is KQuity's game quality score (P(a competitive game) from the event "
         "stream alone); games without one (no event log, mostly 2026) pass with weight 1. Log loss in bits on the "
         "stream's fully known games; differences are against production (min 5 logins, no quality filter), 95% CI "
         "over cabinet-day sessions; negative is better. 2023 is shown as a second window, not used to choose.", "",
         "| Group | Config | partial games | " + " | ".join(f"{c} (n={n[c]:,})" for c in cols) + " |",
         "|---|---|---|" + "---|" * len(cols)]
    for r in out:
        cells = []
        for c in cols:
            x = r["sets"][c]
            d = x.get("vs_production")
            cells.append(f"{x['ll']:.4f}" + (f"<br>{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]" if d else ""))
        L.append(f"| {r['group']} | {r['label']} | {r['partial_games']:,} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


def report_ranked(out: list[dict], cols: list[str], n: dict) -> str:
    f = lambda d: f"{d[0]:+.4f} [{d[1]:+.4f}, {d[2]:+.4f}]" if d else "-"  # noqa: E731
    L = ["# Weighting partial games' updates: shapes and modes", "",
         "Generated by `scripts/partial_quality.py --sweep weights`. Production Weng-Lin, games with 5+ logins "
         "(unless noted), each empty seat its cabinet's unknown player; a partial game's update is discounted by a "
         "weight w(q, n) of KQuity's quality score q and its logged-in seats n (see `WeightedWengLin` for the "
         "modes). Ranked by log loss on 2023's fully known games (tournament and logged-in pooled: the choosing "
         "window); 2024+ is the test. Differences against production (no weight), 95% CI over cabinet-day sessions; "
         "negative is better.", "",
         "| # | Group | Config | 2023 (choose) | 2024+ tournament (n=" + f"{n['2024+ tournament']:,}) | 2024+ logged-in (n="
         + f"{n['2024+ hm']:,}) |", "|---|---|---|---|---|---|"]
    rows = sorted(out, key=lambda r: r["tune_2023"])
    for k, r in enumerate(rows, 1):
        L.append(f"| {k} | {r['group']} | {r['label']} | {r['tune_2023']:.4f}<br>{f(r.get('tune_vs_production'))} | "
                 f"{r['sets']['2024+ tournament']['ll']:.4f}<br>{f(r['sets']['2024+ tournament'].get('vs_production'))} | "
                 f"{r['sets']['2024+ hm']['ll']:.4f}<br>{f(r['sets']['2024+ hm'].get('vs_production'))} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
