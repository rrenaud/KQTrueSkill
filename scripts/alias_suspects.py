"""Suspicious possible aliases: two ids in the rating stream that may be one person.

A person can't be in one game twice, so a pair that never shares a game but has similar names,
the same teammates and the same cabinets looks like one player with two HiveMind accounts, or an
old-spreadsheet name (2016-2020) that never got linked to the player's HiveMind account.

Evidence per pair (both ids with MIN_GAMES+ rated games, never in one game):
- name:      best match over every name each id is known by (players.csv, results/aliases.json,
             old-sheet names): 1 equal once case, spaces, emoji and brackets are dropped;
             0.9 one is the other plus more ("Jasmine" / "Jasmine Deng", "Alex" / "Alex Kogan"),
             at a word break or past a 4+ letter stem; else the spelling ratio (difflib).
- teammates: cosine similarity of the two ids' teammate counts (games on the same team), each count
             damped to log(1 + n) so that a few constant teammates don't drown out the rest.
- cabinets:  cosine similarity of their cabinet counts (old sheets count as their scene).
A pair is listed when name >= 0.85 and teammates >= 0.15 (looser names with shared teammates were
mostly scene-mates). Score = name * teammates. The four pairs merged on 2026-12-15 scored
teammates 0.20-0.51 before the merge. Pairs already handled (data/account_merges.csv merges them away;
data/alias_not_same.csv says they are two people) don't show up.

Writes:
    results/alias_suspects.json   pairs for player pages (scripts/build_site.py)
    results/alias_suspects.md     the review list, with the old-sheet names first

    python scripts/alias_suspects.py
"""

from __future__ import annotations

import difflib
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.legacy import LEGACY_BASE, legacy_ids, load_old  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NOT_SAME = ROOT / "data/alias_not_same.csv"
MIN_GAMES = 3
NAME_MIN, MATES_MIN = 0.85, 0.15        # similar names and some shared teammates


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", s)
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


def name_score(a: str, b: str) -> float:
    """1 for the same name; 0.9 when one extends the other ("jasmine" / "jasmine deng"); else the spelling ratio."""
    x, y = a.replace(" ", ""), b.replace(" ", "")
    if len(x) < 3 or len(y) < 3:
        return 0.0
    if x == y:
        return 1.0
    short, long = sorted((a, b), key=len)
    if long.startswith(short) and (long[len(short)] == " " or len(short.replace(" ", "")) >= 4):
        return 0.9
    return difflib.SequenceMatcher(None, x, y).ratio()


def is_legacy(u: int) -> bool:
    return u <= LEGACY_BASE


def legacy_names() -> dict[int, str]:
    """Rating id -> old-sheet full name, for every old name (linked ones carry their account's id)."""
    return {u: name for name, u in legacy_ids().items()}


def profiles(games):
    """Per id: games, teammates, cabinets, first and last day; and every pair that shared a game."""
    n, first, last = Counter(), {}, {}
    mates: dict[int, Counter] = defaultdict(Counter)
    cabs: dict[int, Counter] = defaultdict(Counter)
    together: set[tuple[int, int]] = set()
    for g in games:
        sides = [[u for u, _ in t.members() if u > 0 or is_legacy(u)] for t in (g.blue, g.gold)]
        everyone = sides[0] + sides[1]
        day = str(g.start.date())
        for side in sides:
            for u in side:
                n[u] += 1
                first.setdefault(u, day)
                last[u] = day
                cabs[u][g.cabinet] += 1
                for v in side:
                    if v != u:
                        mates[u][v] += 1
        for i, u in enumerate(everyone):
            for v in everyone[i + 1:]:
                together.add((min(u, v), max(u, v)))
    return n, first, last, mates, cabs, together


def cosine_rows(counts: dict[int, Counter], ids: list[int], damp: bool = False) -> sparse.csr_matrix:
    """Row-normalized sparse matrix of the ids' count vectors, so M @ M.T is cosine similarity.
    damp: count log(1 + n), so a few constant teammates don't drown out the rest."""
    col: dict = {}
    rows, cols, vals = [], [], []
    for i, u in enumerate(ids):
        c = counts.get(u, Counter())
        if damp:
            c = {k: math.log1p(v) for k, v in c.items()}
        norm2 = sum(v * v for v in c.values()) ** 0.5 or 1.0
        for k, v in c.items():
            rows.append(i)
            cols.append(col.setdefault(k, len(col)))
            vals.append(v / norm2)
    return sparse.csr_matrix((vals, (rows, cols)), shape=(len(ids), max(1, len(col))))


def scan(games, names: dict[int, set[str]], display: dict[int, str]) -> pd.DataFrame:
    n, first, last, mates, cabs, together = profiles(games)
    ids = sorted(u for u in n if n[u] >= MIN_GAMES)
    idx = {u: i for i, u in enumerate(ids)}
    # teammate vectors over ids: a teammate's own merged identity is what matters, so count by id
    M = cosine_rows(mates, ids, damp=True)
    S = (M @ M.T).tocoo()
    mate_sim = {(ids[i], ids[j]): v for i, j, v in zip(S.row, S.col, S.data) if i < j}
    C = cosine_rows(cabs, ids)
    normed = {u: {norm(x) for x in names.get(u, ()) if norm(x)} for u in ids}

    cand = [p for p, v in mate_sim.items() if v >= MATES_MIN]  # shared teammates are required

    rows = []
    for a, b in sorted(cand):
        if (a, b) in together:
            continue
        if is_legacy(a) and is_legacy(b):
            continue  # two old names: the old sheets list each person once per team, nothing to link
        ms = mate_sim.get((a, b), 0.0)
        if ms < MATES_MIN:
            continue
        ns, x, y = max(((name_score(x, y), x, y) for x in normed[a] for y in normed[b]), default=(0.0, "", ""))
        if ns < NAME_MIN:
            continue
        cs = float(C[idx[a]].multiply(C[idx[b]]).sum())
        shared = sorted(set(mates[a]) & set(mates[b]), key=lambda v: -(mates[a][v] + mates[b][v]))
        overlap = not (last[a] < first[b] or last[b] < first[a])
        rows.append(dict(a=a, b=b, name_a=display.get(a, str(a)), name_b=display.get(b, str(b)),
                         games_a=n[a], games_b=n[b], span_a=f"{first[a]}..{last[a]}", span_b=f"{first[b]}..{last[b]}",
                         matched=f"{x} / {y}", name=round(ns, 3), teammates=round(ms, 3), cabinets=round(cs, 3),
                         score=round(ns * ms, 3), overlap=overlap,
                         shared_mates=[display.get(v, str(v)) for v in shared[:5] if v > 0 or is_legacy(v)],
                         legacy=is_legacy(a) or is_legacy(b)))
    return pd.DataFrame(rows).sort_values("score", ascending=False) if rows else pd.DataFrame()


def known_names() -> tuple[dict[int, set[str]], dict[int, str]]:
    names: dict[int, set[str]] = defaultdict(set)
    display: dict[int, str] = {}
    for u, nm in pd.read_csv(ROOT / "data/corpus/players.csv", keep_default_na=False).itertuples(index=False):
        names[int(u)].add(nm)
        display[int(u)] = nm
    al = ROOT / "results/aliases.json"
    for r in json.load(open(al)) if al.exists() else []:
        names[int(r["id"])].update(a["name"] for a in r["aliases"])
    for u, nm in legacy_names().items():
        names[u].add(nm)
        display.setdefault(u, nm)
    return names, display


def not_same() -> set[tuple[int, int]]:
    if not NOT_SAME.exists():
        return set()
    d = pd.read_csv(NOT_SAME)
    return {(min(a, b), max(a, b)) for a, b in zip(d.id_a.astype(int), d.id_b.astype(int))}


def main() -> None:
    games, _ = load_stream()
    names, display = known_names()
    df = scan(games, names, display)
    skip = not_same()
    if len(df):
        df = df[[(min(a, b), max(a, b)) not in skip for a, b in zip(df.a, df.b)]]
    scenes = {}
    rosters = load_old()[1]
    for name, sc in rosters.groupby("player").scene.agg(lambda s: Counter(s).most_common(1)[0][0]).items():
        scenes[name] = sc
    out = []
    for r in df.itertuples(index=False):
        out.append({k: (int(v) if isinstance(v, (np.integer,)) else float(v) if isinstance(v, np.floating) else
                        bool(v) if isinstance(v, np.bool_) else v) for k, v in r._asdict().items()})
    Path(ROOT / "results/alias_suspects.json").write_text(json.dumps(out, indent=0, ensure_ascii=False))

    def row(r):
        who = lambda u, nm: (f"{nm} (old sheets{', ' + scenes[nm] if nm in scenes else ''})" if is_legacy(u)
                             else f"{nm} #{u}")
        return (f"| {who(r['a'], r['name_a'])} | {r['games_a']} | {r['span_a']} | {who(r['b'], r['name_b'])} | {r['games_b']} "
                f"| {r['span_b']} | {r['matched']} | {r['name']:.2f} | {r['teammates']:.2f} | "
                f"{'–' if r['legacy'] else format(r['cabinets'], '.2f')} | {', '.join(r['shared_mates'][:3])} |")

    head = ("| Id | Games | Dates | Id | Games | Dates | Names matched | Name | Teammates | Cabinets | Shared teammates |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|")
    leg = [r for r in out if r["legacy"]]
    hm = [r for r in out if not r["legacy"]]
    md = ["# Suspicious possible aliases", "",
          "Pairs of ids that never played in one game but have similar names and share teammates "
          "(`scripts/alias_suspects.py`). Name: 1 = same name, 0.9 = one name extends the other, else spelling "
          "similarity. Teammates and cabinets: cosine similarity of who each played with and where. "
          "A confirmed pair of HiveMind accounts goes in `data/account_merges.csv`; an old-sheet name goes in "
          "`data/legacy_link_overrides.csv`; two different people go in `data/alias_not_same.csv` (id_a,id_b,note).", "",
          f"## Old-sheet names (2016-2020) that may be a HiveMind player ({len(leg)})", "",
          "The old sheet's id is the unlinked name; its teammates are the old teammates who were linked.", "",
          head, *[row(r) for r in leg], "",
          f"## HiveMind accounts that may be one person ({len(hm)})", "", head, *[row(r) for r in hm], ""]
    Path(ROOT / "results/alias_suspects.md").write_text("\n".join(md))
    print(f"{len(out)} suspicious pairs: {len(leg)} with an old-sheet name, {len(hm)} HiveMind pairs")


if __name__ == "__main__":
    main()
