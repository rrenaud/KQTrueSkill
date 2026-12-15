"""Warmup-like games in KQuity's quality-filtered set: a scan of every HiveMind event log.

A real game starts with both teams tagging the warrior gates (blessMaiden at a maiden_wings gate).
A warmup leaves them neutral. For every game in the HiveMind event logs
($KQ_DATA_ROOT/KQ_hivemind_data/unfiltered_partitioned/gameevents_*.csv.gz) this counts warrior-gate
and speed-gate tags, kills, queen kills, berry deposits and the length, then splits the games by
whether KQuity's quality filter kept them (quality_filtered/encoded/all_games.kqg; game ids read
with KQuity's packed_games), whether they are logged-in games (logged_in_games/) and whether the
rating stream uses them (data/corpus/, plus data/excluded_games.csv).

Writes data/no_warrior_gate_games.csv (every such game id; scripts/warmup_check.py excludes them from
the ratings), results/quality_vs_warmup.md and results/quality_vs_warmup_games.csv (the no-warrior-gate games that are
quality-filtered, logged in, rated or excluded).

    python scripts/quality_vs_warmup.py --kquity ../KQuity [--hivemind ../KQ_hivemind_data] [--jobs 4]
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.paths import DATA_ROOT, HIVEMIND_DIR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NO_WINGS = ROOT / "data/no_warrior_gate_games.csv"
csv.field_size_limit(1 << 24)


def gate_types(kquity: Path) -> dict[str, dict[tuple[int, int], str]]:
    info = json.loads((kquity / "map_structure_info.json").read_text())
    return {m: {(x, y): kind for kind, x, y in v["maiden_info"]} for m, v in info.items()}


def scan(args: tuple[str, dict]) -> list[dict]:
    path, gates = args
    games: dict[int, dict] = {}
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            gid = int(r["game_id"])
            g = games.get(gid)
            if g is None:
                g = games[gid] = {"game_id": gid, "map": "", "start": None, "end": None, "victory": "",
                                  "wings_tags": 0, "speed_tags": 0, "unknown_tags": 0, "kills": 0,
                                  "queen_kills": 0, "deposits": 0, "snail": 0, "_tags": [], "_used": {}}
            et, vals = r["event_type"], r["values"].strip("{}").split(",")
            if et == "mapstart":
                g["map"] = vals[0]
            elif et == "gamestart":
                g["start"] = r["timestamp"]
            elif et == "victory":
                g["end"], g["victory"] = r["timestamp"], vals[1] if len(vals) > 1 else ""
            elif et == "blessMaiden":
                g["_tags"].append((int(vals[0]), int(vals[1])))
            elif et == "useMaiden" and len(vals) > 2:
                g["_used"][(int(vals[0]), int(vals[1]))] = vals[2]
            elif et == "playerKill":
                g["kills"] += 1
                g["queen_kills"] += len(vals) > 4 and vals[4] == "Queen"
            elif et == "berryDeposit":
                g["deposits"] += 1
            elif et == "getOnSnail":
                g["snail"] += 1
    out = []
    for g in games.values():
        kinds = {**g.pop("_used"), **gates.get(g["map"], {})}
        for pos in g.pop("_tags"):
            k = kinds.get(pos)
            g["wings_tags" if k == "maiden_wings" else "speed_tags" if k == "maiden_speed" else "unknown_tags"] += 1
        out.append(g)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hivemind", type=Path, default=HIVEMIND_DIR)
    ap.add_argument("--kquity", type=Path, default=DATA_ROOT / "KQuity")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    sys.path.insert(0, str(a.kquity))
    import packed_games  # KQuity's reader for .kqg files

    gates = gate_types(a.kquity)
    shards = sorted((a.hivemind / "unfiltered_partitioned").glob("gameevents_*.csv.gz"))
    rows = []
    with ProcessPoolExecutor(a.jobs) as ex:
        for i, part in enumerate(ex.map(scan, [(str(p), gates) for p in shards], chunksize=4)):
            rows += part
            if i % 100 == 0:
                print(f"{i}/{len(shards)} shards, {len(rows):,} games", file=sys.stderr)
    df = pd.DataFrame(rows).drop_duplicates("game_id")
    for c in ("start", "end"):
        df[c] = pd.to_datetime(df[c], utc=True, format="mixed")
    df["length_s"] = (df.end - df.start).dt.total_seconds()
    qf = set(packed_games.read_game_ids(str(a.hivemind / "quality_filtered/encoded/all_games.kqg")).tolist())
    li = set(packed_games.read_game_ids(str(a.hivemind / "logged_in_games/encoded/all_games.kqg")).tolist())
    corpus = pd.read_csv(ROOT / "data/corpus/games.csv.gz", usecols=["id", "source"])
    excl = pd.read_csv(ROOT / "data/excluded_games.csv")
    df["quality"] = df.game_id.isin(qf)
    df["logged_in"] = df.game_id.isin(li)
    df["rated"] = df.game_id.map(corpus.set_index("id").source)
    df["excluded"] = df.game_id.isin(excl.game_id)
    df["complete"] = df.victory.ne("") & df.start.notna()
    df["no_wings"] = df.complete & (df.wings_tags == 0)
    # every finished game nobody tagged a warrior gate in: scripts/warmup_check.py excludes them (no_wing_tags)
    df.loc[df.no_wings, ["game_id"]].sort_values("game_id").to_csv(NO_WINGS, index=False)
    keep = df.no_wings & (df.quality | df.logged_in | df.rated.notna() | df.excluded)
    df[keep].drop(columns=["start", "end"]).to_csv(ROOT / "results/quality_vs_warmup_games.csv", index=False,
                                                   float_format="%.3f")

    done = df[df.complete]
    L = ["# Warmup-like games and KQuity's quality filter", "",
         "Generated by `scripts/quality_vs_warmup.py` from every HiveMind event log. *No warrior gates*: a finished "
         "game in which nobody tagged a warrior gate (blessMaiden at a maiden_wings gate). *Quality*: kept by KQuity's "
         "quality filter (`quality_filtered/`).", "",
         f"- Finished games scanned: {len(done):,} (game ids {done.game_id.min():,}-{done.game_id.max():,})",
         f"- In the quality-filtered set: {int(done.quality.sum()):,}", ""]

    def share(d: pd.DataFrame) -> str:
        return f"{int(d.no_wings.sum()):,} of {len(d):,} ({100 * d.no_wings.mean():.2f}%)" if len(d) else "–"

    L += ["| Games | No warrior gates |", "|---|---|",
          f"| all finished | {share(done)} |",
          f"| quality-filtered | {share(done[done.quality])} |",
          f"| not quality-filtered | {share(done[~done.quality])} |",
          f"| logged-in set | {share(done[done.logged_in])} |",
          f"| logged-in and quality-filtered | {share(done[done.logged_in & done.quality])} |",
          f"| rated (in the stream) | {share(done[done.rated.notna()])} |",
          f"| rated tournament | {share(done[done.rated == 'tournament'])} |",
          f"| excluded from ratings | {share(done[done.excluded])} |", ""]
    nw = done[done.no_wings]
    L += ["## No-warrior-gate games by whether the quality filter kept them", "",
          "| | Kept | Dropped |", "|---|---|---|"]
    for name, f in [("games", lambda d: f"{len(d):,}"),
                    ("median length", lambda d: f"{d.length_s.median():.0f}s"),
                    ("military wins", lambda d: f"{100 * (d.victory == 'military').mean():.0f}%"),
                    ("median kills", lambda d: f"{d.kills.median():.0f}"),
                    ("median berry deposits", lambda d: f"{d.deposits.median():.0f}"),
                    ("speed gate tagged", lambda d: f"{100 * (d.speed_tags > 0).mean():.0f}%"),
                    ("rated", lambda d: f"{int(d.rated.notna().sum()):,}"),
                    ("already excluded", lambda d: f"{int(d.excluded.sum()):,}")]:
        L.append(f"| {name} | {f(nw[nw.quality])} | {f(nw[~nw.quality])} |")
    L += ["", "Length of kept no-warrior-gate games:", "",
          "| Length | Games |", "|---|---|"]
    for k, v in pd.cut(nw[nw.quality].length_s, [0, 30, 60, 90, 120, 180, 300, 1e5]).value_counts(sort=False).items():
        L.append(f"| {k} | {v:,} |")
    leak = nw[nw.rated.notna() & ~nw.excluded].sort_values("game_id")
    L += ["", f"## Rated games with no warrior gates that the warmup check misses: {len(leak)}", "",
          "These lack HiveMind per-game stats, so `no_gates` can't see them.", "",
          "| Source | Games |", "|---|---|"]
    for k, v in leak.rated.value_counts().items():
        L.append(f"| {k} | {v:,} |")
    (ROOT / "results/quality_vs_warmup.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
