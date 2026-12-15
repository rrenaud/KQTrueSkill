"""Show how one player's games flow through lineup inference: kept, and in which role, or why dropped.

    python scripts/trace_player.py 1622
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import DEFAULT_DATA_DIR, load_games, read_hivemind  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, hivemind_players, load_tournament_games  # noqa: E402


def main() -> None:
    uid = int(sys.argv[1])
    hm = load_games()
    tourn, stats = load_tournament_games()
    used = {g.id: g for g in hm}
    used.update({g.id: g for g in tourn if g.id not in used})
    roles = Counter()
    for g in used.values():
        for team in (g.blue, g.gold):
            if team.queen == uid:
                roles["queen"] += 1
            elif uid in team.drones:
                roles["drone"] += 1
    print(f"user {uid} in rated games: {dict(roles)}")

    ug = read_hivemind("usergame.csv").dropna(subset=["user_id"])
    mine = ug[ug.user_id.astype(int) == uid]
    print(f"logins: {len(mine)} ({mine.position_id.isin([1, 2]).sum()} at queen)")

    # tournament games of every team this user is rostered on
    players = hivemind_players()
    teams = {int(p["team"]) for p in players if p["user"] == uid and p["team"] is not None}
    teamnames = {int(t["id"]): t["name"] for t in json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/team.json"))}
    print(f"rostered on {len(teams)} teams: {sorted(teamnames.get(t, t) for t in teams)}")
    g = read_hivemind("game.csv", usecols=["id", "blue_team", "gold_team", "tournament_match_id"])
    names = {teamnames[t].strip().lower() for t in teams if t in teamnames}
    cand = g[g.tournament_match_id.notna() & (g.blue_team.str.strip().str.lower().isin(names)
                                              | g.gold_team.str.strip().str.lower().isin(names))]
    fate = Counter()
    for gid in cand.id:
        if gid in used:
            gm = used[gid]
            fate["kept: queen" if uid in (gm.blue.queen, gm.gold.queen) else
                 "kept: drone" if uid in gm.blue.drones + gm.gold.drones else "kept: not in lineup"] += 1
        else:
            failed = stats.dropped_games.get(int(gid))
            if failed is None:
                fate["dropped: no unique tournament match"] += 1
            else:
                own = [why for team, why in failed if team in teams]
                fate[f"dropped: own side {own[0]}" if own else
                     f"dropped: opponent {failed[0][1]}"] += 1
    print(f"tournament games for teams with those names: {len(cand)}")
    for k, v in fate.most_common():
        print(f"  {v:5d}  {k}")


if __name__ == "__main__":
    main()
