"""Who the ratings assume queened for each team at one tournament, least sure first.

    python scripts/queens.py 1041                 # by HiveMind tournament id
    python scripts/queens.py "camp kq 2026"       # or by part of its name (newest match wins)
    python scripts/queens.py 1041 --all           # also list teams whose queen logged in every game

Reruns the lineup inference (kqtrueskill/tournament.py) for that tournament's games, so it reflects
the current sheets, data/known_queens.csv and HiveMind rosters, not the last refresh.

Each game's queen comes from one rule. Sureness is the average, over the team's games, of how often
that rule names the right queen when it is checked on logged-in games with their queen login hidden
(RULE_HIT, measured 2026-12 with every tournament game; the last three rules were checked on few games,
mostly teams that rotate queens, so their rates are pessimistic for a team whose queen never logs in).
A game whose queen nobody could name counts 0, so teams with unrated games come first.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kqtrueskill.tournament import (DEFAULT_SHEETS_DIR, InferenceStats, display_names,  # noqa: E402
                                    resolve_games, tournament_context)

RULE_HIT = {"login": 1.0, "known queen": 0.995, "map vote": 0.985, "team vote": 0.972,
            "queen history": 0.62, "elimination": 0.59, "sheet crown": 0.27}
SHORT = {"login": "logged in", "known queen": "hand-checked list", "map vote": "logins on this map",
         "team vote": "logins at this event", "queen history": "usually queens",
         "elimination": "never seen at drone", "sheet crown": "crown on sheet"}


def find_tournament(query: str) -> tuple[int, str, str]:
    t = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv")
    if query.isdigit():
        hit = t[t.tournament_id == int(query)]
    else:
        words = query.lower().split()
        hit = t[t.name.str.lower().apply(lambda n: all(w in n for w in words))]
    if hit.empty:
        sys.exit(f"no tournament matches {query!r}")
    hit = hit.sort_values("date")
    if len(hit) > 1:
        print("also matching: " + "; ".join(f"{r.tournament_id} {r.name} ({r.date})"
                                            for r in hit.iloc[:-1].tail(5).itertuples()), file=sys.stderr)
    r = hit.iloc[-1]
    return int(r.tournament_id), str(r["name"]), str(r.date)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tournament", help="HiveMind tournament id, or words from its name")
    ap.add_argument("--all", action="store_true", help="include teams whose queen logged in for every game")
    args = ap.parse_args()

    tid, tname, tdate = find_tournament(args.tournament)
    ctx = tournament_context()
    gids = {int(r.id) for r, tour, _, _ in ctx.matched if tour == tid}
    print(f"{tname} ({tdate}), tournament {tid}: {len(gids)} games tied to it\n")
    if not gids:
        return
    names = display_names()[0]
    team_name = {}
    for r, tour, bt, gt in ctx.matched:
        if tour == tid:
            team_name[bt], team_name[gt] = r.blue_team, r.gold_team

    per = defaultdict(lambda: dict(queens=defaultdict(Counter), unknown=Counter()))
    for _r, sides in resolve_games(ctx, InferenceStats(), only=gids):
        for team, side, why, src, _ in sides:
            if side is None:
                if why in ("queen unknown", "queen also logged in as drone"):
                    per[team]["unknown"][why] += 1
                else:  # queen may be known but the drones are not
                    per[team]["unknown"]["not rated, " + why] += 1
            else:
                per[team]["queens"][side.queen][src] += 1

    rows = []
    for team, t in per.items():
        n = sum(sum(c.values()) for c in t["queens"].values()) + sum(t["unknown"].values())
        sure = sum(RULE_HIT[s] * k for c in t["queens"].values() for s, k in c.items()) / n
        guessed = n - sum(c["login"] for c in t["queens"].values())
        rows.append((sure, -guessed, team, n, t))
    rows.sort(key=lambda x: (x[0], x[1], str(team_name.get(x[2], ""))))

    hidden = 0
    for sure, _, team, n, t in rows:
        if sure == 1.0 and not args.all:
            hidden += 1
            continue
        print(f"{int(sure * 100):4d}%  {team_name.get(team, team)}  ({n} games)")
        for q, c in sorted(t["queens"].items(), key=lambda kv: -sum(kv[1].values())):
            how = ", ".join(f"{SHORT[s]} {k}" for s, k in sorted(c.items(), key=lambda kv: RULE_HIT[kv[0]]))
            print(f"         {names.get(q, f'#{q}')}: {sum(c.values())} games  ({how})")
        for why, k in t["unknown"].items():
            print(f"         ?: {k} games  ({why})")
    if hidden:
        print(f"\n{hidden} more teams had their queen logged in for every game (--all to list them)")


if __name__ == "__main__":
    main()
