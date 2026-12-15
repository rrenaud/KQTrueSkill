import pandas as pd

from kqtrueskill.sets import fill_from_sets, infer_sets

T0 = pd.Timestamp("2026-03-01 03:00", tz="UTC")


def games(rows):
    """rows: (id, start minute, tournament match or None, cabinet)"""
    return pd.DataFrame([{"id": i, "cabinet_name": c, "start_time": T0 + pd.Timedelta(float(m), "min"),
                          "end_time": T0 + pd.Timedelta(m + 2.0, "min"), "map_name": "map_day",
                          "tournament_match_id": tm} for i, m, tm, c in rows])


def test_sets_split_on_gap_conflict_and_cabinet():
    g = games([(1, 0, None, "a"), (2, 2.5, None, "a"), (3, 5, None, "a"), (4, 12, None, "a"), (5, 14.5, None, "b")])
    seats = {1: {3: 100}, 2: {}, 3: {3: 200}, 4: {}}
    s = infer_sets(g, seats)
    assert s[1] == s[2]          # 0.5 min gap, no conflict
    assert s[3] != s[2]          # seat 3 signed in to by someone else
    assert s[4] != s[3]          # 5 min gap
    assert s[5] != s[4]          # another cabinet


def test_tournament_match_is_one_set_and_changes_split():
    g = games([(1, 0, 7, "a"), (2, 2.5, 7, "a"), (3, 5, 8, "a")])
    s = infer_sets(g, {1: {3: 100}, 2: {3: 200}})
    assert s[1] == s[2] and s[3] != s[2]


def test_fill_kinds_and_distances():
    g = games([(i, 2.5 * i, None, "a") for i in range(1, 6)])
    seats = {1: {}, 2: {4: 100}, 3: {}, 4: {4: 100, 5: 300}, 5: {6: 100}}
    s = infer_sets(g, seats)
    assert len(set(s.values())) == 2  # game 5 puts user 100 in another seat
    f = fill_from_sets(s, seats, [1, 2, 3, 4, 5])
    assert f[1][4] == (100, "later", 1, None)
    assert f[3][4] == (100, "both", 1, 1)
    assert f[1][5] == (300, "later", 3, None) and f[3][5] == (300, "later", 1, None)
    assert 5 not in f  # its set has no other games


def test_new_play_session_in_a_seat_starts_a_set():
    import pandas as pd
    from kqtrueskill.sets import infer_sets
    t = pd.Timestamp("2026-03-01 03:00", tz="UTC")
    g = pd.DataFrame({"id": [1, 2, 3], "cabinet_name": "c", "map_name": "map_day", "tournament_match_id": None,
                      "start_time": [t + pd.Timedelta(minutes=3 * i) for i in range(3)],
                      "end_time": [t + pd.Timedelta(minutes=3 * i + 2.5) for i in range(3)]})
    seats = {i: {3: 30} for i in (1, 2, 3)}
    assert len(set(infer_sets(g, seats).values())) == 1
    # the same player signs in again before game 3
    sets = infer_sets(g, seats, sessions={1: {3: 7}, 2: {3: 7}, 3: {3: 8}})
    assert sets[1] == sets[2] != sets[3]
