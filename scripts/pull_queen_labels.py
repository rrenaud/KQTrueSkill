"""Turn answers from the site's "Who queened?" page into data/known_queens.csv lines.

Reads every answer from the Google Sheet behind the page (the Apps Script web app in
site_src/label_config.json, apps_script/queen_labels.gs), or from a CSV download of that sheet, and
sorts each team into:

  ready      everyone who answered names the same roster player (at least --min-votes browsers)
  conflict   answers disagree: settle by hand
  manual     "someone else" or "queens switched": needs a known_queens.csv line by hand
             (with a date per day for a switch) or a roster fix
  listed     the team is already on known_queens.csv (answers that disagree with it are shown)

A browser's latest answer for a team replaces its earlier ones. Prints the report; --apply appends the
ready lines to data/known_queens.csv in the file's own line-ending style (it mixes CRLF and LF), with
source "label.html <names> <date>". Then a refresh (prep onward) puts the games in the ratings.

    python scripts/pull_queen_labels.py                 # report from the sheet
    python scripts/pull_queen_labels.py --apply
    python scripts/pull_queen_labels.py --csv labels.csv --min-votes 2 --apply
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from site_labels import _norm  # noqa: E402  (kqtrueskill.tournament.norm_name, standard library only)

KNOWN = ROOT / "data/known_queens.csv"
CONFIG = ROOT / "site_src/label_config.json"
CHECK = ROOT / "results/data_check.json"


def load_answers(args) -> list[dict]:
    if args.csv:
        return list(csv.DictReader(open(args.csv, newline="", encoding="utf-8")))
    url = args.url or json.loads(CONFIG.read_text()).get("endpoint")
    if not url:
        sys.exit("no endpoint: set site_src/label_config.json, or pass --url or --csv")
    req = urllib.request.Request(url, headers={"User-Agent": "KQTrueSkill pull_queen_labels"})
    with urllib.request.urlopen(req, timeout=60) as r:  # Apps Script redirects to googleusercontent: followed
        return json.load(r)["labels"]


def as_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="the web app URL (default: site_src/label_config.json)")
    ap.add_argument("--csv", help="a CSV download of the sheet instead of the web app")
    ap.add_argument("--min-votes", type=int, default=1, help="browsers that must agree before a line is ready")
    ap.add_argument("--apply", action="store_true", help="append the ready lines to data/known_queens.csv")
    ap.add_argument("--known", type=Path, default=KNOWN, help=argparse.SUPPRESS)  # for tests
    args = ap.parse_args()

    answers = load_answers(args)
    listed = {}
    for r in csv.DictReader(open(args.known, newline="", encoding="utf-8")):
        if (r.get("tournament_id") or "").isdigit():
            listed[(int(r["tournament_id"]), _norm(r["team"]))] = r
    rosters = {}  # (tid, team id) -> {member id}: to check a named queen is still on the roster
    if CHECK.exists():
        for tid, c in json.load(open(CHECK)).items():
            for t in c["teams"]:
                rosters[(int(tid), t["team_id"])] = {m["id"] for m in t["roster"]}

    latest = {}  # (tid, team id, browser) -> answer: a browser's last answer for a team stands
    for a in answers:
        tid, team = as_int(a.get("tournament_id")), as_int(a.get("team_id"))
        if tid is None or team is None:
            continue
        latest[(tid, team, a.get("voter") or a.get("client") or a.get("by_name"))] = a
    by_team = defaultdict(list)
    for (tid, team, _), a in latest.items():
        by_team[(tid, team)].append(a)

    ready, report = [], defaultdict(list)
    for (tid, team), ans in sorted(by_team.items()):
        a0 = ans[0]
        label = f"{a0['tournament']} ({tid}) / {a0['team']}"
        votes = defaultdict(list)
        for a in ans:
            if a["kind"] == "queen":
                votes[("queen", as_int(a["queen_id"]), a["queen"])].append(a["by_name"])
            else:
                votes[(a["kind"], None, a.get("note") or "")].append(a["by_name"])
        say = "; ".join(f"{k[2] or k[0]} ({', '.join(v)})" for k, v in votes.items())
        known = listed.get((tid, _norm(a0["team"])))
        if known:
            agree = all(k[0] == "queen" and k[1] == as_int(known["queen_user_id"]) for k in votes)
            report["listed"].append(f"{label}: list says {known['queen']}; answers: {say}" + ("" if agree else "  <-- DISAGREE"))
        elif len(votes) > 1:
            report["conflict"].append(f"{label}: {say}")
        else:
            (kind, qid, qname), who = next(iter(votes.items()))
            if kind != "queen":
                report["manual"].append(f"{label}: {say}")
            elif len(who) < args.min_votes:  # one answer per browser
                report["waiting"].append(f"{label}: {say}")
            elif rosters and qid not in rosters.get((tid, team), {qid}):
                report["conflict"].append(f"{label}: {say}  <-- not on the team's roster any more")
            else:
                day = max(str(a.get("received", ""))[:10] for a in ans)
                ready.append([tid, a0["tournament"], a0["team"], "", qid, qname,
                              f"label.html {', '.join(dict.fromkeys(who))} {day}"])
                report["ready"].append(f"{label}: {say}")

    for k in ("ready", "conflict", "manual", "waiting", "listed"):
        if report[k]:
            print(f"\n{k} ({len(report[k])})")
            for line in report[k]:
                print("  " + line)
    print(f"\n{len(answers)} answers, {len(by_team)} teams, {len(ready)} lines ready")
    if args.apply and ready:
        raw = args.known.read_bytes()
        last = raw.rstrip(b"\r\n").rsplit(b"\n", 1)[-1]
        eol = "\r\n" if raw.endswith(b"\r\n") or (not raw.endswith(b"\n") and last.endswith(b"\r")) else "\n"
        buf = io.StringIO()
        csv.writer(buf, lineterminator=eol).writerows(ready)
        with open(args.known, "ab") as f:  # append only: the file's other lines keep their endings
            if not raw.endswith(b"\n"):
                f.write(eol.encode())
            f.write(buf.getvalue().encode("utf-8"))
        print(f"appended {len(ready)} lines to {args.known}")


if __name__ == "__main__":
    main()
