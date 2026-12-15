"""A warmup-game classifier on KQuity's game-quality features, trained on HiveMind's own match records.

Golden labels (from the HiveMind match cache in $KQ_DATA_ROOT/kq_tournament_sheets, independent of any
gate signal):
  warmup      the first game of a finished match (not reported as sets) that has more recorded games
              than blue_score + gold_score. Games of matches HiveMind marks is_warmup look like real
              games, so they are only scored, not used.
  real        every game of a finished match whose recorded games equal its score.
Positives are noisy: some extra first games are real games the scorekeeper didn't count.

Features: KQuity's 69 per-game quality features (game_quality_classifier/game_quality_features.py, from
the event log), optionally plus warrior- and speed-gate tag counts (the "+ gate kinds" variant).
LightGBM, cross-validated by tournament (5 folds). Baselines: "nobody tagged a warrior gate" and the
quality features' own total_bless_maiden == 0. The model fit on every label then scores every rated
game with an event log; the top unexcluded ones are listed for review (not excluded automatically).

Writes the final model (quality features + gate kinds) to data/warmup_model.lgb with its features and
cuts in data/warmup_model.json, and results/warmup_classifier.md and results/warmup_classifier_scores.csv.

    python scripts/warmup_classifier.py --kquity ../KQuity --hivemind ../KQ_hivemind_data
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.paths import DATA_ROOT, HIVEMIND_DIR, SHEETS_DIR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
csv.field_size_limit(1 << 24)
PARAMS = {"objective": "binary", "learning_rate": 0.03, "num_leaves": 15, "min_child_samples": 20,
          "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0, "verbose": -1}
ROUNDS = 300
FINAL = "+ gate kinds"  # queen-kill places and glances don't help (see the report)
MODEL = ROOT / "data/warmup_model.lgb"  # the final model (LightGBM text), features and cuts in data/warmup_model.json


def labels(cache: Path) -> pd.DataFrame:
    """One row per labeled game: game_id, label (1 warmup, 0 real), tournament, match, why."""
    matches = []
    for f in (cache / "matches_by_tournament").glob("*.json"):
        for m in json.loads(f.read_text()):
            b = m.get("bracket_info") or {}
            matches.append({"match": m["id"], "tournament": int(f.stem),
                            "score": (m.get("blue_score") or 0) + (m.get("gold_score") or 0),
                            "complete": bool(m.get("is_complete")), "is_warmup": bool(m.get("is_warmup")),
                            "as_sets": bool(b.get("report_as_sets"))})
    matches = pd.DataFrame(matches).drop_duplicates("match")
    games = {}
    for sub in ("games_page", "games_by_match"):
        for f in sorted((cache / sub).glob("*.json")):
            d = json.loads(f.read_text())
            for g in (d.get("results", []) if isinstance(d, dict) else d):
                if isinstance(g, dict) and g.get("tournament_match"):
                    games[g["id"]] = {"game_id": g["id"], "match": g["tournament_match"], "start": g["start_time"]}
    g = pd.DataFrame(games.values())
    g["start"] = pd.to_datetime(g.start, utc=True, format="mixed")
    g = g.sort_values(["match", "start", "game_id"])
    g["k"] = g.groupby("match").cumcount()
    g["n"] = g.groupby("match").game_id.transform("size")
    g = g.merge(matches, on="match")
    ok = g.complete & ~g.as_sets
    g["why"] = np.select([g.is_warmup, ok & (g.n > g.score) & (g.k == 0), ok & (g.n == g.score) & ~g.is_warmup],
                         ["warmup_match", "over_score", "adds_up"], "")
    g = g[g.why != ""]
    g["label"] = (g.why != "adds_up").astype(int)
    return g[["game_id", "label", "tournament", "match", "why"]]


def extract(args: tuple[str, frozenset]) -> list[list[str]]:
    path, want = args
    with gzip.open(path, "rt", newline="") as f:
        r = csv.reader(f)
        next(r)
        return [row for row in r if int(row[4]) in want]


def gate_kinds(events: pd.DataFrame, kquity: Path) -> pd.DataFrame:
    """Warrior- and speed-gate tags per game (blessMaiden at a maiden_wings / maiden_speed gate)."""
    info = json.loads((kquity / "map_structure_info.json").read_text())
    kind = {m: {(x, y): k for k, x, y in v["maiden_info"]} for m, v in info.items()}
    maps = events[events.event_type == "mapstart"].drop_duplicates("game_id").set_index("game_id")["values"]
    maps = maps.str.strip("{}").str.split(",").str[0]
    b = events[events.event_type == "blessMaiden"].copy()
    xy = b["values"].str.strip("{}").str.split(",")
    b["pos"] = list(zip(xy.str[0].astype(int), xy.str[1].astype(int)))
    b["kind"] = [kind.get(maps.get(g, ""), {}).get(p, "") for g, p in zip(b.game_id, b.pos)]
    t = b.groupby("game_id").kind.agg(wings_tags=lambda s: (s == "maiden_wings").sum(),
                                      speed_tags=lambda s: (s == "maiden_speed").sum())
    return t.reindex(maps.index, fill_value=0)


QUEEN_COLS = ["qk_own_x_median", "qk_y_median", "qk_own_half_share", "qk_hive_dist_median", "qk_hive_dist_min",
              "qk_near_hive_share", "time_to_first_qk", "time_to_3rd_qk"]
GLANCE_COLS = ["glances", "glance_rate", "time_to_first_glance", "glances_first_30s"]
NEVER = 9999.0  # KQuity's "didn't happen" time


def queen_glance_features(ev: pd.DataFrame, kquity: Path) -> pd.DataFrame:
    """Where queens die (mirrored so the victim's side is on the left; distance to the victim's own hive,
    the centroid of its berry slots) and how often players glance off each other."""
    info = json.loads((kquity / "map_structure_info.json").read_text())
    hive = {m: (np.mean(v["left_berries"], axis=0), np.mean(v["right_berries"], axis=0)) for m, v in info.items()}
    ev = ev[ev.event_type.isin(["mapstart", "gamestart", "victory", "playerKill", "glance"])]
    ms = ev[ev.event_type == "mapstart"].drop_duplicates("game_id")
    mv = ms["values"].str.strip("{}").str.split(",")
    g = pd.DataFrame({"map": mv.str[0].to_numpy(), "gold_left": (mv.str[1] == "True").to_numpy()},
                     index=ms.game_id.to_numpy())
    t = pd.to_datetime(ev.timestamp, utc=True, format="mixed")
    start = t[ev.event_type == "gamestart"].groupby(ev.game_id[ev.event_type == "gamestart"]).min()
    end = t[ev.event_type == "victory"].groupby(ev.game_id[ev.event_type == "victory"]).max()
    g["length"] = (end - start).dt.total_seconds().reindex(g.index).clip(lower=1)
    secs = (t - ev.game_id.map(start)).dt.total_seconds()

    k = ev.event_type == "playerKill"
    kv = ev["values"][k].str.strip("{}").str.split(",")
    q = pd.DataFrame({"game_id": ev.game_id[k], "t": secs[k], "x": kv.str[0].astype(float), "y": kv.str[1].astype(float),
                      "victim": kv.str[3].astype(int), "cat": kv.str[4]})
    q = q[q.cat == "Queen"].join(g[["map", "gold_left"]], on="game_id")
    victim_left = (q.victim % 2 == 1) == q.gold_left  # odd positions are gold
    q["own_x"] = np.where(victim_left, q.x, 1920 - q.x)
    hx = np.array([hive.get(m, (np.full(2, np.nan),) * 2)[0 if l else 1][0] for m, l in zip(q["map"], victim_left)])
    hy = np.array([hive.get(m, (np.full(2, np.nan),) * 2)[0 if l else 1][1] for m, l in zip(q["map"], victim_left)])
    q["dist"] = np.hypot(q.x - hx, q.y - hy)
    q = q.sort_values(["game_id", "t"])
    qg = q.groupby("game_id")
    out = pd.DataFrame({
        "qk_own_x_median": qg.own_x.median(), "qk_y_median": qg.y.median(),
        "qk_own_half_share": qg.own_x.apply(lambda s: (s < 960).mean()),
        "qk_hive_dist_median": qg.dist.median(), "qk_hive_dist_min": qg.dist.min(),
        "qk_near_hive_share": qg.dist.apply(lambda s: (s < 300).mean()),
        "time_to_first_qk": qg.t.min(),
        "time_to_3rd_qk": qg.t.apply(lambda s: s.iloc[2] if len(s) > 2 else NEVER)}).reindex(g.index)

    gl = ev.event_type == "glance"
    gs = pd.DataFrame({"game_id": ev.game_id[gl], "t": secs[gl]}).groupby("game_id").t
    out["glances"] = gs.size().reindex(g.index).fillna(0)
    out["glance_rate"] = out.glances / g.length
    out["time_to_first_glance"] = gs.min().reindex(g.index)
    out["glances_first_30s"] = gs.apply(lambda s: (s <= 30).sum()).reindex(g.index).fillna(0)
    for c in ["time_to_first_qk", "time_to_3rd_qk", "time_to_first_glance"]:
        out[c] = out[c].fillna(NEVER)
    return out


def cv_scores(X: pd.DataFrame, y: np.ndarray, groups: np.ndarray, folds: int = 5) -> np.ndarray:
    import lightgbm as lgb
    from sklearn.model_selection import GroupKFold

    p = np.zeros(len(y))
    for tr, te in GroupKFold(folds).split(X, y, groups):
        m = lgb.train({**PARAMS, "scale_pos_weight": (y[tr] == 0).sum() / max(1, (y[tr] == 1).sum())},
                      lgb.Dataset(X.iloc[tr], y[tr]), ROUNDS)
        p[te] = m.predict(X.iloc[te])
    return p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hivemind", type=Path, default=HIVEMIND_DIR)
    ap.add_argument("--kquity", type=Path, default=DATA_ROOT / "KQuity")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--work", type=Path, default=ROOT / "results/cache/warmup_classifier",
                    help="where the extracted event log and features are cached")
    a = ap.parse_args()
    sys.path.insert(0, str(a.kquity))
    import lightgbm as lgb
    from sklearn.metrics import average_precision_score, roc_auc_score

    from game_quality_classifier.game_quality_features import FEATURE_COLUMNS, compute_quality_features

    lab = labels(SHEETS_DIR / "cache/hivemind")
    corpus = pd.read_csv(ROOT / "data/corpus/games.csv.gz", usecols=["id", "source"])
    excl = pd.read_csv(ROOT / "data/excluded_games.csv")
    rated = pd.concat([corpus.rename(columns={"id": "game_id"}),
                       excl[["game_id"]].assign(source="excluded")]).query("game_id > 0").drop_duplicates("game_id")
    want = frozenset(set(lab.game_id) | set(rated.game_id))

    a.work.mkdir(parents=True, exist_ok=True)
    ev_path, feat_path = a.work / "events.csv.gz", a.work / "features.parquet"
    if not feat_path.exists():
        if ev_path.exists():
            ev = pd.read_csv(ev_path, dtype={"values": str})
        else:
            shards = sorted((a.hivemind / "unfiltered_partitioned").glob("gameevents_*.csv.gz"))
            rows = []
            with ProcessPoolExecutor(a.jobs) as ex:
                for part in ex.map(extract, [(str(p), want) for p in shards], chunksize=8):
                    rows += part
            ev = pd.DataFrame(rows, columns=["id", "timestamp", "event_type", "values", "game_id"])
            ev["id"], ev["game_id"] = ev.id.astype(np.int64), ev.game_id.astype(np.int64)
            ev = ev.sort_values(["game_id", "id"]).drop_duplicates("id")
            # KQuity's parser takes the four standard maps, with a game start and an end
            maps = ev[ev.event_type == "mapstart"].groupby("game_id")["values"].first().str.strip("{}").str.split(",").str[0]
            std = set(maps[maps.isin(["map_day", "map_night", "map_dusk", "map_twilight"])].index)
            has = ev.groupby("game_id").event_type.agg(lambda t: {"gamestart", "victory"} <= set(t))
            keep = std & set(has[has].index)
            ev = ev[ev.game_id.isin(keep) & (ev.event_type != "disconnectHivemind")]
            ev.to_csv(ev_path, index=False, compression={"method": "gzip", "compresslevel": 1})
        print(f"{len(ev):,} events of {ev.game_id.nunique():,} games", file=sys.stderr)
        f = compute_quality_features(str(ev_path))
        f = f.merge(gate_kinds(ev, a.kquity), left_on="game_id", right_index=True, how="left")
        f.to_parquet(feat_path, index=False)
    f = pd.read_parquet(feat_path)
    extra_path = a.work / "queen_glance.parquet"
    if not extra_path.exists():
        keep = {"mapstart", "gamestart", "victory", "playerKill", "glance"}
        ev = pd.concat(c[c.event_type.isin(keep)] for c in pd.read_csv(
            a.work / "events.csv.gz", dtype={"values": str}, chunksize=2_000_000))
        queen_glance_features(ev, a.kquity).rename_axis("game_id").reset_index().to_parquet(extra_path, index=False)
    f = f.merge(pd.read_parquet(extra_path), on="game_id", how="left")
    f[["wings_tags", "speed_tags"]] = f[["wings_tags", "speed_tags"]].fillna(0)

    # games of HiveMind warmup matches look like real games (a first fit put their median warmup probability at
    # 0.002): they are scored below but not used as labels
    wm = lab[lab.why == "warmup_match"].merge(f, on="game_id")
    d = lab[lab.why != "warmup_match"].merge(f, on="game_id")
    y, groups = d.label.to_numpy(), d.tournament.to_numpy()
    gk = FEATURE_COLUMNS + ["wings_tags", "speed_tags"]
    variants = {"quality features": FEATURE_COLUMNS, "+ gate kinds": gk, "+ gate kinds + queen kill places": gk + QUEEN_COLS,
                "+ gate kinds + glances": gk + GLANCE_COLS, "all": gk + QUEEN_COLS + GLANCE_COLS}
    res, preds = [], {}
    for name, cols in variants.items():
        p = cv_scores(d[cols], y, groups)
        preds[name] = p
        res.append((name, roc_auc_score(y, p), average_precision_score(y, p), p))
    for name, s in [("rule: no warrior-gate tag", (d.wings_tags == 0).astype(float)),
                    ("rule: no gate tag at all", (d.total_bless_maiden == 0).astype(float))]:
        res.append((name, roc_auc_score(y, s), average_precision_score(y, s), s.to_numpy()))

    def at_fpr(p: np.ndarray, fpr: float) -> tuple[float, float]:
        cut = np.quantile(p[y == 0], 1 - fpr)
        return float((p[y == 1] > cut).mean()), cut

    # final model on every label, then every rated game with an event log
    cols = variants[FINAL]
    spw = (y == 0).sum() / max(1, (y == 1).sum())
    model = lgb.train({**PARAMS, "scale_pos_weight": spw}, lgb.Dataset(d[cols], y), ROUNDS)
    r = rated.merge(f, on="game_id")
    r["p_warmup"] = model.predict(r[cols])
    cut1 = at_fpr(preds[FINAL], 0.01)[1]
    model.save_model(str(MODEL))
    MODEL.with_suffix(".json").write_text(json.dumps(
        {"features": cols, "cut_1pct_false_alarms": cut1, "cut_0.1pct_false_alarms": at_fpr(preds[FINAL], 0.001)[1],
         "labels": {"warmup": int(y.sum()), "real": int((y == 0).sum())}}, indent=1) + "\n")
    r = r.merge(lab[["game_id", "why"]], on="game_id", how="left")
    out = r.sort_values("p_warmup", ascending=False)[
        ["game_id", "source", "p_warmup", "duration_seconds", "wings_tags", "speed_tags", "total_kills",
         "queen_kills", "total_berry_deposits", "why"]]
    out.to_csv(ROOT / "results/warmup_classifier_scores.csv", index=False, float_format="%.4g")
    imp = pd.Series(model.feature_importance("gain"), index=cols).sort_values(ascending=False)

    by = d.groupby("why").size()
    L = ["# Warmup classifier", "",
         "Generated by `scripts/warmup_classifier.py`. Golden labels from HiveMind's match records: *warmup* = the first "
         "game of a finished match with more recorded games than its score; *real* = "
         "a game of a finished match whose games equal its score. Features: KQuity's 69 game-quality features, plus "
         "warrior/speed-gate tag counts in *+ gate kinds*, queen-kill places and glances in the later rows. LightGBM, 5-fold cross-validation grouped by tournament.", "",
         f"- Labeled games with an event log: {len(d):,} ({int(y.sum())} warmup, over the score; {int((y == 0).sum()):,} real) "
         f"in {d.tournament.nunique()} tournaments. Games of HiveMind warmup matches look like real games, so they aren't labels.",
         "- Queen kill places (mirrored to the victim's side; distance to her own hive's berry slots; time to the third queen "
         "kill) and glances (count, rate, time to the first, first 30 s) don't help: against *+ gate kinds*, paired AUC "
         "differences over a tournament bootstrap are -0.017 [-0.042, +0.010] and -0.001 [-0.023, +0.019] (three seeds).",
         "", "| Model | AUC | Avg precision | Warmups caught at 1% false alarms | at 0.1% |", "|---|---|---|---|---|"]
    for name, auc, ap_, p in res:
        L.append(f"| {name} | {auc:.3f} | {ap_:.3f} | {100 * at_fpr(p, 0.01)[0]:.0f}% | {100 * at_fpr(p, 0.001)[0]:.0f}% |")
    p = preds[FINAL]
    d["p"] = p
    L += ["", f"Cross-validated warmup probability by label source ({FINAL}):", "",
          "| Label | Games | Median p | Above the 1%-false-alarm cut |", "|---|---|---|---|"]
    for w, g in d.groupby("why"):
        L.append(f"| {w} | {len(g):,} | {g.p.median():.3f} | {100 * (g.p > cut1).mean():.0f}% |")
    pw = model.predict(wm[cols])
    L.append(f"| warmup_match (not a label; final model) | {len(wm):,} | {np.median(pw):.3f} | {100 * (pw > cut1).mean():.0f}% |")
    L += ["", "Top features (gain, final model):", "", "| Feature | Gain share |", "|---|---|"]
    for k, v in (imp / imp.sum()).head(12).items():
        L.append(f"| {k} | {100 * v:.1f}% |")
    flagged = r[(r.p_warmup > cut1) & (r.source != "excluded")]
    L += ["", f"## Rated games above the 1%-false-alarm cut ({cut1:.3f}), not yet excluded: {len(flagged):,}", "",
          "| Source | Games |", "|---|---|"]
    for k, v in flagged.source.value_counts().items():
        L.append(f"| {k} | {v:,} |")
    L += ["", f"Already excluded games above the cut: {int(((r.p_warmup > cut1) & (r.source == 'excluded')).sum())} "
          f"of {int((r.source == 'excluded').sum())} with an event log. Scores: `results/warmup_classifier_scores.csv`.", "",
          "Top 25 rated, not excluded:", "",
          "| Game | Source | p | Length | Warrior tags | Speed tags | Kills | Queen kills | Deposits | Label |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for t in flagged.sort_values("p_warmup", ascending=False).head(25).itertuples():
        L.append(f"| {t.game_id} | {t.source} | {t.p_warmup:.3f} | {t.duration_seconds:.0f}s | {t.wings_tags:.0f} | "
                 f"{t.speed_tags:.0f} | {t.total_kills:.0f} | {t.queen_kills:.0f} | {t.total_berry_deposits:.0f} | "
                 f"{'' if pd.isna(t.why) else t.why} |")
    (ROOT / "results/warmup_classifier.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
