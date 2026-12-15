"""HiveMind: every game, the tournament list, rosters and tournament matches, incrementally.

Games (cache/hivemind/games_page/<n>.json). The game list (/api/game/game/) ignores filters
and page sizes: 20 games a page, oldest id first. A full page never changes, so it is cached
for good; each run refetches the newest cached page (partial when cached, and it carries the
live total) and reads on to the end. Two corrections keep the frozen pages honest:
- if the newest page's first id moved (games deleted upstream shift every later page), the
  pages before it are refetched until one matches;
- a recent page cached with a game still in progress (not complete, started within
  IN_PROGRESS of the fetch) is refetched, so the finished game gets picked up.

Tournaments (hivemind/raw/raw_tournaments_<page>.json): the whole list, ~50 pages, is read
again each run (newest date first, so a new tournament shifts every page).

Rosters (hivemind/raw/{player,team}.json). Neither whole list has a stable order (paging
through one repeats some players and skips others), so each run fetches per tournament
(?tournament_id=, cached in cache/hivemind/{players,teams}_by_tournament/<id>.json) for
tournaments that are live, upcoming, recent (RECENT_DAYS), or new since the last list, and
merges those into the raw files. `--full-rosters` refetches every tournament's (~2,000 requests).

Matches (cache/hivemind/matches_by_tournament/<id>.json), for every tournament up to today.

A cached roster or match list is final once fetched at least FINAL_AFTER days after the
tournament's date; until then each run refetches it. Older rosters are also rechecked when the
site's data check (results/roster_recheck.json) lists their tournament as missing games, so a
fix made on HiveMind long after the event (a 👑 on the queen's name, a missing player) is
picked up: up to RECHECK_MAX per run, each at most once every RECHECK_DAYS. A final match
list is also refetched when a game from the last ACTIVE_DAYS names a match it lacks and was
played after the list was fetched (leagues add matches for weeks after their start date).
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .kqcache import Cache, write_atomic

API = "https://kqhivemind.com/api"
GAME_LIST = f"{API}/game/game/"
TOURNAMENT_LIST = f"{API}/tournament/tournament/?format=json"
PAGE = 20
FINAL_AFTER = timedelta(days=7)
RECENT_DAYS = 30
ACTIVE_DAYS = 120  # an `is_active` tournament (a league, say) is refetched every run for this long
IN_PROGRESS = timedelta(hours=2)
RECHECK_PAGES = 200  # how far back from the newest page to look for in-progress games
MAX_SHIFT_PAGES = 50

Log = Callable[[str], None]


def _log(msg: str) -> None:
    print(msg, flush=True)


def day_of(t: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(t.get("date"))).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def is_live(t: dict, today: date) -> bool:
    """Marked active on HiveMind and started recently (old events keep stale active flags)."""
    day = day_of(t)
    return bool(t.get("is_active")) and day is not None and day.date() >= today - timedelta(days=ACTIVE_DAYS)


def is_final(c: Cache, path: Path, day: datetime) -> bool:
    """True if `path` is cached and was fetched at least FINAL_AFTER after `day`."""
    if not path.exists():
        return False
    at = c.fetched_at(path)
    return at is not None and at >= day + FINAL_AFTER


# -- games ----------------------------------------------------------------------------------

def page_path(c: Cache, n: int) -> Path:
    return c.dir / "hivemind" / "games_page" / f"{n}.json"


def get_page(c: Cache, n: int, force: bool = False) -> dict | None:
    """{count, results} for page n; a cached partial page is refetched."""
    path = page_path(c, n)
    cached = c.load(path)
    if isinstance(cached, dict) and len(cached.get("results", [])) < PAGE:
        force = True  # the last page was still filling when cached
    url = f"{GAME_LIST}?page={n}"
    return c.get(path, url, lambda: {k: v for k, v in c.read_json(url).items() if k in ("count", "results")}, force)


def cached_pages(c: Cache) -> list[int]:
    d = c.dir / "hivemind" / "games_page"
    return sorted(int(f.stem) for f in d.glob("*.json") if f.stem.isdigit()) if d.exists() else []


def _ids(page: dict | None) -> list[int]:
    return [int(g["id"]) for g in (page or {}).get("results", [])]


def first_page_after(c: Cache, game_id: int, total: int) -> int:
    """Smallest page whose last id is > game_id (binary search, cached pages where possible)."""
    lo, hi = 1, max(1, (total + PAGE - 1) // PAGE)
    while lo < hi:
        mid = (lo + hi) // 2
        ids = _ids(get_page(c, mid))
        if ids and ids[-1] > game_id:
            hi = mid
        else:
            lo = mid + 1
    return lo


def _in_progress(c: Cache, n: int) -> bool:
    """Cached page n holds a game that wasn't finished but had only just started when fetched."""
    page = c.load(page_path(c, n))
    at = c.fetched_at(page_path(c, n))
    if not page or at is None:
        return False
    for g in page.get("results", []):
        if g.get("status") != "complete":
            try:
                start = datetime.fromisoformat(str(g.get("start_time")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if at - start < IN_PROGRESS:
                return True
    return False


def fetch_games(c: Cache, after_id: int | None = None, max_pages: int | None = None, log: Log = _log) -> dict:
    """Cache every game page past the newest cached one. Returns a summary."""
    pages = cached_pages(c)
    if after_id is None and not pages:
        raise SystemExit("no cached game pages: pass --after-id (the HiveMind export's highest game id)")
    newest_before = max(_ids(c.load(page_path(c, pages[-1]))), default=None) if pages else after_id
    if after_id is None:
        last = pages[-1]
        old_first = _ids(c.load(page_path(c, last)))[:1]
        live = get_page(c, last, force=True)
        if live is None:
            raise SystemExit(f"could not read game page {last}")
        total = int(live["count"])
        # games deleted upstream shift every later page down: refetch back to a page that still matches
        p, steps = last, 0
        while old_first and _ids(live)[:1] != old_first and p > 1 and steps < MAX_SHIFT_PAGES:
            log(f"  game page {p} moved (first id {old_first[0]} -> {_ids(live)[:1]}); refetching page {p - 1}")
            p, steps = p - 1, steps + 1
            old_first = _ids(c.load(page_path(c, p)))[:1]
            live = get_page(c, p, force=True)
        recheck = [n for n in pages[-RECHECK_PAGES:] if n < p and _in_progress(c, n)]
        for n in recheck:
            get_page(c, n, force=True)
        start = last + 1
    else:
        first = get_page(c, 1, force=True)
        total = int(first["count"])
        start, recheck = first_page_after(c, after_id, total), []
    end = (total + PAGE - 1) // PAGE
    if max_pages is not None:
        end = min(end, start + max_pages - 1)
    log(f"games: {total} on HiveMind; newest cached id {newest_before}; "
        f"rechecked {len(recheck)} pages with games in progress; reading pages {start}-{end}")
    for i, p in enumerate(range(start, end + 1), 1):
        get_page(c, p)
        if i % 200 == 0:
            log(f"  page {p}/{end}")
    newest = max(_ids(c.load(page_path(c, max(cached_pages(c))))), default=newest_before)
    log(f"games: newest cached id now {newest}")
    return {"total": total, "pages_read": max(0, end - start + 1), "newest_before": newest_before,
            "newest": newest}


# -- tournaments ----------------------------------------------------------------------------

def raw_dir(c: Cache) -> Path:
    return c.root / "hivemind" / "raw"


def load_tournaments(c: Cache) -> dict[int, dict]:
    return {int(t["id"]): t for f in sorted(raw_dir(c).glob("raw_tournaments_*.json"))
            for t in json.loads(f.read_text())["results"]}


def fetch_tournaments(c: Cache, log: Log = _log) -> tuple[dict[int, dict], set[int]]:
    """Reread the tournament list into raw_tournaments_<page>.json. Returns (tournaments, new ids)."""
    old = load_tournaments(c)
    pages, url = [], TOURNAMENT_LIST
    while url:  # read every page before writing any, so a failure leaves the old list whole
        data = c.read_json(url)
        pages.append(data)
        nxt = data.get("next")
        url = nxt and (nxt if nxt.startswith("http") else "https://kqhivemind.com" + nxt)
    raw = raw_dir(c)
    for i, data in enumerate(pages, 1):
        write_atomic(raw / f"raw_tournaments_{i}.json", json.dumps(data))
    for f in sorted(raw.glob("raw_tournaments_*.json")):
        if int(f.stem.rsplit("_", 1)[1]) > len(pages):
            f.unlink()
    tours = load_tournaments(c)
    new = set(tours) - set(old)
    gone = set(old) - set(tours)
    log(f"tournaments: {len(tours)} ({len(new)} new{f', {len(gone)} no longer listed: {sorted(gone)}' if gone else ''})")
    return tours, new


# -- rosters --------------------------------------------------------------------------------

def roster_path(c: Cache, kind: str, tid: int) -> Path:
    return c.dir / "hivemind" / f"{kind}s_by_tournament" / f"{tid}.json"


def roster_targets(c: Cache, tours: dict[int, dict], new: set[int], today: date,
                   recent_days: int = RECENT_DAYS) -> list[int]:
    """Tournaments whose rosters may have changed: live, upcoming, recent or new, and not final."""
    cutoff = datetime.combine(today - timedelta(days=recent_days), datetime.min.time(), timezone.utc)
    out = []
    for tid, t in sorted(tours.items()):
        day = day_of(t)
        if day is None:
            continue
        live = is_live(t, today)
        if not (live or day >= cutoff or tid in new):
            continue
        if not live and all(is_final(c, roster_path(c, k, tid), day) for k in ("player", "team")):
            continue
        out.append(tid)
    return out


RECHECK_MAX, RECHECK_DAYS = 60, 7


def recheck_targets(c: Cache, recheck: list[int], tours: dict[int, dict], now: datetime,
                    limit: int = RECHECK_MAX, days: int = RECHECK_DAYS) -> list[int]:
    """The first `limit` tournaments of `recheck` (most missing games first) whose roster wasn't fetched in `days`."""
    out = []
    for tid in recheck:
        if tid not in tours or len(out) >= limit:
            continue
        at = c.fetched_at(roster_path(c, "player", tid))
        if at is None or now - at >= timedelta(days=days):
            out.append(tid)
    return out


def fetch_roster(c: Cache, kind: str, tid: int, force: bool) -> list | None:
    url = f"{API}/tournament/{kind}/?format=json&tournament_id={tid}"
    return c.get(roster_path(c, kind, tid), url, lambda: c.paged(url), force)


def merge_rosters(c: Cache, log: Log = _log) -> None:
    """player.json/team.json: every tournament fetched per tournament replaces its rows.

    The old whole-list files repeat some rows and miss others (the lists have no stable order,
    so paging through them skips and repeats); rows are kept once per id."""
    for kind in ("player", "team"):
        path = raw_dir(c) / f"{kind}.json"
        rows = json.loads(path.read_text()) if path.exists() else []
        fresh: dict[int, list] = {}
        d = c.dir / "hivemind" / f"{kind}s_by_tournament"
        for f in sorted(d.glob("*.json")) if d.exists() else []:
            data = c.load(f)
            if isinstance(data, list):
                fresh[int(f.stem)] = data
        before = len(rows)
        merged = {r["id"]: r for r in rows if int(r["tournament"]) not in fresh}
        merged.update((r["id"], r) for t in sorted(fresh) for r in fresh[t])
        rows = list(merged.values())
        write_atomic(path, json.dumps(rows))
        log(f"rosters: {kind}.json {before} -> {len(rows)} rows ({len(fresh)} tournaments fetched per tournament)")


def fetch_rosters(c: Cache, tours: dict[int, dict], new: set[int], today: date, recent_days: int = RECENT_DAYS,
                  limit: int | None = None, full: bool = False, log: Log = _log,
                  recheck: list[int] = (), recheck_max: int = RECHECK_MAX) -> int:
    """Refetch the rosters that may have changed (every tournament's, if `full`), plus up to
    `recheck_max` of the data check's `recheck` list, then merge."""
    todo = sorted(t for t in tours if day_of(tours[t])) if full else roster_targets(c, tours, new, today, recent_days)
    todo = todo[:limit] if limit is not None else todo
    extra = [] if full else [t for t in recheck_targets(c, list(recheck), tours, datetime.now(timezone.utc), recheck_max)
                             if t not in todo]
    todo = todo + extra
    log(f"rosters: {len(todo)} tournaments to (re)fetch ({len(extra)} rechecked for the data check)")
    for tid in todo:
        for kind in ("player", "team"):
            fetch_roster(c, kind, tid, force=True)
    merge_rosters(c, log)
    return len(todo)


def write_tables(c: Cache, today: date, log: Log = _log) -> None:
    """hivemind/tournaments.csv and rosters.csv from the raw files (was hivemind_rosters.py)."""
    T = load_tournaments(c)
    teams = {t["id"]: t for t in json.loads((raw_dir(c) / "team.json").read_text())}
    players = json.loads((raw_dir(c) / "player.json").read_text())
    nteams: dict[int, int] = {}
    for tm in teams.values():
        nteams[tm["tournament"]] = nteams.get(tm["tournament"], 0) + 1
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["tournament_id", "date", "name", "scene", "link_type", "num_teams", "url"])
    for t in sorted(T.values(), key=lambda t: (t["date"], t["id"])):
        w.writerow([t["id"], t["date"], t["name"], t["scene_name"], t["link_type"], nteams.get(t["id"], 0),
                    f"https://kqhivemind.com/t/{t['scene_name']}/{t['slug']}"])
    write_atomic(c.root / "hivemind" / "tournaments.csv", buf.getvalue())
    buf, n = io.StringIO(), 0
    w = csv.writer(buf)
    w.writerow(["tournament_id", "date", "tournament", "tournament_scene", "team_id", "team", "player_id", "player",
                "player_scene", "games", "wins", "losses"])
    for p in sorted(players, key=lambda p: (T.get(p["tournament"], {}).get("date", ""), p["tournament"], p["team"] or 0,
                                            p["name"])):
        t = T.get(p["tournament"], {})
        if t.get("date", "9") >= today.isoformat():
            continue  # rosters of events that haven't happened yet
        st = {s["name"]: s["value"] for s in p.get("stats") or []}
        w.writerow([p["tournament"], t.get("date"), t.get("name"), t.get("scene_name"), p["team"],
                    teams.get(p["team"], {}).get("name", ""), p["id"], p["name"], p["scene"], st.get("games"),
                    st.get("wins"), st.get("losses")])
        n += 1
    write_atomic(c.root / "hivemind" / "rosters.csv", buf.getvalue())
    log(f"tables: tournaments.csv {len(T)} tournaments, rosters.csv {n} player rows")


# -- matches --------------------------------------------------------------------------------

def matches_path(c: Cache, tid: int) -> Path:
    return c.dir / "hivemind" / "matches_by_tournament" / f"{tid}.json"


def _start(g: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(g.get("start_time")).replace("Z", "+00:00"))
    except ValueError:
        return None


def outdated_match_lists(c: Cache, today: date, log: Log = _log) -> set[int]:
    """Tournaments whose cached match list was fetched before a game of the last ACTIVE_DAYS that
    names a match the list lacks (a league adding matches long after its start date, say).

    Each such match's tournament comes from /tournament/match/<id>/ (cache/hivemind/match_by_id)."""
    known: set[int] = set()
    for f in (c.dir / "hivemind" / "matches_by_tournament").glob("*.json"):
        known.update(int(m["id"]) for m in c.load(f) or [] if isinstance(m, dict) and "id" in m)
    cutoff = datetime.combine(today - timedelta(days=ACTIVE_DAYS), datetime.min.time(), tzinfo=timezone.utc)
    orphans: dict[int, datetime] = {}  # match id -> latest start of a game naming it
    for n in reversed(cached_pages(c)):
        games = (c.load(page_path(c, n)) or {}).get("results", [])
        starts = [s for s in map(_start, games) if s is not None]
        if starts and max(starts) < cutoff:
            break
        for g in games:
            mid, st = g.get("tournament_match"), _start(g)
            if mid and int(mid) not in known and st is not None and st >= cutoff:
                orphans[int(mid)] = max(st, orphans.get(int(mid), st))
    out = set()
    for mid, st in orphans.items():
        url = f"{API}/tournament/match/{mid}/"
        m = c.get(c.dir / "hivemind" / "match_by_id" / f"{mid}.json", url, lambda: c.read_json(url))
        tid = ((m or {}).get("tournament") or {}).get("id")
        at = c.fetched_at(matches_path(c, int(tid))) if tid else None
        if tid and (at is None or at < st):
            out.add(int(tid))
    log(f"matches: {len(orphans)} matches of recent games are in no cached list; "
        f"{len(out)} tournaments' lists predate those games")
    return out


def match_targets(c: Cache, tours: dict[int, dict], today: date, log: Log = _log) -> list[int]:
    """Tournaments up to today whose match list is missing, not final yet, live, or outdated
    (see outdated_match_lists)."""
    outdated = outdated_match_lists(c, today, log)
    out = []
    for tid, t in sorted(tours.items()):
        day = day_of(t)
        if day is None or day.year < 2015 or day.date() > today:
            continue
        if is_live(t, today) or tid in outdated or not is_final(c, matches_path(c, tid), day):
            out.append(tid)
    return out


def fetch_matches(c: Cache, tours: dict[int, dict], today: date, limit: int | None = None,
                  log: Log = _log) -> list[int]:
    todo = match_targets(c, tours, today, log)
    todo = todo[:limit] if limit is not None else todo
    log(f"matches: {len(todo)} tournaments to (re)fetch")
    for tid in todo:
        url = f"{API}/tournament/match/?tournament_id={tid}"
        c.get(matches_path(c, tid), url, lambda: c.paged(url + "&page=1&limit=100"), force=True)
    return todo


def fetch_match_games(c: Cache, tids: list[int], log: Log = _log) -> int:
    """Games of the completed matches of `tids` (cache/hivemind/games_by_match; was fetch_match_games.py).

    The game pages already hold every game, so this is optional (--match-games)."""
    n = 0
    for tid in tids:
        for m in c.load(matches_path(c, tid)) or []:
            if str(m.get("is_complete")) != "True":
                continue
            mid = int(m["id"])
            url = f"{GAME_LIST}?tournament_match_id={mid}"
            path = c.dir / "hivemind" / "games_by_match" / f"{mid}.json"
            n += not path.exists()
            c.get(path, url, lambda: c.paged(url + "&page=1&limit=100"))
    log(f"match games: {n} matches fetched")
    return n
