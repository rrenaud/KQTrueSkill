"""Import the 2016-2020 match spreadsheets of the old KQTrueSkill (old/KQTrueSkill/datasets)
and link their players to HiveMind accounts.

The old data is set-level: for each tournament, team rosters (full names + scene tags) and
set results (team 1 wins, team 2 wins). No queen, no per-game detail.

Linking. Every HiveMind account gets the names it is known by: login names, linked roster
entries, Google-sheet names (results/aliases.json) and data/player_aliases.csv. An old
name is matched against them in tiers:
    4  full name equal
    3  "First L", "First SCENE" (Andy KC) or a quoted nickname (Matthew "Arde" Zwilling)
    2  an old single-word name equal
    1  first name, last name, or a 3+ letter prefix of either (KatieDFW ~ Katie)
An account also known as "First Otherlast" is never a tier 1-3 match. Evidence = 1 if one
of the account's HiveMind scenes matches an old scene tag, + 1 per old teammate (already
linked) who has shared a HiveMind roster with the account, up to 3. The best account in
the best tier links if: tier 4, evidence at least the next tier-4 account's (two accounts
with one full name are usually one person); tier 2-3, evidence 1+ and ahead by 1+;
tier 1, 2+ teammates and ahead by 2+. Each account keeps only its strongest old name and
that name's spelling variants. Three passes, so teammate evidence builds on earlier links.
data/legacy_link_overrides.csv (old_name,user_id; blank user_id = never link) wins.

Writes:
    results/legacy_sets.csv       one row per set, both teams' linked member ids
    results/legacy_links.csv      every old name: link, tier, evidence, best candidate, runner-up
    results/legacy_ratings.csv    team-mean Weng-Lin over the old sets, per linked account
    results/legacy.json           tournaments, teams, sets and per-player history for the site
    results/legacy_links.md       summary

    python scripts/legacy_import.py
"""

from __future__ import annotations

import bisect
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.hivemind import user_tables  # noqa: E402
from kqtrueskill.legacy import LINKS, load_old, scene_key  # noqa: E402
from kqtrueskill.raters import sigmoid  # noqa: E402
from kqtrueskill.tournament import (DEFAULT_SHEETS_DIR, PLAYER_ALIASES, _load_rosters, hivemind_players,  # noqa: E402
                                    norm_name)

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "data/legacy_link_overrides.csv"


class Accounts:
    """HiveMind accounts: the names each is known by, scenes, and co-rostered accounts."""

    def __init__(self):
        players = hivemind_players()
        names: dict[int, Counter] = defaultdict(Counter)
        for uid, name, n in user_tables()["user_names"][["user_id", "name", "count"]].itertuples(index=False):
            names[int(uid)][name] += int(n)
        for p in players:
            if p["user"] and p["name"]:
                names[int(p["user"])][p["name"]] += 1
        for a in json.load(open(ROOT / "results/aliases.json")):
            if a["id"] > 0:
                for al in a["aliases"]:
                    names[a["id"]][al["name"]] += al["roster"] + al["sheet"] + al["login"]
        if PLAYER_ALIASES.exists():
            for r in pd.read_csv(PLAYER_ALIASES).itertuples():
                names[int(r.user_id)][r.name] += 1
                names[int(r.user_id)][r.canonical] += 1
        self.display = {u: c.most_common(1)[0][0] for u, c in names.items()}
        self.uses = {u: sum(c.values()) for u, c in names.items()}
        self.full_names: dict[int, set[tuple[str, str]]] = defaultdict(set)  # (first, last) of multi-word names
        for u, c in names.items():
            for n in c:
                t = norm_name(re.sub(r"\(.*?\)|\[.*?\]", "", n)).split()
                if len(t) >= 2 and all(len(x) >= 2 and x.isalpha() for x in (t[0], t[-1])):
                    self.full_names[u].add((t[0], t[-1]))
        self.index: dict[str, set[int]] = defaultdict(set)
        for u, c in names.items():
            for n in c:
                for k in {norm_name(n), norm_name(re.sub(r"\(.*?\)|\[.*?\]", "", n))}:
                    if k:
                        self.index[k].add(u)
        self.keys = sorted(self.index)

        scene_of = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/rosters.csv").set_index("player_id").player_scene
        self.scenes: dict[int, set[str]] = defaultdict(set)
        for p in players:
            s = p["scene"] or scene_of.get(p["id"])
            if p["user"] and isinstance(s, str):
                self.scenes[int(p["user"])].add(scene_key(s))

        rosters = _load_rosters(DEFAULT_SHEETS_DIR)
        self.teams: dict[int, set[int]] = defaultdict(set)
        for team, members in rosters.roster.items():
            for u in members:
                if u > 0:
                    self.teams[u].add(team)

    def look(self, key: str) -> set[int]:
        return self.index.get(key, set())

    def prefixed(self, stem: str) -> set[int]:
        """Accounts with a single-word name starting with `stem` (3+ letters)."""
        out = set()
        lo = bisect.bisect_left(self.keys, stem)
        for k in self.keys[lo:]:
            if not k.startswith(stem):
                break
            if " " not in k:
                out |= self.index[k]
        return out

    def candidates(self, name: str, scenes: set[str]) -> dict[int, tuple[int, str]]:
        """account -> (tier, method). Tiers: 4 full name; 3 "First L", "First SCENE" or a quoted
        nickname; 2 an old single-word name equal; 1 first name, last name or a prefix of either."""
        nick = re.findall(r'"([^"]+)"', name)
        n = norm_name(re.sub(r'"[^"]*"', " ", name))
        toks = n.split()
        out: dict[int, tuple[int, str]] = {}

        def add(us, tier, method):
            for u in us:
                if out.get(u, (0, ""))[0] < tier:
                    out[u] = (tier, method)

        for k in nick:
            add(self.look(norm_name(k)), 3, "nickname")
        if len(toks) >= 2:
            first, last = toks[0], toks[-1]
            add(self.look(" ".join(toks)), 4, "full name")
            add(self.look(f"{first} {last[0]}") | self.look(f"{first}{last[0]}"), 3, "first + initial")
            for sc in scenes:
                add(self.look(f"{first} {sc.lower()}") | self.look(f"{first}{sc.lower()}"), 3, "first + scene tag")
            for t in (first, last):
                if len(t) >= 3:
                    add(self.look(t) | self.prefixed(t), 1, "first or last name")
        elif toks:
            add(self.look(n), 2, "single name")
            if len(n) >= 3:
                add(self.prefixed(n), 1, "prefix")
        if len(toks) >= 2:
            first, last = toks[0], toks[-1]
            for u in [u for u, (tier, _) in out.items() if tier < 4]:
                fl = self.full_names.get(u, set())
                same_first = [l for f, l in fl if f == first]
                if same_first and not any(l[:3] == last[:3] for l in same_first):
                    del out[u]
        return out


def variant(a: str, b: str) -> bool:
    """Two old spellings of one name: same first word, last words sharing a 3+ letter prefix
    (Mike Dunn / Mike Dunnnn, Chris Cads / Chris Cadayona), or one name a prefix of the other."""
    a, b = norm_name(a).split(), norm_name(b).split()
    if not a or not b:
        return False
    if len(a) == 1 or len(b) == 1:
        return a[0] == b[0]
    return a[0] == b[0] and a[-1][:3] == b[-1][:3]


def link(acc: Accounts, rosters: pd.DataFrame) -> pd.DataFrame:
    """Links each old name to at most one account; see the module docstring for the rules."""
    old_scenes = rosters.groupby("player").scene.agg(lambda s: {x for x in s if x})
    mates: dict[str, set[str]] = defaultdict(set)
    for _, g in rosters.groupby(["code", "team"]):
        for p in g.player:
            mates[p] |= set(g.player) - {p}
    overrides = {}
    if OVERRIDES.exists():
        for r in pd.read_csv(OVERRIDES, dtype={"user_id": "Int64"}).itertuples():
            overrides[r.old_name] = None if pd.isna(r.user_id) else int(r.user_id)

    cands = {p: acc.candidates(p, old_scenes[p]) for p in old_scenes.index}
    linked: dict[str, int] = {u: v for u, v in overrides.items() if v}
    rows = {}
    for _pass in range(3):
        for p, cs in cands.items():
            scored = []
            for u, (tier, method) in cs.items():
                scene = int(bool(acc.scenes.get(u, set()) & old_scenes[p]))
                team = min(3, sum(1 for m in mates[p] if linked.get(m) not in (None, u)
                                  and acc.teams.get(u, set()) & acc.teams.get(linked[m], set())))
                scored.append((tier, scene + team, acc.uses[u], u, method, scene, team))
            scored.sort(reverse=True)
            row = {"old_name": p, "scenes": " ".join(sorted(old_scenes[p])), "user_id": None, "hm_name": "",
                   "method": "", "tier": 0, "evidence": 0, "runner_up": "", "n_candidates": len(scored),
                   "candidate": "", "rival": ""}
            if scored:
                tier, ev, _, u, method, scene, team = scored[0]
                rival = next((x for x in scored[1:] if x[0] == tier), None)
                row.update(tier=tier, evidence=ev, runner_up=f"{rival[0]}/{rival[1]}" if rival else "",
                           candidate=f"{acc.display[u]} #{u}", rival=f"{acc.display[rival[3]]} #{rival[3]}" if rival else "",
                           method=method + (" + scene" if scene else "") + (f" + {team} teammate{'s' * (team > 1)}" if team else ""))
                gap = ev - (rival[1] if rival else -9)
                ok = {4: gap >= 0,             # same full name on two accounts: usually one person twice
                      3: ev >= 1 and gap >= 1,
                      2: ev >= 1 and gap >= 1,
                      1: team >= 2 and gap >= 2}[tier]
                if ok:
                    row.update(user_id=u, hm_name=acc.display[u])
            if p in overrides:
                u = overrides[p]
                row.update(user_id=u, hm_name=acc.display.get(u, "") if u else "", method="override")
            rows[p] = row
        # one person per account: keep the strongest claim and its spelling variants
        by_acc = defaultdict(list)
        for p, r in rows.items():
            if r["user_id"] and r["method"] != "override":
                by_acc[r["user_id"]].append(p)
        for u, ps in by_acc.items():
            best = max(ps, key=lambda p: (rows[p]["tier"], rows[p]["evidence"]))
            for p in ps:
                if p != best and not variant(p, best):
                    rows[p].update(user_id=None, hm_name="", method=rows[p]["method"] + f" (lost to {best})")
        linked = {**{p: r["user_id"] for p, r in rows.items() if r["user_id"]}}
    return pd.DataFrame(rows.values())


def legacy_ratings(sets: pd.DataFrame, members: dict[tuple[str, str], list[str]],
                   links: dict[str, int], sigma0: float = 0.25, beta: float = 1.0) -> pd.DataFrame:
    """Weng-Lin Bradley-Terry over each game of each set, team strength = mean of its roster
    (rosters of 6+ have subs, and who played is unknown). One rating per person, no roles."""
    mu: dict[str, float] = defaultdict(float)
    var: dict[str, float] = defaultdict(lambda: sigma0 ** 2)
    games: Counter = Counter()
    for s in sets.itertuples():
        t1, t2 = members[(s.code, s.team1)], members[(s.code, s.team2)]
        for won1 in [True] * s.w1 + [False] * s.w2:
            k1, k2 = 1 / len(t1), 1 / len(t2)
            m1, m2 = k1 * sum(mu[p] for p in t1), k2 * sum(mu[p] for p in t2)
            v1, v2 = k1 * k1 * sum(var[p] for p in t1), k2 * k2 * sum(var[p] for p in t2)
            c = math.sqrt(v1 + v2 + 2 * beta ** 2)
            p1 = sigmoid((m1 - m2) / c)
            for team, k, tv, score, p in ((t1, k1, v1, float(won1), p1), (t2, k2, v2, float(not won1), 1 - p1)):
                omega = tv / c * (score - p)
                delta = math.sqrt(tv) / c * tv / c ** 2 * p * (1 - p)
                for m in team:
                    share = k * k * var[m] / tv
                    mu[m] += share / k * omega
                    var[m] *= max(1 - share * delta, 1e-4)
                    games[m] += 1
    out = pd.DataFrame({"old_name": list(mu), "mu": list(mu.values()),
                        "sigma": [math.sqrt(var[p]) for p in mu], "games": [games[p] for p in mu]})
    out["user_id"] = out.old_name.map(links).astype("Int64")
    return out.sort_values("mu", ascending=False)


def main() -> None:
    tours, rosters, sets = load_old()
    acc = Accounts()
    links = link(acc, rosters)
    link_of = {r.old_name: int(r.user_id) for r in links.itertuples() if pd.notna(r.user_id)}

    members = {k: list(g.player) for k, g in rosters.groupby(["code", "team"])}
    rostered = [(s.code, s.team1) in members and (s.code, s.team2) in members for s in sets.itertuples()]
    no_roster = sets[[not r for r in rostered]]
    sets = sets[rostered].reset_index(drop=True)
    ratings = legacy_ratings(sets, members, link_of)
    ratings.to_csv(ROOT / "results/legacy_ratings.csv", index=False, float_format="%.4f")

    tinfo = tours.set_index("code")
    dates = sets.groupby("code").date.agg(["min", "max"])
    sets_out = sets.assign(tournament=sets.code.map(tinfo.name),
                           ids1=[" ".join(str(link_of.get(p, "")) for p in members[(s.code, s.team1)]) for s in sets.itertuples()],
                           ids2=[" ".join(str(link_of.get(p, "")) for p in members[(s.code, s.team2)]) for s in sets.itertuples()])
    sets_out.drop(columns="time").to_csv(ROOT / "results/legacy_sets.csv", index=False)
    links.assign(sets=links.old_name.map(rosters.groupby("player").size())).sort_values(
        ["user_id", "tier"], ascending=[True, False], na_position="last").to_csv(
        LINKS, index=False)

    # site / dashboard export
    rating_of = ratings.set_index("old_name")
    record = defaultdict(lambda: [0, 0, 0, 0])  # (code, team) -> set W, L, game W, L
    for s in sets.itertuples():
        for t, a, b in ((s.team1, s.w1, s.w2), (s.team2, s.w2, s.w1)):
            r = record[(s.code, t)]
            r[0 if a > b else 1] += 1
            r[2] += a
            r[3] += b
    tournaments = []
    for code, g in rosters.groupby("code", sort=False):
        teams = []
        for team, tg in g.groupby("team", sort=False):
            r = record[(code, team)]
            teams.append({"name": team, "sets_won": r[0], "sets_lost": r[1], "games_won": r[2], "games_lost": r[3],
                          "members": [{"name": p, "scene": sc, "id": link_of.get(p)} for p, sc in zip(tg.player, tg.scene)]})
        teams.sort(key=lambda t: (-t["games_won"] / max(1, t["games_won"] + t["games_lost"]), t["name"]))
        tournaments.append({"code": code, "name": tinfo.name[code], "scene": tinfo.scene[code] if pd.notna(tinfo.scene[code]) else "",
                            "hivemind_tournament_id": None if pd.isna(tinfo.hivemind_tournament_id[code]) else int(tinfo.hivemind_tournament_id[code]),
                            "start": dates["min"].get(code), "end": dates["max"].get(code), "teams": teams,
                            "sets": [{"bracket": s.bracket, "team1": s.team1, "team2": s.team2, "w1": s.w1, "w2": s.w2, "date": s.date}
                                     for s in sets[sets.code == code].itertuples()]})
    tournaments.sort(key=lambda t: t["start"] or "")
    players = defaultdict(list)
    for t in tournaments:
        for team in t["teams"]:
            for m in team["members"]:
                if m["id"]:
                    players[m["id"]].append({"code": t["code"], "tournament": t["name"], "date": t["start"],
                                             "team": team["name"], "as": m["name"],
                                             "games_won": team["games_won"], "games_lost": team["games_lost"]})
    legacy = {"tournaments": tournaments,
              "players": {str(u): {"names": sorted({h["as"] for h in hist}),
                                   "rating": float(rating_of.mu[hist[0]["as"]]),
                                   "history": hist} for u, hist in players.items()}}
    (ROOT / "results/legacy.json").write_text(json.dumps(legacy, ensure_ascii=False, indent=0))

    # report
    n_people = len(links)
    lk = links[links.user_id.notna()]
    appearances = rosters.player.map(link_of).notna()
    seat_games = Counter()
    for s in sets.itertuples():
        for t in (s.team1, s.team2):
            for p in members[(s.code, t)]:
                seat_games[p] += s.w1 + s.w2
    tot = sum(seat_games.values())
    linked_games = sum(v for p, v in seat_games.items() if p in link_of)
    unl = links[links.user_id.isna()].assign(games=lambda d: d.old_name.map(seat_games)).sort_values("games", ascending=False)
    lines = ["# Old KQTrueSkill spreadsheets (2016–2020), linked to HiveMind", "",
             f"{len(tours)} tournaments, {sets.code.nunique()} with set results; {len(sets):,} sets, "
             f"{int((sets.w1 + sets.w2).sum()):,} games; {rosters[['code', 'team']].drop_duplicates().shape[0]} teams, "
             f"{n_people:,} distinct names. {len(no_roster)} sets skipped because a team has no roster "
             f"({', '.join(sorted(set(no_roster.code)))}).", "",
             f"Linked to a HiveMind account: **{len(lk):,} of {n_people:,} names** "
             f"({len(lk) / n_people:.0%}), {appearances.mean():.0%} of roster spots, "
             f"{linked_games / tot:.0%} of player-games. {lk.user_id.nunique():,} accounts.", "",
             "| Method | Names |", "|---|---|"]
    for m, n in lk.method.str.replace(r" \+ \d teammates?", " + teammates", regex=True).value_counts().items():
        lines.append(f"| {m} | {n} |")
    multi = lk.groupby("user_id").old_name.agg(list)
    multi = multi[multi.map(len) > 1]
    lines += ["", f"## Accounts reached from more than one old name ({len(multi)})", "",
              "Usually spelling variants; check any that look like two people.", "",
              "| Account | Old names |", "|---|---|"]
    lines += [f"| {acc.display[u]} (#{int(u)}) | {'; '.join(ns)} |" for u, ns in multi.items()]
    lines += ["", "## Most-played unlinked names", "",
              "Best candidate's tier (4 full name, 3 first + initial / scene tag / nickname, 2 single name, "
              "1 first or last name) and evidence (scene + teammates); runner-up is tier/evidence of the next "
              "account in the same tier. Settle these in data/legacy_link_overrides.csv.", "",
              "| Old name | Scenes | Games | Best candidate | Tier | Evidence | Why | Runner-up |", "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r.old_name} | {r.scenes} | {r.games} | {r.candidate} | {r.tier} | {r.evidence} | {r.method} | {r.rival} {r.runner_up} |"
              for r in unl.head(80).itertuples()]
    top = ratings[ratings.games >= 40].head(30)
    lines += ["", "## Highest legacy ratings (40+ games)", "",
              "Team-mean Weng-Lin over every game of every old set; one rating per person.", "",
              "| Old name | HiveMind | μ | σ | Games |", "|---|---|---|---|---|"]
    lines += [f"| {r.old_name} | {acc.display[r.user_id] if pd.notna(r.user_id) else '–'} | {r.mu:+.3f} | {r.sigma:.3f} | {r.games} |"
              for r in top.itertuples()]
    (ROOT / "results/legacy_links.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:6]))


if __name__ == "__main__":
    main()
