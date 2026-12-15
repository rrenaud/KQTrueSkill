"""One row per tournament team, for the dashboard's team pages.

A team is a (tournament, team name) pair seen in the rated games (results/games.json),
joined to its HiveMind tournament team (kq_tournament_sheets/hivemind/raw/team.json)
for the roster and team-page link, to placements (challonge/placements.csv) for its
top-three place, and to Challonge brackets (challonge/matches.csv) for bracket links.

"finish" is the team's knockout result: where it went out of the tournament's final
elimination bracket, as a tied range ("5th–6th"), or "groups" when the tournament has a
knockout bracket the team didn't reach. HiveMind-run brackets record each loser's place
(loser_place). For Challonge brackets it is derived: a team's place is one more than the
number of teams knocked out after it (single elimination: its loss; double elimination:
its loss in the losers' bracket, or the grand final).

"Similar teams" are other teams that share core players: players in at least a
quarter of the team's rated games (or the HiveMind roster when the team has no
rated lineups with known players). Similarity is Jaccard overlap of core sets,
with at least two players shared.

Writes results/teams.json.

    python scripts/export_teams.py
"""

from __future__ import annotations

import csv
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, hivemind_players  # noqa: E402

SHEETS = DEFAULT_SHEETS_DIR
CORE_SHARE = 0.25
MAX_SIMILAR = 6


def ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _ranges(out_key: dict[str, float], champion: str | None) -> dict[str, tuple[int, int]]:
    """(first, last) place per team from how late it went out (higher key = later; champion first)."""
    keys = sorted(set(out_key.values()), reverse=True)
    places, above = {}, 1 if champion else 0
    if champion:
        places[champion] = (1, 1)
    for k in keys:
        tied = [t for t, v in out_key.items() if v == k]
        for t in tied:
            places[t] = (above + 1, above + len(tied))
        above += len(tied)
    return places


def hivemind_finish(path: Path) -> tuple[str, dict[str, tuple[int, int]]] | None:
    """Knockout places from a HiveMind-run bracket: (bracket name, {norm team: (first, last)})."""
    if not path.exists():
        return None
    ms = json.loads(path.read_text())
    if not isinstance(ms, list):
        return None
    size, has_winner, name = Counter(), set(), {}
    for m in ms:
        b = m.get("bracket_info") or {}
        if b.get("stage_type") in ("double_elim", "single_elim"):
            size[b.get("id")] += 1
            name[b.get("id")] = b.get("name") or "Knockout"
            if str(m.get("winner_place")) == "1":
                has_winner.add(b.get("id"))
    if not has_winner:
        return None
    main = max(has_winner, key=lambda b: size[b])
    place = {}
    for m in sorted(ms, key=lambda m: m.get("id") or 0):  # a grand-final reset's second match decides
        if (m.get("bracket_info") or {}).get("id") != main or str(m.get("is_complete")) != "True":
            continue
        blue, gold = (m.get("blue_team_info") or {}).get("name"), (m.get("gold_team_info") or {}).get("name")
        win, lose = (blue, gold) if int(m.get("blue_score") or 0) > int(m.get("gold_score") or 0) else (gold, blue)
        for team, p in ((win, m.get("winner_place")), (lose, m.get("loser_place"))):
            if team and p not in (None, "None", ""):
                place[norm(team)] = int(p)
    count = Counter(place.values())
    return name[main], {t: (p, p + count[p] - 1) for t, p in place.items()}


def challonge_finish(rows: list[dict]) -> tuple[str, dict[str, tuple[int, int]]] | None:
    """Knockout places from the tournament's largest Challonge elimination bracket. Group stages
    aren't always flagged, so a bracket counts as elimination when no team loses more than twice
    and, without a losers' side (negative rounds), at most one team (a third-place match) loses twice."""
    loser = lambda r: r["team2"] if r["winner"] == r["team1"] else r["team1"]  # noqa: E731
    by_bracket = defaultdict(list)
    for r in rows:
        if r["group"] != "True" and r["state"] == "complete" and r["winner"]:
            by_bracket[r["bracket"]].append(r)
    def is_elim(ms):
        losses = Counter(loser(r) for r in ms)
        double = any(int(r["round"]) < 0 for r in ms)
        return max(losses.values()) <= 2 and (double or sum(v == 2 for v in losses.values()) <= 1)
    elim = {b: ms for b, ms in by_bracket.items() if is_elim(ms)}
    if not elim:
        return None
    bracket, done = max(elim.items(), key=lambda kv: len({t for r in kv[1] for t in (r["team1"], r["team2"])}))
    top = max(int(r["round"]) for r in done)
    final = max((r for r in done if int(r["round"]) == top), key=lambda r: (r["completed_at"], int(r["match_id"])))
    double = any(int(r["round"]) < 0 for r in done)
    out = {}
    for r in done:
        rnd = int(r["round"])
        if double and rnd > 0 and r is not final:
            continue  # a winners'-bracket loss only drops a team to the losers' bracket
        out[norm(loser(r))] = (10 ** 6 if r is final else abs(rnd))
    champion = norm(final["winner"])
    out.pop(champion, None)
    return bracket, _ranges(out, champion)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    return "".join(ch for ch in s if ch.isalnum())


def main() -> None:
    tours = {r["name"]: r for r in csv.DictReader(open(SHEETS / "hivemind/tournaments.csv"))}
    tour_by_id = {int(r["tournament_id"]): r for r in tours.values()}
    hm_team = {(int(t["tournament"]), norm(t["name"])): int(t["id"])
               for t in json.load(open(SHEETS / "hivemind/raw/team.json"))}
    roster = defaultdict(dict)  # HM team id -> {user id: name}
    for p in hivemind_players(SHEETS):
        if p.get("user") and p.get("team"):
            roster[int(p["team"])].setdefault(int(p["user"]), p["name"])
    placements = [r for r in csv.DictReader(open(SHEETS / "challonge/placements.csv")) if r["tournament_id"].isdigit()]
    place = {(int(r["tournament_id"]), norm(r["team"])): int(r["place"]) for r in placements}
    # bracket winners for the site, including winners with no rated games (no team page)
    winners = {}
    for r in placements:
        if r["place"] == "1":
            winners.setdefault(r["tournament_id"], r["team"])
    Path("results/bracket_winners.json").write_text(json.dumps(winners, ensure_ascii=False, sort_keys=True, indent=0))
    brackets = defaultdict(set)
    for r in csv.DictReader(open(SHEETS / "challonge/matches.csv")):
        if r["hm_tournament_id"].isdigit() and r["challonge_url"]:
            brackets[int(r["hm_tournament_id"])].add(r["challonge_url"])
    ratings = {(p["id"], p["role"]): p for p in json.load(open("results/ratings.json"))["players"]}
    ch_rows = defaultdict(list)
    for r in csv.DictReader(open(SHEETS / "challonge/matches.csv")):
        if r["hm_tournament_id"].isdigit():
            ch_rows[int(r["hm_tournament_id"])].append(r)
    knockout_cache: dict[int, tuple[str, dict] | None] = {}

    def knockout(tid: int):
        if tid not in knockout_cache:
            knockout_cache[tid] = (hivemind_finish(SHEETS / f"cache/hivemind/matches_by_tournament/{tid}.json")
                                   or (challonge_finish(ch_rows[tid]) if ch_rows.get(tid) else None))
        return knockout_cache[tid]

    # group rated games by (event, team name)
    teams: dict[tuple[str, str], dict] = {}
    for g in json.load(open("results/games.json")):
        if not g["event"] or g["event"] not in tours:
            continue
        for side, other in (("blue", "gold"), ("gold", "blue")):
            name = g[f"{side}_team"]
            if not name:
                continue
            t = teams.setdefault((g["event"], name), {
                "games": 0, "won": 0, "expected": 0.0, "first": g["start"], "last": g["start"],
                "queen": Counter(), "drone": Counter(), "names": {}, "opponents": Counter(), "logged_in": 0})
            won = g["blue_won"] if side == "blue" else not g["blue_won"]
            p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
            t["games"] += 1
            t["won"] += int(won)
            t["expected"] += p
            t["logged_in"] += g["source"] == "hm"
            t["first"], t["last"] = min(t["first"], g["start"]), max(t["last"], g["start"])
            if g[f"{other}_team"]:
                t["opponents"][g[f"{other}_team"]] += 1
            for i, seat in enumerate(g[side]):
                if seat["id"] is None:
                    continue
                (t["queen"] if i == 0 else t["drone"])[seat["id"]] += 1
                t["names"][seat["id"]] = seat["name"]

    rows, cores = [], {}
    for (event, name), t in teams.items():
        tr = tour_by_id[int(tours[event]["tournament_id"])]
        tid = int(tr["tournament_id"])
        team_id = hm_team.get((tid, norm(name)))
        key = str(team_id) if team_id else f"t{tid}:{name}"
        appear = t["queen"] + t["drone"]
        members = []
        for uid, n in appear.most_common():
            q, d = t["queen"][uid], t["drone"][uid]
            role = "queen" if q >= d else "drone"
            r = ratings.get((uid, role))
            members.append({"id": uid, "name": t["names"][uid], "queen": q, "drone": d,
                            "seat_win": r["seat_win"] if r else None, "role": role})
        listed = roster.get(team_id, {}) if team_id else {}
        for uid, n in listed.items():
            if uid not in appear:
                members.append({"id": uid, "name": n, "queen": 0, "drone": 0, "seat_win": None, "role": None})
        core = {uid for uid, n in appear.items() if uid > 0 and n >= max(2, CORE_SHARE * t["games"])} \
            or set(listed)
        cores[key] = core
        main_queen = t["queen"].most_common(1)[0][0] if t["queen"] else None
        drones = [m["seat_win"] for m in members if m["drone"] and m["seat_win"] is not None
                  and m["drone"] >= CORE_SHARE * t["games"]][:4]
        qr = ratings.get((main_queen, "queen")) if main_queen else None
        ko = knockout(tid)
        finish = None
        if ko:
            rng = ko[1].get(norm(name))
            finish = ({"first": rng[0], "last": rng[1], "bracket": ko[0], "in_bracket": len(ko[1]),
                       "label": ordinal(rng[0]) + (f"–{ordinal(rng[1])}" if rng[1] != rng[0] else "")}
                      if rng else {"label": "Groups", "bracket": ko[0], "in_bracket": len(ko[1])})
        rows.append({
            "key": key, "team_id": team_id, "name": name, "event": event, "tournament_id": tid,
            "date": tr["date"], "scene": tr["scene"], "tournament_url": tr["url"],
            "team_url": f"https://kqhivemind.com/tournament-team/{team_id}" if team_id else None,
            "brackets": sorted(brackets.get(tid, [])),
            "place": place.get((tid, norm(name))),
            "finish": finish,
            "games": t["games"], "won": t["won"], "expected": round(t["expected"], 2),
            "logged_in": t["logged_in"], "first": t["first"], "last": t["last"],
            "queen_id": main_queen, "queen": t["names"].get(main_queen) if main_queen else None,
            "queen_seat_win": qr["seat_win"] if qr else None,
            "drone_seat_win": round(sum(drones) / len(drones), 4) if drones else None,
            "members": members,
            "opponents": [{"name": n, "games": c} for n, c in t["opponents"].most_common()],
        })

    by_player = defaultdict(set)
    for k, c in cores.items():
        for uid in c:
            by_player[uid].add(k)
    info = {r["key"]: r for r in rows}
    for r in rows:
        mine = cores[r["key"]]
        shared = Counter(k for uid in mine for k in by_player[uid] if k != r["key"])
        sims = []
        for k, n in shared.items():
            if n < 2:
                continue
            o = info[k]
            jac = n / len(mine | cores[k])
            names = sorted((r_["name"] for r_ in r["members"] if r_["id"] in cores[k] and r_["id"] in mine))
            sims.append({"key": k, "name": o["name"], "event": o["event"], "date": o["date"], "place": o["place"],
                         "finish": o["finish"],
                         "shared": n, "overlap": round(jac, 3), "shared_names": names,
                         "same_queen": o["queen_id"] is not None and o["queen_id"] == r["queen_id"]})
        r["similar"] = sorted(sims, key=lambda s: (-s["overlap"], -s["shared"], s["date"]))[:MAX_SIMILAR]
        r["n_similar"] = len(sims)

    # teams in the tournament: HiveMind's registered count, else the teams seen in rated games
    seen = Counter(r["tournament_id"] for r in rows)
    for r in rows:
        r["n_teams"] = int(tour_by_id[r["tournament_id"]]["num_teams"] or 0) or seen[r["tournament_id"]]
    for r in rows:
        for sm in r["similar"]:
            sm["n_teams"] = info[sm["key"]]["n_teams"]
    rows.sort(key=lambda r: (r["date"], r["event"], r["place"] or 99, r["name"]))
    Path("results/teams.json").write_text(json.dumps(rows, ensure_ascii=False))
    linked = sum(r["team_id"] is not None for r in rows)
    print(f"wrote results/teams.json: {len(rows)} teams in {len({r['tournament_id'] for r in rows})} tournaments; "
          f"{linked} linked to a HiveMind team, {sum(r['place'] is not None for r in rows)} with a placement, "
          f"{sum(bool(r['similar']) for r in rows)} with similar teams")


if __name__ == "__main__":
    main()
