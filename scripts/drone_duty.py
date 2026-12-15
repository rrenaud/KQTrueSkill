"""Drone work and warriors who drone: team-role terms on top of Weng-Lin.

From the event logs (scripts/seat_roles.py), each drone seat in each game has:
  time   share of game time not spent as a warrior
  work   berries deposited or kicked in, and snail distance ridden, each relative to the
         average drone seat (berries / mean berries + snail px / mean snail px)
A player's profile is their average over every earlier HiveMind game with event logs (only
games that started before the one being predicted), shrunk toward the population average
with PRIOR_GAMES pseudo-games. On each team the drone with the most work is the designated
drone; the other three are the warriors. Per side:
  dwork  designated drone's work      dtime  designated drone's time
  wtime  warriors' mean time
The rater adds, to the Weng-Lin logit,  b_dwork * dwork diff - b_dtime * dtime diff
- b_wtime * wtime diff  (blue minus gold), plus an optional penalty
-b_duty * (max(0, t - dwork_blue) - max(0, t - dwork_gold)) for a team with no productive drone.
Terms change predictions only; Weng-Lin's updates are unchanged. Each variant's betas are
tuned per half-year with the production Weng-Lin settings, and 2023+ games are scored as in
scripts/progressive.py. Writes results/drone_duty.md and .json.

    python scripts/drone_duty.py
"""

from __future__ import annotations

import bisect
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.data import read_hivemind  # noqa: E402
from kqtrueskill.grids import production_params  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.raters import RATERS, WengLin, logit, sigmoid  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import evaluate  # noqa: E402

PRIOR_GAMES = 10
VARIANTS = {  # label -> grid of the extra parameters (all zero = plain Weng-Lin, always included)
    "warriors' time": {"b_wtime": [0, 1, 2, 3]},
    "drone work": {"b_dwork": [0, 0.05, 0.1, 0.2, 0.3]},
    "drone work + warriors' time": {"b_dwork": [0, 0.05, 0.1, 0.2], "b_wtime": [0, 1, 2, 3]},
    "drone work + drone time + warriors' time": {"b_dwork": [0, 0.1, 0.2, 0.3, 0.4], "b_dtime": [0, 1, 2, 3, 4],
                                                 "b_wtime": [0, 1, 2, 3, 4]},
    "no productive drone (penalty)": {"b_duty": [0, 0.25, 0.5, 1], "threshold": [0.5, 1, 1.5, 2]},
}


class WengLinTeamRoles(WengLin):
    """feats[game id] = {"blue": {"dwork", "dtime", "wtime"}, "gold": {...}}."""

    def __init__(self, feats: dict, b_dwork: float = 0.0, b_dtime: float = 0.0, b_wtime: float = 0.0,
                 b_duty: float = 0.0, threshold: float = 1.0, **kw):
        super().__init__(**kw)
        self.feats, self.t, self.b_duty = feats, threshold, b_duty
        self.b = {"dwork": b_dwork, "dtime": -b_dtime, "wtime": -b_wtime}  # more warrior time is better

    def predict(self, g) -> float:
        p = super().predict(g)
        f = self.feats.get(g.id)
        if f is None or not (any(self.b.values()) or self.b_duty):
            return p
        z = sum(b * (f["blue"][k] - f["gold"][k]) for k, b in self.b.items() if b)
        if self.b_duty:
            z -= self.b_duty * (max(0.0, self.t - f["blue"]["dwork"]) - max(0.0, self.t - f["gold"]["dwork"]))
        return sigmoid(logit(min(max(p, 1e-9), 1 - 1e-9)) + z)


RATERS["WengLinTeamRoles"] = WengLinTeamRoles


def profiles():
    """(user -> (sorted start times, cumulative sums per metric)), population means per drone seat."""
    sr = pd.read_parquet("results/seat_roles.parquet")
    sr = sr[sr.game_s > 60].copy()
    sr["time"] = 1 - (sr.sw_s + sr.vw_s) / sr.game_s
    sr["berries_all"] = sr.berries + sr.berries_kicked
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"]).dropna()
    g = read_hivemind("game.csv", usecols=["id", "start_time"]).rename(columns={"id": "game_id"})
    start = pd.to_datetime(g.start_time, utc=True, format="mixed")
    g["ts"] = (start - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(seconds=1)  # whatever the datetime unit
    m = sr.merge(ug, on=["game_id", "position_id"]).merge(g[["game_id", "ts"]], on="game_id")
    cols = ("time", "berries_all", "snail_px")
    mean = {c: float(m[c].mean()) for c in cols}
    out = {}
    for u, d in m.sort_values("ts").groupby("user_id"):
        out[int(u)] = (d.ts.to_numpy(), {c: np.concatenate([[0.0], np.cumsum(d[c].to_numpy())]) for c in cols})
    return out, mean


def team_features(games, prof, mean) -> dict:
    def player(u: int, ts: int) -> dict:
        if u > 0 and u in prof:
            times, cs = prof[u]
            n = bisect.bisect_left(times, ts)
            v = {c: (cs[c][n] + PRIOR_GAMES * mean[c]) / (n + PRIOR_GAMES) for c in mean}
        else:
            v = dict(mean)
        return {"time": v["time"], "work": v["berries_all"] / mean["berries_all"] + v["snail_px"] / mean["snail_px"]}

    feats = {}
    for g in games:
        if g.source == "legacy":
            continue
        ts, f = int(g.start.timestamp()), {}
        for side, team in (("blue", g.blue), ("gold", g.gold)):
            ps = [player(u, ts) for u in team.drones]
            i = max(range(4), key=lambda j: ps[j]["work"])
            rest = [ps[j] for j in range(4) if j != i]
            f[side] = {"dwork": ps[i]["work"], "dtime": ps[i]["time"], "wtime": float(np.mean([r["time"] for r in rest]))}
        feats[g.id] = f
    return feats


def main() -> None:
    games, _ = load_stream()
    prof, mean = profiles()
    feats = team_features(games, prof, mean)
    base = {k: [v] for k, v in production_params().items() if not k.startswith("b_")} | {"feats": [feats]}  # no production role terms
    raters = [("Weng-Lin", "WengLinTeamRoles", base)] + [
        (label, "WengLinTeamRoles", base | grid) for label, grid in VARIANTS.items()]
    rows, stitched = evaluate(games, raters)

    y = np.array([g.blue_won for g in games], float)
    src = np.array([g.source for g in games])
    blocks = np.array([g.session for g in games])
    ref = stitched["Weng-Lin"]
    scored = ~np.isnan(ref)
    lines = ["# Drone work and warriors who drone (log loss in bits, 2023+)", "",
             f"Averages per drone seat: {mean['time']:.2f} of game time not as a warrior, {mean['berries_all']:.2f} "
             f"berries, {mean['snail_px']:.0f} px of snail. Drone work = berries and snail relative to those averages "
             "(1 = average). Each variant's betas are tuned per half-year; production Weng-Lin otherwise.", "",
             "| Variant | Games | n | Weng-Lin | With terms | Δ [95% CI] |", "|---|---|---|---|---|---|"]
    summary = {}
    for label in VARIANTS:
        p = stitched[label]
        for name, m in (("logged-in", scored & (src == "hm")), ("tournament", scored & (src == "tournament"))):
            a, b = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
            summary[f"{label} | {name}"] = {"n": int(m.sum()), "base": float(b.mean()), "with": float(a.mean()),
                                            "d": d, "lo": lo, "hi": hi}
            lines.append(f"| {label} | {name} | {m.sum():,} | {b.mean():.4f} | {a.mean():.4f} | "
                         f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}] |")
    df = pd.DataFrame(rows)
    chosen = {}
    for label, grid in VARIANTS.items():
        c = df[(df.rater == label) & (df.source == "tournament")]
        chosen[label] = [{"period": r.period, **{k: r.params.get(k) for k in grid}} for r in c.itertuples()]
        lines += ["", f"{label}, chosen per half-year: " + "; ".join(
            f"{x['period']} " + ", ".join(f"{k}={x[k]}" for k in grid) for x in chosen[label])]
    dw = np.array([f[s]["dwork"] for f in feats.values() for s in ("blue", "gold")])
    wt = np.array([f[s]["wtime"] for f in feats.values() for s in ("blue", "gold")])
    lines += ["", f"Designated drone's work: median {np.median(dw):.2f}, middle half {np.percentile(dw, 25):.2f}–"
              f"{np.percentile(dw, 75):.2f}. Warriors' time not as a warrior: median {np.median(wt):.2f}, middle half "
              f"{np.percentile(wt, 25):.2f}–{np.percentile(wt, 75):.2f}."]
    Path("results/drone_duty.md").write_text("\n".join(lines) + "\n")
    Path("results/drone_duty.json").write_text(json.dumps({"summary": summary, "chosen": chosen, "means": mean}, indent=1))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
