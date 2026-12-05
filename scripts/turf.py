"""On someone else's turf: games where most, but not all, of the 10 players are local to the venue.

The venue's scene is a tournament's host scene, or for casual play the cabinet's scene (the scene
most of its casual players claim, as kqtrueskill/scenes.py places home play). Each player's scene
is their home on that day from scene_timeline (slow to change; built from all play, so a little
hindsight). A game is a turf game when 6-9 of the 10 seats are local; the feature is
locals on blue minus locals on gold. Reports how often that happens, and what it is worth on top
of Weng-Lin's pregame logit (one-parameter logistic regression with the logit as an offset,
95% bootstrap over cabinet-days). Writes results/turf.md.

    KQ_CORPUS=1 KQ_DATA_ROOT=.. python scripts/turf.py
"""

from __future__ import annotations

import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.grids import latest_params  # noqa: E402
from kqtrueskill.harness import log_loss  # noqa: E402
from kqtrueskill.raters import WengLin, logit  # noqa: E402
from kqtrueskill.scenes import HOST_SCENE, MIN_CAB_DAYS, scene_on, scene_timeline  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, display_names, is_anonymous, scene_plays  # noqa: E402


def cabinet_scenes(plays, hm) -> dict[str, str]:
    """As kqtrueskill.scenes.home_play: the scene most of a cabinet's casual player-days claim."""
    votes, seen = defaultdict(Counter), set()
    for p in plays:
        if not p.event:
            for u in p.ids:
                if hm.get(u) and (u, p.cabinet, p.day) not in seen:
                    seen.add((u, p.cabinet, p.day))
                    votes[p.cabinet][hm[u]] += 1
    return {c: v.most_common(1)[0][0] for c, v in votes.items() if sum(v.values()) >= MIN_CAB_DAYS}


def fit_offset(x, off, y, iters=25):
    """MLE of b in P(y) = sigmoid(off + b x)."""
    b = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(off + b * x)))
        g, h = (x * (y - p)).sum(), (x * x * p * (1 - p)).sum()
        if h <= 0:
            break
        b += g / h
    return b


def main() -> None:
    games, stats = load_stream()
    plays = [p for p in scene_plays(games, stats) if p.cabinet and not p.cabinet.startswith("legacy:")]
    hm = display_names()[1]
    timeline = scene_timeline(plays, hm)
    cab = cabinet_scenes(plays, hm)
    t = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id")
    host = t.scene.fillna("").to_dict()

    wl = WengLin(**latest_params())
    rows = []
    for g in games:
        p = wl.predict(g)
        wl.update(g)
        if g.source == "legacy":
            continue
        tour = stats.tournament_of.get(g.id)
        venue = HOST_SCENE.get(host.get(tour, "")) if tour else cab.get(g.cabinet)
        day = g.start.tz_convert("America/Los_Angeles").date()
        local, known = {}, 0
        for side, tm in (("blue", g.blue), ("gold", g.gold)):
            sc = [None if is_anonymous(u) else scene_on(timeline, u, day) for u in (tm.queen, *tm.drones)]
            known += sum(s is not None for s in sc)
            local[side] = sum(s == venue for s in sc) if venue else 0
            local[f"{side}_q"] = float(sc[0] == venue) if venue else 0.0
        rows.append({"id": g.id, "year": g.start.year, "source": g.source, "venue": venue, "known": known,
                     "blue": local["blue"], "gold": local["gold"], "blue_q": local["blue_q"], "gold_q": local["gold_q"],
                     "wl": logit(min(max(p, 1e-9), 1 - 1e-9)), "y": float(g.blue_won), "session": g.session,
                     "event": bool(tour)})
    df = pd.DataFrame(rows)
    df["n_local"] = df.blue + df.gold
    df["diff"] = df.blue - df.gold
    df["turf"] = df.venue.notna() & df.n_local.between(6, 9)

    L = ["# On someone else's turf", "",
         "A turf game: 6–9 of the 10 seats are players whose home scene is the venue's (tournament host, or the "
         "cabinet's scene for casual play). Rated non-legacy games.", ""]
    L += ["| Games | n | Venue known | All 10 local | 6–9 local (turf) | ≤5 local | Turf with uneven sides |",
          "|---|---|---|---|---|---|---|"]
    for name, m in (("all", np.ones(len(df), bool)), ("logged-in casual", (df.source == "hm") & ~df.event),
                    ("tournament", df.event)):
        d = df[m]
        v = d.venue.notna()
        L.append(f"| {name} | {len(d):,} | {v.mean():.0%} | {(v & (d.n_local == 10)).mean():.1%} | "
                 f"{d.turf.mean():.1%} ({d.turf.sum():,}) | {(v & (d.n_local <= 5)).mean():.1%} | "
                 f"{(d.turf & (d['diff'] != 0)).mean():.1%} ({(d.turf & (d['diff'] != 0)).sum():,}) |")

    tg = df[df.turf]
    L += ["", "## Turf games by year", "", "| Year | Turf games | Share of rated games | Of which tournament |",
          "|---|---|---|---|"]
    for yr, d in df.groupby("year"):
        L.append(f"| {yr} | {d.turf.sum():,} | {d.turf.mean():.1%} | {d[d.turf].event.mean() if d.turf.any() else 0:.0%} |")
    L += ["", "## How the locals split in turf games (more-local side vs less-local side)", "",
          "| Split | Games | Share |", "|---|---|---|"]
    split = Counter(tuple(sorted((a, b), reverse=True)) for a, b in zip(tg.blue, tg.gold))
    for (a, b), n in sorted(split.items(), key=lambda kv: -kv[1])[:12]:
        L.append(f"| {a}–{b} | {n:,} | {n / len(tg):.0%} |")
    L += ["", "Turf venues: " + ", ".join(f"{k} {v:,}" for k, v in tg.venue.value_counts().head(10).items())]

    # effect on top of Weng-Lin
    L += ["", "## Worth on top of Weng-Lin", "",
          "b in P(blue) = sigmoid(Weng-Lin logit + b × x), fit over the games listed; logit units "
          "(0.1 ≈ 2.5 points of win probability in an even game). Positive = the more-local team does better than "
          "its ratings say. 95% bootstrap over cabinet-days.", "",
          "| Feature | Games | n | b [95% CI] | Mean pred. Weng-Lin vs actual, more-local side |", "|---|---|---|---|---|"]
    rng = np.random.default_rng(0)
    feats = {"locals, blue minus gold": "diff", "sign of that (more-local team)": "sign", "local queen, blue minus gold": "qdiff"}
    df["sign"] = np.sign(df["diff"])
    df["qdiff"] = df.blue_q - df.gold_q
    for fname, col in feats.items():
        for gname, m in (("turf, all", df.turf), ("turf, tournament", df.turf & df.event),
                         ("turf, casual", df.turf & ~df.event), ("any venue known", df.venue.notna())):
            d = df[m & (df[col] != 0)]
            if len(d) < 30:
                continue
            x, off, y = d[col].to_numpy(float), d.wl.to_numpy(), d.y.to_numpy()
            b = fit_offset(x, off, y)
            sess = d.session.to_numpy()
            groups = pd.Series(np.arange(len(d))).groupby(sess).apply(list).tolist()
            bs = []
            for _ in range(500):
                idx = np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])
                bs.append(fit_offset(x[idx], off[idx], y[idx]))
            lo, hi = np.percentile(bs, [2.5, 97.5])
            s = np.sign(x)
            pred = np.where(s > 0, 1 / (1 + np.exp(-off)), 1 / (1 + np.exp(off)))
            act = np.where(s > 0, y, 1 - y)
            L.append(f"| {fname} | {gname} | {len(d):,} | {b:+.3f} [{lo:+.3f}, {hi:+.3f}] | "
                     f"{pred.mean():.1%} vs {act.mean():.1%} |")
    Path("results/turf.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
