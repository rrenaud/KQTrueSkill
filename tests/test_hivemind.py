"""The slim HiveMind snapshot: what the scan keeps, and that fast mode reads the same as full mode."""

import pandas as pd
import pytest

from kqtrueskill import data, hivemind
from kqtrueskill.hivemind import most_common, scan, write_snapshot

CAB = 7


def game(gid, minute, blue=None, gold=None, match=None):
    return {"id": gid, "start_time": f"2025-05-01 12:{minute:02d}:00+00", "end_time": f"2025-05-01 12:{minute + 3:02d}:00+00",
            "win_condition": "military", "winning_team": "blue", "map_name": "map_day", "player_count": 10.0,
            "cabinet_id": CAB, "cabinet_name": "cab", "tournament_match_id": match, "blue_team": blue, "gold_team": gold}


def seats(gid, users, names=None):
    """One login per (position, user) pair; position i + 1 for the i-th user, None = nobody."""
    return [{"game_id": gid, "position_id": p + 1, "user_id": u, "name": (names or {}).get(u, f"u{u}"), "scene": "SF"}
            for p, u in enumerate(users) if u is not None]


@pytest.fixture
def export(tmp_path, monkeypatch):
    """A tiny export, an API supplement after it, and an account merge; the module paths point at them."""
    full = list(range(1, 11))
    games = [
        game(1, 0, "Alpha", "Beta", match=100),                 # tournament: kept
        game(2, 5, "Gamma", "Delta", match=101),                # next match: user 1 left logged in at seat 1 (stale)
        game(3, 10),                                            # casual, 10 logins: kept
        game(4, 15),                                            # casual, 3 logins: dropped
        game(5, 20, "Alpha", "Beta", match=102),                # 8 logins: kept
    ]
    ug = (seats(1, full) + seats(2, [1, *range(12, 21)]) + seats(3, full, {3: "Third"})
          + seats(4, [1, 2, 3]) + seats(5, [*range(1, 9), None, None], {3: "Tie"}))
    ug = pd.DataFrame(ug).assign(id=lambda d: range(1, len(d) + 1))[["id", "game_id", "position_id", "user_id", "name", "scene"]]
    exp = tmp_path / "export"
    exp.mkdir()
    pd.DataFrame(games).to_csv(exp / "game.csv", index=False)
    ug.to_csv(exp / "usergame.csv", index=False)

    sup = tmp_path / "api"
    sup.mkdir()
    # after the export: user 1 still logged in at seat 1 from Beta's games, now for Delta (stale)
    pd.DataFrame([game(6, 40, "Gamma", "Delta", match=103)]).to_csv(sup / "game.csv", index=False)
    pd.DataFrame(seats(6, [*range(1, 10), 21])).assign(id=lambda d: range(1000, 1000 + len(d)), scene="")[
        ["id", "game_id", "position_id", "user_id", "name", "scene"]].to_csv(sup / "usergame.csv", index=False)
    pd.DataFrame({"alias_user_id": [20], "user_id": [10]}).to_csv(tmp_path / "merges.csv", index=False)

    monkeypatch.setattr(data, "DEFAULT_DATA_DIR", exp)
    monkeypatch.setattr(hivemind, "DEFAULT_DATA_DIR", exp)
    monkeypatch.setattr(data, "SUPPLEMENT_DIR", sup)
    monkeypatch.setattr(data, "ACCOUNT_MERGES", tmp_path / "merges.csv")
    for mod in (data, hivemind):
        monkeypatch.setattr(mod, "HIVEMIND_SLIM_DIR", tmp_path / "slim")
    monkeypatch.delenv("KQ_HM", raising=False)
    return exp


def test_scan_keeps_tournament_and_8_login_games_without_stale_logins(export):
    snap = scan(pd.read_csv(export / "game.csv"), pd.read_csv(export / "usergame.csv"))
    assert sorted(snap["game"].id) == [1, 2, 3, 5]
    ug = snap["usergame"]
    assert set(ug.game_id) == {1, 2, 3, 5}
    assert not ((ug.game_id == 2) & (ug.position_id == 1)).any()  # user 1's leftover login
    counts = snap["user_counts"].set_index("user_id")
    assert counts.loc[1, "login_games"] == 4  # games 1, 3, 4, 5; not the stale one in game 2
    assert counts.loc[1, "queen_games"] == 4
    assert snap["manifest"]["last_game_id"] == 5 and snap["manifest"]["usergame_rows"] == 41


def test_most_common_breaks_ties_toward_the_earlier_name(export):
    names = scan(pd.read_csv(export / "game.csv"), pd.read_csv(export / "usergame.csv"))["user_names"]
    assert most_common(names, "name")[3] == "u3"  # u3 twice (games 1, 4), Third once, Tie once
    assert most_common(names[names.name != "u3"], "name")[3] == "Third"  # Third and Tie once each: Third came first


def test_fast_mode_reads_what_full_mode_reads(export, monkeypatch):
    def everything():
        g = data.read_hivemind("game.csv")
        tables = hivemind.user_tables.__wrapped__()
        return (data.load_games.__wrapped__(data_dir=export), hivemind.export_names(), tables,
                data.fresh_logins(data.read_hivemind("usergame.csv"), g).query("game_id > 5"))

    assert not data.slim_mode()
    full = everything()
    write_snapshot(scan(pd.read_csv(export / "game.csv"), pd.read_csv(export / "usergame.csv")), None, None)
    monkeypatch.setenv("KQ_HM", "slim")
    assert data.slim_mode()
    assert sorted(data.read_hivemind("game.csv").id) == [1, 2, 3, 5, 6]
    slim = everything()

    assert [g.id for g in full[0]] == [1, 3] and full[0] == slim[0]
    assert full[1] == slim[1] == (5, {u: f"u{u}" for u in [*range(1, 11), *range(12, 21)]})
    for k in full[2]:
        pd.testing.assert_frame_equal(full[2][k], slim[2][k], check_dtype=False)
    counts = full[2]["user_counts"].set_index("user_id")
    assert 20 not in counts.index and counts.loc[10, "login_games"] == 2  # 20 is 10, so stale in game 2
    assert counts.loc[9, "login_games"] == 3 and counts.loc[1, "login_games"] == 4  # game 6 counts, not 1's stale login
    assert 1 not in set(full[3].user_id)  # the supplement's stale login is dropped in both modes
    pd.testing.assert_frame_equal(full[3].reset_index(drop=True), slim[3].reset_index(drop=True))
