from datetime import date, timedelta

from kqtrueskill.scenes import Play, play_scenes

D0 = date(2026, 1, 1)


def _locals(pid, cabinet, n, extra=()):
    """n weekly casual nights for pid on cabinet, with a few regulars who claim the cabinet's scene."""
    return [Play(D0 + timedelta(days=7 * i), [pid, *extra], cabinet) for i in range(n)]


def test_stale_hivemind_scene_gives_way_to_home_play():
    regulars = [10, 11, 12]
    hm = {1: "LOU", 10: "DFW", 11: "DFW", 12: "DFW"}
    scene, why = play_scenes(_locals(1, "kqntx", 12, regulars), hm)
    assert scene[1] == "DFW" and why[1]["hivemind"] == "LOU" and why[1]["days"] == 12
    assert scene[10] == "DFW" and 10 not in why


def test_travel_events_are_not_home_play():
    # a NYC field drawn from five scenes: the PHL player's days there don't make them NYC
    hm = {1: "PHL", 2: "NYC", 3: "BMOR", 4: "DC", 5: "SF"}
    games = [Play(D0 + timedelta(days=30 * i + j), [1, 2, 3, 4, 5], f"coro{j}", f"Coronation {i}", "nyc")
             for i in range(8) for j in range(2)]
    scene, why = play_scenes(games, hm)
    assert scene[1] == "PHL" and not why


def test_a_few_home_days_are_not_enough():
    hm = {1: "SEA", 10: "PDX", 11: "PDX", 12: "PDX"}
    scene, why = play_scenes(_locals(1, "groundkontrol", 5, [10, 11, 12]) * 4, hm)
    assert scene[1] == "SEA" and not why


def _nights(pid, cabinet, start, n, step=7, extra=()):
    return [Play(start + timedelta(days=step * i), [pid, *extra], cabinet) for i in range(n)]


def _cabs():
    """Regulars who claim each cabinet's scene, so the cabinets get one."""
    hm = {10: "SEA", 11: "SEA", 12: "SEA", 20: "PDX", 21: "PDX", 22: "PDX", 30: "MPLS", 31: "MPLS", 32: "MPLS"}
    games = (_nights(10, "sea", date(2022, 1, 1), 300, 3, [11, 12]) + _nights(20, "pdx", date(2022, 1, 1), 300, 3, [21, 22])
             + _nights(30, "mpls", date(2022, 1, 1), 300, 3, [31, 32]))
    return hm, games


def test_a_move_needs_two_quarters_and_is_dated_from_the_first_night_there():
    from kqtrueskill.scenes import scene_on, scene_timeline
    hm, games = _cabs()
    hm[1] = "SEA"
    games += _nights(1, "sea", date(2022, 1, 5), 40) + _nights(1, "pdx", date(2022, 11, 2), 30)
    line = scene_timeline(games, hm, end=date(2024, 6, 1))
    assert line[1][0] == (date.min, "SEA") and line[1][1][1] == "PDX"
    assert scene_on(line, 1, date(2022, 6, 1)) == "SEA" and scene_on(line, 1, date(2024, 1, 1)) == "PDX"
    assert date(2022, 11, 1) < line[1][1][0] < date(2023, 4, 1)


def test_a_summer_away_moves_nobody():
    from kqtrueskill.scenes import scene_timeline
    hm, games = _cabs()
    hm[1] = "SEA"
    # weekly SEA nights all along, plus a summer of PDX nights twice a week
    games += _nights(1, "sea", date(2022, 1, 5), 120) + _nights(1, "pdx", date(2023, 6, 1), 26, 3)
    assert [s for _, s in scene_timeline(games, hm, end=date(2024, 6, 1))[1]] == ["SEA"]


def test_the_profile_scene_agreeing_confirms_a_move_in_one_quarter():
    from kqtrueskill.scenes import scene_timeline
    hm, games = _cabs()
    games += _nights(1, "sea", date(2022, 1, 5), 20) + _nights(1, "mpls", date(2023, 3, 1), 14, 4)
    # MPLS is a clear home only at the last checkpoint: one quarter, so only the profile can confirm it
    hm[1] = "MPLS"   # picked on HiveMind after moving
    assert [s for _, s in scene_timeline(games, hm, end=date(2023, 4, 30))[1]] == ["SEA", "MPLS"]
    hm[1] = "SEA"
    assert [s for _, s in scene_timeline(games, hm, end=date(2023, 4, 30))[1]] == ["SEA"]


def test_a_stale_home_gives_way_to_the_profile_and_one_registration_is_not_enough():
    from kqtrueskill.scenes import scene_timeline
    hm, games = _cabs()
    hm[1] = "SF"
    games += _nights(1, "pdx", date(2022, 1, 5), 30)
    line = scene_timeline(games, hm, end=date(2026, 1, 1), registrations={2: ["AKL"], 3: ["DEN", "DEN"]})
    assert [s for _, s in line[1]] == ["PDX", "SF"]
    assert 2 not in line and line[3] == [(date.min, "DEN")]
