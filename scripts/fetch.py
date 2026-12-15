"""The refresh's `fetch` stage: bring the tournament-sheets cache up to date (kqtrueskill/fetch/).

In order, each step picking up where the cache ends:
  1. games: every HiveMind game past the newest cached game page (cache/hivemind/games_page/)
  2. tournaments: the whole tournament list (hivemind/raw/raw_tournaments_*.json)
  3. rosters: players and teams of active, upcoming, recent (--recent-days) and new tournaments,
     plus older ones the site's data check flags (results/roster_recheck.json, --recheck-max per run),
     merged into hivemind/raw/{player,team}.json
  4. tables: hivemind/tournaments.csv and rosters.csv
  5. matches: tournaments up to today whose match list isn't final (cache/hivemind/matches_by_tournament/)
  6. challonge: brackets those matches link to, then challonge/matches.csv from the cache
  7. placements: challonge/placements.csv
  (8. --match-games: games per tournament match, cache/hivemind/games_by_match/; the game pages
      already hold them)
Standard library only; at most 2 requests/s to HiveMind and 1 per 3 s to Challonge.

    python scripts/fetch.py --max-pages 2 --limit 2   # smoke test
    python scripts/fetch.py
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.fetch import challonge, hivemind  # noqa: E402
from kqtrueskill.fetch.kqcache import Cache  # noqa: E402
from kqtrueskill.paths import SHEETS_DIR  # noqa: E402


RECHECK = Path(__file__).resolve().parents[1] / "results/roster_recheck.json"  # scripts/export_data_check.py


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheets-dir", type=Path, default=SHEETS_DIR)
    ap.add_argument("--max-pages", type=int, help="read at most this many new game pages")
    ap.add_argument("--after-id", type=int, help="start after this game id instead of the newest cached page")
    ap.add_argument("--limit", type=int, help="(re)fetch at most this many tournaments' rosters and matches")
    ap.add_argument("--recent-days", type=int, default=hivemind.RECENT_DAYS,
                    help="refetch rosters of tournaments this recent (default %(default)s) until final")
    ap.add_argument("--full-rosters", action="store_true", help="refetch every tournament's roster (~2,000 requests; repairs the old whole-list files)")
    ap.add_argument("--match-games", action="store_true", help="also cache games per tournament match")
    ap.add_argument("--skip-games", action="store_true")
    ap.add_argument("--recheck-max", type=int, default=hivemind.RECHECK_MAX,
                    help="recheck at most this many older rosters listed by the data check")
    ap.add_argument("--skip-challonge", action="store_true", help="no Challonge requests (still rebuilds CSVs)")
    args = ap.parse_args()

    c = Cache(args.sheets_dir)
    today = date.today()
    t0 = time.time()
    print(f"fetch into {args.sheets_dir}", flush=True)
    if not args.skip_games:
        hivemind.fetch_games(c, after_id=args.after_id, max_pages=args.max_pages)
    tours, new = hivemind.fetch_tournaments(c)
    recheck = RECHECK.exists() and json.loads(RECHECK.read_text()) or []
    hivemind.fetch_rosters(c, tours, new, today, args.recent_days, args.limit, args.full_rosters,
                           recheck=recheck, recheck_max=args.recheck_max)
    hivemind.write_tables(c, today)
    tids = hivemind.fetch_matches(c, tours, today, args.limit)
    if not args.skip_challonge:
        challonge.fetch_brackets(c, tids, tours, today)
    challonge.write_matches(c)
    challonge.write_placements(c)
    if args.match_games:
        hivemind.fetch_match_games(c, tids)
    reqs = ", ".join(f"{n} {h}" for h, n in sorted(c.requests.items())) or "none"
    print(f"fetch done in {time.time() - t0:.0f}s; requests: {reqs}", flush=True)


if __name__ == "__main__":
    main()
