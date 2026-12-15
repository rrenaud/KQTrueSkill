"""Pessimistic prior for newcomers: does starting new players below 0 help predictions?

Production Weng-Lin starts a (player, role) rating at mu = 0 (or at the player's legacy rating,
if they have one), with sigma0 = 0.5. mu = 0 is roughly the average over everyone ever rated,
but players who stick around improve and newcomers usually lose more than that implies.

Variant: a brand-new real player's first rating in a role starts at mu = -d_role (drone, queen,
legacy). A player whose role rating is seeded from a legacy rating keeps that seed (the offset
applies only when nothing about the player is known). Cabinets' anonymous players (negative
ids, partial games) are left alone.

Prints the newcomer bias of the production rater (mean of outcome minus prediction, against
the newcomer imbalance between teams), then log-loss changes vs production for a grid of d,
with paired session-bootstrap 95% intervals.

Usage: KQ_CORPUS=1 python scripts/newcomer_prior.py [results/newcomer_prior.json]
"""
import itertools, json, math, os, sys, warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
from kqtrueskill.grids import production_params
from kqtrueskill.harness import block_bootstrap_diff, log_loss
from kqtrueskill.raters import WengLin, _key
from kqtrueskill.stream import load_stream

games, _ = load_stream()
y = np.array([g.blue_won for g in games], float)
t = pd.DatetimeIndex([g.start for g in games])
src = np.array([g.source for g in games])
blocks = np.array([g.session for g in games])


class Newcomer(WengLin):
    def __init__(self, d_drone=0.0, d_queen=0.0, d_legacy=0.0, **kw):
        super().__init__(**kw)
        self.d = {"drone": d_drone, "queen": d_queen, "legacy": d_legacy, "any": d_drone}

    def _prior(self, m, day):
        k = _key(m, self.split_roles)
        if k not in self.mu and m[0] >= 0 and (m[0], "legacy") not in self.mu:
            return -self.d[m[1]], self.sigma0[m[1]] ** 2
        return super()._prior(m, day)


def run1(cfg):
    r = Newcomer(**cfg, **production_params()); p = np.empty(len(games))
    for i, g in enumerate(games):
        p[i] = r.predict(g); r.update(g)
    return p


def newcomer_counts(n_new=10):
    """Per game: blue's minus gold's seats held by a real player within their first n_new games
    (any role, any source), and whether any seat is."""
    seen, diff, anyn = {}, np.zeros(len(games)), np.zeros(len(games), bool)
    for i, g in enumerate(games):
        for sgn, team in ((1, g.blue), (-1, g.gold)):
            for u, _ in team.members():
                if u < 0:
                    continue
                if seen.get(u, 0) < n_new:
                    diff[i] += sgn; anyn[i] = True
                seen[u] = seen.get(u, 0) + 1
    return diff, anyn


if __name__ == "__main__":
    ds = [0.0, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8]
    cfgs = [dict(d_drone=d, d_queen=d, d_legacy=d) for d in ds]
    cfgs += [dict(d_drone=a, d_queen=b, d_legacy=a) for a, b in [(0.3, 0.0), (0.0, 0.3), (0.3, 0.6), (0.2, 0.45)]]
    with ProcessPoolExecutor(min(len(cfgs), os.cpu_count())) as ex:
        P = np.stack(list(ex.map(run1, cfgs)))
    L = log_loss(P, y); ref = L[0]

    diff, anyn = newcomer_counts()
    w23 = t >= pd.Timestamp("2023-01-01", tz="UTC")
    wins = {"2023+ logged-in": w23 & (src == "hm"), "2023+ tournament": w23 & (src == "tournament"),
            "2023+ partial": w23 & (src == "partial"),
            "2023+ any newcomer (first 10 games)": w23 & anyn & (src != "legacy"),
            "2023+ all rated": w23 & (src != "legacy")}

    # bias of production: does the team with more newcomers do worse than predicted?
    m = w23 & (src != "legacy") & (diff != 0)
    resid = (y - P[0])[m]
    bias = {}
    for k in sorted(set(diff[m].astype(int))):
        sel = diff[m] == k
        if sel.sum() >= 30:
            bias[int(k)] = (int(sel.sum()), round(float(resid[sel].mean()), 4))
    print("production, 2023+: blue newcomers minus gold -> (games, mean of blue_won - p_blue)")
    print(bias)

    print("\nwindow sizes:", {k: int(v.sum()) for k, v in wins.items()})
    rows = []
    for c, l in zip(cfgs, L):
        row = {"cfg": c}
        for wn, w in wins.items():
            d, lo, hi = block_bootstrap_diff(l[w], ref[w], blocks[w])
            row[wn] = (round(d, 4), round(lo, 4), round(hi, 4))
        rows.append(row)
        print(c, " | ".join(f"{k}: {v[0]:+.4f} [{v[1]:+.4f},{v[2]:+.4f}]" for k, v in list(row.items())[1:]), flush=True)
    out = sys.argv[1] if len(sys.argv) > 1 else "results/newcomer_prior.json"
    Path(out).write_text(json.dumps({"bias": bias, "rows": rows}, indent=1, default=str))
    sys.stdout.flush(); os._exit(0)
