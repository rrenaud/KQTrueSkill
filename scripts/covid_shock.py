"""(1) Fixed settings vs per-half-year re-tuning. (2) A one-time COVID shock at the 2020-22 gap."""
import itertools, json, math, os, sys, warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts")); os.chdir(ROOT)
from kqtrueskill.grids import FULL
from kqtrueskill.harness import block_bootstrap_diff, log_loss, run_grids
from kqtrueskill.raters import WengLin
from kqtrueskill.stream import load_stream
from progressive import periods

games, _ = load_stream()
y = np.array([g.blue_won for g in games], float)
t = pd.DatetimeIndex([g.start for g in games])
src = np.array([g.source for g in games])
blocks = np.array([g.session for g in games])
T2023 = pd.Timestamp("2023-01-01", tz="UTC")
y2022 = (t >= pd.Timestamp("2021-01-01", tz="UTC")) & (t < T2023)

def cmp(a, b, mask):
    out = {}
    for s in ("hm", "tournament"):
        m = mask & (src == s)
        d, lo, hi = block_bootstrap_diff(a[m], b[m], blocks[m])
        out[s] = (round(float(a[m].mean()), 4), round(d, 4), round(lo, 4), round(hi, 4), int(m.sum()))
    return out

# ---------- (1) constant settings ----------
grid = next(g for l, n, g in FULL if l == "Weng-Lin, queen/drone split")
configs, preds = run_grids([("WengLin", grid, games)])[0]
losses = np.stack([log_loss(p, y) for p in preds]).astype(np.float32); del preds
pers = [((t >= s - pd.Timedelta(days=365)) & (t < s), (t >= s) & (t < e)) for s, e in periods()]
pers = [(a, b) for a, b in pers if a.any() and b.any()]
rolling = np.full(len(games), np.nan)
for tu, te in pers:
    rolling[te] = losses[int(np.argmin(losses[:, tu].mean(1))), te]
scored = ~np.isnan(rolling)
def idx(**kw):
    return next(i for i, c in enumerate(configs) if all(c[k] == v for k, v in kw.items()))
cands = {
    "frozen: picked on 2022 (first window)": int(np.argmin(losses[:, pers[0][0]].mean(1))),
    "frozen: picked on all pre-2023 HiveMind-era games": int(np.argmin(losses[:, (t < T2023) & (src != "legacy") & (t > pd.Timestamp('2021-01-01', tz='UTC'))].mean(1))),
    "hand default (s0 .5, sq .5, tau 0, tau_day 0, qw 2, side .01, lqp .8, no decay)": idx(
        sigma0=0.5, sigma0_queen=0.5, tau=0, tau_day=0, queen_weight=2, k_side=0.01, legacy_queen_p=0.8,
        mu_halflife_days=math.inf),
    "current production (latest pick)": None,
}
res1 = {}
last_pick = int(np.argmin(losses[:, pers[-1][0]].mean(1)))
cands["current production (latest pick)"] = last_pick
for name, i in cands.items():
    res1[name] = {"params": configs[i], **cmp(losses[i], rolling, scored)}
print(json.dumps(res1, indent=1, default=str), flush=True)

# ---------- (2) COVID shock ----------
GAP = pd.Timestamp("2021-01-01", tz="UTC").timestamp() / 86400

class Covid(WengLin):
    def __init__(self, c=0.0, s=1.0, **kw):
        super().__init__(**kw); self.c2, self.s, self.done = c * c, s, False
    def _shock(self, g):
        if not self.done and self._day(g) > GAP:
            self.done = True
            for k in self.mu:
                self.mu[k] *= self.s
                self.var[k] += self.c2
    def predict(self, g):
        self._shock(g); return super().predict(g)

BASE = dict(sigma0=0.5, sigma0_queen=0.5, tau=0, k_side=0.01, queen_weight=2, legacy_queen_p=0.8)
SHOCKS = [(0, 1), (0.25, 1), (0.5, 1), (1.0, 1), (0, 0.75), (0, 0.5), (0.5, 0.75), (0.5, 0.5)]
BG = [dict(tau_day=0, mu_halflife_days=math.inf), dict(tau_day=0.01, mu_halflife_days=math.inf),
      dict(tau_day=0, mu_halflife_days=1460), dict(tau_day=0.01, mu_halflife_days=1460)]

def run1(args):
    bg, (c, s) = args
    r = Covid(c=c, s=s, **BASE, **bg)
    p = np.empty(len(games))
    for i, g in enumerate(games):
        p[i] = r.predict(g); r.update(g)
    return log_loss(p, y)

jobs = list(itertools.product(range(len(BG)), SHOCKS))
with ProcessPoolExecutor(32) as ex:
    out = list(ex.map(run1, [(BG[b], sh) for b, sh in jobs]))
L = dict(zip(jobs, out))
ref = L[(0, (0, 1))]
res2 = []
for (b, (c, s)), l in L.items():
    res2.append({"tau_day": BG[b]["tau_day"], "halflife": BG[b]["mu_halflife_days"], "var_bump_sd": c, "mu_scale": s,
                 "2021-22": cmp(l, ref, y2022), "2023+": cmp(l, ref, scored)})
    print(res2[-1], flush=True)
Path(sys.argv[1]).write_text(json.dumps({"constant": res1, "covid": res2}, indent=1, default=str))
os._exit(0)
