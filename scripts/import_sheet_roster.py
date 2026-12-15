"""Compare a tournament's team sheet with its HiveMind rosters, and fill the gaps from the sheet.

For sheets laid out as one block per team, queen first: "Queen [Scene]" in column 0 starting a
block, then the drafted teammates "Name [Scene]" in column 1 (the CampKQ 2026 Team List).
Each sheet team is matched to the HiveMind team named "<queen>'s Team" (or the most shared
names). Each sheet name resolves to the HiveMind roster member with that name, else through
data/player_aliases.csv and the rating names (scene preferred), as in infer_camp_draft.py.

Prints, per team: who the sheet adds, and HiveMind roster members the sheet doesn't list.
With --write, appends the queen to data/known_queens.csv and the missing teammates to
data/roster_additions.csv (rows already there are skipped).

    python scripts/import_sheet_roster.py 863 ~/projects/kq_tournament_sheets/sheets/2026-camp-kq/Team_List.csv [--write]
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, _load_rosters, hivemind_players, norm_name  # noqa: E402
import infer_camp_draft as icd  # noqa: E402

SCENE_FIX = {"LA": "LAX", "CHAT": "CHA"}


def parse(path: Path):
    teams, cur = [], None
    for row in csv.reader(open(path)):
        if not row or row[0].startswith("Queen ["):
            continue
        def split(cell):
            m = re.match(r"\s*(.*?)\s*\[([^\]]*)\]\s*$", cell)
            return (m.group(1), SCENE_FIX.get(m.group(2).strip(), m.group(2).strip())) if m else (cell.strip(), "")
        if row[0].strip():
            cur = {"queen": split(row[0]), "mates": []}
            teams.append(cur)
        if cur is not None and len(row) > 1 and row[1].strip():
            cur["mates"].append(split(row[1]))
    return teams


def main() -> None:
    tour, sheet = int(sys.argv[1]), Path(sys.argv[2])
    write = "--write" in sys.argv
    tname = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id").name[tour]
    rosters = _load_rosters(DEFAULT_SHEETS_DIR)
    teams = {t["id"]: t["name"] for t in json.loads((DEFAULT_SHEETS_DIR / "hivemind/raw/team.json").read_text()) if t["tournament"] == tour}
    pname = {}
    for p in hivemind_players():
        if p["tournament"] == tour:
            pname[int(p["user"]) if p["user"] else -int(p["id"])] = p["name"]
    _, by_name, _ = icd.load_ratings()
    rating_name = {p["id"]: p["name"] for ps in by_name.values() for p in ps}

    def nm(u):
        return pname.get(u) or rating_name.get(u) or f"#{u}"

    kq_rows, add_rows, report = [], [], []
    for t in parse(sheet):
        qn, qs = t["queen"]
        tid = next((i for i, n in teams.items() if norm_name(n.replace("'s Team", "")) == norm_name(qn)), None)
        if tid is None:
            report.append(f"?? no HiveMind team for queen {qn}")
            continue
        hm = rosters.roster.get(tid, [])
        def resolve(n, s):
            k = norm_name(n)
            keys = {k, k.split()[0] if k else k}
            for u in hm:  # a roster member with this name (or its first word plus initial)
                un = norm_name(nm(u))
                if un == k or (un and un.split()[0] == k.split()[0] and (len(k.split()) == 1 or un.startswith(k))):
                    return u, "roster"
            return icd.resolve(n, s, by_name, (), tour)
        q, qhow = resolve(qn, qs)
        mates = [(n, s, *resolve(n, s)) for n, s in t["mates"]]
        sheet_ids = {q} | {m[2] for m in mates if m[2] is not None}
        extra = [u for u in hm if u not in sheet_ids]
        adds = [(n, s, u, how) for n, s, u, how in mates if u is not None and u not in hm]
        unres = [n for n, s, u, how in mates if u is None]
        report.append(f"{teams[tid]}: queen {qn}->{nm(q)} ({qhow}); adds {[f'{n}->{nm(u)} ({h})' for n, s, u, h in adds]}"
                      + (f"; UNRESOLVED {unres}" if unres else "") + (f"; HM-only {[nm(u) for u in extra]}" if extra else ""))
        if q is not None:
            kq_rows.append([str(tour), tname, teams[tid], "", str(q), nm(q), f"{sheet.parent.name} team sheet: queen (rrenaud 2026-11-27)"])
        for n, s, u, how in adds:
            add_rows.append([str(tour), tname, teams[tid], str(u), nm(u), f"{sheet.parent.name} team sheet: {n} [{s}] ({how})"])
    print("\n".join(report))
    if write:
        for path, rows, key in ((ROOT / "data/known_queens.csv", kq_rows, (0, 2)), (ROOT / "data/roster_additions.csv", add_rows, (0, 2, 3))):
            have = {tuple(r[i] for i in key) for r in list(csv.reader(open(path)))[1:]}
            new = [r for r in rows if tuple(r[i] for i in key) not in have]
            with open(path, "a", newline="") as f:
                csv.writer(f).writerows(new)
            print(f"{path.name}: +{len(new)} rows")


if __name__ == "__main__":
    main()
