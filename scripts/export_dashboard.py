"""Write the dashboard's data files (dashboard/data/*.json) from results/.

Run after progressive.py, validate_inference.py and export_ratings.py.
Each file is a JSON array of row objects.
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path("dashboard/data")
LABELS = {"login": "Logged in that game", "match seat": "Queen seat in the match's other games", "team vote": "Team's queen at the event",
          "elimination": "Only teammate never at drone", "sheet crown": "Crown on signup sheet",
          "queen history": "Roster's usual queen"}


def write(name: str, rows: list[dict]) -> None:
    (OUT / f"{name}.json").write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n")
    print(f"{name}: {len(rows)} rows")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ratings = json.loads(Path("results/ratings.json").read_text())
    write("ratings", [
        {"key": f"{p['id']}:{p['role']}", **{k: p[k] for k in (
            "id", "name", "scene", "role", "mu", "sigma", "seat_win", "seat_win_lo", "seat_win_hi", "games", "win_rate",
            "hm_games", "tournament_games", "last_played")}}
        for p in ratings["players"] if p["games"] >= 5])

    # KQ50 out-of-sample check (scripts/kq50_report.py)
    import csv
    for name in ("kq50_teams", "kq50_matches"):
        f = Path(f"results/{name}.csv")
        if f.exists():
            rows = [{k: (v if v != "" else None) for k, v in r.items()} for r in csv.DictReader(open(f))]
            if name == "kq50_teams":
                for r in rows:
                    r["key"] = r["team_id"]
            write(name, rows)

    # per-player daily rating / rank history with tournaments (scripts/export_player_history.py)
    ph = Path("results/player_history.json")
    if ph.exists():
        write("player_history", json.loads(ph.read_text()))

    # month-end ratings of the top players, for the swim-lane chart (scripts/export_rating_history.py)
    hist = Path("results/rating_history.json")
    if hist.exists():
        write("rating_history", json.loads(hist.read_text()))

    # one row per game; seats flattened to columns so the page can filter by player id
    # (columns bq, bd1-bd4, gq, gd1-gd4 hold player ids; null is an unknown filler seat)
    rows, names = [], {}
    for g in json.loads(Path("results/games.json").read_text()):
        row = {k: v for k, v in g.items() if k not in ("blue", "gold")}
        for side in ("blue", "gold"):
            for i, seat in enumerate(g[side]):
                row[f"{side[0]}{'q' if i == 0 else f'd{i}'}"] = seat["id"]
                if seat["id"] is not None:
                    names[seat["id"]] = seat["name"]
        rows.append(row)
    write("games", rows)
    write("names", [{"id": k, "name": v} for k, v in sorted(names.items())])

    import pandas as pd
    mp = pd.read_csv("results/missing_players.csv").head(150)
    write("missing_players", [
        {"key": str(r.user_id), "id": int(r.user_id), "name": r.name, "priority": float(r.priority),
         "big_top3": int(r.big_top3), "finishes": r.finishes,
         "sw_share": None if pd.isna(r.sw_share) else float(r.sw_share), "logins": int(r.logins),
         "team_games": int(r.team_games), "rated": int(r.rated), "missing": int(r.missing),
         "big_top3_missing": int(r.big_top3_missing), "main_reason": r.main_reason if isinstance(r.main_reason, str) else ""}
        for r in mp.itertuples()])

    sf = pd.read_csv("results/2027-sf-draft_matched.csv")
    num = lambda v, f=float: None if pd.isna(v) else f(v)  # noqa: E731
    write("sf_draft", [
        {"key": r.signup, "signup": r.signup, "scene": r.scene, "user_id": num(r.user_id, int), "hivemind_name": r.hivemind_name if isinstance(r.hivemind_name, str) else "",
         "evidence": r.evidence, "confidence": r.confidence if isinstance(r.confidence, str) else "",
         "queen_seat_win": num(r.queen_seat_win), "queen_games": num(r.queen_games, int),
         "drone_seat_win": num(r.drone_seat_win), "drone_games": num(r.drone_games, int),
         "sw_share": num(r.sw_share), "big_top3": num(r.big_top3, int)}
        for r in sf.itertuples()])

    # in-game event stats per (player, role), for the player pages (scripts/export_player_stats.py)
    if Path("results/player_stats.json").exists():
        write("player_stats", json.loads(Path("results/player_stats.json").read_text()))

    # other names players appear under: rosters, team sheets, logins (scripts/export_aliases.py)
    if Path("results/aliases.json").exists():
        write("aliases", json.loads(Path("results/aliases.json").read_text()))

    # tournament teams: roster, record, placing, links, similar teams (scripts/export_teams.py)
    if Path("results/teams.json").exists():
        write("teams", json.loads(Path("results/teams.json").read_text()))

    periods = json.loads(Path("results/progressive_periods.json").read_text())
    write("periods", [{k: r[k] for k in ("stream", "rater", "period", "source", "n", "ll")} for r in periods])

    pooled = json.loads(Path("results/progressive.json").read_text())
    write("pooled", [{"key": f"{r['stream']}|{r['rater']}|{r['source']}", **r} for r in pooled])

    check = json.loads(Path("results/inference_check.json").read_text())
    st = check["stats"]
    write("inference", [
        {"stage": "Tournament games", "games": st["tournament_games"]},
        {"stage": "Matched to one tournament", "games": st["matched"]},
        {"stage": "Full lineup inferred", "games": st["kept"]},
        {"stage": "Not already logged in", "games": ratings["sources"]["tournament"]},
    ])
    write("queen_sources", [{"source": LABELS.get(k, k), "sides": v}
                            for k, v in sorted(st["queen_source"].items(), key=lambda kv: -kv[1])])
    write("inference_check", [{k: check[k] for k in (
        "logged_in_tournament_games", "checked_games", "queen_correct", "drone_correct")}])


if __name__ == "__main__":
    main()
