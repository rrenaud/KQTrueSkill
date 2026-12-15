"""Names each player goes by: HiveMind roster names, team-sheet names and login names.

- roster: the name on each HiveMind tournament roster entry linked to the user.
- sheet:  names on the Google team/signup sheets (kq_tournament_sheets/sheets) of
          tournaments linked to HiveMind. A sheet cell is credited to a player only
          when it matches exactly one rostered player at that tournament: same
          normalized name, one name a prefix of the other (at a word break, or past
          a 4+ letter stem, so "Mel" doesn't claim "Mellie"), or a close
          spelling (difflib ratio >= 0.8) clearly ahead of the runner-up. Matched
          signup sheets (results/*_matched.csv, high confidence) count too.
- login:  the names a user signed in to HiveMind games with.

Writes results/aliases.json: one row per user with names other than their
display name, most used first.

    python scripts/export_aliases.py
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.hivemind import user_tables  # noqa: E402
from kqtrueskill.tournament import hivemind_players  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, display_names, is_anonymous, norm_name  # noqa: E402

SHEETS = DEFAULT_SHEETS_DIR
SKIP = {"true", "false", "yes", "no", "x", "team", "teams", "players", "player", "scene", "queen", "captain", "sub"}


def clean(cell: str) -> str:
    """Cell text without crowns or a trailing scene tag like "[PDX]"."""
    text = re.sub(r"\s*\[[^\]]{1,12}\]\s*$", "", str(cell).replace("👑", ""))
    return " ".join(text.split()).strip(" ,;:-")


def prefix_of(short: str, long: str) -> bool:
    """`long` extends `short` the way one person's names do: at a word break ("mel" -> "mel b"),
    or past a 4+ letter stem ("katie" -> "katiedfw"). A shorter stem running on mid-word is
    usually another name ("mel" -> "mellie", "dan" -> "daniel"), so it doesn't count."""
    if not long.startswith(short):
        return False
    return len(long) == len(short) or long[len(short)] == " " or len(short) >= 4


def match(cell: str, roster: dict[str, set[int]]) -> int | None:
    """User id for a sheet cell among one tournament's rostered names (normalized name -> user ids)."""
    n = norm_name(cell)
    if len(n) < 2 or n in SKIP:
        return None
    if n in roster:
        return next(iter(roster[n])) if len(roster[n]) == 1 else None
    if len(n) >= 3:
        pre = {u for k, us in roster.items() if len(k) >= 3 and (prefix_of(k, n) or prefix_of(n, k)) for u in us}
        if len(pre) == 1:
            return next(iter(pre))
        if pre:
            return None
    scored = sorted(((difflib.SequenceMatcher(None, n, k).ratio(), k) for k in roster), reverse=True)
    if scored and scored[0][0] >= 0.8 and (len(scored) == 1 or scored[0][0] - scored[1][0] >= 0.1) \
            and len(roster[scored[0][1]]) == 1:
        return next(iter(roster[scored[0][1]]))
    return None


def main() -> None:
    players = hivemind_players(SHEETS)
    counts: dict[int, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))  # user -> name -> source counts
    by_tour: dict[int, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
    for p in players:
        if p.get("user") and p.get("tournament") is not None:
            u = int(p["user"])
            counts[u][p["name"].strip()]["roster"] += 1
            by_tour[int(p["tournament"])][norm_name(p["name"])].add(u)

    index = pd.read_csv(SHEETS / "sheets_index.csv")
    n_cells = n_hits = 0
    for r in index.dropna(subset=["hivemind_tournament_id"]).itertuples():
        roster = by_tour.get(int(r.hivemind_tournament_id))
        if not roster:
            continue
        seen: set[tuple[int, str]] = set()
        for f in (SHEETS / "sheets" / f"{r.year}-{r.tournament}").glob("*.csv"):
            for cell in pd.read_csv(f, header=None, dtype=str, keep_default_na=False).values.ravel():
                text = clean(cell)
                if not text or len(text) > 30 or text.replace(".", "").isdigit():
                    continue
                n_cells += 1
                u = match(text, roster)
                if u is not None and (u, text) not in seen:  # once per name per tournament
                    seen.add((u, text))
                    counts[u][text]["sheet"] += 1
                    n_hits += 1
    for f in Path("results").glob("*_matched.csv"):
        for row in csv.DictReader(open(f)):
            uid, conf = row.get("user_id") or "", row.get("confidence") or "high"
            name = row.get("signup") or ""
            if uid and conf == "high" and name and float(uid) > 0:
                counts[int(float(uid))][clean(name)]["sheet"] += 1

    for u, name, n in user_tables()["user_names"][["user_id", "name", "count"]].itertuples(index=False):
        counts[int(u)][str(name).strip()]["login"] += int(n)

    # players the site shows (HiveMind and tournament games), by display name
    shown = {u for g in load_stream(legacy=False)[0] for t in (g.blue, g.gold) for u in (t.queen, *t.drones)
             if not is_anonymous(u)}
    display = {u: n for u, n in display_names()[0].items() if u in shown}
    rows = []
    for u, names in counts.items():
        if u not in display:
            continue
        merged: dict[str, dict] = {}
        for name, c in names.items():
            key = norm_name(name)
            if not key or key == norm_name(display[u]):
                continue
            m = merged.setdefault(key, {"name": name, "roster": 0, "sheet": 0, "login": 0, "_best": 0})
            for k in ("roster", "sheet", "login"):
                m[k] += c[k]
            weight = c["roster"] + c["sheet"] + min(c["login"], 5)
            if weight > m["_best"]:
                m["name"], m["_best"] = name, weight
        al = sorted(merged.values(), key=lambda m: -(m["roster"] + m["sheet"] + min(m["login"], 5)))
        al = [{k: v for k, v in m.items() if k != "_best"} for m in al if m["roster"] + m["sheet"] or m["login"] >= 3]
        if al:
            rows.append({"key": str(u), "id": u, "aliases": al[:12]})
    Path("results/aliases.json").write_text(json.dumps(rows, ensure_ascii=False))
    print(f"wrote results/aliases.json: {len(rows)} players with other names; "
          f"{n_hits} sheet names matched to players out of {n_cells} candidate cells")


if __name__ == "__main__":
    main()
