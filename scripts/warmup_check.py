"""Flag rated games that look like warmups, forfeits or exhibitions rather than real games.

A real Killer Queen game has both teams fighting over the warrior gates from the first seconds:
HiveMind's warrior-gate control (blue + gold seconds held, data/game_stats/) is about 2x the game
length in 93% of rated games. A warmup ("everyone grab a gate and go kill the queen") leaves the
gates neutral. Three signals:

  no_gates       warrior gates held under 25% of the game length (sum of both teams; median 2.0).
                 About 0.5% of games with stats. Fires on 27% of the first games of matches that
                 have one more game than their score, against 0.3% of games in matches that add up.
  over_score     the first game of a HiveMind tournament match that has more recorded games than
                 blue_score + gold_score (the bracket's auto_warmup game attached to the match; game
                 1903444, KQ50 grand final, 3-4 with 8 games). Needs the match cache in
                 $KQ_DATA_ROOT/kq_tournament_sheets. Weak: most of these games look like real games.
  warmup_match   a game of a match HiveMind marks is_warmup.

A quick classifier on the score-mismatch labels (gradient boosting on length, gate and speed-gate
control, berries, kills, queen kills, snail, warrior uptime, gap before the game; cross-validated by
tournament) reaches AUC 0.71 only, because those labels are mostly real games; no_gates is the clean
signal. Skipping the flagged games in the production Weng-Lin changes 2023+ tournament and logged-in
log loss by +0.00005 [-0.0003, +0.0005] bits (no_gates) and -0.0001 [-0.0006, +0.0004] (all three),
so production keeps them. The flagged games themselves score 1.10 bits, worse than a coin flip.

Writes results/warmup_check.md and results/warmup_check.json.

    python scripts/warmup_check.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.fetch.game_stats import read_table  # noqa: E402
from kqtrueskill.paths import SHEETS_DIR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GATE_FRAC = 0.25


def match_tables(cache: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """HiveMind tournament matches (scores, warmup settings) and every cached game tied to one."""
    rows = []
    for f in (cache / "matches_by_tournament").glob("*.json"):
        for m in json.loads(f.read_text()):
            b = m.get("bracket_info") or {}
            rows.append({"match": m["id"], "score": (m.get("blue_score") or 0) + (m.get("gold_score") or 0),
                         "complete": bool(m.get("is_complete")), "is_warmup": bool(m.get("is_warmup")),
                         "as_sets": bool(b.get("report_as_sets")), "auto_warmup": str(b.get("auto_warmup"))})
    matches = pd.DataFrame(rows).drop_duplicates("match")
    games = {}
    for sub in ("games_page", "games_by_match"):
        for f in (cache / sub).glob("*.json"):
            d = json.loads(f.read_text())
            for g in (d.get("results", []) if isinstance(d, dict) else d):
                if isinstance(g, dict) and g.get("tournament_match"):
                    games[g["id"]] = {"id": g["id"], "match": g["tournament_match"], "start": g["start_time"]}
    games = pd.DataFrame(games.values())
    games["start"] = pd.to_datetime(games.start, utc=True, format="mixed")
    games = games.sort_values(["match", "start"])
    games["k"] = games.groupby("match").cumcount()
    games["n"] = games.groupby("match").id.transform("size")
    return matches, games


def main() -> None:
    gm = read_table("games")
    length = gm.length_s.clip(lower=1)
    gm["gate_frac"] = (gm.gate_blue_s.fillna(0) + gm.gate_gold_s.fillna(0)) / length
    corpus = pd.read_csv(ROOT / "data/corpus/games.csv.gz", low_memory=False)
    corpus = corpus[corpus.id > 0]
    df = corpus.merge(gm[["game_id", "length_s", "gate_frac", "berries_used"]], left_on="id",
                      right_on="game_id", how="left")
    df["no_gates"] = df.gate_frac < GATE_FRAC
    df["over_score"] = False
    df["warmup_match"] = False

    cache = SHEETS_DIR / "cache/hivemind"
    have_matches = (cache / "matches_by_tournament").exists()
    if have_matches:
        matches, mgames = match_tables(cache)
        mg = mgames.merge(matches, on="match")
        over = mg[mg.complete & ~mg.as_sets & (mg.n > mg.score) & (mg.k == 0)]
        df["over_score"] = df.id.isin(over.id)
        df["warmup_match"] = df.id.isin(mg[mg.is_warmup].id)

    flags = ["no_gates", "over_score", "warmup_match"]
    df["flagged"] = df[flags].any(axis=1)
    stats = df[df.gate_frac.notna()]
    out = df[df.flagged].sort_values("id")
    summary = {
        "rated_games": int(len(df)), "with_stats": int(len(stats)), "match_cache": have_matches,
        "flagged": int(len(out)),
        "by_flag": {f: int(df[f].sum()) for f in flags},
        "flagged_by_source": {k: int(v) for k, v in out.source.value_counts().items()},
    }
    cols = ["id", "start", "source", "blue_team_name", "gold_team_name", "length_s", "gate_frac",
            "berries_used", "win_condition"] + flags
    recs = json.loads(out[cols].to_json(orient="records"))
    (ROOT / "results/warmup_check.json").write_text(json.dumps({"summary": summary, "games": recs}, indent=1))

    lines = ["# Warmup check", "",
             "Rated games that look like warmups, forfeits or exhibitions (`scripts/warmup_check.py`).", "",
             f"- Rated games: {len(df):,}; with HiveMind stats: {len(stats):,}",
             f"- `no_gates` (warrior gates held < {GATE_FRAC:.0%} of the game): {int(df.no_gates.sum())}",
             f"- `over_score` (first game of a match with more games than its score): {int(df.over_score.sum())}"
             + ("" if have_matches else " (match cache not found)"),
             f"- `warmup_match` (game of a HiveMind warmup match): {int(df.warmup_match.sum())}",
             f"- Flagged: {len(out)} ({', '.join(f'{k} {v}' for k, v in summary['flagged_by_source'].items())})",
             "", "All of them update ratings today; skipping them doesn't change prediction (see the script).", "",
             "| Game | Date | Source | Blue | Gold | Length | Gates | Flags |", "|---|---|---|---|---|---|---|---|"]
    for r in out.itertuples():
        fl = " ".join(f for f in flags if getattr(r, f))
        gate = "" if pd.isna(r.gate_frac) else f"{r.gate_frac:.2f}"
        ln = "" if pd.isna(r.length_s) else f"{r.length_s:.0f}s"
        name = lambda s: "" if pd.isna(s) else str(s).replace("|", "/")  # noqa: E731
        lines.append(f"| {r.id} | {str(r.start)[:10]} | {r.source} | {name(r.blue_team_name)} | "
                     f"{name(r.gold_team_name)} | {ln} | {gate} | {fl} |")
    (ROOT / "results/warmup_check.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
