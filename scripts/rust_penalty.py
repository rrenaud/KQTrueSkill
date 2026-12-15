"""Rust penalty after any long break (not just COVID).

When a (player, role) plays after a gap >= MIN_GAP days, a temporary offset is subtracted from
their mu: r * f(gap), fading by half every h games back (h=inf: never fades, i.e. a one-time cut
that later games must earn back... implemented as a permanent offset that updates don't erase).
f: 'lin' = min(gap, 3y)/1y, 'log' = log2(1 + gap/180d). Offsets are on top of the stored mu, so
updates don't bake them in.
"""
import itertools, json, math, os, sys, warnings
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts")); os.chdir(ROOT)
from kqtrueskill.harness import block_bootstrap_diff, log_loss
from kqtrueskill.raters import WengLin, _key
from kqtrueskill.data import seats
from kqtrueskill.stream import load_stream
from progressive import periods

games, _ = load_stream()
y = np.array([g.blue_won for g in games], float)
t = pd.DatetimeIndex([g.start for g in games])
src = np.array([g.source for g in games])
blocks = np.array([g.session for g in games])
BASE = dict(sigma0=0.5, sigma0_queen=0.5, tau=0, tau_day=0, k_side=0.01, queen_weight=2,
            legacy_queen_p=0.8, mu_halflife_days=math.inf)
MIN_GAP = 60
F = {"lin": lambda d: min(d, 3 * 365) / 365, "log": lambda d: math.log2(1 + d / 180)}


class Rust(WengLin):
    def __init__(self, r=0.0, h=math.inf, f="lin", **kw):
        super().__init__(**kw)
        self.r, self.h, self.f = r, h, F[f]
        self.off0: dict = {}    # key -> offset at return
        self.nback: dict = defaultdict(int)

    def _off(self, k):
        o = self.off0.get(k, 0.0)
        return o if not o or math.isinf(self.h) else o * 0.5 ** (self.nback[k] / self.h)

    def _prior(self, m, day):
        k = _key(m, self.split_roles)
        if self.r and k in self.mu:
            gap = day - self.last_seen[k]
            if gap >= MIN_GAP:  # new break: set a fresh offset (replacing any older one)
                self.off0[k] = self.r * self.f(gap); self.nback[k] = 0
        mu, var = super()._prior(m, day)
        return mu - self._off(k), var

    def update(self, g):
        if not self.r:
            return super().update(g)
        ks = [_key(m, self.split_roles) for team in (g.blue, g.gold) for m in seats(g, team, self.legacy_queen_p)]
        day = self._day(g)
        # offsets in force for this game (computed after _prior may refresh them)
        for team in (g.blue, g.gold):
            for m in seats(g, team, self.legacy_queen_p):
                self._prior(m, day)
        offs = {k: self._off(k) for k in ks}
        super().update(g)
        for k in ks:
            self.mu[k] += offs[k]   # store mu without the offset
            if k in self.off0:
                self.nback[k] += 1


def run1(cfg):
    r = Rust(**cfg, **BASE); p = np.empty(len(games))
    for i, g in enumerate(games):
        p[i] = r.predict(g); r.update(g)
    return log_loss(p, y)


if __name__ == "__main__":
    cfgs = [dict(r=0.0)] + [dict(r=r, h=h, f=f) for r, h, f in itertools.product(
        [0.05, 0.1, 0.2, 0.4, 0.8], [5, 20, math.inf], ["lin", "log"])]
    with ProcessPoolExecutor(32) as ex:
        L = np.stack(list(ex.map(run1, cfgs)))
    ref = L[0]

    # rust exposure: games where someone is within 20 games of returning from a >= 180 d break
    last, nb, exposed = {}, {}, np.zeros(len(games), bool)
    for i, g in enumerate(games):
        d = g.start.timestamp() / 86400
        for u, _ in g.blue.members() + g.gold.members():
            if u in last and d - last[u] >= 180:
                nb[u] = 0
            if u in nb and nb[u] < 20:
                exposed[i] = True; nb[u] += 1
            last[u] = d
    w23 = t >= pd.Timestamp("2023-01-01", tz="UTC")
    wins = {"2023+ logged-in": w23 & (src == "hm"), "2023+ tournament": w23 & (src == "tournament"),
            "2023+ with a player <=20 games back from a 180d+ break": w23 & exposed,
            "2021-22 (COVID return)": (t > pd.Timestamp("2021-01-01", tz="UTC")) & ~w23}
    print("mu sd by role at end (base): see note; window sizes:", {k: int(v.sum()) for k, v in wins.items()})

    rows = []
    for c, l in zip(cfgs, L):
        row = {"cfg": c}
        for wn, w in wins.items():
            d, lo, hi = block_bootstrap_diff(l[w], ref[w], blocks[w])
            row[wn] = (round(d, 4), round(lo, 4), round(hi, 4))
        rows.append(row)
        print(c, " | ".join(f"{k.split(' ')[0]} {k.split(' ')[1] if len(k.split())>1 else ''}: {v[0]:+.4f} [{v[1]:+.4f},{v[2]:+.4f}]" for k, v in list(row.items())[1:]), flush=True)

    # honest: pick the rust config per half-year on the previous 365 days, as progressive.py does
    stitched = np.full(len(games), np.nan); picks = []
    for s, e in periods():
        tu = (t >= s - pd.Timedelta(days=365)) & (t < s); te = (t >= s) & (t < e)
        if tu.any() and te.any():
            b = int(np.argmin(L[:, tu].mean(1))); stitched[te] = L[b, te]; picks.append(cfgs[b])
    print("\nrolling picks:", picks)
    honest = {}
    for wn, w in wins.items():
        m = w & ~np.isnan(stitched)
        if m.any():
            d, lo, hi = block_bootstrap_diff(stitched[m], ref[m], blocks[m])
            honest[wn] = (round(d, 4), round(lo, 4), round(hi, 4))
    print("rolling-selected rust vs none:", honest)
    Path(sys.argv[1]).write_text(json.dumps({"rows": rows, "picks": picks, "honest": honest}, indent=1, default=str))
    sys.stdout.flush(); os._exit(0)
