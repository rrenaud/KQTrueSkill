"""The queen labeller (label.html): a player picks who queened their tournament teams, and their opponents,
where nobody logged in at queen and no rule could tell. Answers go to a Google Sheet through a small Apps
Script web app (apps_script/queen_labels.gs, its URL in site_src/label_config.json), and
scripts/pull_queen_labels.py turns them into data/known_queens.csv lines.

  label.html             the page; ?p=<player id> shows that player's tournaments
  label.js               the page's script (site_src/label.js)
  label/index.json       players, and for each the tournaments and teams they were on
  label/t/<id>.json      one tournament's teams whose queen is unknown: roster, hints, opponents

A player's tournaments are ranked by the games that would count toward the ratings if every queen there
were named (data_check.json `queen_only`): most tournament games are missing because *both* queens are
unknown, so a tournament gains most when someone who was there names several. Within a tournament the
player's own team comes first, then the teams it played, then the rest. Standard library only, like
build_site.py.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

CONFIG = Path("site_src/label_config.json")
KNOWN_QUEENS = Path("data/known_queens.csv")

CSS = """
.lb-intro { display: grid; gap: 8px; }
.lb-sum { display: flex; gap: 10px 28px; flex-wrap: wrap; }
.lb-sum b { display: block; font-size: 26px; font-weight: 500; }
.lb-tour { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; }
.lb-tour > summary { padding: 10px 14px; cursor: pointer; display: flex; gap: 6px 14px; flex-wrap: wrap; align-items: baseline; }
.lb-tour > summary .gain { margin-left: auto; font-weight: 600; }
.lb-tour .body { padding: 0 14px 12px; display: grid; gap: 10px; }
.lb-team { border-top: 1px solid var(--line); padding-top: 10px; display: grid; gap: 6px; }
.lb-team.mine { border-left: 3px solid var(--accent); padding-left: 10px; }
.lb-team.done { opacity: .6; }
.lb-team h3 { font-size: 15px; margin: 0; display: flex; gap: 4px 10px; flex-wrap: wrap; align-items: baseline; }
.lb-opts { display: flex; flex-wrap: wrap; gap: 6px; }
.lb-opts label { display: inline-flex; gap: 6px; align-items: baseline; padding: 3px 10px; border: 1px solid var(--line);
  border-radius: 999px; cursor: pointer; font-size: 14px; background: var(--bg); }
.lb-opts label:has(input:checked) { border-color: var(--accent); background: var(--hl); font-weight: 600; }
.lb-opts input[type=radio] { margin: 0; accent-color: var(--accent); }
.lb-opts .hint { font-size: 12px; color: var(--muted); font-weight: 400; }
.lb-opts input[type=text] { font: inherit; font-size: 13px; padding: 1px 6px; border: 1px solid var(--line); border-radius: 4px;
  background: var(--panel); color: var(--fg); width: 10em; }
.lb-pending { font-size: 13px; }
.lb-bar { position: sticky; bottom: 0; z-index: 5; background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
  padding: 10px 14px; display: flex; gap: 8px 14px; flex-wrap: wrap; align-items: center; box-shadow: 0 -4px 14px rgba(0,0,0,.08); }
.lb-bar input { font: inherit; padding: 4px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--fg); }
.lb-bar button, .lb-btn { font: inherit; padding: 4px 14px; border: 1px solid var(--accent); border-radius: 6px; background: var(--accent);
  color: var(--bg); cursor: pointer; font-weight: 600; }
.lb-bar button:disabled { opacity: .45; cursor: default; }
.lb-btn.ghost { background: none; color: var(--fg); border-color: var(--line); font-weight: 400; font-size: 13px; padding: 1px 10px; }
.lb-bar textarea { width: 100%; font: 12px/1.4 ui-monospace, monospace; min-height: 6em; background: var(--bg); color: var(--fg);
  border: 1px solid var(--line); border-radius: 6px; }
.lb-hp { position: absolute; left: -9999px; }
"""


def _norm(s: str) -> str:
    """kqtrueskill.tournament.norm_name, standard library only: case-, accent- and emoji-insensitive."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN" or c == " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def _queen_problem(t: dict) -> dict | None:
    return next((p for p in t["problems"] if p["problem"] == "queen unknown"), None)


def build_labeller(out: Path, ctx: dict) -> int:
    """Write label.html, label.js and label/*.json. Returns the number of players with something to label."""
    e, page, updated = ctx["e"], ctx["page"], ctx["updated"]
    checks, names, scene, ratings, team_sheets = (ctx["checks"], ctx["names"], ctx["scene"], ctx["ratings"],
                                                  ctx["team_sheets"])
    config = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    # teams already on the hand-checked list (a line can land before the refresh that uses it)
    listed = set()
    if KNOWN_QUEENS.exists():
        for r in csv.DictReader(open(KNOWN_QUEENS, newline="", encoding="utf-8")):
            if (r.get("tournament_id") or "").isdigit():
                listed.add((int(r["tournament_id"]), _norm(r["team"])))
    # queen share of each player's rated games, a hint next to each roster name
    role_games = defaultdict(dict)
    for p in ratings:
        role_games[p["id"]][p["role"]] = p["games"]

    (out / "label" / "t").mkdir(parents=True, exist_ok=True)
    tours = {}          # tid -> [name, date, games missing only for want of queens, {team id: [queen games, solo]}]
    of = defaultdict(list)  # player -> [[tid, team id], ...]: every tournament team they were on (roster or logins)
    pname = {}
    for tid, c in checks.items():
        qteams = [(t, q) for t in c["teams"] if (q := _queen_problem(t)) and (tid, _norm(t["name"])) not in listed]
        if not qteams:
            continue
        # without the newer data_check fields: a game missing for both teams' queens is in both teams' counts
        gain = c.get("queen_only")
        if gain is None:
            solo = sum(min(t["only_this_team"], q["games"]) for t, q in qteams)
            gain = solo + (sum(q["games"] for _, q in qteams) - solo) // 2
        tours[tid] = [c["name"], c["date"], gain,
                      {t["team_id"]: [q["games"], t.get("queen_solo", min(t["only_this_team"], q["games"]))]
                       for t, q in qteams}]
        teams = []
        for t, q in qteams:
            qlog = t.get("queen_logins", {})
            roster = []
            for m in t["roster"]:
                rg = role_games.get(m["id"], {})
                tot = rg.get("queen", 0) + rg.get("drone", 0)
                roster.append([m["id"], m["name"], round(100 * rg.get("queen", 0) / tot) if tot >= 10 else None,
                               qlog.get(str(m["id"]), 0)])
            teams.append(dict(id=t["team_id"], name=t["name"], q=q["games"], solo=tours[tid][3][t["team_id"]][1],
                              games=t["games"], likely=q.get("likely_id"), why=q.get("likely_why") or "",
                              roster=roster, vs=t.get("vs", {})))  # all opponents: the player's team may be fine
        (out / "label" / "t" / f"{tid}.json").write_text(json.dumps(dict(
            id=tid, name=c["name"], date=c["date"], url=c["url"], gain=gain, sheets=team_sheets.get(tid, []),
            teams=teams), ensure_ascii=False, separators=(",", ":")))
    for tid, c in checks.items():
        for t in c["teams"]:
            ids = {m["id"] for m in t["roster"]} | {int(u) for u in t.get("logins", {})}
            for m in t["roster"]:
                pname.setdefault(m["id"], m["name"].split(" (HiveMind account:")[0])
            for pid in ids:
                if pid > 0:
                    of[pid].append([tid, t["team_id"]])
    # only players with a tournament to label, and only those tournaments
    of = {pid: [x for x in v if x[0] in tours] for pid, v in of.items()}
    of = {pid: v for pid, v in of.items() if v}
    players = sorted(([pid, names.get(pid) or pname.get(pid, f"#{pid}"), scene.get(pid, "")] for pid in of),
                     key=lambda x: x[1].lower())
    (out / "label" / "index.json").write_text(json.dumps(dict(
        players=players, of=of, tours=tours, endpoint=config.get("endpoint", ""), updated=updated),
        ensure_ascii=False, separators=(",", ":")))
    (out / "label.js").write_text(Path("site_src/label.js").read_text())

    total = sum(v[2] for v in tours.values())
    endpoint = config.get("endpoint", "")
    send_note = ("Answers go to a shared sheet; the maintainer checks them and adds them to the ratings at the next refresh."
                 if endpoint else
                 "Answers turn into lines for the hand-checked queen list, ready to paste into a GitHub edit.")
    body = f"""<h1>Who queened?</h1>
<div class="lb-intro"><p>{total:,} tournament games are missing from the ratings only because nobody logged in at queen and
the roster doesn't say who queened. If you were there, you can fix that in a few clicks: pick a player to see
their tournaments, most games to gain first. Your own team comes first, then the teams you played.</p>
<p class="muted">A game counts only when <b>both</b> queens are known, so naming the queens of teams you played
counts too. Skip anything you're not sure of. {send_note}</p>
<label class="find">Show tournaments for: <input id="lb-who" list="lb-players" placeholder="type your name" autocomplete="off"></label>
<datalist id="lb-players"></datalist></div>
<div id="lb-app" aria-live="polite"><p class="muted">Loading…</p></div>
<script src="label.js" defer></script>"""
    (out / "label.html").write_text(page("Who queened?", body, 0, updated).replace('href="../', 'href="'))
    return len(players)
