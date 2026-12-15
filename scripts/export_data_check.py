"""Per-tournament data check: why games are missing from the ratings, in plain language, with fixes.

For every HiveMind tournament with tournament-tagged games, explains each team's missing games
for people who don't work on the code (organizers, captains, players): which rule tried to name
the team's queen and why it couldn't, who the queen most likely was, and what to change on
HiveMind so the next refresh picks it up. Games that couldn't be tied to the tournament at all
(a team name the cabinet recorded that isn't on the tournament's HiveMind teams, a wrong
tournament date) are listed with their fix too.

The explanations come from the same evidence and rules as kqtrueskill/tournament.py: the
outcome of each queen rule is traced from the real inference run (resolve_games(trace=True));
the "why not" text re-reads the evidence that rule looked at.

Writes results/data_check.json (read by scripts/build_site.py for tournaments/<id>-check.html and the
data debug on each player page)
and results/roster_recheck.json (tournaments whose HiveMind rosters the next fetch rechecks,
so a fix made on HiveMind is picked up).

    python scripts/export_data_check.py
    python scripts/export_data_check.py --show 222      # print one tournament's check as text
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import difflib
import json
import sys
from collections import ChainMap, Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kqtrueskill.tournament import (CROWN, MATCH_WINDOW_DAYS, DEFAULT_SHEETS_DIR, InferenceStats,  # noqa: E402
                                    _pair_queen, display_names, is_anonymous, norm_name, queen_share,
                                    resolve_games, team_day, tournament_context)

OUT = ROOT / "results/data_check.json"
RECHECK = ROOT / "results/roster_recheck.json"
NEARBY_DAYS = 10  # an unmatched game counts toward a tournament when a team name fits one this close

RULE_LABEL = {
    "login": "Someone logged in at the queen seat",
    "match seat": "Queen seat logins in this match's other games",
    "known queen": "Hand-checked queen list",
    "map vote": "Queen logins on this map",
    "team vote": "Queen logins at this event",
    "elimination": "Only roster player never seen at drone",
    "sheet crown": f"{CROWN} on the signup sheet or HiveMind roster",
    "queen history": "Roster player who usually queens",
}


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def nm(names: dict, u: int) -> str:
    return names.get(u) or f"unnamed HiveMind account #{u}"


def name_list(ids, names, limit: int = 8) -> str:
    out = [nm(names, u) for u in ids]
    return ", ".join(out[:limit]) + (f" and {len(out) - limit} more" if len(out) > limit else "")


def queen_rules(ctx, team: int, members: list[int], names: dict, has_sheet: bool) -> list[dict]:
    """Plain-language reason each queen rule found nobody for this team, from the evidence it reads."""
    votes = {u: c for u, c in ctx.votes[team].items() if c > 0}
    seen_drone = {u for u, c in ctx.drone_seen[team].items() if c > 0}
    qg, lg = ctx.queen_games, ctx.login_games
    out = []

    out.append(dict(rule="known queen", text="This team isn't on the hand-checked queen list."))

    if not votes:
        out.append(dict(rule="team vote", text="Nobody ever logged in at this team's queen seat at this event."))
    else:
        total = sum(votes.values())
        split = ", ".join(f"{nm(names, u)} ×{c}" for u, c in sorted(votes.items(), key=lambda kv: -kv[1]))
        out.append(dict(rule="team vote", text=(
            f"Queen-seat logins are split ({split}). A queen is only assumed for the other games when one "
            f"player has at least 80% of them; the top one has {pct(max(votes.values()) / total)}.")))

    unseen = [u for u in members if u not in seen_drone]
    if len(members) < 2:
        text = f"Needs a roster to rule players out; HiveMind lists {len(members)} player(s) for this team."
    elif len(unseen) == 0:
        text = "Every roster player has logged in at a drone seat, so nobody is left over."
    elif len(unseen) > 1:
        text = (f"Works when every roster player but one has logged in at a drone seat. "
                f"{len(unseen)} were never seen at drone: {name_list(unseen, names)}.")
    elif votes and unseen[0] not in votes:
        text = (f"{nm(names, unseen[0])} is the only player never seen at drone, but this team's queens "
                "do log in and they never did, so they're more likely a drone who doesn't log in.")
    else:
        text = (f"{nm(names, unseen[0])} is the only player never seen at drone, but in these games "
                "they were logged in elsewhere or another rule blocked it.")
    out.append(dict(rule="elimination", text=text))

    where = "the signup sheet or " if has_sheet else ""
    out.append(dict(rule="sheet crown", text=(
        f"No {CROWN} next to exactly one of this team's players on {where}the team's HiveMind roster."
        + ("" if has_sheet else " (No signup sheet is linked to this tournament.)"))))

    day = team_day(ctx, team)

    def frac(u):
        return queen_share(u, qg, lg, ctx.history, day)
    open_members = [u for u in members if u not in seen_drone]
    cands = [u for u in open_members if qg[u] >= 3 and frac(u) >= 0.5]
    rule = ("Looks for the one roster player who usually queens elsewhere (3+ queen games, and queening at least half "
            "the time in their play around this date) when every other player has 10+ logged-in games and rarely "
            "queens around then. ")
    if not cands:
        text = rule + "Nobody on this roster (other than players seen at drone here) has that history."
    elif len(cands) > 1:
        text = rule + f"Several do: {name_list(cands, names)}."
    else:
        blockers = [u for u in open_members if u != cands[0] and not (lg[u] >= 10 and frac(u) < 0.25)]
        why = [f"{nm(names, u)} ({lg[u]} logged-in games" + (f", queens {pct(frac(u))}" if lg[u] else "") + ")"
               for u in blockers]
        text = rule + (f"{nm(names, cands[0])} fits, but these teammates can't be ruled out: "
                       f"{', '.join(why[:6])}." if why else f"{nm(names, cands[0])} fits.")
    out.append(dict(rule="queen history", text=text))
    return out


def _year(day: float) -> int:
    return datetime.fromtimestamp(day * 86400, timezone.utc).year


def player_notes(ctx, team: int, members: list[int], names: dict) -> list[dict]:
    """One line per roster player for whoever labels the queen: how much they queen around this date, how that
    changed by year, and who took queen when they shared a side with a teammate. Read from the dated role
    history (kqtrueskill/role_history.py), which leaves out this event's own days."""
    day, h = team_day(ctx, team), ctx.history
    out = []
    for u in members:
        if is_anonymous(u) or h is None or day is None:
            continue
        years = [(y, n, q) for y, (n, q) in h.by_year(u, _year).items() if n >= 5]
        share = h.share(u, day)
        if share is None and not years:
            out.append(dict(id=u, name=nm(names, u), text="no signed-in games away from this event"))
            continue
        parts = []
        if share is not None:
            parts.append(f"queens {pct(share)} of the time around this date")
        if years:
            parts.append("by year " + ", ".join(f"{y}: {pct(q)} of {n}" for y, n, q in years[-5:]))
        for o, a, b in sorted(h.partners(u, members, day), key=lambda x: -(x[1] + x[2])):
            if a > b:
                parts.append(f"queened with {nm(names, o)} on drone in {a} of their {a + b} shared games")
            elif b > a:
                parts.append(f"droned while {nm(names, o)} queened in {b} of their {a + b} shared games")
        out.append(dict(id=u, name=nm(names, u), text="; ".join(parts)))
    return out


def likely_queen(ctx, team: int, members: list[int], names: dict) -> tuple[int | None, str]:
    """A best guess for volunteers to confirm, with the reason. Not used by the ratings."""
    votes = Counter({u: c for u, c in ctx.votes[team].items() if c > 0})
    if votes:
        u, c = votes.most_common(1)[0]
        return u, f"most queen-seat logins for this team here ({c} of {sum(votes.values())})"
    seen = {u for u, c in ctx.drone_seen[team].items() if c > 0}
    unseen = [u for u in members if u not in seen]
    if len(unseen) == 1 and len(members) > 1:
        return unseen[0], "the only roster player never seen at a drone seat"
    qg, lg = ctx.queen_games, ctx.login_games
    day = team_day(ctx, team)
    share = {u: queen_share(u, qg, lg, ctx.history, day) for u in unseen}
    hist = sorted((u for u in unseen if qg[u] >= 3 and share[u] >= 0.5), key=lambda u: -share[u])
    if len(hist) > 1:  # two who queen: who took queen when they played together (right about 3 times in 4)
        p = _pair_queen(members, qg, lg, ruled_out=seen, history=ctx.history, day=day)
        if p is not None:
            mates = ", ".join(f"{nm(names, o)} ({a} of {a + b})" for o, a, b in ctx.history.partners(p, hist, day))
            return p, f"took queen over the other queens on this roster when they played together: {mates} shared games"
    if hist:
        u = hist[0]
        return u, f"queens {pct(share[u])} of the time around this date, in {lg[u]} logged-in games in all"
    return None, ""


def drone_problem(why: str, members: list[int], names: dict, outsiders: list[int], picks: Counter) -> dict:
    """Plain text and fix for a side that failed after (or instead of) the queen rules.
    `outsiders`: players who logged in for the team but aren't on its roster; `picks`: (rule, queen) the
    queen rules proposed in games where that queen was logged in at a drone seat."""
    add = (f" Logged in for this team but not on its HiveMind roster: {name_list(outsiders, names)}."
           if outsiders else "")
    if why == "roster too small":
        return dict(problem=why, text=(
            f"HiveMind lists only {len(members)} player(s) on this team ({name_list(members, names)}), so at least two "
            "seats in these games can't be filled." + add),
            fix="List the whole team on the tournament's team sheet (or have them log in at the cabinet next time).")
    if why == "roster has extra subs":
        return dict(problem=why, text=(
            f"More roster players are left than open drone seats in these games ({len(members)} on the roster), and "
            "logins don't clearly show which of them played. Subs are only picked when logins clearly separate "
            "regulars from subs." + add),
            fix=("Take players who didn't play off the team on the tournament's team sheet, and add anyone missing. "
                 "Logging in at the cabinet fixes it for future games."))
    if why == "queen also logged in as drone":
        who = "; ".join(f"{nm(names, q)} (from “{RULE_LABEL[rule]}”, {n} games)" for (rule, q), n in picks.most_common(3))
        return dict(problem=why, text=(
            f"The player our rules picked as queen ({who or 'see above'}) was logged in at a drone seat in these games, "
            "so someone else queened them and we don't know who."),
            fix=f"Put {CROWN} next to whoever queened those games on the tournament's team sheet, if one person did.")
    return dict(problem=why, text=why, fix="")


def match_problem(reason: str, bn: str, gn: str, tour_names: list[str], day: str, tour_date: str) -> dict:
    """Plain text and fix for a game that couldn't be tied to this tournament."""
    def close(n):
        c = difflib.get_close_matches(norm_name(n), [norm_name(x) for x in tour_names], n=1, cutoff=0.5)
        if not c:
            return ""
        real = next(x for x in tour_names if norm_name(x) == c[0])
        return f" (closest team here: “{real}”)"
    norm_here = {norm_name(x) for x in tour_names}
    missing = [n for n in (bn, gn) if norm_name(n) not in norm_here]
    if reason.startswith("ambiguous: two teams"):
        return dict(text="Two teams at this tournament share one of these names, so the games can't be assigned.",
                    fix="The maintainer can tie these games to the right team by hand.")
    if reason.startswith("ambiguous"):
        return dict(text="Both team names fit more than one tournament in the same few days.",
                    fix="The maintainer can tie these games to the right tournament by hand.")
    if "window" in reason:
        return dict(text=(f"HiveMind dates this tournament {tour_date}, but these games were played {day}; games "
                          f"must fall within {-MATCH_WINDOW_DAYS[0]} days before to {MATCH_WINDOW_DAYS[1]} days after."),
                    fix="The maintainer can tie these games to the tournament by hand.")
    if missing:
        which = "; ".join(f"“{n}”{close(n)}" for n in missing)
        return dict(text=f"The cabinet recorded a team name that isn't one of this tournament's HiveMind teams: {which}.",
                    fix="The maintainer can tie these games to the team by hand.")
    return dict(text=reason, fix="")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", type=int, help="print this tournament's check as text instead of writing files")
    args = ap.parse_args()

    ctx = tournament_context()
    all_names = display_names()[0]
    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id")
    team_rows = json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/team.json"))
    # the name each player has on the team's HiveMind roster, which is what a volunteer will look for there
    # (an unlinked entry tied to an account by name, alias or logins is listed under that account, with its roster name)
    roster_name = {}
    for p in sorted(json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/player.json")), key=lambda p: not p["user"]):
        if p["team"] is not None and p["name"]:
            uid = int(p["user"]) if p["user"] else ctx.rosters.entry_user.get(int(p["id"]), -int(p["id"]))
            roster_name.setdefault((int(p["team"]), uid), p["name"].strip())
    team_name = {int(t["id"]): t["name"] for t in team_rows}
    tour_teams = defaultdict(list)
    for t in team_rows:
        tour_teams[int(t["tournament"])].append(t["name"])
    idx = pd.read_csv(DEFAULT_SHEETS_DIR / "sheets_index.csv")
    sheet_tours = {int(x) for x in idx.hivemind_tournament_id.dropna()}
    rosters = ctx.rosters

    by_tour = defaultdict(list)
    for r, tour, bt, gt in ctx.matched:
        by_tour[tour].append(int(r.id))
    if args.show is not None:
        by_tour = {args.show: by_tour.get(args.show, [])}

    # unmatched games near each tournament: a team name fits it within NEARBY_DAYS, or the
    # game's tournament match also has games matched there
    tour_of_match = defaultdict(set)
    for r, tour, _, _ in ctx.matched:
        tour_of_match[int(r.tournament_match_id)].add(tour)
    tagged = ctx.tagged.set_index("id")
    unmatched = defaultdict(list)
    for gid, (reason, _) in ctx.match_failures.items():
        r = tagged.loc[gid]
        day = r.start_time.tz_convert(None).normalize()
        near = set(tour_of_match.get(int(r.tournament_match_id), ()))
        for n in (r.blue_team, r.gold_team):
            for tour, _ in rosters.by_name.get(norm_name(n), []):
                d = rosters.tour_date.get(tour)
                if d is not None and abs((day - d).days) <= NEARBY_DAYS:
                    near.add(tour)
        for tour in near:
            if tour in by_tour or args.show is None:
                unmatched[tour].append((gid, reason, r))

    out, recheck = {}, Counter()
    for tour in sorted(set(by_tour) | set(unmatched)):
        if tour not in tours.index:
            continue
        gids = set(by_tour.get(tour, []))
        resolved = resolve_games(ctx, InferenceStats(), only=gids, trace=True) if gids else []
        per_team = defaultdict(lambda: dict(games=0, rated=0, own=Counter(), opp=0, solo=0, sources=Counter(),
                                            picks=Counter()))
        rated = 0
        for r, sides in resolved:
            ok = all(side is not None for _, side, _, _, _ in sides)
            rated += ok
            for i, (team, side, why, qsrc, trace) in enumerate(sides):
                t = per_team[team]
                t["games"] += 1
                t["rated"] += ok
                if side is None:
                    t["own"][why] += 1
                    t["solo"] += all(o is not None for j, (_, o, _, _, _) in enumerate(sides) if j != i)
                    t["picks"].update((step, q) for step, q, outcome in trace if outcome.startswith("logged in at a drone"))
                else:
                    t["sources"][qsrc] += 1
                    if not ok:
                        t["opp"] += 1
        has_sheet = tour in sheet_tours
        teams_out = []
        for team, t in per_team.items():
            members = list(dict.fromkeys(rosters.roster.get(team, [])))
            names = ChainMap({}, all_names)  # this team's roster names over account names
            for u in members:
                rn = roster_name.get((team, u))
                if rn and all_names.get(u) and norm_name(rn) != norm_name(all_names[u]):
                    names[u] = f"{rn} (HiveMind account: {all_names[u]})"
                elif rn:
                    names[u] = rn
            problems = []
            if t["own"].get("queen unknown"):
                q, qwhy = likely_queen(ctx, team, members, names)
                fix = (f"If {nm(names, q)} queened, put {CROWN} next to their name on the tournament's team sheet."
                       if q is not None else f"Put {CROWN} next to the queen's name on the tournament's team sheet.")
                problems.append(dict(problem="queen unknown", games=t["own"]["queen unknown"],
                                     text="None of the rules below could tell who queened the games nobody logged in at queen.",
                                     rules=[{**r, "label": RULE_LABEL[r["rule"]]} for r in queen_rules(ctx, team, members, names, has_sheet)],
                                     likely=nm(names, q) if q is not None else None, likely_id=q, likely_why=qwhy, fix=fix,
                                     notes=player_notes(ctx, team, members, names)))
            for why, n in t["own"].items():
                if why != "queen unknown":
                    outsiders = [u for u in ctx.appear[team] if ctx.appear[team][u] > 0 and u not in members]
                    problems.append({**drone_problem(why, members, names, outsiders, t["picks"]), "games": n})
            if problems:
                recheck[tour] += sum(t["own"].values())
            teams_out.append(dict(
                team_id=team, name=team_name.get(team, str(team)), games=t["games"], rated=t["rated"],
                blocked_by_opponent=t["opp"],
                # games only this team's lineup kept out (the opponent's was known): fixing this team alone adds them
                only_this_team=t["solo"],
                # by_name: an unlinked roster entry tied to this account by its name alone (kqtrueskill.tournament)
                roster=[dict(id=u, name=nm(names, u), **({"by_name": True} if (team, u) in ctx.rosters.name_linked else {}))
                        for u in members if not is_anonymous(u)],
                roster_from_logins=team in ctx.login_roster_teams,
                queen_sources={RULE_LABEL.get(k, k): v for k, v in t["sources"].most_common()},
                # per player: games logged in for this team at this tournament (any seat, then at queen),
                # for each player page's data debug (scripts/build_site.py), roster or not
                logins={str(u): n for u, n in ctx.appear[team].most_common() if n > 0 and not is_anonymous(u)},
                queen_logins={str(u): n for u, n in ctx.votes[team].most_common() if n > 0 and not is_anonymous(u)},
                problems=problems))
        teams_out.sort(key=lambda x: (-(x["games"] - x["rated"]), x["name"].lower()))

        groups = defaultdict(list)
        for gid, reason, r in unmatched.get(tour, []):
            groups[(str(r.blue_team), str(r.gold_team), reason)].append((gid, r))
        um = []
        tdate = str(tours.date.get(tour, ""))
        for (bn, gn, reason), gs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            day = gs[0][1].start_time.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d")
            um.append(dict(blue=bn, gold=gn, games=len(gs), first_game=min(g for g, _ in gs), day=day,
                           **match_problem(reason, bn, gn, tour_teams.get(tour, []), day, tdate)))
            recheck[tour] += len(gs)
        out[int(tour)] = dict(
            name=str(tours.name.get(tour, "")), date=tdate, url=str(tours.url.get(tour, "")),
            teams_registered=len(tour_teams.get(tour, [])), has_sheet=has_sheet,
            games=len(gids), rated=rated, unmatched_games=sum(x["games"] for x in um),
            teams=teams_out, unmatched=um)

    if args.show is not None:
        show(out.get(args.show))
        return
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    RECHECK.write_text(json.dumps([t for t, _ in recheck.most_common()]))
    miss = sum(x["games"] - x["rated"] + x["unmatched_games"] for x in out.values())
    print(f"data check: {len(out)} tournaments, {miss:,} games missing from the ratings; "
          f"{len(recheck)} tournaments to recheck on HiveMind")


def show(t: dict | None) -> None:
    if not t:
        print("no tournament-tagged games for that tournament")
        return
    print(f"{t['name']} ({t['date']}) {t['url']}")
    print(f"{t['games']} games matched, {t['rated']} rated; {t['unmatched_games']} more couldn't be tied to it\n")
    for x in t["teams"]:
        if not x["problems"] and not x["blocked_by_opponent"]:
            continue
        print(f"== {x['name']}: {x['rated']} of {x['games']} games rated"
              + (f" ({x['blocked_by_opponent']} lost to the opponent's problems)" if x["blocked_by_opponent"] else ""))
        print(f"   roster: {', '.join(m['name'] for m in x['roster']) or '(none)'}" + (" [from logins]" if x["roster_from_logins"] else ""))
        for p in x["problems"]:
            print(f"   - {p['problem']} ({p['games']} games): {p['text']}")
            for rr in p.get("rules", []):
                print(f"       · {RULE_LABEL[rr['rule']]}: {rr['text']}")
            if p.get("likely"):
                print(f"     likely queen: {p['likely']} ({p['likely_why']})")
            for n in p.get("notes", []):
                print(f"       {n['name']}: {n['text']}")
            if p.get("fix"):
                print(f"     fix: {p['fix']}")
    for u in t["unmatched"]:
        print(f"== not tied to the tournament: {u['blue']} vs {u['gold']} ({u['games']} games, {u['day']})\n"
              f"   {u['text']}\n   fix: {u['fix']}")


if __name__ == "__main__":
    main()
