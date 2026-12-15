"""Infer Camp KQ draft order from final team rosters, after checking the heuristic on BB Remix 2021.

Camp KQ's rosters list players alphabetically, so pick order has to be inferred:
  * Queens draft weakest first, ranked by queen seat_win from results/ratings.json.
  * Camp format (per Killer Qontent podcast 8): rounds 1, 2 and 4 go weakest queen first;
    round 3 snakes, so the strongest queen goes first.
  * Within a team, picks are ordered by score = z(drone seat_win) + b * z(speed_first_rate),
    because a team's first pick is usually a speed warrior. speed_first_rate is the share of
    drone games where the player's first gate was a speed gate (results/user_roles.json).
  * b is chosen on BB Remix 2021, where the true pick order is known.

    ~/envs/pytorch/bin/python scripts/infer_camp_draft.py
writes results/camp_draft_inferred.csv and results/camp_draft_inferred.md.
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, _load_rosters, hivemind_players, norm_name

ROOT = Path(__file__).resolve().parents[1]
BB = ROOT / "references/bb_remix_2021"


def load_ratings():
    d = json.load(open(ROOT / "results/ratings.json"))
    rating = {(p["id"], p["role"]): p for p in d["players"]}
    by_name = defaultdict(list)
    for p in d["players"]:
        if not p["name"].startswith("#"):
            by_name[norm_name(p["name"])].append(p)
    roles = {int(k): v for k, v in json.load(open(ROOT / "results/user_roles.json")).items()}
    return rating, by_name, roles


ALIASES = [r for r in csv.DictReader(open(ROOT / "data/player_aliases.csv"))]


def alias(names, tournament=None):
    for n in names:
        for a in ALIASES:
            if norm_name(a["name"]) == norm_name(n) and (not a["tournament_id"] or int(a["tournament_id"]) == tournament):
                return int(a["user_id"])
    return None


def resolve(names, scene, by_name, hint_ids=(), tournament=None):
    """Map sheet name(s) to a rating id: alias file, roster hint, exact name, then first name (scene match preferred)."""
    if isinstance(names, str):
        names = [names]
    a = alias(names, tournament)
    if a is not None:
        return a, "alias"
    for i in hint_ids:
        if i is not None:
            return i, "roster"
    keys = [k for k in (norm_name(re.sub(r"\[.*?\]|\(.*?\)", "", n)) for n in names) if k]
    for key in keys:
        cands = by_name.get(key, [])
        if cands:
            ids = {p["id"] for p in cands}
            return max(cands, key=lambda p: p["games"])["id"], "exact" if len(ids) == 1 else f"exact-ambiguous({len(ids)})"
    if not keys:
        return None, "unmatched"
    firsts = {k.split()[0] for k in keys}
    cands = [p for k, ps in by_name.items() if k and k.split()[0] in firsts for p in ps]
    local = [p for p in cands if scene and p["scene"].upper() == scene.upper()]
    cands = local or cands
    if not cands:
        return None, "unmatched"
    ids = {p["id"] for p in cands}
    how = ("first-name+scene" if local else "first-name") + ("" if len(ids) == 1 else f"-ambiguous({len(ids)})")
    return max(cands, key=lambda p: p["games"])["id"], how


def drone_strength(i, rating):
    p = rating.get((i, "drone"))
    return p["seat_win"] if p else 0.5


def queen_strength(i, rating):
    p = rating.get((i, "queen"))
    return p["seat_win"] if p else 0.5


def zs(xs):
    m = statistics.mean(xs)
    s = statistics.pstdev(xs) or 1.0
    return [(x - m) / s for x in xs]


def speed(i, roles):
    r = roles.get(i)
    return r["speed_first_rate"] if r and r["drone_games"] >= 30 and r["speed_first_rate"] is not None else None


def score_fn(pool_ids, rating, roles, b):
    ids = [i for i in pool_ids if i is not None]
    st = dict(zip(ids, zs([drone_strength(i, rating) for i in ids])))
    sp_known = [speed(i, roles) for i in ids if speed(i, roles) is not None]
    mu = statistics.mean(sp_known) if sp_known else 0.4
    sd = statistics.pstdev(sp_known) or 1.0 if sp_known else 1.0
    def f(i):
        if i is None:
            return -9.0
        s = speed(i, roles)
        return st[i] + b * (((s if s is not None else mu) - mu) / sd)
    return f


def spearman(a, b):
    return pd.Series(a).corr(pd.Series(b), method="spearman")


# ---------------- BB Remix validation ----------------
def bb_validation(rating, by_name, roles):
    pool = {}
    for r in csv.DictReader(open(BB / "player_pool_by_city.csv")):
        pool[norm_name(r["Name"])] = r["City"]
    picks = list(csv.DictReader(open(BB / "draft_picks.csv")))
    full = {norm_name(r["Name"]): r["Name"] for r in csv.DictReader(open(BB / "player_pool_by_city.csv"))}

    def bb_id(name):
        k = norm_name(name)
        scene, names = pool.get(k), [name]
        if scene is None and k:  # short name -> unique full name in pool with that first token
            m = [f for f in full if f.split()[0] == k.split()[0]]
            if len(m) == 1:
                scene = pool[m[0]]
                names.append(full[m[0]])
        return resolve(names, scene, by_name)

    rows = []
    for p in picks:
        i, how = bb_id(p["player"])
        rows.append({**p, "id": i, "match": how})
    df = pd.DataFrame(rows)
    df["pick"] = pd.to_numeric(df["pick"], errors="coerce")
    drafted = df[df.is_captain == "0"]
    matched = drafted.id.notna().mean()

    # claim check: first pick per team vs later picks, speed_first_rate
    first = drafted.sort_values("pick").groupby("captain").head(1)
    later = drafted[~drafted.index.isin(first.index)]
    sp = lambda ids: [speed(int(i), roles) for i in ids.dropna() if speed(int(i), roles) is not None]
    claim = (statistics.mean(sp(first.id)), len(sp(first.id)), statistics.mean(sp(later.id)), len(sp(later.id)))

    allids = [int(i) if pd.notna(i) else None for i in drafted.id]
    res = {}
    for b in [0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0]:
        f = score_fn(allids, rating, roles, b)
        rhos, top1 = [], []
        for cap, g in drafted.groupby("captain"):
            g = g.sort_values("pick")
            ids = [int(i) if pd.notna(i) else None for i in g.id]
            sc = [f(i) for i in ids]
            rhos.append(spearman(list(range(len(ids))), [-s for s in sc]))
            top1.append(int(max(range(len(ids)), key=lambda k: sc[k]) == 0))
        res[b] = (statistics.mean(r for r in rhos if pd.notna(r)), statistics.mean(top1))
    # captain order vs captain strength (captain slot 1 = first in round 1)
    caps = df[df.is_captain == "1"].drop_duplicates("captain")
    capq = [(int(c.captain_slot), queen_strength(int(c.id), rating) if pd.notna(c.id) else None, c.captain, c.match) for c in caps.itertuples()]
    return df, matched, claim, res, capq


# ---------------- Camp KQ ----------------
def camp_teams(rosters, tid_tour, sheet_csv=None):
    """[(team name, captain name, [(player name, scene, roster id or None)])]."""
    players = hivemind_players()
    teams = {t["id"]: t["name"] for t in json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/team.json")) if t["tournament"] == tid_tour}
    hm = defaultdict(list)
    for p in players:
        if p["team"] in teams:
            hm[p["team"]].append(p)
    out = []
    if sheet_csv:  # 2024: full 5-person rosters on the sheet, captain in column 0
        rows = list(csv.reader(open(sheet_csv)))
        for c in range(0, len(rows[2]), 3):
            cur = None
            for r in rows[2:]:
                if len(r) <= c + 1 or not r[c + 1].strip():
                    continue
                if r[c].strip():
                    cur = [r[c].strip(), []]
                    out.append(cur)
                scene = re.sub(r"[\[\]]", "", r[c + 2].split("]")[0]) if len(r) > c + 2 else ""
                cur[1].append((r[c + 1].strip(), scene))
        name2team = {norm_name(n.replace("'s Team", "")): t for t, n in teams.items()}
        res = []
        for cap, mem in out:
            tid = name2team.get(norm_name(cap))
            ident = {}
            for p in hm.get(tid, []):
                ident.setdefault(norm_name(p["name"]), p)
            res.append((teams.get(tid, cap + "'s Team"), cap, [(n, s, ident.get(norm_name(n))) for n, s in mem]))
        return res
    res = []
    for tid, tname in teams.items():
        cap = tname.replace("'s Team", "")
        mem, seen = [], set()
        for p in sorted(hm[tid], key=lambda p: not p["user"]):
            k = norm_name(p["name"])
            if k in seen:
                continue
            seen.add(k)
            mem.append((p["name"], p["scene"] or "", p))
        res.append((tname, cap, mem))
    return res


def camp_infer(tour, label, teams, rating, by_name, roles, b):
    resolved = []
    for tname, cap, mem in teams:
        ms = []
        for n, s, p in mem:
            hint = [int(p["user"])] if p and p.get("user") else []
            i, how = resolve(n, s, by_name, hint, tour)
            ms.append((n, s, i, how))
        capk = norm_name(cap)
        def is_cap(n):
            toks = norm_name(n).split()
            return " ".join(toks) == capk or capk in toks or " ".join(toks).startswith(capk) \
                or (len(capk.split()) == 1 and toks[:1] == [capk])
        qi = next((k for k, m in enumerate(ms) if is_cap(m[0])), None)
        if qi is None:  # captain missing from the roster: rate them by name alone
            i, how = resolve(cap, "", by_name, (), tour)
            resolved.append((tname, (cap, "", i, how + " (not on roster)"), ms))
        else:
            resolved.append((tname, ms[qi], [m for k, m in enumerate(ms) if k != qi]))
    resolved.sort(key=lambda t: queen_strength(t[1][2], rating) if t[1][2] is not None else 0.5)
    N = len(resolved)
    allids = [m[2] for _, _, ms in resolved for m in ms]
    f = score_fn(allids, rating, roles, b)
    rows = []
    for qrank, (tname, q, ms) in enumerate(resolved):
        sc = sorted(((f(m[2]), m) for m in ms), key=lambda x: -x[0])
        qs = rating.get((q[2], "queen"))
        rows.append(dict(tournament=label, team=tname, queen=q[0], queen_seat_win=qs and round(qs["seat_win"], 3),
                         queen_games=qs and qs["games"], queen_slot=qrank + 1, round=0, pick="", player=q[0],
                         player_scene=q[1], match=q[3], drone_seat_win="", speed_first_rate="", score=""))
        for r, (s, m) in enumerate(sc, start=1):
            if r <= 4:
                pos = (N - qrank) if r == 3 else (qrank + 1)
                pick = (r - 1) * N + pos
            else:
                pick = ""
            dp = rating.get((m[2], "drone")) if m[2] is not None else None
            rows.append(dict(tournament=label, team=tname, queen=q[0], queen_seat_win=qs and round(qs["seat_win"], 3),
                             queen_games=qs and qs["games"], queen_slot=qrank + 1, round=r if r <= 4 else f"extra{r}",
                             pick=pick, player=m[0], player_scene=m[1], match=m[3],
                             drone_seat_win=dp and round(dp["seat_win"], 3),
                             speed_first_rate=speed(m[2], roles) if m[2] is not None else "", score=round(s, 2)))
    return rows


def main():
    rating, by_name, roles = load_ratings()
    df, matched, claim, res, capq = bb_validation(rating, by_name, roles)
    best_b = max(res, key=lambda b: res[b][0])
    rosters = _load_rosters(DEFAULT_SHEETS_DIR)
    rows = []
    rows += camp_infer(431, "Camp KQ 2024", camp_teams(rosters, 431, DEFAULT_SHEETS_DIR / "sheets/2024-camp-kq/Teams_and_pools.csv"), rating, by_name, roles, best_b)
    rows += camp_infer(863, "Camp KQ 2026", camp_teams(rosters, 863), rating, by_name, roles, best_b)
    out = ROOT / "results/camp_draft_inferred.csv"
    pd.DataFrame(rows).to_csv(out, index=False)
    df.to_csv(ROOT / "results/bb_remix_picks_matched.csv", index=False)

    md = ["# Camp KQ inferred draft order", "",
          f"Pick-order heuristic validated on BB Remix 2021 ({matched:.0%} of drafted players matched to a rating id).", "",
          "BB Remix speed-first rate: a team's first non-captain pick vs. its later picks: "
          f"{claim[0]:.3f} (n={claim[1]}) vs {claim[2]:.3f} (n={claim[3]}).", "",
          "| speed weight b | mean within-team Spearman (pick order vs score) | first pick predicted correctly |", "|---|---|---|"]
    md += [f"| {b} | {r:.3f} | {t:.0%} |" for b, (r, t) in res.items()]
    md += ["", f"Using b = {best_b}.", "",
           "BB Remix captain slot vs. captain queen seat_win (slot 1 picks first):", "",
           "| slot | captain | queen seat_win | match |", "|---|---|---|---|"]
    md += [f"| {s} | {c} | {'' if q is None else round(q, 3)} | {m} |" for s, q, c, m in sorted(capq)]
    md += ["", "Caveats: ratings are final (data_end 2026-01-14), so Camp 2024 results leak into them, "
           "and Camp 2026 happened after data_end. Camp 2026 Hivemind rosters are incomplete (2–8 entries per team). "
           "Camp format assumed the same for both years: R1, R2 and R4 go weakest queen first; R3 snakes."]
    (ROOT / "results/camp_draft_inferred.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    print(f"wrote {out}: {len(rows)} rows")


if __name__ == "__main__":
    main()
