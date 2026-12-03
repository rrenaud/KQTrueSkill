"""Draft tournaments as a holdout: can we rank who will underperform their seed?

In a draft, captains pick teams from a pool, so nearly everyone plays with new teammates. The question:
before the event, can a model say which teams (and players) will do worse than their ratings say?

- Seed: production Weng-Lin ratings frozen at the event's first game. Expected wins come from those
  ratings, so the label isn't blurred by updates during the event.
- Label: a team's (or player's) residual over the event: (wins - expected wins) / games played.
  "Underperformed" means the residual is below 0.
- Scores (higher = predicted to underperform):
    favorite     the team's mean frozen log-odds (do favorites regress?)
    calibration  the correction model with logit(p) only (it shrinks favorites toward 50%)
    newcomers    + new players' counts
    familiarity  + unfamiliarity and insularity x unfamiliarity terms (scripts/teammate_familiarity.py)
  The model is fit on every non-draft rated game (old spreadsheets included), never on a draft game.
  A team's score is the mean over its event games of (p_model - p_seed), negated. Player-level
  scores add each player's own insularity, unfamiliarity and newness.
- AUROC, with 95% intervals from a bootstrap over teams (a team's players share its label).
- Ceiling: outcomes simulated from the model itself (as if it were exactly right) give the AUROC
  it could reach with labels this noisy.

    KQ_CORPUS=1 python scripts/draft_underperformance.py
"""

from __future__ import annotations

import copy
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.chdir(ROOT)

from kqtrueskill.grids import production_params  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.raters import WengLin  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from teammate_familiarity import INSUL_MEAN, day_of, fit, insularity, shrunk, team_features  # noqa: E402

MODELS = {"calibration": [], "newcomers": ["new", "new2"],
          "familiarity": ["new", "new2", "unfam", "q_unfam", "ixu", "q_ixu"],
          "compression": ["LxU"], "compression + newcomers": ["new", "new2", "LxU"]}


def draft_of_game():
    """game id -> draft key, from data/draft_tournaments.csv (HiveMind tournament ids, legacy cabinets)."""
    drafts = list(csv.DictReader(open("data/draft_tournaments.csv")))
    by_tid = {int(d["ref"]): d["key"] for d in drafts if d["source"] == "hivemind"}
    by_cab = {f"legacy:{d['ref']}": d["key"] for d in drafts if d["source"] == "legacy"}
    c = pd.read_csv("data/corpus/games.csv.gz", usecols=["id", "cabinet", "tournament_id", "blue_team_name", "gold_team_name"])
    out, names = {}, {}
    for r in c.itertuples():
        key = by_cab.get(r.cabinet) or (by_tid.get(int(r.tournament_id)) if pd.notna(r.tournament_id) else None)
        if key:
            out[r.id] = key
            names[r.id] = (r.blue_team_name, r.gold_team_name)
    return out, names, {d["key"]: d["name"] for d in drafts}


def auroc(score, label):
    """P(score of a positive > score of a negative), ties count half."""
    s, y = np.asarray(score, float), np.asarray(label, bool)
    r = pd.Series(s).rank().to_numpy()
    npos, nneg = y.sum(), (~y).sum()
    return (r[y].sum() - npos * (npos + 1) / 2) / (npos * nneg) if npos and nneg else np.nan


def boot_auroc(score, label, cluster, n=2000, seed=0):
    score, label, cluster = map(np.asarray, (score, label, cluster))
    ids, inv = np.unique(cluster, return_inverse=True)
    members = [np.flatnonzero(inv == k) for k in range(len(ids))]
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        ii = np.concatenate([members[k] for k in rng.integers(0, len(ids), len(ids))])
        vals.append(auroc(score[ii], label[ii]))
    return auroc(score, label), np.nanpercentile(vals, 2.5), np.nanpercentile(vals, 97.5)


def main():
    games, _ = load_stream()
    draft, team_names, draft_names = draft_of_game()
    rater = WengLin(**production_params())
    days: dict[int, int] = defaultdict(int)
    partners: dict[int, Counter] = defaultdict(Counter)
    today, lineups = None, []
    frozen: dict[str, tuple] = {}  # draft -> (rater, days, partners) at its first game
    tid = pd.read_csv("data/corpus/games.csv.gz", usecols=["id", "tournament_id"]).dropna()
    tid = dict(zip(tid.id, tid.tournament_id.astype(int)))
    tn = pd.read_csv("data/corpus/games.csv.gz", usecols=["id", "blue_team_name", "gold_team_name"])
    team_names_all = dict(zip(tn.id, zip(tn.blue_team_name, tn.gold_team_name)))
    frozen_other: dict[int, WengLin] = {}  # control: non-draft tournaments' seeds, frozen the same way
    control_p, control_y = [], []
    control_team = defaultdict(lambda: [[], []])  # (tournament, team name) -> [residuals, seed log-odds]
    train, test = [], []

    def close_day():
        players, pairs = set(), set()
        for m in lineups:
            players.update(m)
            pairs.update((u, v) for u in m for v in m if u != v)
        for u in players:
            days[u] += 1
        for u, v in pairs:
            partners[u][v] += 1
        lineups.clear()

    def player_feats(m, d_, p_):
        return [dict(u=u, days=d_[u], known=sum(p_[u][v] > 0 for v in m if v != u),
                     insul=shrunk(*insularity(p_[u]))) for u in m]

    for g in games:
        if day_of(g) != today:
            close_day()
            today = day_of(g)
        key = draft.get(g.id)
        if key and key not in frozen:
            frozen[key] = (copy.deepcopy(rater), copy.deepcopy(days), copy.deepcopy(partners))
        sides = [[u for u, _ in t.members()] for t in (g.blue, g.gold)]
        if key:
            r0, d0, p0 = frozen[key]
            p = r0.predict(g)
            test.append(dict(draft=key, block=g.session, y=int(g.blue_won), p=p, p_live=rater.predict(g), names=team_names[g.id], lineups=sides,
                             feats=[player_feats(m, d0, p0) for m in sides]))
        else:
            t_ = tid.get(g.id)
            if t_ is not None:
                if t_ not in frozen_other:
                    frozen_other[t_] = copy.deepcopy(rater)
                pc = frozen_other[t_].predict(g)
                control_p.append(pc); control_y.append(int(g.blue_won))
                lc = np.log(np.clip(pc, 1e-4, 1 - 1e-4) / (1 - np.clip(pc, 1e-4, 1 - 1e-4)))
                for nm, won, pp, sgn in ((team_names_all.get(g.id, (None, None))[0], g.blue_won, pc, 1),
                                         (team_names_all.get(g.id, (None, None))[1], not g.blue_won, 1 - pc, -1)):
                    if isinstance(nm, str):
                        control_team[(t_, nm)][0].append(won - pp); control_team[(t_, nm)][1].append(sgn * lc)
            train.append(dict(y=int(g.blue_won), p=rater.predict(g), feats=[player_feats(m, days, partners) for m in sides]))
        rater.update(g)
        lineups.extend(sides)

    def design(rows, cols):
        p = np.clip([r["p"] for r in rows], 1e-4, 1 - 1e-4)
        F = (pd.DataFrame([team_features(r["feats"][0]) for r in rows])
             - pd.DataFrame([team_features(r["feats"][1]) for r in rows]))
        L = np.log(p / (1 - p))
        # skill-gap compression: the seed log-odds times how unfamiliar the 10 players are with their teams
        U = np.array([(team_features(r["feats"][0])["unfam"] + team_features(r["feats"][1])["unfam"]) / 2 for r in rows])
        F["LxU"] = L * U
        return np.c_[L, F[cols].to_numpy()]

    ytr = np.array([r["y"] for r in train], float)
    p_seed = np.array([r["p"] for r in test])
    y_te = np.array([r["y"] for r in test], float)
    def seed_fit(p, y, draft_keys=None):
        L = np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
        a = fit(L[:, None], y, np.r_[1e-3])[0]
        out = dict(games=len(y), sd_logodds=round(float(L.std()), 3), slope=round(float(a), 3),
                   bits=round(float(log_loss(p, y).mean()), 4), favorite_won=round(float(((p > .5) == y).mean()), 3))
        if draft_keys is not None:  # bootstrap over whole drafts' days would be too few; resample games
            rng = np.random.default_rng(0)
            b = [fit(L[i, None], y[i], np.r_[1e-3])[0] for i in (rng.integers(0, len(y), len(y)) for _ in range(500))]
            out["slope_ci"] = [round(float(np.percentile(b, 2.5)), 3), round(float(np.percentile(b, 97.5)), 3)]
        return out

    p_train = np.array([r["p"] for r in train])
    seed_quality = {"non-draft": seed_fit(p_train, ytr),
                    "non-draft tournaments, seeds frozen at the event's start": seed_fit(np.array(control_p), np.array(control_y, float), True), "draft": seed_fit(p_seed, y_te, True),
                    "draft, ratings updated game by game": seed_fit(np.array([r["p_live"] for r in test]), y_te, True)}
    p_model, weights = {}, {}
    for name, cols in MODELS.items():
        w = fit(design(train, cols), ytr, np.r_[1e-3, np.ones(len(cols))])
        weights[name] = dict(zip(["a"] + cols, np.round(w, 3).tolist()))
        p_model[name] = 1 / (1 + np.exp(-(design(test, cols) @ w)))

    # ---- teams: residual and scores; players: their own games
    team_rows, player_rows = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
    for i, r in enumerate(test):
        for s in (0, 1):
            tkey = (r["draft"], r["names"][s] if isinstance(r["names"][s], str) else f"lineup:{sorted(r['lineups'][s])}")
            sign = 1 if s == 0 else -1
            won = r["y"] if s == 0 else 1 - r["y"]
            ps = p_seed[i] if s == 0 else 1 - p_seed[i]
            T = team_rows[tkey]
            T["res"].append(won - ps)
            T["logit"].append(sign * np.log(p_seed[i] / (1 - p_seed[i])))
            for name in MODELS:
                T[name].append(-sign * (p_model[name][i] - p_seed[i]))  # predicted shortfall vs seed
            for x in r["feats"][s]:
                P = player_rows[(r["draft"], x["u"])]
                P["team"].append(tkey); P["res"].append(won - ps)
                P["insul"].append(x["insul"] - INSUL_MEAN); P["unfam"].append(1 - x["known"] / 4)
                P["days"].append(x["days"])
                for name in MODELS:
                    P[name].append(T[name][-1])
                P["logit"].append(T["logit"][-1])
    teams = pd.DataFrame([dict(draft=k[0], team=k[1], games=len(v["res"]), res=np.mean(v["res"]),
                               **{n: np.mean(v[n]) for n in ["logit", *MODELS]}) for k, v in team_rows.items()])
    players = pd.DataFrame([dict(draft=k[0], u=k[1], team=Counter(v["team"]).most_common(1)[0][0], games=len(v["res"]),
                                 res=np.mean(v["res"]), insul=v["insul"][0], unfam=np.mean(v["unfam"]),
                                 newness=-np.log1p(v["days"][0]), **{n: np.mean(v[n]) for n in ["logit", *MODELS]})
                            for k, v in player_rows.items()])
    players["ixu"] = players.insul * players.unfam
    teams["under"], players["under"] = teams.res < 0, players.res < 0
    teams["cluster"] = teams.draft + "|" + teams.team.astype(str)
    players["cluster"] = players.draft + "|" + players.team.astype(str)

    # ---- ceiling: simulate outcomes from the familiarity model, as if it were the truth
    rng = np.random.default_rng(1)
    sims = {n: [] for n in MODELS}
    tkeys = [(r["draft"], r["names"][s] if isinstance(r["names"][s], str) else f"lineup:{sorted(r['lineups'][s])}")
             for r in test for s in (0, 1)]
    idx = {k: j for j, k in enumerate(zip(teams.draft, teams.team))}
    tj = np.array([idx[k] for k in tkeys])
    for _ in range(200):
        ys = (rng.random(len(test)) < p_model["familiarity"]).astype(float)
        res = np.c_[ys - p_seed, (1 - ys) - (1 - p_seed)].ravel()
        tres = np.bincount(tj, res, len(teams)) / np.bincount(tj, minlength=len(teams))
        for n in MODELS:
            sims[n].append(auroc(teams[n], tres < 0))
    ceiling = {n: [round(float(np.mean(v)), 3), round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]
               for n, v in sims.items()}

    def table(df, scores):
        return {s: [round(float(x), 3) for x in boot_auroc(df[s], df.under, df.cluster)] for s in scores}

    per_draft = {}
    for k, d in teams.groupby("draft"):
        per_draft[k] = dict(name=draft_names[k], teams=len(d), games=int(d.games.sum() // 2),
                            **{s: round(float(auroc(d[s], d.under)), 3) for s in ["logit", *MODELS]})
    ct = pd.DataFrame([dict(cluster=f"{k[0]}|{k[1]}", res=np.mean(v[0]), logit=np.mean(v[1]), games=len(v[0]))
                       for k, v in control_team.items()])
    ct = ct[ct.games >= 5]
    control_auroc = dict(n=len(ct), auroc=[round(float(x), 3) for x in boot_auroc(ct.logit, ct.res < 0, ct.cluster, n=500)])
    out = dict(control_auroc=control_auroc, seed_quality=seed_quality, weights=weights, n_train=len(train), n_test_games=len(test),
               teams=dict(n=len(teams), under=int(teams.under.sum()), auroc=table(teams, ["logit", *MODELS])),
               players=dict(n=len(players), under=int(players.under.sum()),
                            auroc=table(players, ["logit", *MODELS, "insul", "unfam", "ixu", "newness"])),
               ceiling_teams=ceiling, per_draft=per_draft,
               log_loss=dict(seed=round(float(log_loss(p_seed, y_te).mean()), 4),
                             **{n: [round(float(x), 4) for x in block_bootstrap_diff(
                                 log_loss(p_model[n], y_te), log_loss(p_seed, y_te), np.array([r["block"] for r in test]))]
                                for n in MODELS}))
    json.dump(out, open("results/draft_underperformance.json", "w"), indent=1)
    write_md(out)
    print(Path("results/draft_underperformance.md").read_text())


def write_md(o):
    lab = {"logit": "Favorite (seed log-odds)", "calibration": "Model: calibration only",
           "newcomers": "Model: + newcomers", "familiarity": "Model: + familiarity/insularity",
           "compression": "Model: unfamiliarity shrinks skill gaps", "compression + newcomers": "Model: shrinkage + newcomers",
           "insul": "Own insularity", "unfam": "Own unfamiliarity", "ixu": "Own insularity × unfamiliarity",
           "newness": "Own newness (−log days)"}
    f = lambda v: f"{v[0]:.3f} [{v[1]:.3f}, {v[2]:.3f}]"
    L = ["# Draft tournaments as a holdout: who underperforms their seed? (`scripts/draft_underperformance.py`)", "",
         f"{o['n_test_games']} draft games held out; the model is fit on {o['n_train']} other games. Seeds are "
         "production ratings frozen at each draft's first game. AUROC: 0.5 is random; 95% CI from a bootstrap over teams.", "",
         f"## Teams ({o['teams']['n']}, {o['teams']['under']} underperformed)", "",
         "| Score | AUROC | If the model were exactly right |", "|---|---|---|"]
    for s, v in o["teams"]["auroc"].items():
        c = o["ceiling_teams"].get(s)
        L.append(f"| {lab[s]} | {f(v)} | {f(c) if c else ''} |")
    c = o["control_auroc"]
    L += ["", f"For comparison, in non-draft tournaments (seeds frozen the same way, {c['n']} teams with 5+ games) "
          f"the favorite score's AUROC is {f(c['auroc'])}."]
    L += ["", f"## Players ({o['players']['n']}, {o['players']['under']} underperformed; label = their games' residual)", "",
          "| Score | AUROC |", "|---|---|"]
    L += [f"| {lab[s]} | {f(v)} |" for s, v in o["players"]["auroc"].items()]
    cols = ["logit", *MODELS]
    L += ["", "## By draft (team AUROC)", "", "| Draft | Teams | Games | " + " | ".join(lab[c] for c in cols) + " |",
          "|---|---|---|" + "---|" * len(cols)]
    for k, v in o["per_draft"].items():
        L.append(f"| {v['name']} | {v['teams']} | {v['games']} | " + " | ".join(f"{v[c]:.2f}" for c in cols) + " |")
    L += ["", "## How much do seeds predict single games?", "",
          "| Games | n | Spread of seed log-odds (sd) | Fitted slope on seed log-odds | Log loss (bits) | Favorite won |",
          "|---|---|---|---|---|---|"]
    for k, v in o["seed_quality"].items():
        ci = f" [{v['slope_ci'][0]:.2f}, {v['slope_ci'][1]:.2f}]" if "slope_ci" in v else ""
        L.append(f"| {k} | {v['games']} | {v['sd_logodds']:.2f} | {v['slope']:.2f}{ci} | {v['bits']:.4f} | {v['favorite_won']:.1%} |")
    L += ["", f"Model weights (fit on non-draft games): {o['weights']}", "",
          "## Log loss on the held-out draft games", "",
          f"Seeds: {o['log_loss']['seed']:.4f} bits (a coin flip scores 1). Change from the seeds (95% CI over cabinet-days):", "",
          "| Model | Δ bits |", "|---|---|"]
    L += [f"| {lab[n]} | {v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}] |" for n, v in o["log_loss"].items() if n != "seed"]
    Path("results/draft_underperformance.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
