"""The fetch stage's incremental logic, against a fake HiveMind (no network)."""

import csv
import io
import json
import urllib.error
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from kqtrueskill.fetch import challonge, hivemind
from kqtrueskill.fetch.kqcache import Cache

TODAY = date.today()


def iso(d: date) -> str:
    return d.isoformat()


class FakeHiveMind:
    """Serves the few list endpoints the fetch stage reads, 20 results a page like HiveMind."""

    def __init__(self, n_games=0):
        self.games = [self.game(i) for i in range(1, n_games + 1)]
        self.tournaments = []
        self.players, self.teams, self.matches = [], [], []
        self.urls = []

    @staticmethod
    def game(i, status="complete", start=None):
        return {"id": i, "status": status, "start_time": start or "2026-01-01T00:00:00Z",
                "winning_team": "blue", "users": []}

    def page(self, rows, n, base):
        chunk = rows[(n - 1) * 20: n * 20]
        nxt = f"{base}page={n + 1}" if n * 20 < len(rows) else None
        return {"count": len(rows), "next": nxt, "previous": None, "results": chunk}

    def __call__(self, url, headers):
        assert "User-Agent" in headers
        self.urls.append(url)
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        n = int(q.get("page", 1))
        if u.path == "/api/game/game/":
            return json.dumps(self.page(self.games, n, "/api/game/game/?")).encode()
        if u.path == "/api/tournament/tournament/":
            return json.dumps(self.page(self.tournaments, n, "/api/tournament/tournament/?format=json&")).encode()
        kind = u.path.split("/")[3]
        rows = {"player": self.players, "team": self.teams, "match": self.matches}[kind]
        rows = [r for r in rows if str(r["tournament"] if kind != "match" else r["tournament"]["id"]) == q["tournament_id"]]
        return json.dumps(self.page(rows, n, f"{u.path}?tournament_id={q['tournament_id']}&")).encode()


def cache(tmp_path, fake):
    return Cache(tmp_path, opener=fake, sleep=lambda s: None)


def logs():
    out = []
    return out, out.append


# -- games ----------------------------------------------------------------------------------

def test_games_start_from_newest_cached_page_and_refetch_partial(tmp_path):
    fake = FakeHiveMind(50)
    c = cache(tmp_path, fake)
    out = hivemind.fetch_games(c, after_id=0)  # first run: pages 1-3, the last one partial
    assert out["newest"] == 50 and hivemind.cached_pages(c) == [1, 2, 3]
    fake.games += [fake.game(i) for i in range(51, 76)]
    fake.urls.clear()
    out = hivemind.fetch_games(c)
    assert out["newest_before"] == 50 and out["newest"] == 75
    assert [u.rsplit("=", 1)[1] for u in fake.urls] == ["3", "4"]  # the partial page again, then the new one
    fake.urls.clear()
    hivemind.fetch_games(c)  # nothing new: only the (partial) newest page is read
    assert [u.rsplit("=", 1)[1] for u in fake.urls] == ["4"]


def test_games_max_pages_and_resume(tmp_path):
    fake = FakeHiveMind(20)
    c = cache(tmp_path, fake)
    hivemind.fetch_games(c, after_id=0)
    fake.games += [fake.game(i) for i in range(21, 101)]
    assert hivemind.fetch_games(c, max_pages=2)["newest"] == 60
    assert hivemind.fetch_games(c)["newest"] == 100


def test_games_after_id_skips_old_pages(tmp_path):
    fake = FakeHiveMind(200)
    c = cache(tmp_path, fake)
    hivemind.fetch_games(c, after_id=150)
    assert hivemind.cached_pages(c)[-3:] == [8, 9, 10]
    assert len(fake.urls) == 6  # page 1 for the total, probes 5, 8, 7, then 9-10 (8 is cached by then)


def test_games_deleted_upstream_refetches_shifted_pages(tmp_path):
    fake = FakeHiveMind(70)
    c = cache(tmp_path, fake)
    hivemind.fetch_games(c, after_id=0)
    del fake.games[30]  # game 31 (page 2) deleted: game 41 moves from page 3 to page 2
    fake.games += [fake.game(i) for i in range(71, 90)]
    hivemind.fetch_games(c)
    ids = [g["id"] for p in hivemind.cached_pages(c) for g in c.load(hivemind.page_path(c, p))["results"]]
    assert set(range(1, 90)) - {31} <= set(ids)


def test_games_in_progress_page_is_rechecked_once(tmp_path):
    fake = FakeHiveMind(39)
    now = datetime.now(timezone.utc)
    fake.games.append(fake.game(40, status="in_progress", start=now.isoformat().replace("+00:00", "Z")))
    fake.games.append(fake.game(41))
    c = cache(tmp_path, fake)
    hivemind.fetch_games(c, after_id=0)  # page 2 is full and frozen with game 40 unfinished
    fake.games[39]["status"] = "complete"
    fake.games += [fake.game(i) for i in range(42, 62)]
    hivemind.fetch_games(c)
    assert c.load(hivemind.page_path(c, 2))["results"][-1]["status"] == "complete"
    fake.urls.clear()
    hivemind.fetch_games(c)
    assert not any(u.endswith("page=2") for u in fake.urls)


# -- cache semantics ------------------------------------------------------------------------

def test_cache_reads_once_caches_http_failures_not_network_failures(tmp_path):
    calls = []

    def opener(url, headers):
        calls.append(url)
        if "missing" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if "flaky" in url:
            raise urllib.error.URLError("timeout")
        return b'{"ok": 1}'

    c = cache(tmp_path, opener)
    for _ in range(2):
        assert c.get(c.dir / "a.json", "https://kqhivemind.com/ok", lambda: c.read_json("https://kqhivemind.com/ok")) == {"ok": 1}
        assert c.get(c.dir / "b.json", "https://kqhivemind.com/missing",
                     lambda: c.read_json("https://kqhivemind.com/missing")) is None
        assert c.get(c.dir / "c.json", "https://kqhivemind.com/flaky",
                     lambda: c.read_json("https://kqhivemind.com/flaky")) is None
    assert calls.count("https://kqhivemind.com/ok") == 1
    assert calls.count("https://kqhivemind.com/missing") == 1
    assert calls.count("https://kqhivemind.com/flaky") == 2
    recs = [json.loads(line) for line in (c.dir / "index.jsonl").read_text().splitlines()]
    assert [(r["path"], r["status"]) for r in recs] == [("a.json", 200), ("b.json", 404)]
    assert Cache(tmp_path).fetched_at(c.dir / "a.json") is not None  # the index survives a restart


def test_rate_limit_per_host(tmp_path):
    t, slept = [0.0], []
    c = Cache(tmp_path, opener=lambda u, h: b"{}", sleep=lambda s: (slept.append(s), t.__setitem__(0, t[0] + s)),
              clock=lambda: t[0])
    c.read_url("https://kqhivemind.com/a")
    c.read_url("https://kqhivemind.com/b")
    c.read_url("https://challonge.com/x")  # another host: no wait
    c.read_url("https://challonge.com/y")
    assert slept == [0.5, 3.0]
    assert c.requests == {"kqhivemind.com": 2, "challonge.com": 2}


# -- tournaments, rosters, matches ----------------------------------------------------------

def tournament(tid, day, active=False):
    return {"id": tid, "name": f"T{tid}", "scene": 1, "scene_name": "sc", "slug": f"t{tid}", "date": iso(day),
            "is_active": active, "link_type": "manual", "description": ""}


def player(pid, tid, team, name):
    return {"id": pid, "name": name, "tournament": tid, "team": team, "scene": "sc", "user": None, "stats": []}


def seed(tmp_path, fake):
    """The state an earlier (old-script) run left: a tournament list and whole-list rosters."""
    raw = tmp_path / "hivemind" / "raw"
    raw.mkdir(parents=True)
    (raw / "raw_tournaments_1.json").write_text(json.dumps({"results": fake.tournaments[:2]}))
    (raw / "raw_tournaments_9.json").write_text(json.dumps({"results": []}))  # a page that no longer exists
    (raw / "player.json").write_text(json.dumps([player(1, 1, 10, "old"), player(2, 2, 20, "a")]))
    (raw / "team.json").write_text(json.dumps([{"id": 10, "name": "A", "tournament": 1},
                                               {"id": 20, "name": "B", "tournament": 2}]))


def test_tournaments_rosters_and_matches_incremental(tmp_path):
    fake = FakeHiveMind()
    fake.tournaments = [tournament(1, TODAY - timedelta(days=400)),  # old and final
                        tournament(2, TODAY - timedelta(days=3)),  # recent: rosters still changing
                        tournament(3, TODAY + timedelta(days=20)),  # upcoming, new since the last list
                        tournament(4, TODAY - timedelta(days=60), active=True)]  # a league still running
    seed(tmp_path, fake)
    fake.players = [player(1, 1, 10, "renamed upstream"), player(2, 2, 20, "a"), player(3, 2, 20, "late add"),
                    player(4, 3, 30, "signup")]
    fake.teams = [{"id": 10, "name": "A", "tournament": 1}, {"id": 20, "name": "B", "tournament": 2},
                  {"id": 30, "name": "C", "tournament": 3}]
    fake.matches = [{"id": 100, "tournament": {"id": 2, "name": "T2", "date": iso(TODAY)}, "is_complete": "True",
                     "bracket_info": {"id": 5, "stage_type": "single_elim"}, "winner_place": 1, "loser_place": 2,
                     "blue_team_info": {"name": "B"}, "gold_team_info": {"name": "X"},
                     "blue_score": 2, "gold_score": 0}]
    c = cache(tmp_path, fake)
    log, say = logs()

    tours, new = hivemind.fetch_tournaments(c, say)
    assert set(tours) == {1, 2, 3, 4} and new == {3, 4}
    assert not (tmp_path / "hivemind/raw/raw_tournaments_9.json").exists()

    assert hivemind.roster_targets(c, tours, new, TODAY) == [2, 3, 4]
    hivemind.fetch_rosters(c, tours, new, TODAY, log=say)
    players = {p["id"]: p["name"] for p in json.loads((tmp_path / "hivemind/raw/player.json").read_text())}
    assert players == {1: "old", 2: "a", 3: "late add", 4: "signup"}  # tournament 1 kept as it was

    hivemind.write_tables(c, TODAY, say)
    rosters = list(csv.DictReader(open(tmp_path / "hivemind/rosters.csv")))
    assert {r["player"] for r in rosters} == {"old", "a", "late add"}  # not the upcoming event's signups
    tcsv = list(csv.DictReader(open(tmp_path / "hivemind/tournaments.csv")))
    assert [r["tournament_id"] for r in tcsv] == ["1", "4", "2", "3"]

    assert hivemind.match_targets(c, tours, TODAY) == [1, 2, 4]  # not the upcoming one
    hivemind.fetch_matches(c, tours, TODAY, log=say)
    # next run: 1 is final (fetched long after its date); 2 is too recent to be; 4 is live
    assert hivemind.match_targets(c, tours, TODAY) == [2, 4]
    assert hivemind.roster_targets(c, tours, set(), TODAY) == [2, 3, 4]

    (tmp_path / "challonge").mkdir()
    challonge.write_matches(c, say)
    challonge.write_placements(c, say)
    places = list(csv.DictReader(open(tmp_path / "challonge/placements.csv")))
    assert [(p["tournament_id"], p["place"], p["team"]) for p in places] == [("2", "1", "B"), ("2", "2", "X")]


def test_roster_merge_drops_repeated_rows(tmp_path):
    fake = FakeHiveMind()
    fake.tournaments = [tournament(2, TODAY - timedelta(days=3))]
    seed(tmp_path, fake)
    raw = tmp_path / "hivemind/raw/player.json"
    raw.write_text(json.dumps(json.loads(raw.read_text()) * 2))  # the old whole-list paging repeated rows
    hivemind.merge_rosters(cache(tmp_path, fake), lambda m: None)
    assert sorted(p["id"] for p in json.loads(raw.read_text())) == [1, 2]


def test_failed_tournament_list_leaves_raw_files(tmp_path):
    fake = FakeHiveMind()
    fake.tournaments = [tournament(i, TODAY - timedelta(days=i)) for i in range(1, 30)]
    seed(tmp_path, fake)

    def opener(url, headers):
        if "page=2" in url:
            raise urllib.error.URLError("down")
        return fake(url, headers)

    before = (tmp_path / "hivemind/raw/raw_tournaments_1.json").read_text()
    with pytest.raises(urllib.error.URLError):
        hivemind.fetch_tournaments(cache(tmp_path, opener), lambda m: None)
    assert (tmp_path / "hivemind/raw/raw_tournaments_1.json").read_text() == before


def test_challonge_bracket_parse_and_places():
    state = {"TournamentStore": {"tournament": {"tournament_type": "single elimination"},
                                 "participants": [{"id": 1, "display_name": "A"}, {"id": 2, "display_name": "B"},
                                                  {"id": 3, "display_name": "C"}, {"id": 4, "display_name": "D"}],
                                 "matches_by_round": {
                                     "1": [{"id": 11, "player1": {"id": 1}, "player2": {"id": 2}, "winner_id": 1,
                                            "state": "complete", "games": [[3, 1]], "completed_at": "a"},
                                           {"id": 12, "player1": {"id": 3}, "player2": {"id": 4}, "winner_id": 3,
                                            "state": "complete", "games": [[3, 0]], "completed_at": "b"}],
                                     "2": [{"id": 13, "player1": {"id": 1}, "player2": {"id": 3}, "winner_id": 3,
                                            "state": "complete", "games": [[2, 3]], "completed_at": "c"}]}}}
    rows = challonge.bracket_matches("x", state)
    assert [(r["team1"], r["team2"], r["winner"], r["score1"]) for r in rows][-1] == ("A", "C", "C", 2)
    rows = list(csv.DictReader(io.StringIO(_csv(rows))))
    assert challonge.challonge_places(rows, "single elimination") == [(1, "C"), (2, "A"), (3, "B"), (3, "D")]


def _csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def test_data_check_rechecks_old_rosters_once_a_week(tmp_path):
    fake = FakeHiveMind()
    fake.tournaments = [tournament(1, TODAY - timedelta(days=400)), tournament(5, TODAY - timedelta(days=500)),
                        tournament(6, TODAY - timedelta(days=600))]
    seed(tmp_path, fake)
    fake.players = [player(1, 1, 10, "👑 crowned since"), player(5, 5, 50, "e")]
    fake.teams = [{"id": 10, "name": "A", "tournament": 1}, {"id": 50, "name": "E", "tournament": 5}]
    c = cache(tmp_path, fake)
    log, say = logs()
    tours, new = hivemind.fetch_tournaments(c, say)
    now = datetime.now(timezone.utc)
    # most missing games first, capped; a tournament not on HiveMind's list is skipped
    assert hivemind.recheck_targets(c, [5, 99, 1, 6], tours, now, limit=2) == [5, 1]
    hivemind.fetch_rosters(c, tours, set(), TODAY, log=say, recheck=[1, 99])
    players = {p["id"]: p["name"] for p in json.loads((tmp_path / "hivemind/raw/player.json").read_text())}
    assert players[1] == "👑 crowned since"
    # fetched just now: not again until RECHECK_DAYS have passed
    assert hivemind.recheck_targets(c, [1, 5], tours, now) == [5]
    assert hivemind.recheck_targets(c, [1, 5], tours, now + timedelta(days=hivemind.RECHECK_DAYS)) == [1, 5]
