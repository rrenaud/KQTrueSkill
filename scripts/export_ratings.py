"""Final Weng-Lin queen/drone ratings on the HM + inferred tournament stream, as JSON for display.

Uses the fixed production settings (kqtrueskill/grids.py PRODUCTION).
Each rating is also expressed as "seat win %": P(win) for a team of
established average players with this player swapped into that role.

    python scripts/export_ratings.py
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import seats  # noqa: E402
from kqtrueskill.grids import production_params  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.scenes import play_scenes, scene_timeline  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, display_names, is_anonymous, scene_plays  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

RATER = "Weng-Lin, queen/drone split"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("results/ratings.json"))
    args = ap.parse_args()

    params = production_params()  # fixed settings (kqtrueskill/grids.py)
    print("params", params)

    games, tstats = load_stream()  # includes 2016-2020 games from the old spreadsheets

    r = WengLin(**params)
    count: Counter = Counter()
    wins: Counter = Counter()
    by_source: dict = defaultdict(Counter)
    p_blue = {}
    for g in games:
        p_blue[g.id] = r.predict(g)
        r.update(g)
        for team, won in ((g.blue, g.blue_won), (g.gold, not g.blue_won)):
            for m in seats(g, team, r.legacy_queen_p):
                count[m] += 1
                wins[m] += won
                by_source[m][g.source] += 1
    end = games[-1].start
    end_day = end.timestamp() / 86400

    name, hm_scene = display_names()  # most common login name, else roster name
    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id").name.to_dict()
    # a stale HiveMind scene gives way to where the player plays at home (kqtrueskill/scenes.py)
    plays = scene_plays(games, tstats)
    scene, moved = play_scenes(plays, hm_scene)
    timeline = scene_timeline(plays, hm_scene)  # moves are listed here; the site reads scene_history.json
    for uid, why in sorted(moved.items(), key=lambda kv: -kv[1]["days"]):
        print(f"scene: {name.get(uid, uid)} {why['hivemind'] or '(none)'} -> {why['home']} "
              f"({why['days']} of {why['home_play_days']} home-play days in the past year)")
    for uid, line in timeline.items():
        if len(line) > 1:
            print(f"scene moves: {name.get(uid, uid)} " + " -> ".join(
                f"{s}{f' from {d}' if d.year > 1 else ''}" for d, s in line))

    # reference scale: an established average team (median variance of players with 20+ games)
    est = [r.var[m] for m in r.var if count[m] >= 20 and m[1] != "legacy"]
    v_ref = float(np.median(est))
    w = {"queen": r.w_q, "drone": 1.0}
    team_var = (w["queen"] ** 2 + 4) * (v_ref + r.tau2)
    c = math.sqrt(2 * team_var + 2 * r.BETA ** 2)

    players = []
    for m, mu in r.mu.items():
        uid, role = m
        if is_anonymous(uid) or role == "legacy":
            continue
        sigma = math.sqrt(r._prior(m, end_day)[1])
        players.append({
            "id": uid, "linked": uid > 0, "name": name.get(uid, f"#{uid}"), "scene": scene.get(uid, ""),
            **({"hivemind_scene": hm_scene.get(uid, "")} if uid in moved else {}),
            "role": role, "mu": round(mu, 4), "sigma": round(sigma, 4),
            "seat_win": round(sigmoid(w[role] * mu / c), 4),
            "seat_win_lo": round(sigmoid(w[role] * (mu - sigma) / c), 4),
            "seat_win_hi": round(sigmoid(w[role] * (mu + sigma) / c), 4),
            "games": count[m], "win_rate": round(wins[m] / count[m], 3),
            "hm_games": by_source[m]["hm"], "tournament_games": by_source[m]["tournament"],
            "legacy_games": by_source[(uid, "legacy")]["legacy"],
            "last_played": pd.Timestamp(r.last_seen[m] * 86400, unit="s", tz="UTC").strftime("%Y-%m-%d"),
        })

    def seat(uid: int) -> dict:
        return {"id": None, "name": "(unknown)"} if is_anonymous(uid) else {"id": uid, "name": name.get(uid, f"#{uid}")}

    game_rows = []
    for g in games:
        if g.source == "legacy":  # shown on the site's pre-HiveMind tournament pages instead
            continue
        tour = tstats.tournament_of.get(g.id)
        game_rows.append({
            "id": g.id, "start": g.start.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d %H:%M"),
            "source": g.source, "event": tours.get(tour, "") if tour else "", "cabinet": g.cabinet,
            "map": g.map.removeprefix("map_"), "win_condition": g.win_condition,
            "duration_s": round(g.duration_s), "blue_won": g.blue_won, "p_blue": round(p_blue[g.id], 4),
            "blue_team": g.blue_team_name, "gold_team": g.gold_team_name,
            "blue": [seat(g.blue.queen)] + [seat(d) for d in g.blue.drones],
            "gold": [seat(g.gold.queen)] + [seat(d) for d in g.gold.drones],
        })
    games_out = args.out.with_name("games.json")
    games_out.write_text(json.dumps(game_rows, ensure_ascii=False))
    print(f"wrote {games_out}: {len(game_rows)} games")

    args.out.write_text(json.dumps({
        "rater": RATER, "params": params, "games": sum(g.source != "legacy" for g in games), "data_end": end.strftime("%Y-%m-%d"),
        "sources": dict(Counter(g.source for g in games)), "players": players}, indent=0))
    print(f"wrote {args.out}: {len(players)} (player, role) ratings from {len(games)} games ({sum(g.source == 'legacy' for g in games)} pre-HiveMind)")


if __name__ == "__main__":
    main()
