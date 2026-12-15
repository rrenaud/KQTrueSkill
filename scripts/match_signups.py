"""Match a signup sheet's names to HiveMind users, with ratings and roles for each.

Signup sheets list short names ("Ryan", "Josh B") with a home scene, so a name alone
is ambiguous. Each HiveMind user gets aliases from their login names and tournament
roster names, and a scene from their logins and roster entries. A signup matches a
user when an alias equals the name (case, spacing, emoji ignored), or the name is
the alias's first word; a scene match and more games break ties. Matches are
labeled with their evidence, and close calls list the alternatives.

Writes results/<sheet name>_matched.csv.

    python scripts/match_signups.py ~/projects/kq_tournament_sheets/sheets/2027-sf-draft/Sheet1.csv
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import BLUE_DRONES, DEFAULT_DATA_DIR, GOLD_DRONES, fresh_logins, read_hivemind  # noqa: E402
from kqtrueskill.hivemind import login_counters, user_tables  # noqa: E402
from kqtrueskill.roles import seat_roles_file  # noqa: E402
from kqtrueskill.tournament import hivemind_players, norm_name  # noqa: E402


DEBUG = set(sys.argv[2:])  # signup names to print candidate scores for


def scene_code(s: str) -> str:
    m = re.search(r"\[([A-Za-z]+)\]", str(s))
    return (m.group(1) if m else str(s)).strip().upper()


def compact(s: str) -> str:
    return norm_name(s).replace(" ", "")


def main() -> None:
    sheet = Path(sys.argv[1])
    rows = list(csv.reader(open(sheet)))
    signups = [(r[0].strip(), scene_code(r[1]) if len(r) > 1 else "") for r in rows[1:] if r and r[0].strip()]

    g = read_hivemind("game.csv")
    ug = read_hivemind("usergame.csv")
    li = fresh_logins(ug.dropna(subset=["user_id"]), g).assign(user_id=lambda d: d.user_id.astype(int))

    # names and scenes over every HiveMind login, in order of first use
    aliases: dict[int, Counter] = defaultdict(Counter)
    scenes: dict[int, Counter] = defaultdict(Counter)
    t = user_tables()
    for uid, name, n in t["user_names"].sort_values("first")[["user_id", "name", "count"]].itertuples(index=False):
        aliases[uid][name.strip()] += n
    for uid, scene, n in t["user_scenes"].sort_values("first")[["user_id", "scene", "count"]].itertuples(index=False):
        scenes[uid][scene_code(scene)] += n
    for p in hivemind_players():
        if p["user"] and p["name"]:
            aliases[int(p["user"])][p["name"].strip()] += 1
            if p.get("scene"):
                scenes[int(p["user"])][scene_code(p["scene"])] += 1
    queen_logins, activity = login_counters()

    # ratings and roles
    ratings = pd.DataFrame(json.load(open("results/ratings.json"))["players"])
    rq = ratings[ratings.role == "queen"].set_index("id")
    rd = ratings[ratings.role == "drone"].set_index("id")
    seats = pd.read_parquet(seat_roles_file())
    seats["team"] = seats.position_id % 2
    top = seats[seats.sw_s >= 20].sort_values("sw_s", ascending=False).drop_duplicates(["game_id", "team"])
    primary = set(zip(top.game_id, top.position_id))
    dl = li[li.position_id.isin(BLUE_DRONES + GOLD_DRONES) & li.game_id.isin(seats.game_id.unique())]
    sw = dl.assign(p=[(a, b) in primary for a, b in zip(dl.game_id, dl.position_id)]).groupby("user_id").p.agg(["size", "sum"])
    mp = pd.read_csv("results/missing_players.csv").set_index("user_id") if Path("results/missing_players.csv").exists() else None

    by_full: dict[str, set[int]] = defaultdict(set)
    by_first: dict[str, set[int]] = defaultdict(set)
    for uid, al in aliases.items():
        for a in al:
            by_full[compact(a)].add(uid)
            first = norm_name(a).split(" ")[0] if norm_name(a) else ""
            if first:
                by_first[first].add(uid)

    overrides = {}
    ov_path = Path(__file__).resolve().parents[1] / "data" / "signup_matches.csv"
    if ov_path.exists():
        ov = pd.read_csv(ov_path)
        overrides = {r.signup: int(r.user_id) for r in ov[ov.sheet == sheet.parent.name].itertuples()}

    out = []
    for name, scene in signups:
        key, first = compact(name), (norm_name(name).split(" ") or [""])[0]
        cands = {}
        for uid in by_full.get(key, ()):
            cands[uid] = 3
        if " " not in norm_name(name):  # a bare first name also matches "Ryan Piaget"
            for uid in by_first.get(first, ()):
                cands.setdefault(uid, 1)
        else:  # "Josh B" also matches "JoshB" and "Josh Bxxx"
            for uid, al in aliases.items():
                if any(compact(a).startswith(key) for a in al):
                    cands.setdefault(uid, 2)
        def home(u: int) -> str:
            return scenes[u].most_common(1)[0][0] if scenes[u] else "?"

        # the home scene outweighs an exact name elsewhere; activity only breaks ties
        rated_games = lambda u: (int(rq.games.get(u, 0)) if u in rq.index else 0) + (int(rd.games.get(u, 0)) if u in rd.index else 0)  # noqa: E731
        scored = sorted(((s + (2.5 if home(u) == scene else 0) + min(activity[u] + rated_games(u), 2000) / 20000, u)
                         for u, s in cands.items()), reverse=True)
        row = {"signup": name, "scene": scene, "user_id": None, "hivemind_name": "", "evidence": "no match",
               "confidence": "", "alternatives": "; ".join(f"{aliases[u].most_common(1)[0][0]} ({home(u)})"
                                                         for _, u in scored[1:4])}
        if name in DEBUG:
            print(name, [(round(sc, 3), u, aliases[u].most_common(2), home(u), cands[u]) for sc, u in scored[:5]])
        if scored:
            best, u = scored[0]
            runner = scored[1] if len(scored) > 1 else None
            same_person = (runner is not None and cands[runner[1]] == cands[u] and home(runner[1]) == home(u)
                           and compact(aliases[runner[1]].most_common(1)[0][0]) == compact(aliases[u].most_common(1)[0][0]))
            if best >= 3 and (runner is None or best - runner[0] >= 0.4 or same_person):
                kind = {3: "name", 2: "prefix", 1: "first name"}[cands[u]]
                in_scene = home(u) == scene
                row.update(user_id=u, hivemind_name=aliases[u].most_common(1)[0][0],
                           evidence=kind + (" + scene" if in_scene else "")
                           + (f" (2nd account #{runner[1]})" if same_person else ""),
                           confidence="high" if in_scene and kind != "first name" else
                                      "medium" if in_scene or kind == "name" else "low")
                if activity[u] > 10000:
                    row["confidence"] = "low"  # likely a shared cabinet account
            else:
                row["evidence"] = "ambiguous"
        if name in overrides:  # confirmed by hand in data/signup_matches.csv
            u = overrides[name]
            row.update(user_id=u, hivemind_name=aliases[u].most_common(1)[0][0] if aliases[u] else str(u),
                       evidence="confirmed by hand", confidence="confirmed")
        u = row["user_id"]
        if u is not None:
            q = rq.loc[u] if u in rq.index else None
            d = rd.loc[u] if u in rd.index else None
            row.update({
                "logins": activity[u], "queen_logins": queen_logins[u],
                "queen_seat_win": None if q is None else q.seat_win, "queen_games": None if q is None else int(q.games),
                "drone_seat_win": None if d is None else d.seat_win, "drone_games": None if d is None else int(d.games),
                "sw_share": round(sw.loc[u, "sum"] / sw.loc[u, "size"], 3) if u in sw.index and sw.loc[u, "size"] >= 10 else None,
                "big_top3": int(mp.loc[u, "big_top3"]) if mp is not None and u in mp.index else 0,
                "last_played": max([x for x in (None if q is None else q.last_played, None if d is None else d.last_played) if x], default=""),
            })
        out.append(row)
    df = pd.DataFrame(out)
    path = Path("results") / f"{sheet.parent.name}_matched.csv"
    df.to_csv(path, index=False)
    print(f"wrote {path}: {df.user_id.notna().sum()} of {len(df)} matched "
          f"({(df.evidence == 'ambiguous').sum()} ambiguous, {(df.evidence == 'no match').sum()} not found)")
    with pd.option_context("display.width", 250, "display.max_colwidth", 60):
        print(df.to_string(index=False, columns=[c for c in ["signup", "scene", "hivemind_name", "evidence", "confidence", "logins",
              "queen_seat_win", "queen_games", "drone_seat_win", "drone_games", "sw_share", "alternatives"] if c in df]))


if __name__ == "__main__":
    main()
