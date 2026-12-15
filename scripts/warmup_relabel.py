"""How the warmup classifier would change KQuity's quality-filter labels.

KQuity's game quality classifier (game_quality_classifier/) learns logged-in games (positive) against
all games (negative) and keeps games scoring above a cut that 99% of late tournament games pass
(quality_filtered/). Warmups pass it: they are logged in and played at tournaments. This scores every
game in the HiveMind event logs with the warmup model (data/warmup_model.lgb, scripts/warmup_classifier.py)
and counts, at a few cuts, how many games of each set it calls warmups: the logged-in positives, the
quality-filtered set, the late tournament games (KQuity's 99% anchor) and the rated games.

Writes results/warmup_relabel.md; every scored game is cached in results/cache/warmup_scores.parquet.

    python scripts/warmup_relabel.py --kquity ../KQuity --hivemind ../KQ_hivemind_data [--jobs 4]
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.paths import DATA_ROOT, HIVEMIND_DIR  # noqa: E402
from warmup_classifier import MODEL, gate_kinds  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STANDARD = {"map_day", "map_night", "map_dusk", "map_twilight"}
SCORES = ROOT / "results/cache/warmup_scores.parquet"  # not committed (~1M rows)


def score_shard(args: tuple[str, str]) -> pd.DataFrame:
    """Warmup probability of every standard-map game with a start and an end in one event shard."""
    path, kquity = args
    os.chdir(kquity)  # KQuity's map_structure reads its JSON from the working directory
    sys.path.insert(0, kquity)
    import lightgbm as lgb
    from game_quality_classifier.game_quality_features import compute_quality_features

    ev = pd.read_csv(path, dtype={"values": str})
    ev = ev.sort_values(["game_id", "id"])
    ms = ev[ev.event_type == "mapstart"].groupby("game_id")["values"].first().str.strip("{}").str.split(",").str[0]
    std = set(ms[ms.isin(STANDARD)].index)
    has = ev.groupby("game_id").event_type.agg(lambda t: {"gamestart", "victory"} <= set(t))
    ev = ev[ev.game_id.isin(std & set(has[has].index)) & (ev.event_type != "disconnectHivemind")]
    if ev.empty:
        return pd.DataFrame()
    with tempfile.NamedTemporaryFile(suffix=".csv.gz") as tmp:
        ev.to_csv(tmp.name, index=False, compression={"method": "gzip", "compresslevel": 1})
        with contextlib.redirect_stdout(io.StringIO()):
            f = compute_quality_features(tmp.name)
    if f.empty:
        return f
    f = f.merge(gate_kinds(ev, Path(kquity)), left_on="game_id", right_index=True, how="left")
    f[["wings_tags", "speed_tags"]] = f[["wings_tags", "speed_tags"]].fillna(0)
    meta = json.loads(MODEL.with_suffix(".json").read_text())
    f["p_warmup"] = lgb.Booster(model_file=str(MODEL)).predict(f[meta["features"]])
    return f[["game_id", "p_warmup", "duration_seconds", "wings_tags", "total_kills", "queen_kills",
              "total_berry_deposits"]]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hivemind", type=Path, default=HIVEMIND_DIR)
    ap.add_argument("--kquity", type=Path, default=DATA_ROOT / "KQuity")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    a.hivemind, a.kquity = a.hivemind.resolve(), a.kquity.resolve()
    sys.path.insert(0, str(a.kquity))
    import packed_games  # KQuity's reader for .kqg files

    if not SCORES.exists():
        shards = sorted((a.hivemind / "unfiltered_partitioned").glob("gameevents_*.csv.gz"))
        parts = []
        with ProcessPoolExecutor(a.jobs) as ex:
            for i, part in enumerate(ex.map(score_shard, [(str(p), str(a.kquity)) for p in shards])):
                parts.append(part)
                if i % 50 == 0:
                    print(f"{i}/{len(shards)} shards", file=sys.stderr, flush=True)
        s = pd.concat(parts).drop_duplicates("game_id").sort_values("game_id")
        s.to_parquet(SCORES, index=False)
    s = pd.read_parquet(SCORES)
    meta = json.loads(MODEL.with_suffix(".json").read_text())

    def ids(rel: str) -> set[int]:
        return set(packed_games.read_game_ids(str(a.hivemind / rel)).tolist())

    tourn = set(pd.read_csv(a.hivemind / "late_tournament_games/late_tournament_game_events.csv.gz",
                            usecols=["game_id"]).game_id)
    p26 = a.hivemind / "late_tournament_games_2026/all_games_game_ids.txt"
    if p26.exists():
        tourn |= {int(x) for x in p26.read_text().split() if x.strip().isdigit()}
    corpus = pd.read_csv(ROOT / "data/corpus/games.csv.gz", usecols=["id"]).id
    sets = {
        "all scored games (KQuity's negatives)": set(s.game_id),
        "logged-in games (KQuity's positives)": ids("logged_in_games/encoded/all_games.kqg"),
        "quality-filtered games": ids("quality_filtered/encoded/all_games.kqg"),
        "late tournament games (the 99% anchor)": tourn,
        "rated games (KQTrueSkill stream)": set(corpus),
    }
    cuts = {"0.5": 0.5, f"{meta['cut_1pct_false_alarms']:.2f} (1% false alarms)": meta["cut_1pct_false_alarms"],
            f"{meta['cut_0.1pct_false_alarms']:.2f} (0.1% false alarms)": meta["cut_0.1pct_false_alarms"]}
    p = s.set_index("game_id").p_warmup
    L = ["# Warmup classifier vs KQuity's quality-filter labels", "",
         "Generated by `scripts/warmup_relabel.py`: every game in the HiveMind event logs (standard maps, with a start and "
         "an end) scored by the warmup model (`data/warmup_model.lgb`). Games called warmups at each cut; false-alarm "
         "rates are on games of tournament matches whose games add up to the score.", "",
         f"- Games scored: {len(s):,}", "",
         "| Set | Games scored | " + " | ".join(f"p > {k}" for k in cuts) + " |",
         "|---|---|" + "---|" * len(cuts)]
    for name, ids_ in sets.items():
        q = p[p.index.isin(ids_)]
        cells = [f"{int((q > c).sum()):,} ({100 * (q > c).mean():.2f}%)" for c in cuts.values()]
        L.append(f"| {name} | {len(q):,} | " + " | ".join(cells) + " |")
    li, qf = sets["logged-in games (KQuity's positives)"], sets["quality-filtered games"]
    c = meta["cut_0.1pct_false_alarms"]
    flip = p[p.index.isin(li) & (p > c)]
    drop = p[p.index.isin(qf) & (p > c)]
    both = p[p.index.isin(li) & p.index.isin(qf) & (p > c)]
    L += ["", f"At the 0.1% false-alarm cut ({c:.2f}): {len(flip):,} logged-in positives would become negatives (or leave "
          f"training), and {len(drop):,} quality-filtered games would leave the filtered set ({len(both):,} are both).", "",
          "Flagged quality-filtered games, by length:", "", "| Length | Games |", "|---|---|"]
    d = s[s.game_id.isin(drop.index)]
    for k, v in pd.cut(d.duration_seconds, [0, 30, 60, 90, 120, 180, 300, 1e5]).value_counts(sort=False).items():
        L.append(f"| {k} | {v:,} |")
    L += ["", "Their medians: " + ", ".join(f"{k} {v:.0f}" for k, v in
                                           d.drop(columns=["game_id", "p_warmup"]).median().items())]
    (ROOT / "results/warmup_relabel.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
