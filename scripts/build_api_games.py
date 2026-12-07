"""Turn cached HiveMind API games into export-shaped supplement files.

The HiveMind export (KQ_hivemind_data) stops at 2026-01-15. Later games are cached
by kq_tournament_sheets/scripts/fetch_match_games.py (per tournament match,
cache/hivemind/games_by_match/) and fetch_recent_games.py (every game, from the game
list's pages, cache/hivemind/games_page/). This writes them as
data/hivemind_api/game.csv and usergame.csv, with the export's columns, so every
loader that uses data.read_hivemind sees them. Team names come from the match
(teams never switch colors within a match), and sign-in names from each user's
most common export or roster name. "After the export" and the export's names come from the slim
snapshot's manifest and tables in fast mode (kqtrueskill/hivemind.py).

Also writes data/hivemind_api/play_session.csv (game_id, position_id, play_session) for every cached
sign-in: the id of the sign-in a login comes from, which carries over from game to game until the player
signs out (kqtrueskill/sets.py uses it to split sets). --sessions-only writes just that file, leaving the
supplement (and so the rated games) as they are.

    python scripts/build_api_games.py
    python scripts/build_api_games.py --sessions-only
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import SUPPLEMENT_DIR  # noqa: E402
from kqtrueskill.hivemind import export_names  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR  # noqa: E402

CACHE = DEFAULT_SHEETS_DIR / "cache" / "hivemind"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions-only", action="store_true", help="write only play_session.csv")
    args = ap.parse_args()
    export_max, names = export_names()  # only games after the export
    teams = {}
    for f in sorted((CACHE / "matches_by_tournament").glob("*.json")):
        for m in json.loads(f.read_text()) or []:
            b, g = m.get("blue_team_info") or {}, m.get("gold_team_info") or {}
            teams[int(m["id"])] = (b.get("name"), g.get("name"))

    for p in json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/player.json")):
        if p["user"]:
            names.setdefault(int(p["user"]), p["name"])

    def cached_games():
        """Every cached API game: per tournament match, and from the full game-list pages."""
        for f in sorted((CACHE / "games_by_match").glob("*.json")):
            data = json.loads(f.read_text())
            if isinstance(data, list):
                yield from data
        for f in sorted((CACHE / "games_page").glob("*.json")):
            data = json.loads(f.read_text())
            if isinstance(data, dict):
                yield from data.get("results", [])

    games, seats, seen, sessions = [], [], set(), {}
    for g in cached_games():
        gid = int(g["id"])
        for u in g.get("users") or []:
            if u.get("user") and u.get("play_session") is not None:
                sessions[gid, int(u["player_id"])] = int(u["play_session"])
        if gid in seen or gid <= export_max or g.get("status") != "complete" \
                or g.get("winning_team") not in ("blue", "gold"):
            continue
        seen.add(gid)
        match = int(g["tournament_match"]) if str(g.get("tournament_match") or "None") != "None" else None
        blue, gold = teams.get(match, (None, None)) if match else (None, None)
        cab = g.get("cabinet") or {}
        games.append({
            "id": gid, "start_time": g["start_time"], "end_time": g["end_time"],
            "win_condition": g.get("win_condition"), "winning_team": g["winning_team"],
            "map_name": "map_" + str(g.get("map_name", "")).lower().replace(" ", "_"),
            "player_count": g.get("player_count"), "cabinet_id": cab.get("id"), "cabinet_name": cab.get("name"),
            "tournament_match_id": match, "blue_team": blue, "gold_team": gold,
        })
        for u in g.get("users") or []:
            if u.get("user"):
                seats.append({"id": u["id"], "game_id": gid, "position_id": u["player_id"],
                              "user_id": u["user"], "name": names.get(int(u["user"]), ""), "scene": ""})
    SUPPLEMENT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([(g, p, s) for (g, p), s in sorted(sessions.items())],
                 columns=["game_id", "position_id", "play_session"]).to_csv(SUPPLEMENT_DIR / "play_session.csv", index=False)
    print(f"wrote {SUPPLEMENT_DIR / 'play_session.csv'}: {len(sessions)} sign-ins with a play session")
    if args.sessions_only:
        return
    gdf = pd.DataFrame(games).drop_duplicates("id")
    gdf.to_csv(SUPPLEMENT_DIR / "game.csv", index=False)
    pd.DataFrame(seats).drop_duplicates("id").to_csv(SUPPLEMENT_DIR / "usergame.csv", index=False)
    span = f"{gdf.start_time.min()[:10]} to {gdf.start_time.max()[:10]}" if len(gdf) else "none"
    print(f"wrote {SUPPLEMENT_DIR}: {len(gdf)} games ({span}), {len(seats)} sign-ins")


if __name__ == "__main__":
    main()
