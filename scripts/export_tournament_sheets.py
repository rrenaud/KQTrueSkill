"""Link HiveMind tournaments to their Google team sheets, for the site's tournament pages.

Reads kq_tournament_sheets/sheets_index.csv (one row per sheet: its URL, the HiveMind tournament
it was matched to, and related HiveMind ids for the same event, such as a second bracket) and
writes results/tournament_sheets.json: HiveMind tournament id -> [{"name", "url"}]. Deleted
sheets are left out. The site build reads only this file, so it needs no sheets checkout.

    python scripts/export_tournament_sheets.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kqtrueskill.paths import SHEETS_DIR  # noqa: E402

OUT = Path("results/tournament_sheets.json")


def ids(cell: str) -> list[int]:
    return [int(float(x)) for x in str(cell or "").replace(";", " ").replace(",", " ").split() if x.strip()]


def main() -> None:
    sheets: dict[int, list[dict]] = defaultdict(list)
    for r in csv.DictReader(open(SHEETS_DIR / "sheets_index.csv", newline="")):
        if r["status"] != "ok" or not r["url"]:
            continue
        sheet = {"name": f"{r['year']} {r['tournament']}", "url": r["url"]}
        for tid in ids(r["hivemind_tournament_id"]) + ids(r["related_hivemind_ids"]):
            if sheet not in sheets[tid]:
                sheets[tid].append(sheet)
    OUT.write_text(json.dumps({str(k): v for k, v in sorted(sheets.items())}, indent=1) + "\n")
    print(f"wrote {OUT}: {len(sheets)} HiveMind tournaments with a team sheet")


if __name__ == "__main__":
    main()
