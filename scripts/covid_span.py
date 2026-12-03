"""Per-player COVID span: does a returning player's pre-gap rating hold up, by how soon they came back?

Returner = has old-spreadsheet (legacy) games and HiveMind-era games.
span = first HiveMind-era game - last legacy game. Groups: span quintiles (Q1 = first 20% back).
A. Regression to the mean: on each returner's first N games back, residual (actual - predicted) for
   their team vs their pre-gap rating. Slope < 0 = high-rated players underperform = regression.
B. Prediction: shrink returners' pre-gap mu by s_group at their first game back; grid over s.
"""
import itertools, json, math, os, sys, warnings
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
from kqtrueskill.harness import block_bootstrap_diff, log_loss
from kqtrueskill.raters import WengLin
from kqtrueskill.stream import load_stream

games, _ = load_stream()
y = np.array([g.blue_won for g in games], float)
t = pd.DatetimeIndex([g.start for g in games])
src = np.array([g.source for g in games])
blocks = np.array([g.session for g in games])
GAP = pd.Timestamp("2021-01-01", tz="UTC")
BASE = dict(sigma0=0.5, sigma0_queen=0.5, tau=0, tau_day=0, k_side=0.01, queen_weight=2,
            legacy_queen_p=0.8, mu_halflife_days=math.inf)

def users(g):
    return [m[0] for m in g.blue.members() + g.gold.members()]

last_pre, first_post, n_pre = {}, {}, defaultdict(int)
for g in games:
    for u in users(g):
        if g.source == "legacy":
            last_pre[u] = g.start; n_pre[u] += 1
        elif u not in first_post and g.start > GAP:
            first_post[u] = g.start
ret = sorted(set(last_pre) & set(first_post))
span = pd.Series({u: (first_post[u] - last_pre[u]).days for u in ret})
back = pd.Series({u: first_post[u] for u in ret})
q = pd.qcut(span.rank(method="first"), 5, labels=[f"Q{i}" for i in range(1, 6)])
print(f"returners: {len(ret)} of {len(first_post)} HiveMind-era players")
print("span days by quintile:\n", span.groupby(q).describe()[["count", "min", "50%", "max"]])
print("first game back by quintile:\n", back.groupby(q).agg(["min", "median", "max"]))
print("corr(span, first-back date) =", round(np.corrcoef(span.values, back.map(lambda x: x.value).values)[0, 1], 3))
print("pre-gap games by quintile (median):", pd.Series(n_pre)[ret].groupby(q).median().to_dict())
grp = q.astype(str).to_dict()

class Shrink(WengLin):
    """At a returner's first post-gap game, scale all their mu by s[group]."""
    def __init__(self, s=None, **kw):
        super().__init__(**kw); self.s = s or {}; self.done = set()
        self.pre = {}  # (u, role) -> pre-gap mu snapshot (after shrink)
    def predict(self, g):
        if g.start > GAP:
            for u in users(g):
                if u in grp and u not in self.done:
                    self.done.add(u)
                    f = self.s.get(grp[u], 1.0)
                    for r in ("queen", "drone", "legacy"):
                        if (u, r) in self.mu:
                            self.mu[(u, r)] *= f
        return super().predict(g)

# ---------- A: residual vs pre-gap rating in first N games back ----------
N_BACK = 20
r = Shrink(**BASE)
recs, seen = [], defaultdict(int)
for i, g in enumerate(games):
    p = r.predict(g)
    if g.start > GAP:
        for team, sign in ((g.blue, 1), (g.gold, -1)):
            for (u, role) in team.members():
                if u in grp and seen[u] < N_BACK:
                    seen[u] += 1
                    k = (u, role) if (u, role) in r.mu else (u, "legacy")
                    pre = r.pre.setdefault((u, role), r.mu.get(k, np.nan))
                    recs.append(dict(u=u, role=role, grp=grp[u], pre=pre, resid=sign * (y[i] - p), source=g.source))
    r.update(g)
A = pd.DataFrame(recs).dropna()
A["pre_z"] = A.groupby("role").pre.transform(lambda s: (s - s.mean()) / s.std())

def slope_ci(d, nb=2000, seed=0):
    rng = np.random.default_rng(seed)
    us = d.u.unique(); by = {u: d[d.u == u] for u in us}
    def sl(x):
        return np.polyfit(x.pre_z, x.resid, 1)[0]
    bs = [sl(pd.concat([by[u] for u in rng.choice(us, len(us))])) for _ in range(nb)]
    return round(sl(d), 4), round(np.percentile(bs, 2.5), 4), round(np.percentile(bs, 97.5), 4), len(us), len(d)

print(f"\nA. residual (win - predicted, team) ~ pre-gap rating z-score, first {N_BACK} games back; slope<0 = regression to mean")
resA = {}
for name, d in [("all returners", A)] + [(gq, A[A.grp == gq]) for gq in sorted(A.grp.unique())] + \
        [("Q1 (first 20% back)", A[A.grp == "Q1"]), ("Q2-Q5", A[A.grp != "Q1"])]:
    resA[name] = slope_ci(d, nb=500)
    print(f"  {name:22s} slope {resA[name][0]:+.4f} [{resA[name][1]:+.4f}, {resA[name][2]:+.4f}]  players {resA[name][3]}  player-games {resA[name][4]}  mean resid {d.resid.mean():+.4f}")
for role in ("queen", "drone"):
    for name, m in (("Q1", A.grp == "Q1"), ("Q2-Q5", A.grp != "Q1")):
        d = A[m & (A.role == role)]
        print(f"  {role:5s} {name:6s} slope", slope_ci(d, nb=300))

# ---------- B: predictive test of group shrinks ----------
S = [1.0, 0.85, 0.7, 0.5]
jobs = [{"Q1": a, **{f"Q{i}": b for i in range(2, 6)}} for a, b in itertools.product(S, S)]
jobs += [{f"Q{i}": s for i, s in zip(range(1, 6), sv)} for sv in ([1, .85, .7, .6, .5], [1, 1, .85, .7, .5])]

def run1(s):
    r = Shrink(s=s, **BASE); p = np.empty(len(games))
    for i, g in enumerate(games):
        p[i] = r.predict(g); r.update(g)
    return log_loss(p, y)

with ProcessPoolExecutor(min(32, len(jobs))) as ex:
    L = list(ex.map(run1, jobs))
ref = L[0]
has_ret = np.array([any(u in grp for u in users(g)) for g in games])
w1 = (t > GAP) & (t < pd.Timestamp("2024-01-01", tz="UTC")) & has_ret
w2 = t >= pd.Timestamp("2023-01-01", tz="UTC")
print(f"\nB. shrink returners' mu at first game back. Windows: 2021-2023 games with a returner (n={w1.sum()}), all 2023+ (n={w2.sum()})")
resB = []
for s, l in zip(jobs, L):
    row = {"s": s}
    for wn, w in (("first_back", w1), ("2023+", w2)):
        d, lo, hi = block_bootstrap_diff(l[w], ref[w], blocks[w])
        row[wn] = (round(float(l[w].mean()), 4), round(d, 4), round(lo, 4), round(hi, 4))
    resB.append(row)
    print(f"  {list(s.values())}  first-back {row['first_back']}   2023+ {row['2023+']}")
Path(sys.argv[1]).write_text(json.dumps({"A": resA, "B": resB}, indent=1, default=str))
sys.stdout.flush(); os._exit(0)
