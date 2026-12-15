"""Import a draft's pick order pasted from its draft sheet, matched to HiveMind players.

The paste is the sheet copied as tab-separated rows (paste it into a file, or pipe it in):

    <pool name> <tab> <scene> <tab> <pick name> <tab> <slot> [<tab> <pick name> <tab> <slot> ...]

The first two columns are the player pool with home scenes ("[SEA] Seattle"); they only help
matching. Each following (name, slot) pair is one version of the pick order, read top to bottom:
the slot is the team (captain) picking. A new round starts where the slot repeats or jumps
(1..24, 1..24, 24..1, 1..24 for Camp's format), so rounds and overall pick numbers come from the
order alone. Blank names are skipped (a round cut short).

Names are matched to HiveMind ids with committed data only: current names, roster and sheet
names (results/aliases.json), and scenes (results/ratings.json). A full name or alias match wins;
a bare first name needs a single candidate, or one in the pool's scene. Hand fixes go in
data/draft_pick_matches.csv (key,player,user_id); a blank user_id means "no account".

    python scripts/import_draft_picks.py camp2024 paste.tsv --tournament 431   # every pick column
    python scripts/import_draft_picks.py camp2024 paste.tsv --column 3         # just the third
    pbpaste | python scripts/import_draft_picks.py camp2024 - --tournament 431

Each pick column is one version of the order (the sheet's revisions). With --tournament, a name
that fits several players prefers the one on that HiveMind tournament's rosters.

writes data/draft_picks/<key>.csv (version,pick,round,slot,player,scene,user_id,match) and prints
the names it couldn't match or matched loosely. The site's draft page reads it (site_drafts.py). Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERRIDES = ROOT / "data" / "draft_pick_matches.csv"


def compact(s: str) -> str:
    """Lowercase letters and digits only: emoji, spaces and punctuation dropped."""
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[^a-z0-9]", "", s.lower())


def words(s: str) -> list[str]:
    s = unicodedata.normalize("NFKD", s or "")
    return [w for w in re.sub(r"[^a-z0-9 ]", " ", s.lower()).split() if w]


def scene_code(s: str) -> str:
    m = re.match(r"\s*\[([A-Za-z]+)\]", s or "")
    return m.group(1).upper() if m else ""


def parse(lines: list[str], column: int) -> tuple[list[dict], dict[str, str]]:
    """-> picks [{pick, round, slot, player}], pool {compact name: scene}."""
    rows = [l.rstrip("\r\n").split("\t") for l in lines if l.strip()]
    pool = {}
    for r in rows:
        if r and r[0].strip() and len(r) > 1:
            pool[compact(r[0])] = scene_code(r[1])
    ci = 2 + 2 * (column - 1)
    picks, rnd, prev = [], 0, None
    for r in rows:
        if len(r) <= ci + 1 or not r[ci + 1].strip().isdigit():
            continue
        slot = int(r[ci + 1])
        if prev is None or slot == prev or abs(slot - prev) > 1:
            rnd += 1
        prev = slot
        name = r[ci].strip()
        if name:
            picks.append({"pick": len(picks) + 1, "round": rnd, "slot": slot, "player": name})
    return picks, pool


def candidates() -> tuple[dict, dict, dict, dict]:
    """Name indexes over rated players: full compact name -> ids, first word -> ids; id -> scene, games."""
    full, first = defaultdict(set), defaultdict(set)
    scene, games = {}, defaultdict(int)
    for p in json.load(open(ROOT / "results/ratings.json"))["players"]:
        names = [p["name"]]
        scene[p["id"]] = p.get("scene") or ""
        games[p["id"]] += p["games"]
        for n in names:
            full[compact(n)].add(p["id"])
            if words(n):
                first[words(n)[0]].add(p["id"])
    al = ROOT / "results/aliases.json"
    for r in json.load(open(al)) if al.exists() else []:
        for a in r["aliases"]:
            full[compact(a["name"])].add(r["id"])
            if words(a["name"]):
                first[words(a["name"])[0]].add(r["id"])
    return full, first, scene, games


def match(name: str, scene: str, idx) -> tuple[int | None, str]:
    full, first, scenes, games = idx
    key, ws = compact(name), words(name)
    for part in [name] + [p.strip() for p in name.split("/")] if "/" in name else [name]:
        ids = full.get(compact(part), set())
        if ids:
            ids = sorted(ids, key=lambda i: (scenes.get(i) != scene, i < 0, -games[i]))
            local = [i for i in ids if scenes.get(i) == scene]
            if len(ids) == 1 or len(local) == 1:
                return ids[0], "name" + (" + scene" if scenes.get(ids[0]) == scene and scene else "")
            return ids[0], f"name, {len(ids)} candidates"
    if ws:
        # "Nathan K" / "Nathan Kasten" / "Nathan": first word, narrowed by a last initial and the scene
        ids = first.get(ws[0], set())
        if len(ws) > 1:
            # the surname must agree as far as both go: "Mat K" fits "Mat Knecht", "Dan Shupp" doesn't fit "Dan Steele"
            ids = {i for i in ids if any(len(words(n)) > 1 and (words(n)[1].startswith(ws[1]) or ws[1].startswith(words(n)[1]))
                                         for n in _names_of(i))}
        local = [i for i in ids if scene and scenes.get(i) == scene]
        if len(local) == 1:
            return local[0], "first name + scene"
        if len(ids) == 1:
            return next(iter(ids)), "first name"
    return None, "unmatched" if key else ""


_NAMES: dict[int, list[str]] = {}


def _names_of(pid: int) -> list[str]:
    if not _NAMES:
        for p in json.load(open(ROOT / "results/ratings.json"))["players"]:
            _NAMES.setdefault(p["id"], []).append(p["name"])
        al = ROOT / "results/aliases.json"
        for r in json.load(open(al)) if al.exists() else []:
            _NAMES.setdefault(r["id"], []).extend(a["name"] for a in r["aliases"])
    return _NAMES.get(pid, [])


def roster_ids(tid: int) -> set[int]:
    """Everyone on a HiveMind tournament's rosters: rated teams (results/teams.json) and unrated ones (data check)."""
    ids = {m["id"] for t in json.load(open(ROOT / "results/teams.json")) if t["tournament_id"] == tid for m in t["members"]}
    dc = ROOT / "results/data_check.json"
    if dc.exists():
        ids |= {m["id"] for x in json.load(open(dc)).get(str(tid), {}).get("teams", []) for m in x["roster"] if m.get("id")}
    return ids


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("key", help="the draft's key in data/draft_tournaments.csv, e.g. camp2024")
    ap.add_argument("paste", help="the pasted sheet (tab-separated), or - for stdin")
    ap.add_argument("--column", default="all", help="which pick column to read (1 = first), or all (the default)")
    ap.add_argument("--tournament", type=int, help="HiveMind tournament id: prefer players on its rosters")
    a = ap.parse_args()
    lines = (sys.stdin if a.paste == "-" else open(a.paste)).read().splitlines()
    n_cols = max((len(l.split("\t")) - 2) // 2 for l in lines if l.strip())
    cols = range(1, n_cols + 1) if a.column == "all" else [int(a.column)]
    over = {}
    if OVERRIDES.exists():
        for r in csv.DictReader(open(OVERRIDES)):
            if r["key"] == a.key:
                over[compact(r["player"])] = int(r["user_id"]) if r["user_id"].strip() else None
    idx = candidates()
    entrants = roster_ids(a.tournament) if a.tournament else set()
    full, first, scenes, games = idx
    if entrants:  # on a tie, a player who entered the tournament wins
        idx = (full, first, scenes, defaultdict(int, {i: g + (10 ** 6 if i in entrants else 0) for i, g in games.items()}))
    rows, seen = [], {}
    for col in cols:
        picks, pool = parse(lines, col)
        for p in picks:
            key = compact(p["player"])
            scene = pool.get(key, "")
            if key in over:
                uid, how = over[key], "override"
            else:
                uid, how = match(p["player"], scene, idx)
                if uid is not None and entrants and uid in entrants:
                    how += ", entered"
            p.update(version=col, scene=scene, user_id="" if uid is None else uid, match=how)
            seen.setdefault(key, p)
        rows += picks
    if not rows:
        sys.exit("no picks found: is the paste tab-separated, with (name, slot) pairs after the pool and scene columns?")
    out = ROOT / "data" / "draft_picks" / f"{a.key}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["version", "pick", "round", "slot", "player", "scene", "user_id", "match"])
        w.writeheader()
        w.writerows(rows)
    for col in cols:
        vs = [r for r in rows if r["version"] == col]
        print(f"version {col}: {len(vs)} picks in {max(r['round'] for r in vs)} rounds, "
              f"{sum(1 for r in vs if r['user_id'] != '')} matched")
    print(f"wrote {out.relative_to(ROOT)}")
    for p in sorted(seen.values(), key=lambda p: p["pick"]):  # each name once
        if p["user_id"] == "" and p["match"] != "override":
            print(f"  no match  {p['player']!r} [{p['scene']}]")
        elif p["match"] not in ("override",) and "scene" not in p["match"] and "entered" not in p["match"]:
            print(f"  check     {p['player']!r} -> {p['user_id']} ({_names_of(int(p['user_id']))[0]}; {p['match']})")
    print(f"fix names in {OVERRIDES.relative_to(ROOT)} (key,player,user_id; blank id = no account) and run again")


if __name__ == "__main__":
    main()
