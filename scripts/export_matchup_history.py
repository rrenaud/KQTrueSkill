"""Every player's rating by day, for the site's Matchup page ("Use ratings at the time").

Replays the same Weng-Lin queen/drone rater as export_ratings.py over the same game stream (the
committed corpus is enough) and, at the end of each day (Pacific), records (day, mu, sigma, games)
for every (player, role) that played that day: queen, drone, and the one-rating "legacy" role that
seeds a player's first queen or drone rating. Unlike player_history.json it keeps every player, so
the page can reproduce the rater's pregame forecast for any lineup.

    python scripts/export_matchup_history.py   # after export_ratings.py
writes results/matchup_history.json: {"params": {...}, "ratings": {"id:role": [day, mu, sigma, games, ...]}},
day = days since 1970-01-01.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kqtrueskill.data import seats  # noqa: E402
from kqtrueskill.raters import WengLin, _key  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tournament import is_anonymous  # noqa: E402

EPOCH = date(1970, 1, 1)


def main() -> None:
    params = json.loads((ROOT / "results/ratings.json").read_text())["params"]
    games, _ = load_stream()
    r = WengLin(**params)
    count: Counter = Counter()
    out: dict[str, list] = {}
    played: set = set()

    def close_day(day: str) -> None:
        dnum = (date.fromisoformat(day) - EPOCH).days
        for m in played:
            out.setdefault(f"{m[0]}:{m[1]}", []).extend(
                [dnum, round(r.mu[m], 4), round(math.sqrt(r.var[m]), 4), count[m]])
        played.clear()

    cur = None
    for g in games:
        day = g.start.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d")
        if day != cur and cur is not None:
            close_day(cur)
        cur = day
        r.update(g)
        for team in (g.blue, g.gold):
            for m in seats(g, team, r.legacy_queen_p):
                k = _key(m, r.split_roles)
                if not is_anonymous(k[0]):
                    count[k] += 1
                    played.add(k)
    close_day(cur)
    path = ROOT / "results/matchup_history.json"
    path.write_text(json.dumps({"params": params, "ratings": out}, separators=(",", ":")))
    print(f"wrote {path}: {len(out)} (player, role), {sum(len(v) for v in out.values()) // 4} rows")


if __name__ == "__main__":
    main()
