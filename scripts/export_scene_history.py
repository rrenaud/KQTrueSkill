"""Where multi-scene players play, quarter by quarter, for the scene chart on their player pages.

For every player whose scene timeline (kqtrueskill/scenes.py) has a move, or who plays at home in a
second scene often (MIN_SECOND_DAYS+ days and MIN_SECOND_SHARE+ of their home play), writes
results/scene_history.json: {player id: {"quarters": ["2023Q1", ...], "days": {scene: [days per quarter]},
"timeline": [[from date or "", scene], ...], "travel": [days at majors per quarter]}}. Days are distinct
days of home play (casual games at the cabinet's scene, local events at the host's), as the timeline
reads them; majors (events drawing TRAVEL_SCENES+ scenes) are counted apart, as travel.

    python scripts/export_scene_history.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kqtrueskill.scenes import TRAVEL_SCENES, home_play, scene_timeline  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tournament import display_names, scene_plays  # noqa: E402

OUT = ROOT / "results/scene_history.json"
MIN_SECOND_DAYS = 5      # a second home-play scene this many days...
MIN_SECOND_SHARE = 0.10  # ...and this share of home play makes a player multi-scene


def quarter(d) -> str:
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def quarters_between(a: str, b: str) -> list[str]:
    y, q = int(a[:4]), int(a[-1])
    out = []
    while f"{y}Q{q}" <= b:
        out.append(f"{y}Q{q}")
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    return out


def main() -> None:
    games, stats = load_stream()
    plays = [p for p in scene_plays(games, stats) if p.cabinet and not p.cabinet.startswith("legacy:")]
    hm = display_names()[1]  # HiveMind scenes, as scripts/export_ratings.py reads them
    timeline = scene_timeline(plays, hm)
    home = home_play(plays, hm)
    # travel days, as home_play leaves them out: events whose field spans TRAVEL_SCENES+ scenes
    field = defaultdict(set)
    for p in plays:
        if p.event:
            field[p.event] |= {hm[u] for u in p.ids if hm.get(u)}
    travel = defaultdict(set)
    for p in plays:
        if p.event and len(field[p.event]) >= TRAVEL_SCENES:
            for u in p.ids:
                travel[u].add(p.day)

    out = {}
    for u, by in home.items():
        if u <= 0:
            continue
        sizes = sorted((len(d) for d in by.values()), reverse=True)
        total = sum(sizes)
        line = timeline.get(u, [])
        multi = len(sizes) > 1 and sizes[1] >= MIN_SECOND_DAYS and sizes[1] >= MIN_SECOND_SHARE * total
        if not (multi or len(line) > 1):
            continue
        days = [d for ds in by.values() for d in ds] + list(travel.get(u, ()))
        qs = quarters_between(quarter(min(days)), quarter(max(days)))
        idx = {q: i for i, q in enumerate(qs)}
        counts = {}
        for sc, ds in sorted(by.items(), key=lambda kv: -len(kv[1])):
            row = [0] * len(qs)
            for d in ds:
                row[idx[quarter(d)]] += 1
            counts[sc] = row
        trow = [0] * len(qs)
        for d in travel.get(u, ()):
            trow[idx[quarter(d)]] += 1
        out[str(u)] = {"quarters": qs, "days": counts, "travel": trow,
                       "timeline": [["" if d.year == 1 else d.isoformat(), sc] for d, sc in line]}
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    moved = sum(1 for v in out.values() if len(v["timeline"]) > 1)
    print(f"scene history: {len(out)} multi-scene players ({moved} with a move) -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
