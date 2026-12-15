"""KQ50 (Chicago, 2026-11-07) with the ratings: team strength, predicted vs actual results.

Ratings are replayed over games before KQ50 only (CUTOFF), with the same rater and params as
results/ratings.json, so every KQ50 game is out of sample: a check of how well the ratings
predict a new major.

Teams and rosters come from HiveMind (tournament 1000, linked users where available, the same
identity rules as kqtrueskill/tournament.py); the team sheet adds the registration number.
Each team's queen is the roster member with the most rated queen games (data/known_queens.csv
overrides it). Team strength uses the Weng-Lin model behind results/ratings.json:
    mean = queen_weight * mu_queen + sum(mu_drones), var likewise; a player with no rating in
    the role is a new player (mu 0, sigma0).
P(game win) = sigmoid((mean_a - mean_b) / sqrt(var_a + var_b + 2 beta^2)); a set's games are
scored as independent games (pools play a fixed 3 games; DE sets are best-of).

    python scripts/kq50_report.py
writes results/kq50_teams.csv, results/kq50_matches.csv, results/kq50.md.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd
import re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.tournament import load_tournament_games  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, _load_rosters, hivemind_players, norm_name  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts"))
import infer_camp_draft as icd  # noqa: E402  (name resolution with data/player_aliases.csv)

TOUR = 1000
SHEET = DEFAULT_SHEETS_DIR / "sheets/2026-kq50/Teams.csv"
MATCHES = DEFAULT_SHEETS_DIR / "cache/hivemind/matches_by_tournament/1000.json"
PLACEMENTS = DEFAULT_SHEETS_DIR / "challonge/placements.csv"
CUTOFF = pd.Timestamp("2026-11-06", tz="America/Los_Angeles")  # KQ50 ran Nov 6-8


def main() -> None:
    R = json.loads((ROOT / "results/ratings.json").read_text())
    params = R["params"]
    wq, s0q, s0d, tau = params["queen_weight"], params["sigma0_queen"], params["sigma0"], params["tau"]
    # ratings as of the day before KQ50: replay the same rater over earlier games only, so the
    # check stays out of sample now that later HiveMind games are part of the stream
    hm = load_games()
    tourn, _ = load_tournament_games()
    seen = {g.id for g in hm}
    stream = sorted(hm + [g for g in tourn if g.id not in seen], key=lambda g: (g.start, g.id))
    rater = WengLin(**params)
    count: Counter = Counter()
    for g in stream:
        if g.start >= CUTOFF:
            break
        rater.update(g)
        for team in (g.blue, g.gold):
            for m in team.members():
                count[m] += 1
    cut_day = CUTOFF.timestamp() / 86400
    rating = {}
    for m in rater.mu:
        mu, var = rater._prior(m, cut_day)
        rating[m] = {"mu": mu, "sigma": math.sqrt(var), "games": count[m]}
    data_before = max((g.start for g in stream if g.start < CUTOFF), default=None)

    rosters = _load_rosters(DEFAULT_SHEETS_DIR)
    teams = {t["id"]: t["name"] for t in json.loads((DEFAULT_SHEETS_DIR / "hivemind/raw/team.json").read_text())
             if t["tournament"] == TOUR}
    pname = {}
    for p in hivemind_players():
        if p["tournament"] == TOUR:
            pname.setdefault(int(p["user"]) if p["user"] else -int(p["id"]), p["name"])
    names = {p["id"]: p["name"] for p in R["players"]}

    # sheet: numbered blocks of five players (name, scene); some blocks have no team name
    blocks, cur = {}, None
    for row in csv.reader(open(SHEET)):
        if len(row) > 3 and row[0].strip().isdigit():
            cur = int(row[0])
            blocks[cur] = {"name": norm_name(row[1]), "players": []}
        if cur is not None and len(row) > 3 and row[2].strip():
            blocks[cur]["players"].append((row[2].strip(), re.sub(r".*\[|\].*", "", row[3]).strip()))

    known = {}
    kq = ROOT / "data/known_queens.csv"
    if kq.exists():
        for r in csv.DictReader(open(kq)):
            if int(r["tournament_id"]) == TOUR:
                known[norm_name(r["team"])] = int(r["queen_user_id"])

    def get(uid, role):
        p = rating.get((uid, role))
        return (p["mu"], p["sigma"], p["games"]) if p else (0.0, s0q if role == "queen" else s0d, 0)

    team_rows, strength = [], {}
    _, by_name, _ = icd.load_ratings()
    # each HiveMind team -> its sheet block: same team name, else the most shared first names
    def firsts(names_):
        return {norm_name(n).split()[0] for n in names_ if norm_name(n)}
    reg, sheet_players, used = {}, {}, set()
    hm_first = {tid: firsts(p for u in rosters.roster.get(tid, []) for p in [pname.get(u) or names.get(u) or ""])
                for tid in teams}
    for tid, tname in sorted(teams.items(), key=lambda t: t[0]):
        k = norm_name(tname)
        hit = next((b for b, v in blocks.items() if v["name"] and v["name"].replace(" ", "") == k.replace(" ", "")), None)
        if hit is None:
            scores = [(len(hm_first[tid] & firsts(n for n, _ in v["players"])), b) for b, v in blocks.items() if b not in used]
            best = max(scores, default=(0, None))
            hit = best[1] if best[0] >= 2 else None
        if hit is not None:
            used.add(hit)
            reg[tid] = hit
            sheet_players[tid] = blocks[hit]["players"]
    sheet_source = {}
    for tid, tname in teams.items():
        members = list(rosters.roster.get(tid, []))
        hm_names = {norm_name(pname.get(u) or names.get(u) or "") for u in members}
        # add sheet-listed players HiveMind's roster lacks; an unlinked HiveMind entry with the
        # same name is replaced by the resolved account
        for nm_, scene in sheet_players.get(tid, []):
            uid, how = icd.resolve(nm_, scene, by_name, (), TOUR)
            if uid is None or uid in members:
                continue
            k = norm_name(nm_)
            members = [u for u in members if not (u < 0 and norm_name(pname.get(u, "")) == k)]
            if k in hm_names and how.startswith("first-name"):
                continue  # HiveMind already lists this name; keep its linked account
            members.append(uid)
            sheet_source[(tid, uid)] = f"sheet: {nm_} [{scene}] ({how})"
        if not members:
            continue
        qid = known.get(norm_name(tname))
        how = "known_queens.csv" if qid in members else ""
        if not how:
            qid = max(members, key=lambda u: (get(u, "queen")[2], -get(u, "drone")[2]))
            how = "most rated queen games" if get(qid, "queen")[2] else "guess (no queen history)"
        drones = [u for u in members if u != qid]
        # 5+ on the roster: the 4 drones with the most rated drone games played most
        drones = sorted(drones, key=lambda u: -get(u, "drone")[2])[:4]
        mq, sq, gq = get(qid, "queen")
        ds = [get(u, "drone") for u in drones]
        mean = wq * mq + sum(d[0] for d in ds) + 0.0 * (4 - len(ds))
        var = wq ** 2 * (sq ** 2 + tau ** 2) + sum(d[1] ** 2 + tau ** 2 for d in ds) + (4 - len(ds)) * (s0d ** 2 + tau ** 2)
        strength[tid] = (mean, var)
        nm = lambda u: names.get(u) or pname.get(u) or f"#{u}"
        team_rows.append(dict(
            team_id=tid, team=tname, reg=reg.get(tid, ""), queen=nm(qid), queen_id=qid, queen_source=how,
            queen_mu=round(mq, 3), queen_games=gq,
            drones="; ".join(f"{nm(u)} ({d[0]:+.2f}, {d[2]} g)" for u, d in zip(drones, ds)),
            drone_mu_sum=round(sum(d[0] for d in ds), 3), unrated=sum(1 for d in ([(mq, sq, gq)] + ds) if d[2] == 0),
            subs="; ".join(nm(u) for u in members if u != qid and u not in drones),
            added_from_sheet="; ".join(v for (t, u), v in sheet_source.items() if t == tid),
            strength=round(mean, 3), strength_sd=round(math.sqrt(var), 3)))

    # strength as a win probability vs an average team (all players mu 0, established)
    def p_game(a, b):
        (ma, va), (mb, vb) = strength[a], strength[b]
        return sigmoid((ma - mb) / math.sqrt(va + vb + 2 * 1.0))

    matches = json.loads(MATCHES.read_text())
    mrows, ll, n, right, decided = [], 0.0, 0, 0, 0
    rec = defaultdict(lambda: [0, 0, 0, 0])  # set W, L, game W, L
    for m in matches:
        a, b = m["blue_team"], m["gold_team"]
        if a not in strength or b not in strength or not m["is_complete"]:
            continue
        sa, sb = int(m["blue_score"]), int(m["gold_score"])
        p = p_game(a, b)
        ll += -(sa * math.log2(p) + sb * math.log2(1 - p))
        n += sa + sb
        if sa != sb:
            decided += 1
            right += (p > 0.5) == (sa > sb)
        rec[a][0] += sa > sb; rec[a][1] += sa < sb; rec[a][2] += sa; rec[a][3] += sb
        rec[b][0] += sb > sa; rec[b][1] += sb < sa; rec[b][2] += sb; rec[b][3] += sa
        mrows.append(dict(match_id=m["id"], stage=m["stage_name"], round=m.get("round_name") or "", blue=teams[a], gold=teams[b],
                          blue_score=sa, gold_score=sb, p_blue_game=round(p, 3),
                          favorite_won="" if sa == sb else int((p > 0.5) == (sa > sb))))

    place = {}
    if PLACEMENTS.exists():
        for r in csv.DictReader(open(PLACEMENTS)):
            if r["tournament_id"] == str(TOUR):
                place[norm_name(r["team"])] = int(r["place"])
    # final DE standing from HiveMind's loser_place on DE matches
    for m in matches:
        if m["stage_name"] == "DE" and m.get("loser_place"):
            loser = m["gold_team"] if int(m["blue_score"]) > int(m["gold_score"]) else m["blue_team"]
            place.setdefault(norm_name(teams.get(loser, "")), int(m["loser_place"]))

    for r in team_rows:
        w = rec[r["team_id"]]
        r.update(sets_won=w[0], sets_lost=w[1], games_won=w[2], games_lost=w[3],
                 game_win_pct=round(w[2] / (w[2] + w[3]), 3) if w[2] + w[3] else "",
                 place=place.get(norm_name(r["team"]), ""))
    team_rows.sort(key=lambda r: -r["strength"])
    for i, r in enumerate(team_rows, 1):
        r["predicted_rank"] = i
    # expected game win % vs the field, for a calibration read
    for r in team_rows:
        others = [t for t in strength if t != r["team_id"]]
        r["exp_vs_field"] = round(sum(p_game(r["team_id"], o) for o in others) / len(others), 3)

    pd.DataFrame(team_rows).to_csv(ROOT / "results/kq50_teams.csv", index=False)
    pd.DataFrame(mrows).to_csv(ROOT / "results/kq50_matches.csv", index=False)

    ranked = [r for r in team_rows if r["place"] != ""]
    rho = pd.Series([r["predicted_rank"] for r in team_rows]).corr(
        pd.Series([-(r["game_win_pct"] or 0) for r in team_rows]), method="spearman")
    md = ["# KQ50 with the ratings", "",
          f"{len(team_rows)} teams, {len(mrows)} sets, {n} games, predicted from ratings replayed to {CUTOFF:%Y-%m-%d} (last earlier game {data_before:%Y-%m-%d}).", "",
          f"- Game log loss {ll / n:.4f} bits (coin flip 1)",
          f"- Favorite won {right}/{decided} decided sets ({right / decided:.0%})",
          f"- Spearman(predicted rank, actual game win %) = {-rho:.2f}" if not math.isnan(rho) else "", "",
          "| pred | team | reg # | queen (rating, games) | strength | exp. game win % | actual game win % | sets | place | unrated |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in team_rows:
        md.append(f"| {r['predicted_rank']} | {r['team']} | {r['reg']} | {r['queen']} ({r['queen_mu']:+.2f}, {r['queen_games']}) | "
                  f"{r['strength']:+.2f} ± {r['strength_sd']:.2f} | {r['exp_vs_field']:.0%} | "
                  f"{'' if r['game_win_pct'] == '' else format(r['game_win_pct'], '.0%')} | {r['sets_won']}-{r['sets_lost']} | {r['place']} | {r['unrated']} |")
    (ROOT / "results/kq50.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
