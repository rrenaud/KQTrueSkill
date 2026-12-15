"""Fetch HiveMind's per-game stats for rated games, cached and rate limited (2 requests/s).

Order: rated games (results/games.json) newest first, then the slim snapshot's other kept
games (8+ logins, data/hivemind_slim/game.parquet) newest first. Games already in the committed
data/game_stats/ tables are skipped, so a new session continues where the last one stopped even
without the cache. See kqtrueskill/fetch/game_stats.py for the endpoint and the tables.

    python scripts/fetch_game_stats.py --max-games 20            # smoke test
    python scripts/fetch_game_stats.py --every 500 --git-commit  # long run, commit+push each 500
    python scripts/fetch_game_stats.py --git-commit --also-push master  # ... and fast-forward master
    python scripts/fetch_game_stats.py --condense-only            # rebuild tables from the cache

About 2 hours for the ~17,600 rated games, ~5 more for the other kept games.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.fetch import game_stats  # noqa: E402
from kqtrueskill.fetch.kqcache import Cache  # noqa: E402
from kqtrueskill.paths import HIVEMIND_SLIM_DIR, SHEETS_DIR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def targets(rated_only: bool) -> list[int]:
    # fully known lineups first; games with empty seats (source "partial") wait with the snapshot's other games
    rated = sorted({g["id"] for g in json.load(open(ROOT / "results/games.json"))
                    if g["id"] > 0 and g["source"] != "partial"}, reverse=True)
    if rated_only:
        return rated
    import pandas as pd

    kept = pd.read_parquet(HIVEMIND_SLIM_DIR / "game.parquet", columns=["id"]).id
    seen = set(rated)
    return rated + sorted((int(g) for g in kept if g not in seen), reverse=True)


def git_commit(n: int, also_push: list[str]) -> None:
    """Commit and push data/game_stats only. A failure (say, another git command holding the
    index lock) is reported and left for the next batch, never fatal to a long fetch."""
    paths = ["data/game_stats"]
    try:
        subprocess.run(["git", "add", *paths], cwd=ROOT, check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet", "--", *paths], cwd=ROOT).returncode == 0:
            return
        subprocess.run(["git", "commit", "-q", "-m", f"Game stats: {n} games from HiveMind's stats endpoint",
                        "--", *paths], cwd=ROOT, check=True)
    except subprocess.CalledProcessError as e:
        print(f"commit failed, retrying next batch: {e}", flush=True)
        return
    for ref in ["HEAD"] + [f"HEAD:{b}" for b in also_push]:
        for wait in (0, 5, 20, 60):
            time.sleep(wait)
            if subprocess.run(["git", "push", "-q", "origin", ref], cwd=ROOT).returncode == 0:
                break
        else:  # e.g. the other branch moved on: leave it to a merge
            print(f"push of {ref} failed; committed locally", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheets-dir", type=Path, default=SHEETS_DIR)
    ap.add_argument("--max-games", type=int)
    ap.add_argument("--rated-only", action="store_true", help="skip the slim snapshot's unrated games")
    ap.add_argument("--every", type=int, default=500, help="condense (and commit) after this many fetches")
    ap.add_argument("--git-commit", action="store_true", help="commit and push data/game_stats after each batch")
    ap.add_argument("--also-push", action="append", default=[], metavar="BRANCH",
                    help="with --git-commit, also push each batch to this branch (fast-forward only)")
    ap.add_argument("--condense-only", action="store_true")
    args = ap.parse_args()

    c = Cache(args.sheets_dir)

    def batch() -> None:
        counts = game_stats.condense(c)
        if args.git_commit:
            git_commit(counts["games"], args.also_push)

    if args.condense_only:
        batch()
        return
    ids = targets(args.rated_only)
    n = game_stats.fetch_games(c, ids, game_stats.done_ids(), args.max_games, args.every, batch)
    print(f"fetched {n} games; {c.requests['kqhivemind.com']} requests", flush=True)


if __name__ == "__main__":
    main()
