"""Find games that look like warmups, forfeits or exhibitions, and keep them out of the ratings.

A real Killer Queen game has both teams fighting over the warrior gates from the first seconds:
HiveMind's warrior-gate control (blue + gold seconds held, data/game_stats/) is about 2x the game
length in 93% of rated games. A warmup ("everyone grab a gate and go kill the queen") leaves the
gates neutral. Four signals:

  no_gates       warrior gates held under 25% of the game length (both teams together; median 2.0).
                 About 0.5% of games with stats. Fires on 27% of the first games of matches that
                 have one more game than their score, against 0.3% of games in matches that add up.
                 Also catches forfeits (queens suiciding in 13 s) and exhibition sets.
  over_score     the first game of a HiveMind tournament match that has more recorded games than
                 blue_score + gold_score: the bracket's auto_warmup game attached to the match (game
                 1903444, KQ50 grand final, 3-4 with 8 games). Not part of the official result either way.
  warmup_match   a game of a match HiveMind marks is_warmup.
  no_wing_tags   nobody tagged a warrior gate, from the event log (data/no_warrior_gate_games.csv, written
                 by scripts/quality_vs_warmup.py from the HiveMind event logs). Reaches the games without
                 HiveMind stats, mostly those with empty seats; only games the ratings could use are listed.

A quick classifier on the score-mismatch labels (gradient boosting on length, gate and speed-gate
control, berries, kills, queen kills, snail, warrior uptime, gap before the game; cross-validated by
tournament) reaches AUC 0.71 only, because many of those games look like real games; no_gates is
the clean signal. Before exclusion the flagged games scored 1.10 bits under production Weng-Lin,
worse than a coin flip; skipping them moves 2023+ tournament and logged-in log loss by -0.0001
[-0.0006, +0.0004] bits, i.e. it is about correctness, not accuracy.

Writes data/excluded_games.csv (game_id, reason), which kqtrueskill.stream.load_stream drops from
the rating stream, and the report results/warmup_check.{md,json}. Lines in data/excluded_games_manual.csv
(game_id, reason) are added as they are, for games without HiveMind stats. Runs in data prep before
export_corpus. Games get stats in the reports stage (scripts/fetch_game_stats.py), so a new game's
no_gates flag takes effect at the next refresh.

KQuity's game quality score (P(competitive) from the event log; its quality_filtered set keeps
score >= 0.3643) is joined when $KQ_DATA_ROOT/KQuity/quality_cache/game_scores.parquet exists, to
see which of these games pass that filter. Only games in the HiveMind export (to 2026-01-15) have one.

    python scripts/warmup_check.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.fetch.game_stats import read_table  # noqa: E402
from kqtrueskill.paths import KQUITY_DIR, SHEETS_DIR  # noqa: E402
from kqtrueskill.stream import EXCLUDED, EXCLUDED_MANUAL  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GATE_FRAC = 0.25
KQUITY_SCORES = KQUITY_DIR / "quality_cache/game_scores.parquet"
KQUITY_CUT = 0.3643  # KQuity's quality_filtered threshold (99% of tournament games pass)
FLAGS = ["no_gates", "over_score", "warmup_match", "no_wing_tags"]
NO_WINGS = ROOT / "data/no_warrior_gate_games.csv"


def match_games(cache: Path) -> pd.DataFrame:
    """Every cached game tied to a HiveMind tournament match, with its match's score and settings."""
    rows = []
    for f in (cache / "matches_by_tournament").glob("*.json"):
        for m in json.loads(f.read_text()):
            b = m.get("bracket_info") or {}
            rows.append({"match": m["id"], "score": (m.get("blue_score") or 0) + (m.get("gold_score") or 0),
                         "complete": bool(m.get("is_complete")), "is_warmup": bool(m.get("is_warmup")),
                         "as_sets": bool(b.get("report_as_sets")),
                         "blue": (m.get("blue_team_info") or {}).get("name"),
                         "gold": (m.get("gold_team_info") or {}).get("name")})
    matches = pd.DataFrame(rows).drop_duplicates("match")
    games = {}
    for sub in ("games_page", "games_by_match"):
        for f in sorted((cache / sub).glob("*.json")):
            d = json.loads(f.read_text())
            for g in (d.get("results", []) if isinstance(d, dict) else d):
                if isinstance(g, dict) and g.get("tournament_match"):
                    games[g["id"]] = {"game_id": g["id"], "match": g["tournament_match"], "start": g["start_time"]}
    games = pd.DataFrame(games.values())
    games["start"] = pd.to_datetime(games.start, utc=True, format="mixed")
    games = games.sort_values(["match", "start", "game_id"])
    games["k"] = games.groupby("match").cumcount()
    games["n"] = games.groupby("match").game_id.transform("size")
    return games.merge(matches, on="match")


def main() -> None:
    gm = read_table("games")
    gm["gate_frac"] = (gm.gate_blue_s.fillna(0) + gm.gate_gold_s.fillna(0)) / gm.length_s.clip(lower=1)
    df = gm[["game_id", "start_time", "length_s", "win_condition", "gate_frac", "berries_used"]].copy()
    df["no_gates"] = df.gate_frac < GATE_FRAC

    cache = SHEETS_DIR / "cache/hivemind"
    if not (cache / "matches_by_tournament").exists():
        sys.exit(f"no HiveMind match cache under {cache} (set KQ_DATA_ROOT)")
    mg = match_games(cache)
    mg["over_score"] = mg.complete & ~mg.as_sets & (mg.n > mg.score) & (mg.k == 0)
    mg["warmup_match"] = mg.is_warmup
    df = df.merge(mg[["game_id", "match", "blue", "gold", "over_score", "warmup_match"]], on="game_id", how="outer")
    if NO_WINGS.exists():  # only games the stream could rate: the slim snapshot's, the corpus's, those with stats
        usable = set(pd.read_parquet(ROOT / "data/hivemind_slim/game.parquet", columns=["id"]).id)
        usable |= set(pd.read_csv(ROOT / "data/corpus/games.csv.gz", usecols=["id"]).id) | set(gm.game_id)
        nw = pd.read_csv(NO_WINGS).game_id
        nw = pd.DataFrame({"game_id": nw[nw.isin(usable)], "no_wing_tags": True})
        df = df.merge(nw, on="game_id", how="outer")
    else:
        df["no_wing_tags"] = False
    df[FLAGS] = df[FLAGS].eq(True)  # games outside matches, or matches without stats, have NaN

    out = df[df[FLAGS].any(axis=1)].copy()
    out["reason"] = out[FLAGS].apply(lambda r: " ".join(f for f in FLAGS if r[f]), axis=1)
    if EXCLUDED_MANUAL.exists():
        man = pd.read_csv(EXCLUDED_MANUAL)
        out = pd.concat([out, man[~man.game_id.isin(out.game_id)].assign(reason=lambda d: "manual: " + d.reason)])
    out = out.sort_values("game_id")
    out["game_id"] = out.game_id.astype(int)
    out[["game_id", "reason"]].to_csv(EXCLUDED, index=False, lineterminator="\n")

    # which rated games these are (the corpus written by the previous prep, before or after exclusion)
    corpus = pd.read_csv(ROOT / "data/corpus/games.csv.gz", low_memory=False,
                         usecols=["id", "source", "blue_team_name", "gold_team_name"])
    out = out.merge(corpus.rename(columns={"id": "game_id"}), on="game_id", how="left")
    out["blue"] = out.blue_team_name.fillna(out.get("blue"))
    out["gold"] = out.gold_team_name.fillna(out.get("gold"))
    have_q = KQUITY_SCORES.exists()
    if have_q:
        q = pd.read_parquet(KQUITY_SCORES, columns=["game_id", "quality_score"])
        out = out.merge(q, on="game_id", how="left")
    else:
        out["quality_score"] = float("nan")
    scored = out[out.quality_score.notna()]
    summary = {
        "excluded": int(len(out)),
        "by_flag": {f: int(out[f].fillna(False).astype(bool).sum()) for f in FLAGS},
        "by_source": {str(k): int(v) for k, v in out.source.fillna("not rated").value_counts().items()},
        "kquity_scores": have_q, "kquity_scored": int(len(scored)),
        "kquity_pass": int((scored.quality_score >= KQUITY_CUT).sum()),
    }
    cols = ["game_id", "start_time", "source", "blue", "gold", "length_s", "gate_frac", "berries_used",
            "win_condition", "quality_score", "reason"]
    recs = json.loads(out[cols].to_json(orient="records"))
    (ROOT / "results/warmup_check.json").write_text(json.dumps({"summary": summary, "games": recs}, indent=1) + "\n")

    lines = ["# Warmup check", "",
             "Games kept out of the ratings as warmups, forfeits or exhibitions (`scripts/warmup_check.py`, "
             "list in `data/excluded_games.csv`).", "",
             f"- `no_gates` (warrior gates held < {GATE_FRAC:.0%} of the game): {summary['by_flag']['no_gates']}",
             f"- `over_score` (first game of a match with more games than its score): {summary['by_flag']['over_score']}",
             f"- `warmup_match` (game of a HiveMind warmup match): {summary['by_flag']['warmup_match']}",
             f"- `no_wing_tags` (nobody tagged a warrior gate, from the event log): {summary['by_flag']['no_wing_tags']}",
             f"- Excluded: {len(out)} ({', '.join(f'{k} {v}' for k, v in summary['by_source'].items())})"]
    if have_q:
        lines.append(f"- KQuity quality score: {len(scored)} have one; {summary['kquity_pass']} pass its filter "
                     f"(>= {KQUITY_CUT})")
    else:
        lines.append("- KQuity quality scores not found (`$KQ_DATA_ROOT/KQuity/quality_cache/game_scores.parquet`)")
    lines += ["", "| Game | Date | Source | Blue | Gold | Length | Gates | KQuity | Flags |",
              "|---|---|---|---|---|---|---|---|---|"]
    txt = lambda s: "" if pd.isna(s) else str(s).replace("|", "/")  # noqa: E731
    for r in out.itertuples():
        gate = "" if pd.isna(r.gate_frac) else f"{r.gate_frac:.2f}"
        ln = "" if pd.isna(r.length_s) else f"{r.length_s:.0f}s"
        qs = "" if pd.isna(r.quality_score) else f"{r.quality_score:.2f}"
        lines.append(f"| {r.game_id} | {txt(r.start_time)[:10]} | {txt(r.source)} | {txt(r.blue)} | {txt(r.gold)} | "
                     f"{ln} | {gate} | {qs} | {r.reason} |")
    (ROOT / "results/warmup_check.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
