"""How much a data update moved the published ratings: results/ratings.json against a git revision.

Compares each (player, role) rating in both versions: the change in seat win (the number player
pages show) and in mu, the biggest movers, and the ratings that appeared or went away (a merged
account's rating goes away; its games move to the account it was merged into). Run after a
refresh, before committing, it shows what the refresh changed against the last committed ratings.

Writes results/rating_diff.json (for the site's Rating changes page) and results/rating_diff.md.

    python scripts/rating_diff.py               # against HEAD
    python scripts/rating_diff.py --base HEAD~3
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATINGS = "results/ratings.json"
TOP = 25
MOVE = 0.01  # a seat win move of 1 point counts as "moved"


def at(rev: str) -> dict:
    out = subprocess.run(["git", "show", f"{rev}:{RATINGS}"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"no {RATINGS} at {rev}: {out.stderr.strip()}")
    return json.loads(out.stdout)


def merges() -> dict[int, int]:
    f = ROOT / "data/account_merges.csv"
    if not f.exists():
        return {}
    rows = f.read_text().splitlines()[1:]
    return {int(r.split(",")[0]): int(r.split(",")[1]) for r in rows if r.strip()}


def diff(old: dict, new: dict) -> dict:
    o = {(p["id"], p["role"]): p for p in old["players"]}
    n = {(p["id"], p["role"]): p for p in new["players"]}
    m = merges()
    moved = []
    for k in o.keys() & n.keys():
        a, b = o[k], n[k]
        moved.append({"id": k[0], "role": k[1], "name": b["name"], "scene": b.get("scene", ""),
                      "seat_win_old": a["seat_win"], "seat_win": b["seat_win"],
                      "d_seat_win": round(b["seat_win"] - a["seat_win"], 4), "d_mu": round(b["mu"] - a["mu"], 4),
                      "games_old": a["games"], "games": b["games"], "d_games": b["games"] - a["games"],
                      "d_legacy_games": b.get("legacy_games", 0) - a.get("legacy_games", 0)})
    moved.sort(key=lambda r: -abs(r["d_seat_win"]))
    d = [abs(r["d_seat_win"]) for r in moved]
    gone = [{"id": k[0], "role": k[1], "name": o[k]["name"], "games": o[k]["games"],
             "merged_into": m.get(k[0])} for k in sorted(o.keys() - n.keys())]
    new_ = [{"id": k[0], "role": k[1], "name": n[k]["name"], "games": n[k]["games"]} for k in sorted(n.keys() - o.keys())]
    return {
        "games_old": old["games"], "games": new["games"], "data_end_old": old.get("data_end"), "data_end": new.get("data_end"),
        "compared": len(moved), "max_abs": max(d, default=0.0), "median_abs": statistics.median(d) if d else 0.0,
        "moved": sum(1 for x in d if x >= MOVE), "unchanged": sum(1 for x in d if x < 5e-5),
        "top": moved[:TOP], "gone": gone, "new": new_,
    }


def pts(x: float) -> str:
    return f"{100 * x:+.1f}"


def markdown(r: dict, base: str) -> str:
    lines = [f"# Rating changes: working copy vs {base}", "",
             f"Games {r['games_old']:,} -> {r['games']:,}; data through {r['data_end_old']} -> {r['data_end']}. "
             f"{r['compared']:,} ratings in both: biggest seat-win move {100 * r['max_abs']:.1f} points, median "
             f"{100 * r['median_abs']:.2f}; {r['moved']:,} moved 1+ point, {r['unchanged']:,} unchanged.", "",
             f"## Biggest moves", "", "| Player | Role | Seat win | Change | Games | Old-sheet games |", "|---|---|---|---|---|---|"]
    for x in r["top"]:
        lines.append(f"| {x['name']} #{x['id']} | {x['role']} | {100 * x['seat_win_old']:.1f} -> {100 * x['seat_win']:.1f} "
                     f"| {pts(x['d_seat_win'])} | {x['games_old']} -> {x['games']} | {x['d_legacy_games']:+d} |")
    if r["gone"]:
        lines += ["", f"## Ratings gone ({len(r['gone'])})", "", "| Player | Role | Games | Note |", "|---|---|---|---|"]
        for x in r["gone"]:
            note = f"merged into #{x['merged_into']}" if x["merged_into"] else ""
            lines.append(f"| {x['name']} #{x['id']} | {x['role']} | {x['games']} | {note} |")
    if r["new"]:
        lines += ["", f"## New ratings ({len(r['new'])})", "", "| Player | Role | Games |", "|---|---|---|"]
        lines += [f"| {x['name']} #{x['id']} | {x['role']} | {x['games']} |" for x in r["new"]]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="HEAD", help="git revision of the earlier ratings (default HEAD)")
    a = ap.parse_args()
    new = json.load(open(ROOT / RATINGS))
    r = diff(at(a.base), new)
    r["base"] = subprocess.run(["git", "rev-parse", "--short", a.base], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    (ROOT / "results/rating_diff.json").write_text(json.dumps(r, indent=0, ensure_ascii=False))
    (ROOT / "results/rating_diff.md").write_text(markdown(r, a.base))
    print(f"vs {a.base}: max seat-win move {100 * r['max_abs']:.1f} pts, median {100 * r['median_abs']:.2f}, "
          f"{r['moved']} moved 1+ pt, {len(r['gone'])} gone, {len(r['new'])} new")


if __name__ == "__main__":
    main()
