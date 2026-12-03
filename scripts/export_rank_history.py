"""Plausible monthly rank of the players who spent real time near the top, for the site's "Top 5 over time" page.

Replays the same Weng-Lin queen/drone rater as export_ratings.py and, at the end of every month with games,
ranks each role's pool: players with MIN_GAMES+ games in the role by then who played in the past ACTIVE_DAYS.
A single rank would hide how uncertain it is, so each pool is ranked DRAWS times, each time drawing every
player's skill from N(mu, sigma). A player keeps the same standard-normal draw in every month (common random
numbers), so each draw is one plausible history and the bands don't jitter from month to month.

Shown: players with MIN_MONTHS+ months as a contender (P(rank <= TOP_K) of at least CONTENDER), among months
whose pool has MIN_POOL+ players (top 5 of a dozen proves little). Adding up small chances doesn't qualify:
a drone pool is big and uncertain enough that many players hold a 10-20% chance for years. A stretch of
GAP_MONTHS+ with no games anywhere (COVID) neither counts as time away nor takes up room on the time axis.

    python scripts/export_rank_history.py   # after export_ratings.py
writes results/rank_history.json:
  {role: {"months": [YYYY-MM...], "pool": [size...], "breaks": [[last month before, first month after]...],
          "players": [{"id", "name", "top": expected months in the top TOP_K,
                       "m": [months shown], "q": [[rank quantiles QS...]...], "er": [expected rank (geometric mean)...], "p1": [...], "pk": [...],
                       "sw": [...], "g": [...]}]}}
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import seats  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

MIN_GAMES = 25        # in the role by that month, as the leaderboard asks
ACTIVE_DAYS = 365     # played in the role within this many days of the month end (not counting COVID)
TOP_K, MIN_MONTHS = 5, 6
CONTENDER = 0.4      # a month counts toward MIN_MONTHS when P(rank <= TOP_K) is at least this
MIN_POOL = 20         # months with a smaller pool are left out
DRAWS = 4000
QS = (5, 15, 25, 40, 50, 60, 75, 85, 95)  # nested bands 5-95, 15-85, 25-75, 40-60 and the median
GAP_MONTHS = 6        # stretches this long without games anywhere are cut out of the time axis


def months_between(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:]) - int(a[5:])


def main() -> None:
    final = json.loads(Path("results/ratings.json").read_text())
    params = final["params"]
    names = {(p["id"], p["role"]): p["name"] for p in final["players"]}
    games, _ = load_stream()  # includes 2016-2020 games from the old spreadsheets

    r = WengLin(**params)
    count: Counter = Counter()
    last: dict = {}
    snaps = []  # (month, [(key, mu, sigma, games)])

    def snap(month) -> None:
        end = month.to_timestamp(how="end").tz_localize("UTC").timestamp() / 86400
        rows = []
        for m, n in count.items():
            if m[1] == "legacy" or m[0] <= 0 or n < MIN_GAMES or idle(last[m], end) > ACTIVE_DAYS:
                continue
            mu, var = r._prior(m, end)
            rows.append((m, mu, math.sqrt(var), n))
        snaps.append((str(month), rows))

    # stretches of GAP_MONTHS+ with no games anywhere (COVID) don't count as anyone's time away
    days = sorted(g.start.timestamp() / 86400 for g in games)
    gaps: list = []
    for a, b in zip(days, days[1:]):
        if b - a > 150:
            if gaps and a - gaps[-1][1] < 30:  # one event in Nov 2021 doesn't end the COVID gap
                gaps[-1] = (gaps[-1][0], b)
            else:
                gaps.append((a, b))

    def idle(since: float, end: float) -> float:
        return end - since - sum(max(0.0, min(b, end) - max(a, since)) for a, b in gaps)

    month = None
    for g in games:
        gm = g.start.tz_convert("UTC").tz_localize(None).to_period("M")
        if month is not None and gm != month:
            snap(month)
        month = gm
        r.update(g)
        day = g.start.timestamp() / 86400
        for team in (g.blue, g.gold):
            for m in seats(g, team, r.legacy_queen_p):
                count[m] += 1
                last[m] = day
    snap(month)

    # seat win % on the final reference scale (same as export_ratings.py), for the hover
    est = [r.var[m] for m in r.var if count[m] >= 20 and m[1] != "legacy"]
    c = math.sqrt(2 * (r.w_q ** 2 + 4) * (float(np.median(est)) + r.tau2) + 2 * r.BETA ** 2)
    w = {"queen": r.w_q, "drone": 1.0}

    # a lone month of games between two cut-out gaps (one event in Nov 2021) would be a sliver on the axis: skip it
    ms = [m for m, _ in snaps]
    island = {b for a, b, c in zip(ms, ms[1:], ms[2:]) if months_between(a, b) >= GAP_MONTHS and months_between(b, c) >= GAP_MONTHS}

    rng = np.random.default_rng(20161)
    out = {}
    for role in ("queen", "drone"):
        z: dict = {}
        per: dict = {}  # key -> list of (month index, quantiles, expected rank, p1, pk, sw, games)
        top: Counter = Counter()  # expected months in the top TOP_K
        strong: Counter = Counter()  # months as a contender
        months, pool = [], []
        for mth, rows in snaps:
            rs = [x for x in rows if x[0][1] == role]
            if mth in island or len(rs) < MIN_POOL:  # top 5 of a dozen proves little
                continue
            i = len(months)
            months.append(mth)
            pool.append(len(rs))
            for x in rs:
                if x[0] not in z:
                    z[x[0]] = rng.standard_normal(DRAWS)
            mu = np.array([x[1] for x in rs])
            sg = np.array([x[2] for x in rs])
            skill = mu + sg * np.stack([z[x[0]] for x in rs], 1)
            rank = (-skill).argsort(1).argsort(1) + 1  # DRAWS x players
            qs = np.percentile(rank, QS, axis=0).T
            p1, pk = (rank == 1).mean(0), (rank <= TOP_K).mean(0)
            # expected rank on a log scale (geometric mean): continuous, so lines cross instead of tying,
            # and less dragged by the long tail of an uncertain player than the plain mean
            er = np.exp(np.log(rank).mean(0))
            for j, x in enumerate(rs):
                per.setdefault(x[0], []).append((i, qs[j], er[j], p1[j], pk[j], sigmoid(w[role] * x[1] / c), x[3]))
                top[x[0]] += pk[j]
                strong[x[0]] += pk[j] >= CONTENDER
        keep = [k for k in per if strong[k] >= MIN_MONTHS]
        # rows in order of when each player's time near the top was centred, so eras read top to bottom
        centre = {k: sum(i * pk for i, _, _, _, pk, _, _ in per[k]) / max(1e-9, sum(pk for *_, pk, _, _ in per[k])) for k in keep}
        keep.sort(key=lambda k: centre[k])
        breaks = [[a, b] for a, b in zip(months, months[1:]) if months_between(a, b) >= GAP_MONTHS]
        out[role] = {
            "months": months, "pool": pool, "breaks": breaks, "top_k": TOP_K,
            "players": [{
                "id": k[0], "name": names.get(k, str(k[0])), "top": round(float(top[k]), 1),
                "m": [months[i] for i, *_ in per[k]],
                "q": [[round(float(v), 1) for v in q] for _, q, *_ in per[k]],
                "er": [round(float(v), 2) for _, _, v, *_ in per[k]],
                "p1": [round(float(v), 3) for _, _, _, v, *_ in per[k]],
                "pk": [round(float(v), 3) for *_, v, _, _ in per[k]],
                "sw": [round(float(v), 4) for *_, v, _ in per[k]],
                "g": [int(v) for *_, v in per[k]],
            } for k in keep],
        }
        print(f"{role}: {len(keep)} players, {len(months)} months, breaks {breaks}")
    Path("results/rank_history.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote results/rank_history.json ({Path('results/rank_history.json').stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
