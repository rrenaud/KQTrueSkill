import gzip
import json

import pandas as pd

from kqtrueskill.fetch import game_stats as gs
from kqtrueskill.fetch.kqcache import Cache

STATS = {
    "start_time": "2026-11-16T03:48:38.693000Z", "length_sec": 173.1, "winning_team": "blue",
    "win_condition": "military", "berries_used": 34, "human_players": [str(i) for i in range(1, 11)],
    "game_map": {"name": "map_day", "total_berries": 66, "snail_track_width": 900},
    "signed_in": {"2": {"id": 163, "name": "Imandra"}, "6": {"id": 552, "name": "Lex"}},
    "by_player": {"kills": {"2": 17, "6": 13}, "queen_kills": {"6": 2}, "deaths": {"1": 3}},
    "win_probability": [{"text": "Start of game", "x": 0, "y": 0}, {"text": "Gold (53.38%)", "x": 0.671, "y": -33}],
    "queen_death_data": {"blue": [], "gold": [{"text": "Gold Queen killed by Blue Abs at 1:32", "x": 92.0, "y": -1}]},
    "snail_data": [[{"x": 0, "y": 0}, {"text": ["Blue Checks rode snail to goal at 2:09"], "x": 131.0, "y": 900}]],
}


def test_parse_label():
    assert gs.parse_label("Gold Queen killed by Blue Abs at 1:32") == ("{a} killed by {b}", 1, 6)
    assert gs.parse_label("Speed gate used by Blue Checks at 0:30") == ("Speed gate used by {a}", 10, 0)
    assert gs.parse_label("Berries respawn") == ("Berries respawn", 0, 0)


def test_rows():
    seats = {r["position"]: r for r in gs.seat_rows(7, STATS)}
    assert seats[2]["user_id"] == 163 and seats[2]["kills"] == 17
    assert seats[6]["queen_kills"] == 2 and seats[3]["user_id"] == 0 and seats[3]["kills"] == 0
    g = gs.game_row(7, STATS)
    assert g["blue_won"] and g["human_players"] == 10 and g["map"] == "map_day"
    tl = gs.timeline_rows(7, STATS)
    assert {"kind": "winprob", "y": -33} .items() <= tl[1].items()
    assert any(r["kind"] == "{a} killed by {b}" and (r["a"], r["b"]) == (1, 6) for r in tl)
    assert any(r["kind"] == "{a} rode snail to goal" and r["a"] == 10 for r in tl)


def test_condense_merges_and_skips(tmp_path):
    c = Cache(tmp_path / "sheets")
    for gid in (5, 150_007):
        p = gs.cache_path(c, gid)
        p.parent.mkdir(parents=True)
        with gzip.open(p, "wt") as f:
            json.dump(STATS, f)
    p = gs.cache_path(c, 9)
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt") as f:
        json.dump({"_error": "HTTP Error 500", "_status": 500}, f)
    out = tmp_path / "out"
    counts = gs.condense(c, out, log=lambda m: None)
    assert counts == {"games": 2, "failed": 1, "new": 2}
    assert sorted(p.name for p in (out / "seats").iterdir()) == ["g000.parquet", "g001.parquet"]
    assert gs.done_ids(out) == {5, 9, 150_007}
    assert gs.condense(c, out, log=lambda m: None)["new"] == 0  # already committed: not re-read
    assert len(pd.read_parquet(out / "seats")) == 20
