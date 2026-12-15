"""A self-contained copy of the rating stream (data/corpus/), for fitting and evaluating
raters without the HiveMind export, the tournament-sheet cache or the event logs.

scripts/export_corpus.py writes it from load_stream() at the end of each refresh:
  data/corpus/games.csv.gz        one row per game in stream order: time, map, cabinet,
                                  result, source (hm / tournament / legacy), both lineups
                                  (queen + drones as user ids), inferred-queen confidence,
                                  first speed warrior(s), HiveMind tournament and team ids
  data/corpus/inference.json      lineup-inference counters for reports
  data/corpus/players.csv         display name per user id

load_stream() reads it when the inputs to rebuild the stream aren't on disk (the HiveMind export
or its slim snapshot data/hivemind_slim/, and the tournament sheets), or when KQ_CORPUS=1.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import pandas as pd

from .data import Game, Team
from .paths import HIVEMIND_SLIM_DIR, SHEETS_DIR
from .tournament import InferenceStats

CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus"


def _ids(s) -> tuple[int, ...]:
    return tuple(int(x) for x in str(s).split()) if isinstance(s, str) and s else ()


def write_corpus(games: list[Game], stats: InferenceStats, names: dict[int, str]) -> None:
    CORPUS.mkdir(parents=True, exist_ok=True)
    rows = [{
        "id": g.id, "start": g.start.isoformat(), "end": g.end.isoformat(), "map": g.map,
        "win_condition": g.win_condition, "blue_won": int(g.blue_won), "cabinet": g.cabinet,
        "tournament_match_id": g.tournament_match_id, "source": g.source,
        "blue_team_name": g.blue_team_name, "gold_team_name": g.gold_team_name,
        "blue_queen": g.blue.queen, "blue_drones": " ".join(map(str, g.blue.drones)),
        "gold_queen": g.gold.queen, "gold_drones": " ".join(map(str, g.gold.drones)),
        "blue_queen_p": g.blue_queen_p, "gold_queen_p": g.gold_queen_p,
        "first_sw": " ".join(map(str, sorted(g.first_sw))),
        "roles": " ".join(map(repr, g.roles)),
        "tournament_id": stats.tournament_of.get(g.id),
        "blue_team_id": stats.teams_of.get(g.id, (None, None))[0],
        "gold_team_id": stats.teams_of.get(g.id, (None, None))[1],
    } for g in games]
    pd.DataFrame(rows).to_csv(CORPUS / "games.csv.gz", index=False, float_format="%.17g",
                              compression={"method": "gzip", "mtime": 0})
    summary = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in vars(stats).items()
               if k not in ("teams_of", "tournament_of", "dropped_games")}
    (CORPUS / "inference.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    ids = sorted({u for g in games for t in (g.blue, g.gold) for u in (t.queen, *t.drones) if u in names})
    pd.DataFrame({"id": ids, "name": [names[u] for u in ids]}).to_csv(CORPUS / "players.csv", index=False)


def read_corpus() -> tuple[list[Game], InferenceStats]:
    df = pd.read_csv(CORPUS / "games.csv.gz", dtype={"blue_drones": str, "gold_drones": str, "first_sw": str, "roles": str,
                                                     "win_condition": str, "blue_team_name": str, "gold_team_name": str},
                     float_precision="round_trip", keep_default_na=False, na_values={"tournament_match_id": [""], "tournament_id": [""],
                                                       "blue_team_id": [""], "gold_team_id": [""]})
    summary = json.loads((CORPUS / "inference.json").read_text())
    stats = InferenceStats(**{k: Counter(v) if k in ("queen_source", "drone_source", "dropped") else v
                              for k, v in summary.items()})
    games = []
    for r in df.itertuples(index=False):
        games.append(Game(
            id=int(r.id), start=pd.Timestamp(r.start), end=pd.Timestamp(r.end), map=r.map,
            win_condition=r.win_condition, blue_won=bool(r.blue_won), cabinet=r.cabinet,
            tournament_match_id=None if pd.isna(r.tournament_match_id) else int(r.tournament_match_id),
            blue=Team(int(r.blue_queen), _ids(r.blue_drones)), gold=Team(int(r.gold_queen), _ids(r.gold_drones)),
            source=r.source, blue_team_name=r.blue_team_name, gold_team_name=r.gold_team_name,
            blue_queen_p=float(r.blue_queen_p), gold_queen_p=float(r.gold_queen_p), first_sw=frozenset(_ids(r.first_sw)),
            roles=tuple(float(x) for x in r.roles.split())))
        if not pd.isna(r.tournament_id):
            stats.tournament_of[int(r.id)] = int(r.tournament_id)
            stats.teams_of[int(r.id)] = (int(r.blue_team_id), int(r.gold_team_id))
    return games, stats


def use_corpus(data_dir: Path) -> bool:
    hivemind = (data_dir / "game.csv").exists() or (HIVEMIND_SLIM_DIR / "manifest.json").exists()
    return os.environ.get("KQ_CORPUS") == "1" or not (hivemind and SHEETS_DIR.exists())
