from collections import Counter

from kqtrueskill.data import BLUE_DRONES, BLUE_QUEEN
from kqtrueskill.tournament import (InferenceStats, Rosters, _clear_winner, _resolve_side,
                                    is_anonymous, norm_name)

ANON = [-10**12 - 1, -10**12 - 2, -10**12 - 3, -10**12 - 4]


def rosters(members, sheet_queen=None, known_queen=None):
    return Rosters({}, {}, {}, {7: members}, {7: sheet_queen} if sheet_queen else {},
                   {7: known_queen if isinstance(known_queen, dict) else {None: known_queen}} if known_queen else {})


def resolve(members, seats=None, votes=(), appear=(), queen_games=(), login_games=None,
            sheet_queen=None, max_anon=1, drone_seen=(), known_queen=None, day=None):
    stats = InferenceStats()
    qg = Counter(dict(queen_games))
    lg = Counter(login_games) if login_games is not None else Counter({u: max(qg[u], 20) for u in members})
    team, why, _ = _resolve_side(rosters(members, sheet_queen, known_queen), 7, seats or {}, BLUE_QUEEN, BLUE_DRONES,
                              Counter(dict(votes)), Counter(dict(appear)), Counter(dict(drone_seen)),
                              qg, lg, ANON, max_anon, stats, day)
    return team, why, stats


def test_norm_name_ignores_case_emoji_and_accents():
    assert norm_name("👑 Chloé  B.") == norm_name("chloe b") == "chloe b"


def test_clear_winner_needs_2x_margin():
    assert _clear_winner({1: 4, 2: 2}, [1, 2]) == [1]
    assert _clear_winner({1: 3, 2: 2}, [1, 2]) is None
    assert _clear_winner({1: 5, 2: 5, 3: 1}, [1, 2, 3], k=2) == [1, 2]
    assert _clear_winner({}, [1, 2]) is None


def test_queen_priority_login_then_vote_then_sheet_then_history():
    members = [1, 2, 3, 4, 5]
    assert resolve(members, seats={BLUE_QUEEN: 3}, votes={1: 9})[0].queen == 3
    assert resolve(members, votes={1: 9}, sheet_queen=2)[0].queen == 1
    assert resolve(members, sheet_queen=2, queen_games={4: 50})[0].queen == 2
    assert resolve(members, queen_games={4: 50, 5: 3})[0].queen == 4
    assert resolve(members, queen_games={4: 2})[1] == "queen unknown"  # too little history


def test_queen_history_refuses_when_a_teammate_rarely_logs_in():
    members = [1, 2, 3, 4, 5]
    # user 5 has never logged in, so they could be the real queen
    lg = {1: 30, 2: 30, 3: 30, 4: 60, 5: 0}
    assert resolve(members, queen_games={4: 50}, login_games=lg)[1] == "queen unknown"
    lg[5] = 30
    assert resolve(members, queen_games={4: 50}, login_games=lg)[0].queen == 4
    # a candidate who mostly plays drone is not "the usual queen"
    assert resolve(members, queen_games={4: 10}, login_games={**lg, 4: 100})[1] == "queen unknown"


def test_drones_from_exact_roster_subs_and_anonymous_filler():
    team, _, stats = resolve([1, 2, 3, 4, 5], votes={1: 3})
    assert team.queen == 1 and set(team.drones) == {2, 3, 4, 5}
    team, _, _ = resolve([1, 2, 3, 4, 5, 6], votes={1: 3}, appear={2: 5, 3: 5, 4: 5, 5: 5, 6: 1})
    assert set(team.drones) == {2, 3, 4, 5}
    assert resolve([1, 2, 3, 4, 5, 6], votes={1: 3})[1] == "roster has extra subs"
    team, _, stats = resolve([1, 2, 3, 4], votes={1: 3})
    assert sum(is_anonymous(d) for d in team.drones) == 1 and stats.drone_source["anonymous filler"] == 1
    assert resolve([1, 2, 3], votes={1: 3})[1] == "roster too small"


def test_logged_in_drones_are_kept_and_queen_conflict_rejected():
    team, _, _ = resolve([1, 2, 3, 4, 5], seats={BLUE_DRONES[0]: 9}, votes={1: 3},
                         appear={2: 4, 3: 4, 4: 4, 5: 1})
    assert team.drones[0] == 9 and set(team.drones[1:]) == {2, 3, 4}
    assert resolve([1, 2, 3, 4, 5], seats={BLUE_DRONES[0]: 1}, votes={1: 3})[1] == \
        "queen also logged in as drone"


def test_elimination_finds_a_queen_who_never_logs_in():
    members = [1, 2, 3, 4, 5]
    team, _, stats = resolve(members, drone_seen={2: 3, 3: 1, 4: 2, 5: 1})
    assert team.queen == 1 and stats.queen_source["elimination"] == 1
    # this game's own drone logins count too
    assert resolve(members, seats={BLUE_DRONES[0]: 5}, drone_seen={2: 3, 3: 1, 4: 2})[0].queen == 1
    # two members never seen at drone: ambiguous
    assert resolve(members, drone_seen={2: 3, 3: 1, 4: 2})[1] == "queen unknown"


def test_stale_login_carries_over_to_the_next_team():
    import pandas as pd
    from kqtrueskill.stale import stale_logins
    games = pd.DataFrame({
        "id": [1, 2, 3, 4, 5], "cabinet_id": 7,
        "start_time": [f"2024-10-27 17:{m:02d}:00+00" for m in (10, 20, 30, 40, 50)],
        "blue_team": ["A", "A", "B", "B", "C"], "gold_team": ["Truck", "Truck", "Bee", "Bee", "Truck"],
    })
    # user 82 signs in at gold position 9 for Truck and never signs out
    ug = pd.DataFrame({"game_id": [1, 2, 3, 4, 5], "position_id": 9, "user_id": 82})
    assert stale_logins(ug, games) == {(3, 9), (4, 9)}  # Bee games are stale; Truck again is real
    # one game with the seat empty doesn't end the run
    gap = ug[ug.game_id != 3]
    assert stale_logins(gap, games) == {(4, 9)}
    # someone else signing in ends it: Bee's own player takes the seat, then Rob's team returns
    other = pd.DataFrame({"game_id": [1, 2, 3, 4, 5], "position_id": 9, "user_id": [82, 82, 5, 5, 82]})
    assert stale_logins(other, games) == set()


def _stale_logins_loop(usergame, game, max_gap):
    """The original game-by-game version of stale.stale_logins, as a reference."""
    import pandas as pd
    seats = usergame.dropna(subset=["user_id"]).set_index(["game_id", "position_id"]).user_id.astype(int).to_dict()
    g = game[["id", "cabinet_id", "start_time", "blue_team", "gold_team"]].copy()
    g["t"] = pd.to_datetime(g.start_time, utc=True, format="mixed")
    stale = set()
    for _, cab in g.sort_values(["cabinet_id", "t", "id"]).groupby("cabinet_id", sort=False):
        run = {}
        for r in cab.itertuples(index=False):
            for pos in range(1, 11):
                team = r.blue_team if pos % 2 == 0 else r.gold_team
                team = None if pd.isna(team) else str(team).strip().lower()
                uid = seats.get((r.id, pos))
                if uid is None:
                    continue
                prev = run.get(pos)
                if prev is None or prev[0] != uid or r.t - prev[2] > max_gap:
                    origin = team
                else:
                    origin = prev[1] if prev[1] is not None else team
                    if team is not None and origin is not None and team != origin:
                        stale.add((int(r.id), pos))
                run[pos] = (uid, origin, r.t)
    return stale


def test_stale_logins_matches_the_game_by_game_reference():
    import numpy as np
    import pandas as pd
    from kqtrueskill.stale import stale_logins
    rng = np.random.default_rng(0)
    n = 600
    teams = np.array(["A", "b ", "B", None, "C", 5], dtype=object)
    games = pd.DataFrame({
        "id": rng.permutation(n) + 1, "cabinet_id": rng.choice([1.0, 2.0, np.nan], n, p=[0.5, 0.4, 0.1]),
        "start_time": [str(pd.Timestamp("2024-01-01", tz="UTC") + pd.Timedelta(minutes=m))
                       for m in np.cumsum(rng.choice([1, 5, 30, 90], n))],
        "blue_team": rng.choice(teams, n), "gold_team": rng.choice(teams, n)})
    ug = pd.DataFrame({"game_id": rng.integers(1, n + 1, 4000), "position_id": rng.integers(1, 12, 4000),
                       "user_id": rng.choice([1, 2, 3, np.nan], 4000)})
    for gap in (pd.Timedelta(hours=1), pd.Timedelta(minutes=10)):
        expected = _stale_logins_loop(ug, games, gap)
        assert expected and stale_logins(ug, games, gap) == expected


def test_known_queen_beats_inference_but_not_a_login():
    members = [1, 2, 3, 4, 5]
    team, _, stats = resolve(members, votes={2: 9}, known_queen=1)
    assert team.queen == 1 and set(team.drones) == {2, 3, 4, 5} and stats.queen_source["known queen"] == 1
    assert resolve(members, seats={BLUE_QUEEN: 3}, known_queen=1)[0].queen == 3


def test_known_queen_can_change_by_day():
    members = [1, 2, 3, 4, 5]
    by_day = {"2024-09-28": 2, "2024-09-29": 1}
    assert resolve(members, known_queen=by_day, day="2024-09-28")[0].queen == 2
    assert resolve(members, known_queen=by_day, day="2024-09-29")[0].queen == 1
    assert resolve(members, known_queen=by_day, day="2024-09-30")[1] == "queen unknown"


def test_rotating_queens_get_no_team_vote():
    members = [1, 2, 3, 4, 5]
    assert resolve(members, votes={1: 17, 2: 8})[1] == "queen unknown"
    assert resolve(members, votes={1: 17, 2: 1})[0].queen == 1


def test_a_guess_logged_in_at_drone_falls_through_to_the_next_rule():
    members = [1, 2, 3, 4, 5]
    # team vote says 1, but 1 sat at a drone seat; elimination finds 2, who has queened here before
    team, _, stats = resolve(members, seats={BLUE_DRONES[0]: 1}, votes={1: 9, 2: 1},
                             drone_seen={1: 3, 3: 1, 4: 2, 5: 1})
    assert team.queen == 2 and stats.queen_source["elimination"] == 1


def test_elimination_ignores_a_non_logger_when_the_team_logs_its_queens():
    members = [1, 2, 3, 4, 5]
    # 1 and 2 rotate at queen and also sit at drone; 5 never logs in
    seen = {1: 2, 2: 3, 3: 4, 4: 4}
    assert resolve(members, votes={1: 5, 2: 4}, drone_seen=seen)[1] == "queen unknown"
    # with no queen logins at all, elimination still names the one never at drone
    assert resolve(members, drone_seen=seen)[0].queen == 5


def test_queen_history_ignores_teammates_who_drone_at_this_event():
    members = [1, 2, 3, 4, 5]
    lg = {1: 300, 2: 120, 3: 60, 4: 120, 5: 50}
    qg = {1: 290, 2: 90}  # 2 also queens a lot elsewhere
    assert resolve(members, queen_games=qg, login_games=lg)[1] == "queen unknown"
    # but 2 played drone for this team here, so 1 is the only queen left
    assert resolve(members, queen_games=qg, login_games=lg, drone_seen={2: 19})[0].queen == 1


def test_roster_addition_replaces_same_name_unlinked_entry(tmp_path):
    """An added player who is already on the roster unlinked (same name) replaces that entry."""
    from kqtrueskill.tournament import _add_roster_members
    path = tmp_path / "roster_additions.csv"
    path.write_text("tournament_id,tournament,team,user_id,player,source\n"
                    "431,Camp,Robe Guy's Team,164,Nick,test\n"
                    "431,Camp,Robe Guy's Team,968,Caroline,test\n")
    roster = {7: [592, -5001, 433]}  # -5001 is an unlinked "Nick"
    _add_roster_members(roster, {(431, "robe guys team"): 7}, path, anon_names={-5001: "nick"})
    assert roster[7] == [592, 164, 433, 968]


def test_sheet_crowns_are_order_independent_and_skip_old_tabs(tmp_path):
    from kqtrueskill.tournament import CROWN, _sheet_queens
    (tmp_path / "sheets" / "2024-x").mkdir(parents=True)
    (tmp_path / "sheets_index.csv").write_text("year,tournament,hivemind_tournament_id\n2024,x,1\n")
    players = [{"id": 10, "name": "Ann", "team": 5, "tournament": 1}, {"id": 11, "name": "Bo", "team": 5, "tournament": 1},
               {"id": 12, "name": "Cy", "team": 6, "tournament": 1}, {"id": 13, "name": "Di", "team": 6, "tournament": 1}]
    ident = {10: 100, 11: 101, 12: 102, 13: 103}
    d = tmp_path / "sheets" / "2024-x"
    (d / "Teams.csv").write_text(f"{CROWN}Ann,Bo\n{CROWN}Cy,Di\n")
    (d / "Teams_old.csv").write_text(f"Ann,{CROWN}Bo\n")          # outdated tab: ignored
    (d / "Signup.csv").write_text(f"Cy,{CROWN}Di\n")              # disagrees with Teams.csv for team 6
    assert _sheet_queens(tmp_path, players, ident) == {5: 100}


def test_sheet_crowns_match_short_names_by_their_teammates(tmp_path):
    """"👑 Josh" in STONEDRONE's block is JoshB, not the "Josh" rostered on another team; "👑 Rob" is
    "Rob Neuhaus"; a "Queen 👑" role label names nobody."""
    from kqtrueskill.tournament import CROWN, _sheet_queens
    (tmp_path / "sheets" / "2024-x").mkdir(parents=True)
    (tmp_path / "sheets_index.csv").write_text("year,tournament,hivemind_tournament_id\n2024,x,1\n")
    roster = {5: ["JoshB", "Andi", "Soren", "Austin"], 6: ["Josh", "Quinn", "belia", "Cesar"],
              7: ["Rob Neuhaus 🍑", "Jess", "Marina", "Mo"], 8: ["Ann", "Bo", "Cy", "Di"]}
    players = [{"id": 10 * t + i, "name": n, "team": t, "tournament": 1} for t, ns in roster.items() for i, n in enumerate(ns)]
    ident = {p["id"]: 1000 + p["id"] for p in players}
    (tmp_path / "sheets" / "2024-x" / "Teams.csv").write_text(
        f"1,STONEDRONE,{CROWN} Josh\n,,Andi\n,,Soren\n,,Austin\n"
        f"2,Bi Bi,{CROWN} Rob\n,,Jess\n,,Marina\n,,Mo\n"
        f"3,Team Eight,Queen {CROWN}\n,,Ann\n,,Bo\n,,Cy\n")
    names = {5: "stonedrone", 6: "other", 7: "bi bi", 8: "team eight"}
    assert _sheet_queens(tmp_path, players, ident, team_names=names) == {5: 1050, 7: 1070}


def test_trace_records_each_queen_rule_tried():
    from kqtrueskill.tournament import _resolve_side
    trace = []
    members = [1, 2, 3, 4, 5]
    team, why, src = _resolve_side(rosters(members), 7, {BLUE_DRONES[0]: 2}, BLUE_QUEEN, BLUE_DRONES,
                                   Counter({2: 5}), Counter(), Counter(), Counter({4: 50}),
                                   Counter({u: 30 for u in members} | {4: 60}), ANON, 1, InferenceStats(),
                                   None, None, trace)
    # the team vote proposes 2, who is logged in at drone, so queen history decides
    assert [(r, q, o.split()[0]) for r, q, o in trace] == [
        ("known queen", None, "no"), ("map vote", None, "no"), ("team vote", 2, "logged"),
        ("elimination", None, "no"), ("sheet crown", None, "no"), ("queen history", 4, "chosen")]
    assert team.queen == 4 and src == "queen history"


def test_match_failure_explains_why_a_game_has_no_tournament():
    import pandas as pd
    from kqtrueskill.tournament import _match_failure
    r = Rosters({}, {"a": [(1, 10)], "b": [(1, 11), (2, 21)], "c": [(2, 22)], "d": [(1, 12), (1, 13)]},
                {1: pd.Timestamp("2023-08-19"), 2: pd.Timestamp("2024-03-30")}, {}, {})
    day = pd.Timestamp("2023-08-20")
    assert _match_failure(r, day, "a", "zzz", [])[0].startswith("gold team name on no")
    assert _match_failure(r, day, "a", "c", [])[0].startswith("the two team names never")
    why, tours = _match_failure(r, pd.Timestamp("2023-09-30"), "a", "b", [])
    assert "window" in why and tours == [(1, 42)]
    assert _match_failure(r, day, "a", "d", [(1, 10, 12), (1, 10, 13)])[0].startswith("ambiguous: two teams")


def test_logins_relink_unlinked_names_and_undo_wrong_name_links():
    """Team 1's unlinked "Rob" (matched by name to Chicago Rob, 2576) is Rob Neuhaus (82), who logged in for
    it; team 2's "Dylan", linked by name to 156, is undone because 156 logged in only for team 3 there."""
    from types import SimpleNamespace
    from kqtrueskill.tournament import _relink_by_logins
    r = Rosters(team_ids={}, by_name={}, tour_date={}, roster={1: [10, 2576, 11], 2: [20, 156], 3: [30, 31]},
                sheet_queens={}, entry_user={900: 2576, 901: 156},
                name_linked={(1, 2576), (2, 156)}, entry_name={(1, 2576): "rob", (2, 156): "dylan"},
                names_of={82: {"rob neuhaus"}, 156: {"dylan lee"}}, entry_pid={(1, 2576): 900, (2, 156): 901})
    games = [SimpleNamespace(id=g) for g in range(4)]
    matched = [(games[0], 7, 1, 2), (games[1], 7, 1, 2), (games[2], 7, 3, 1), (games[3], 7, 3, 1)]
    seat = {0: {BLUE_QUEEN: 82}, 1: {BLUE_QUEEN: 82}, 2: {BLUE_DRONES[0]: 156}, 3: {BLUE_DRONES[0]: 156}}
    _relink_by_logins(r, matched, seat)
    assert r.roster[1] == [10, 82, 11] and r.relinked == [(1, 2576, 82)]
    assert r.roster[2] == [20, -901] and r.unlinked == [(2, 156)]
    assert r.entry_user == {900: 82, 901: -901}


def test_hivemind_players_apply_account_merges(tmp_path, monkeypatch):
    import json
    from kqtrueskill import data
    from kqtrueskill.tournament import hivemind_players
    (tmp_path / "hivemind/raw").mkdir(parents=True)
    (tmp_path / "hivemind/raw/player.json").write_text(json.dumps(
        [{"id": 1, "user": 78, "name": "Chrisk", "team": 5, "tournament": 9},
         {"id": 2, "user": 447, "name": "Chris k", "team": 6, "tournament": 9},
         {"id": 3, "user": None, "name": "Pat", "team": 5, "tournament": 9}]))
    (tmp_path / "merges.csv").write_text("alias_user_id,user_id,name,source\n78,447,Chrisk,test\n")
    monkeypatch.setattr(data, "ACCOUNT_MERGES", tmp_path / "merges.csv")
    assert [p["user"] for p in hivemind_players(tmp_path)] == [447, 447, None]


def test_match_fill_copies_a_seat_the_matchs_other_games_agree_on():
    from types import SimpleNamespace

    from kqtrueskill.tournament import _match_fill
    row = lambda gid, mid: SimpleNamespace(id=gid, tournament_match_id=mid)  # noqa: E731
    # team 7 is blue in game 1 and gold in game 2 (sides swap, seats don't); game 3 is another match
    matched = [(row(1, 100), 5, 7, 8), (row(2, 100), 5, 8, 7), (row(3, 101), 5, 7, 8)]
    seat = {1: {2: 11, 4: 12}, 2: {3: 12, 9: 14}, 3: {2: 99}}
    fill = _match_fill(matched, seat)
    assert fill[2][1] == 11            # game 1's blue queen is game 2's gold queen
    assert fill[1][4] == 12 and fill[1][10] == 14  # drone slots 1 (4/3) and 4 (10/9) by role, not colour
    assert 2 not in fill.get(3, {})    # nothing crosses matches
    seat[3] = {}
    matched.append((row(4, 100), 5, 7, 8))
    seat[4] = {2: 15}                  # the match's games disagree on the queen: no fill
    assert 1 not in _match_fill(matched, seat).get(2, {})


def test_role_history_weights_toward_the_date_and_counts_who_queened_with_whom():
    from kqtrueskill.role_history import RoleHistory
    h = RoleHistory()
    for d in range(0, 100):        # player 1 queens with 2 at drone in year one...
        h.add_side(float(d), 1, [2])
    for d in range(1000, 1100):    # ...then drones for 3 three years later
        h.add_side(float(d), 3, [1])
    assert h.share(1, 50.0) > 0.85 and h.share(1, 1050.0) < 0.15
    assert h.share(1, 50.0) != h.share(1, 1050.0)
    assert h.over(1, 2, 2000.0) == 100 and h.over(1, 2, 50.0) == 100 - 7  # days within 3 of the date left out
    assert h.dominates(1, 2, 500.0) and not h.dominates(2, 1, 500.0)
    assert h.share(9, 0.0) is None
    h.add_side(5000.0, 4, [2], count={4})  # only the queen's own game is new; the pair still counts
    assert h.over(4, 2, 0.0) == 1 and h.share(4, 0.0) == 1.0


def test_queen_history_uses_the_share_around_the_date():
    from kqtrueskill.role_history import RoleHistory
    from kqtrueskill.tournament import _usual_queen
    h = RoleHistory()
    for d in range(0, 200):      # 1 queened back then; 2..5 always drone
        h.add_side(float(d), 1, [2, 3, 4, 5])
    for d in range(2000, 2400):  # later 1 drones for 6 (6 isn't on the team)
        h.add_side(float(d), 6, [1, 2, 3, 4])
    qg = Counter({1: 200, 6: 400})
    lg = Counter({u: 600 for u in (1, 2, 3, 4, 5)})
    members = [1, 2, 3, 4, 5]
    assert _usual_queen(members, qg, lg) is None  # career: 1 queens a third of the time, not half
    assert _usual_queen(members, qg, lg, history=h, day=100.5) == 1     # back then 1 was the queen
    assert _usual_queen(members, qg, lg, history=h, day=2200.5) is None  # now 1 drones
