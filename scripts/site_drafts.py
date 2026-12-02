"""Draft pages for the static site: one page per major draft tournament, showing the draft pool as it
stood going into the event, plus how each player's rating went afterwards.

  drafts.html              every draft listed in data/draft_tournaments.csv
  drafts/<key>.html        the pool by role: rating then, rank among everyone then, trend into the
                           draft, rating a year later and now; a few non-pool anchor players at
                           fixed overall ranks for scale; the teams as drafted vs how they finished

A draft's pool comes from one of four sources (column `source`):
  hivemind  a HiveMind tournament id: every rostered player of every team
  legacy    a 2016-2020 tournament code (results/legacy.json), with the inferred queens
  picks     a pick sheet with real pick order (results/bb_remix_picks_matched.csv)
Any draft can also have data/draft_picks/<key>.csv, a pasted draft sheet with one or more versions of
the pick order (scripts/import_draft_picks.py); its page then compares pick order with rating.
  signups   a signup sheet matched to HiveMind accounts (scripts/match_signups.py), for an
            upcoming draft: ratings are today's

Ratings "then" are each player's rating at the end of their last day played before the draft's first
day, with the uncertainty that builds while a player is away (as the Matchup page's "ratings at the
time"), from results/matchup_history.json. Standard library only, like build_site.py.
"""

from __future__ import annotations

import bisect
import csv
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

EPOCH = date(1970, 1, 1)
BOARD_GAMES, BOARD_DAYS = 25, 365  # the leaderboard's rule: 25+ games in the role, played in the past year
ANCHOR_RANKS = (1, 5, 10, 25, 50, 100)  # non-pool players shown at these overall ranks, for scale
MIN_QUEEN_GAMES = 5  # an upcoming draft's queen list: signups with this many queen games
# color tiers: where a seat win falls among established, active players in the role at that date
TIERS = ((1, "Top 1%"), (5, "Top 5%"), (10, "Top 10%"), (25, "Top 25%"), (50, "Top half"))
TIER_MIN_PLAYERS = 20

CSS = """
tr.anchor td { color: var(--muted); font-style: italic; background: transparent; }
tr.anchor td a { color: var(--muted); }
.strip { display: block; }
.strip rect { fill: var(--line); } .strip .ev { stroke: var(--panel); stroke-width: 1px; paint-order: stroke; } .strip rect.away { opacity: .35; } .strip .ev { fill: var(--fg); }
.strip rect.t0 { fill: var(--t0); } .strip rect.t1 { fill: var(--t1); } .strip rect.t2 { fill: var(--t2); }
.strip rect.t3 { fill: var(--t3); } .strip rect.t4 { fill: var(--t4); }
/* tier ramp: one blue hue, darker = higher tier (light); lighter = higher tier on dark. Validated ordinal ramps. */
:root { --t0: #0f4a96; --t1: #1b64be; --t2: #257de0; --t3: #519ced; --t4: #84b9f3; }
@media (prefers-color-scheme: dark) { :root { --t0: #9dc8f7; --t1: #6aabf1; --t2: #338ced; --t3: #2370cd; --t4: #1757ac; } }
.tier { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px;
  border: 1px solid var(--line); background: transparent; }
.tier.t0 { background: var(--t0); border-color: var(--t0); } .tier.t1 { background: var(--t1); border-color: var(--t1); }
.tier.t2 { background: var(--t2); border-color: var(--t2); } .tier.t3 { background: var(--t3); border-color: var(--t3); }
.tier.t4 { background: var(--t4); border-color: var(--t4); }
.tierkey { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 13px; color: var(--muted); align-items: center; }
.wrap { white-space: normal; display: inline-block; min-width: 16ch; }
.picks { width: 100%; min-width: 520px; height: auto; display: block; font-size: 11px; }
.picks text { fill: var(--muted); } .picks .grid { stroke: var(--line); stroke-width: 1; }
.picks .avg { fill: none; stroke: var(--muted); stroke-width: 2; stroke-linejoin: round; }
.picks circle { fill: var(--line); stroke: var(--panel); stroke-width: 1.5; }
.picks circle.t0 { fill: var(--t0); } .picks circle.t1 { fill: var(--t1); } .picks circle.t2 { fill: var(--t2); }
.picks circle.t3 { fill: var(--t3); } .picks circle.t4 { fill: var(--t4); }
"""


def _day(s: str) -> int:
    return (date.fromisoformat(s[:10]) - EPOCH).days


class History:
    """Every player's rating after each day played: key "pid:role" -> parallel lists (day, mu, sigma, games)."""

    def __init__(self, mh: dict, c_ref: float, tau_day: float, queen_weight: float):
        self.rows = {}
        for k, flat in mh.items():
            self.rows[k] = (flat[0::4], flat[1::4], flat[2::4], flat[3::4])
        self.c_ref, self.tau_day = c_ref, tau_day
        self.w = {"queen": queen_weight, "drone": 1.0, "legacy": 1.0}
        self.by_role = defaultdict(list)
        for k in self.rows:
            pid, role = k.rsplit(":", 1)
            self.by_role[role].append(int(pid))

    def at(self, pid, role: str, day: int):
        """Rating going into `day` (after the last day played before it): dict or None."""
        r = self.rows.get(f"{pid}:{role}")
        if not r:
            return None
        i = bisect.bisect_left(r[0], day) - 1
        if i < 0:
            return None
        sg = math.sqrt(r[2][i] ** 2 + self.tau_day ** 2 * (day - r[0][i]))
        return {"mu": r[1][i], "sigma": sg, "games": r[3][i], "last": r[0][i], "sw": self.sw(r[1][i], role),
                "lo": self.sw(r[1][i] - sg, role), "hi": self.sw(r[1][i] + sg, role)}

    def sw(self, mu: float, role: str) -> float:
        return 1 / (1 + math.exp(-self.w[role] * mu / self.c_ref))

    def series(self, pid, role: str, start: int, end: int):
        """(day, seat win) at each day played in [start, end], plus the rating carried in at start."""
        r = self.rows.get(f"{pid}:{role}")
        if not r:
            return []
        i = max(bisect.bisect_left(r[0], start) - 1, 0)
        pts = []
        for d, mu in zip(r[0][i:], r[1][i:]):
            if d > end:
                break
            pts.append((max(d, start), self.sw(mu, role)))
        return pts

    def board(self, role: str, day: int, active: bool = True) -> list[tuple[int, dict]]:
        """The leaderboard as it stood going into `day`: established (and, if `active`, played in the past
        year), best low end first."""
        out = []
        for pid in self.by_role[role]:
            r = self.at(pid, role, day)
            if r and r["games"] >= BOARD_GAMES and (not active or r["last"] >= day - BOARD_DAYS):
                out.append((pid, r))
        out.sort(key=lambda pr: -(pr[1]["mu"] - pr[1]["sigma"]))
        return out


def tier_cuts(board: list[tuple[int, dict]]) -> list[float] | None:
    """Seat win needed for each of TIERS among a leaderboard's players (None with too few players)."""
    sws = sorted((r["sw"] for _, r in board), reverse=True)
    if len(sws) < TIER_MIN_PLAYERS:
        return None
    return [sws[max(math.ceil(len(sws) * q / 100) - 1, 0)] for q, _ in TIERS]


def tier_of(sw: float, cuts) -> int:
    """Index into TIERS (0 = top 1%), or len(TIERS) for the bottom half / unknown."""
    if cuts is None:
        return len(TIERS)
    return next((i for i, c in enumerate(cuts) if sw >= c), len(TIERS))


def chip(k: int, role: str, when: str) -> str:
    label = TIERS[k][1] if k < len(TIERS) else "Bottom half"
    return f'<i class="tier t{k}" title="{label} of established {role}s {when}"></i>'


STRIP_CELLS = 24  # time slices in a trend strip, each one tier at that point in time


def strip(H: "History", pid, role: str, start: int, event: int, end: int, cuts_at) -> str:
    """The trend as a bar from `start` to `end` colored by the player's tier over time (cuts_at(role, day) gives
    the tier cutoffs then): runs of one tier merge into one segment, faint when they hadn't played for a year,
    nothing before their first game. One bar with rounded ends; a dark tick marks the draft."""
    w, h, bh = 112, 18, 10
    span = max(end - start, 1)
    cw = w / STRIP_CELLS
    ev_i = (event - start) / span * STRIP_CELLS if start <= event < end else None
    cells = []
    for i in range(STRIP_CELLS):
        d = start + int((i + 0.5) * span / STRIP_CELLS)
        r = H.at(pid, role, d)
        if not r:
            cells.append(None)
            continue
        k = tier_of(r["sw"], cuts_at(role, d))
        cells.append((f't{k}{" away" if r["last"] < d - BOARD_DAYS else ""}', k, d, r["sw"]))
    runs = []  # [class, first cell, last cell, [(day, tier, sw)]]
    for i, c in enumerate(cells):
        if c and runs and runs[-1][0] == c[0] and runs[-1][2] == i - 1:
            runs[-1][2] = i
            runs[-1][3].append(c[1:])
        elif c:
            runs.append([c[0], i, i, [c[1:]]])
    if not runs:
        return ""
    out = []
    for cls, a, b, pts in runs:
        x0, x1 = a * cw, (b + 1) * cw
        k = pts[0][0]
        label = TIERS[k][1] if k < len(TIERS) else "Bottom half"
        m0 = (EPOCH + timedelta(days=pts[0][1])).strftime("%b %Y")
        m1 = (EPOCH + timedelta(days=pts[-1][1])).strftime("%b %Y")
        when = m0 if m0 == m1 else f"{m0} – {m1}"
        sws = f"{100 * min(p[2] for p in pts):.1f}–{100 * max(p[2] for p in pts):.1f}%" if len(pts) > 1 else f"{100 * pts[0][2]:.1f}%"
        out.append(f'<rect class="{cls}" x="{x0:.1f}" y="{(h - bh) // 2}" width="{max(x1 - x0, 1):.1f}" height="{bh}">'
                   f'<title>{when}: {label} ({sws}){" — not playing" if "away" in cls else ""}</title></rect>')
    if ev_i is not None:
        x = ev_i * cw
        out.append(f'<rect class="ev" x="{x - 0.75:.1f}" y="0" width="1.5" height="{h}" rx="0.75"><title>the draft</title></rect>')
    y = (h - bh) // 2
    first = runs[0][1] * cw
    clip = f'<clipPath id="c{pid}{role[0]}{start}"><rect x="{first:.1f}" y="{y}" width="{w - first:.1f}" height="{bh}" rx="3"/></clipPath>'
    bars = f'<g clip-path="url(#c{pid}{role[0]}{start})">{"".join(x for x in out if "class=\"ev\"" not in x)}</g>'
    tick = "".join(x for x in out if 'class="ev"' in x)
    return (f'<svg class="strip" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Tier over time">'
            f'<defs>{clip}</defs>{bars}{tick}</svg>')


PICK_WINDOW = 2  # a pick is compared with this many picks either side of it


def pick_section(picks, H: "History", day: int, end: int, upcoming: bool, cuts_at, plink, e, pct, table,
                 team_label: str = "Team") -> str:
    """Pick order vs rating: each drafted player's drone seat win going in, against the picks made just
    around them (PICK_WINDOW either side), then and now; plus pick number vs seat win as a scatter."""
    role = "drone"
    then = [H.at(pid, role, day) if pid is not None else None for *_, pid in picks]
    now = [H.at(pid, role, end) if pid is not None else None for *_, pid in picks]

    def vs_neighbors(rs, i):
        nb = [rs[j]["sw"] for j in range(max(i - PICK_WINDOW, 0), min(i + PICK_WINDOW + 1, len(rs))) if j != i and rs[j]]
        return rs[i]["sw"] - sum(nb) / len(nb) if rs[i] and nb else None

    def signed(x):
        if x is None:
            return "–"
        d = 100 * x
        cls = "good" if d >= 3 else "bad" if d <= -3 else ""
        return f'<span class="{cls}">{d:+.1f}</span>'

    rated = sorted((i for i, r in enumerate(then) if r), key=lambda i: -then[i]["sw"])
    rating_rank = {i: k for k, i in enumerate(rated, 1)}
    pick_rank = {i: k for k, i in enumerate(sorted(rated), 1)}
    rows, attrs = [], []
    for i, (pk, rd, cap, name, pid) in enumerate(picks):
        t, n = then[i], now[i]
        if i and rd != picks[i - 1][1]:
            attrs.append(' style="border-top: 2px solid var(--line)"')
        else:
            attrs.append("")
        moved = ""
        if t:
            d = pick_rank[i] - rating_rank[i]  # > 0: went later than their rating ranked them (a value pick)
            moved = (f'<span class="{"good" if d >= 5 else "bad" if d <= -5 else ""}" title="rated #{rating_rank[i]} of '
                     f'{len(rated)} rated picks, taken #{pick_rank[i]}">#{rating_rank[i]}'
                     + (f" ({d:+d})" if d else "") + "</span>")
        tc = (chip(tier_of(t["sw"], cuts_at(role, day)), role, "then") + pct(t["sw"])) if t else '<span class="muted">no rating</span>'
        nc = (chip(tier_of(n["sw"], cuts_at(role, end)), role, "now") + pct(n["sw"])) if n and (not t or n["games"] != t["games"]) else              ('<span class="muted">no games since</span>' if t else "–")
        rows.append([str(pk), str(rd), e(cap), f'<span class="wrap">{plink(pid, name) if pid is not None else e(name)}</span>',
                     tc, moved, signed(vs_neighbors(then, i)), nc, signed(vs_neighbors(now, i)),
                     strip(H, pid, role, day - 365, day, end, cuts_at) if pid is not None else ""])
    table_html = table(["Pick", "Rd", team_label, "Player", "Seat win then", "Rating rank", "vs neighbors then",
                        "Now", "vs neighbors now", "Trend"], rows, left={0, 1, 2, 3}, row_attrs=attrs)

    # scatter: pick number vs seat win then, with the average of the picks around each spot
    W, Hh, pad_l, pad_b, pad_t, pad_r = 640, 230, 40, 26, 10, 12
    pts = [(picks[i][0], then[i]["sw"], picks[i][3], i) for i in range(len(picks)) if then[i]]
    if len(pts) < 5:
        return ""
    n_pk = max(p[0] for p in picks)
    lo_y = math.floor(min(p[1] for p in pts) * 20) / 20
    hi_y = math.ceil(max(p[1] for p in pts) * 20) / 20

    def X(pk):
        return pad_l + (pk - 1) / max(n_pk - 1, 1) * (W - pad_l - pad_r)

    def Y(v):
        return pad_t + (hi_y - v) / (hi_y - lo_y) * (Hh - pad_t - pad_b)

    svg = []
    y = lo_y
    while y <= hi_y + 1e-9:  # gridlines every 5 points of seat win
        svg.append(f'<line x1="{pad_l}" x2="{W - pad_r}" y1="{Y(y):.1f}" y2="{Y(y):.1f}" class="grid"/>'
                   f'<text x="{pad_l - 6}" y="{Y(y) + 4:.1f}" text-anchor="end">{100 * y:.0f}%</text>')
        y += 0.05
    last_label = -1e9
    for i in range(1, len(picks)):
        if picks[i][1] != picks[i - 1][1]:
            xr = (X(picks[i - 1][0]) + X(picks[i][0])) / 2
            svg.append(f'<line x1="{xr:.1f}" x2="{xr:.1f}" y1="{pad_t}" y2="{Hh - pad_b}" class="grid"/>')
            if xr - last_label >= 50:  # a short round's label would sit on the next one
                svg.append(f'<text x="{xr + 4:.1f}" y="{pad_t + 10}">round {picks[i][1]}</text>')
                last_label = xr
    svg.append(f'<text x="{(W + pad_l) / 2:.0f}" y="{Hh - 4}" text-anchor="middle">pick</text>')
    line = []
    for k, (pk, sw, _, i) in enumerate(pts):
        nb = [then[j]["sw"] for j in range(max(i - PICK_WINDOW, 0), min(i + PICK_WINDOW + 1, len(picks))) if then[j]]
        line.append(f"{X(pk):.1f},{Y(sum(nb) / len(nb)):.1f}")
    svg.append(f'<polyline points="{" ".join(line)}" class="avg"/>')
    for pk, sw, name, i in pts:
        k = tier_of(sw, cuts_at(role, day))
        d = vs_neighbors(then, i)
        svg.append(f'<circle cx="{X(pk):.1f}" cy="{Y(sw):.1f}" r="4.5" class="t{k}"><title>Pick {pk}: {e(name)}, '
                   f'{100 * sw:.1f}%{f" ({100 * d:+.1f} vs neighbors)" if d is not None else ""}</title></circle>')
    scatter = (f'<div class="card chart"><svg class="picks" viewBox="0 0 {W} {Hh}" role="img" '
               f'aria-label="Pick number against seat win going in">{"".join(svg)}</svg></div>')
    return scatter + table_html


def picks_html(versions: dict, H: "History", day: int, end: int, cuts_at, plink, e, pct, table) -> str:
    """The "Pick order vs rating" section: one pick_section per version of the order, behind tabs when there
    are several, plus the players the versions disagree on."""
    names = list(versions)
    panes = [pick_section(versions[v], H, day, end, False, cuts_at, plink, e, pct, table) for v in names]
    intro = (f'<h2>Pick order vs rating</h2>'
             f'<p class="muted">Every drafted player in pick order, rated as a drone going into the draft. <b>Rating rank</b> is where '
             f"their seat win ranked among the drafted players with a rating (in brackets: how many spots later than that they "
             f"went, so a plus is a player taken later than their rating suggested). <b>vs neighbors</b> is their seat win minus "
             f"the average of the rated picks within {PICK_WINDOW} either side of them, in points: going in, and again with "
             f"today's ratings, which shows who outplayed their draft slot. In the chart each dot is a pick, colored by tier, and "
             f"the line is the average of the {2 * PICK_WINDOW + 1} picks around each spot: dots above it beat their neighbors.</p>")
    if len(names) == 1:
        return intro + panes[0]
    tabs = ('<div class="tabs" role="group" aria-label="Version of the pick order">'
            + "".join(f'<button type="button" data-pv="{k}" aria-pressed="{str(k == 0).lower()}">{e(v)}</button>'
                      for k, v in enumerate(names)) + "</div>")
    body = "".join(f'<div data-pv-pane="{k}"{"" if k == 0 else " hidden"}>{pane}</div>' for k, pane in enumerate(panes))
    js = ("<script>document.querySelectorAll('[data-pv]').forEach((b) => b.addEventListener('click', () => {"
          "document.querySelectorAll('[data-pv]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));"
          "document.querySelectorAll('[data-pv-pane]').forEach((p) => { p.hidden = p.dataset.pvPane !== b.dataset.pv; });"
          "}));</script>")
    # where the versions disagree: each player's pick in every version, biggest spread first
    at = {}
    for k, v in enumerate(names):
        for pk, rd, cap, name, pid in versions[v]:
            at.setdefault(name, [None] * len(names))[k] = pk
    pid_of = {name: pid for v in names for _, _, _, name, pid in versions[v]}
    diff = [(n, ps) for n, ps in at.items() if len(set(ps)) > 1]
    diff.sort(key=lambda np_: (-(max(x for x in np_[1] if x) - min(x for x in np_[1] if x)), min(x for x in np_[1] if x)))
    rows = []
    for n, ps in diff:
        pid = pid_of.get(n)
        r = H.at(pid, "drone", day) if pid is not None else None
        lo, hi = min(x for x in ps if x), max(x for x in ps if x)
        rows.append([f'<span class="wrap">{plink(pid, n) if pid is not None else e(n)}</span>']
                    + [str(x) if x else '<span class="muted">–</span>' for x in ps]
                    + [str(hi - lo) if None not in ps else f"{hi - lo}+",
                       (chip(tier_of(r["sw"], cuts_at("drone", day)), "drone", "then") + pct(r["sw"])) if r else '<span class="muted">no rating</span>'])
    cmp_html = ""
    if rows:
        cmp_html = (f'<details class="more"><summary>Where the {len(names)} versions disagree ({len(rows)} players)</summary>'
                    + table(["Player"] + [e(v) for v in names] + ["Spread", "Seat win then"], rows, left={0})
                    + '<p class="muted">Each player\'s overall pick number in every version of the order, biggest spread '
                      "first. A dash: not picked in that version.</p></details>")
    return intro + tabs + body + cmp_html + js


def _compact(s: str) -> str:
    return "".join(c for c in (s or "").lower() if c.isalnum())


def pick_fixes(key: str) -> dict:
    """Hand-matched pick sheet names (data/draft_pick_matches.csv): compact name -> HiveMind id."""
    path = Path("data/draft_pick_matches.csv")
    if not path.exists():
        return {}
    return {_compact(r["player"]): int(r["user_id"]) for r in csv.DictReader(open(path))
            if r["key"] == key and r["user_id"].strip().lstrip("-").isdigit()}


def load_drafts(path: Path = Path("data/draft_tournaments.csv")) -> list[dict]:
    return list(csv.DictReader(open(path))) if path.exists() else []


def build_drafts(out: Path, ctx: dict) -> list[list[str]]:
    """Write drafts.html and drafts/<key>.html. ctx carries build_site's data and helpers. Returns the index rows."""
    e, pct, table, page, finish_of = ctx["e"], ctx["pct"], ctx["table"], ctx["page"], ctx["finish_of"]
    H: History = ctx["history"]
    names, has_page, scene, updated = ctx["names"], ctx["has_page"], ctx["scene"], ctx["updated"]
    by_tour, legacy, legacy_queen = ctx["by_tour"], ctx["legacy"], ctx["legacy_queen"]
    end = _day(updated) + 1
    (out / "drafts").mkdir(exist_ok=True)

    def plink(pid, name=None):
        name = name or names.get(pid, f"#{pid}")
        return f'<a href="../players/{pid}.html">{e(name)}</a>' if pid in has_page else e(name)

    def slink(code):
        return f'<a href="../scenes/{ctx["scene_file"](code)}.html">{e(code)}</a>' if code in ctx["scene_codes"] else e(code or "")

    def delta(a, b, games_gain=True):
        if a is None or b is None:
            return "–"
        d = 100 * (b - a)
        cls = "good" if d >= 1 else "bad" if d <= -1 else ""
        return f'<span class="{cls}" title="{pct(a)} → {pct(b)}">{d:+.1f}</span>' if games_gain else '<span class="muted">no games</span>'

    cut_cache = {}

    def cuts_at(role, d):
        """Tier cutoffs on the first of d's month (cached: the strips sample many days)."""
        dd = EPOCH + timedelta(days=d)
        m = (date(dd.year, dd.month, 1) - EPOCH).days
        if (role, m) not in cut_cache:
            # right after a long gap in play (2020-21) almost nobody was active: then rank among all established players
            cut_cache[(role, m)] = tier_cuts(H.board(role, m)) or tier_cuts(H.board(role, m, active=False))
        return cut_cache[(role, m)]

    index_rows = []
    for dr in load_drafts():
        upcoming = dr["source"] == "signups"
        day = end if upcoming or not dr["date"] else _day(dr["date"])
        when = dr["date"] or "upcoming"
        # ---- the pool: pid -> {name, queen (played queen there), team, finish, pick, signup}
        pool, teams, picks = {}, [], []  # picks: (pick, round, captain, name, pid or None), drafted players only
        if dr["source"] == "hivemind":
            ts = by_tour.get(int(dr["ref"])) or by_tour.get(dr["ref"]) or []
            if not ts:
                continue
            when = ts[0]["date"]
            day = _day(when)
            for t in ts:
                played = [m for m in t["members"] if m["id"] is not None]
                for m in played:
                    pool[m["id"]] = {"name": m["name"], "queen": m["queen"] > m["drone"], "team": t["name"],
                                     "team_key": t["key"], "finish": finish_of(t), "pick": None}
                drones = sorted((m for m in played if m["id"] != t["queen_id"] and m["drone"] > 0), key=lambda m: -m["drone"])[:4]
                teams.append({"name": t["name"], "key": t["key"], "finish": finish_of(t), "rank": ctx["finish_rank"](t),
                              "record": f"{t['won']}–{t['games'] - t['won']}", "queen": t["queen_id"],
                              "drones": [m["id"] for m in drones]})
            # teams with no rated games (short HiveMind roster): the roster the data check saw, plus
            # data/roster_additions.csv rows not yet through a refresh; the captain (named in "X's Team") queens
            tid = int(dr["ref"])
            rated_names = {t["name"] for t in ts}
            winner_name = ctx["bracket_winner"].get(tid)
            for c in ctx["checks"].get(tid, {}).get("teams", []):
                if c["name"] in rated_names:
                    continue
                roster = {m["id"]: m["name"] for m in c["roster"] if m.get("id") is not None}
                for a in ctx["roster_additions"].get((tid, c["name"]), []):
                    roster.setdefault(a[0], a[1])
                cap = c["name"].split("'s Team")[0].split("’s Team")[0]
                key_ = lambda x: "".join(ch for ch in x.lower() if ch.isalnum())
                qid = next((pid for pid, n in roster.items() if key_(n).startswith(key_(cap)) or key_(cap).startswith(key_(n) or "-")), None)
                won = c["name"] == winner_name
                fin = "1st" if won else ""
                for pid, n in roster.items():
                    pool[pid] = {"name": n, "queen": pid == qid, "team": c["name"], "team_key": None,
                                 "finish": fin or "no rated games", "pick": None}
                teams.append({"name": c["name"], "key": None, "finish": fin or "–", "rank": 1 if won else None,
                              "record": "unrated", "queen": qid, "drones": [pid for pid in roster if pid != qid][:4]})
        elif dr["source"] == "legacy":
            lt = next((x for x in legacy["tournaments"] if x["code"] == dr["ref"]), None)
            if not lt or not lt["teams"]:
                continue
            for t in lt["teams"]:
                q = legacy_queen.get((lt["code"], t["name"]))
                qid = next((m["id"] for m in t["members"] if q and m["name"] == q["queen"]), None)
                for m in t["members"]:
                    if m["id"] is not None:
                        pool[m["id"]] = {"name": m["name"], "queen": m["id"] == qid, "team": t["name"], "team_key": None,
                                         "finish": f"{t['sets_won']}–{t['sets_lost']} sets", "pick": None}
                teams.append({"name": t["name"], "key": None, "finish": f"{t['sets_won']}–{t['sets_lost']} sets",
                              "rank": None, "record": f"{t['games_won']}–{t['games_lost']}", "queen": qid,
                              "drones": [m["id"] for m in t["members"] if m["id"] is not None and m["id"] != qid][:4],
                              "unlinked": sum(1 for m in t["members"] if m["id"] is None)})
        elif dr["source"] == "picks":
            rows = list(csv.DictReader(open(dr["ref"]))) if Path(dr["ref"]).exists() else []
            by_cap = defaultdict(list)
            fixes = pick_fixes(dr["key"])
            for r in rows:
                pid = int(float(r["id"])) if r["id"] else fixes.get(_compact(r["player"]))
                by_cap[r["captain"]].append((r, pid))
                if r["is_captain"] != "1" and r["pick"]:
                    picks.append((int(float(r["pick"])), int(r["round"]), r["captain"], r["player"], pid))
                if pid is not None:
                    pool[pid] = {"name": r["player"], "queen": r["is_captain"] == "1", "team": f"Team {r['captain']}",
                                 "team_key": None, "finish": "", "pick": None if r["is_captain"] == "1" else int(float(r["pick"] or 0)) or None}
            for cap, rs in by_cap.items():
                qid = next((pid for r, pid in rs if r["is_captain"] == "1"), None)
                teams.append({"name": f"Team {cap}", "key": None, "finish": "", "rank": None, "record": "",
                              "queen": qid, "drones": [pid for r, pid in rs if r["is_captain"] != "1" and pid is not None],
                              "unlinked": sum(1 for r, pid in rs if pid is None)})
        elif dr["source"] == "signups":
            if not Path(dr["ref"]).exists():
                continue
            unmatched = []
            for r in csv.DictReader(open(dr["ref"])):
                if not r["user_id"]:
                    unmatched.append(r)
                    continue
                pid = int(float(r["user_id"]))
                q = H.at(pid, "queen", day)
                pool[pid] = {"name": names.get(pid, r["hivemind_name"] or r["signup"]), "signup": r["signup"],
                             "queen": bool(q and q["games"] >= MIN_QUEEN_GAMES), "team": "", "team_key": None,
                             "finish": "", "pick": None}
        if not pool:
            continue

        # ---- ratings then, trend in, trajectory out
        after = [(day + 365, "+1 yr")] if not upcoming else []

        def facts(pid, role):
            then = H.at(pid, role, day)
            before = H.at(pid, role, day - 182)
            later = {lab: H.at(pid, role, d) if d <= end else None for d, lab in after}
            now = H.at(pid, role, end)
            return then, before, later, now

        boards, ranks = {}, {}
        for role in ("queen", "drone"):
            boards[role] = H.board(role, day)
            ranks[role] = {pid: i for i, (pid, _) in enumerate(boards[role], 1)}
        cuts_then = {role: cuts_at(role, day) for role in ("queen", "drone")}
        cuts_now = {role: cuts_at(role, end) for role in ("queen", "drone")}
        then_word = "now" if upcoming else "then"

        sp_start = day - 365
        tier_key = ('<div class="tierkey">' + "".join(f'<span>{chip(i, "players", "")}{lab}</span>' for i, (_, lab) in enumerate(TIERS))
                    + f'<span>{chip(len(TIERS), "players", "")}Bottom half</span></div>')
        sections = []
        for role in ("queen", "drone"):
            members = [pid for pid, p in pool.items() if p["queen"] == (role == "queen") or (upcoming and role == "drone")]
            if not members:
                continue
            rows = []
            for pid in members:
                then, before, later, now = facts(pid, role)
                rows.append((pid, then, before, later, now, False))
            anchors = [(pid, r) for rank in ANCHOR_RANKS if rank <= len(boards[role])
                       for pid, r in [boards[role][rank - 1]] if pid not in pool]
            for pid, r in anchors:
                then, before, later, now = facts(pid, role)
                rows.append((pid, then, before, later, now, True))
            rows.sort(key=lambda x: (x[1] is None, -(x[1]["sw"] if x[1] else 0)))
            body, attrs, k = [], [], 0
            for pid, then, before, later, now, anchor in rows:
                p = pool.get(pid, {})
                if not anchor:
                    k += 1
                rank = ranks[role].get(pid)
                name = plink(pid, p.get("name") or names.get(pid))
                if anchor:
                    name += f' <span class="tag">anchor</span>'
                sc = scene.get(pid, "")
                cells = [("" if anchor else str(k)), '<span class="wrap">' + name + (f' <span class="muted">{slink(sc)}</span>' if sc else "") + "</span>"]
                if upcoming:
                    sname = p.get("signup", "")
                    cells.append(e(sname) if sname and sname != p.get("name") else "")
                else:
                    team = p.get("team", "")
                    if anchor:
                        cells.append("not in this draft")
                    else:
                        tcell = (f'<a href="../teams/{ctx["team_file"](p["team_key"])}.html">{e(ctx["clip"](team))}</a>'
                                 if p.get("team_key") else e(ctx["clip"](team)))
                        if p.get("pick"):
                            tcell += f' <span class="muted">pick {p["pick"]}</span>'
                        if p.get("finish"):
                            tcell += f' <span class="muted">· {e(p["finish"])}</span>'
                        tcell = tcell.replace(" <span class=\"muted\">· ", "<br><span class=\"muted\">", 1) if p.get("finish") else tcell
                        cells.append(f'<span class="wrap">{tcell}</span>')
                if then:
                    cells += [chip(tier_of(then["sw"], cuts_then[role]), role, then_word)
                              + f'<span title="{pct(then["lo"])}–{pct(then["hi"])}">{pct(then["sw"])}</span>', str(then["games"]),
                              f"#{rank}" if rank else '<span class="muted">–</span>']
                else:
                    cells += ['<span class="bad">new</span>', "0", '<span class="muted">–</span>']
                cells.append(delta(before["sw"], then["sw"], before["games"] != then["games"]) if then and before else "–")
                for _, lab in after:
                    lt_ = later[lab]
                    cells.append(delta(then["sw"] if then else None, lt_["sw"] if lt_ else None,
                                       bool(lt_ and (not then or lt_["games"] != then["games"]))) if lt_ else "–")
                if not upcoming:
                    if now and (not then or now["games"] != then["games"]):
                        tn = tier_of(now["sw"], cuts_now[role])
                        tt = tier_of(then["sw"], cuts_then[role]) if then else None
                        move = ""
                        if tt is not None and tn != tt:  # tiers moved: glyph, so the change isn't told by color alone
                            n_ = abs(tt - tn)
                            move = (f' <span class="{"good" if tn < tt else "bad"}" title="{n_} tier{"s" * (n_ > 1)} '
                                    f'{"up" if tn < tt else "down"}">{"▲" if tn < tt else "▼"}{n_ if n_ > 1 else ""}</span>')
                        cells.append(chip(tn, role, "now") + f'<span title="{now["games"]} games">{pct(now["sw"])}</span>' + move)
                    elif then:
                        cells.append('<span class="muted">no games since</span>')
                    else:
                        cells.append("–")
                else:
                    cells.append(e(EPOCH + timedelta(days=then["last"])) if then else "–")
                cells.append(strip(H, pid, role, sp_start, day, end, cuts_at))
                body.append(cells)
                attrs.append(' class="anchor"' if anchor else "")
            heads = ["#", "Player", "Signed up as" if upcoming else "Team"]
            heads += ["Seat win now" if upcoming else "Seat win then", "Games", "Overall", "6 mo in"]
            heads += [lab for _, lab in after] + (["Last played"] if upcoming else ["Now"])
            heads += ["Trend"]
            label = "Queens" if role == "queen" else "Drones"
            sections.append(f"<h2>{label}</h2>" + tier_key + table(heads, body, left={0, 1, 2}, row_attrs=attrs))

        # ---- teams as drafted: strength going in vs how they finished
        team_html = ""
        if teams:
            sig0 = ctx["sigma0"]
            avg_sig = ctx["avg_sigma"]

            def seat(pid, role):
                r = H.at(pid, role, day) if pid is not None else None
                if r:
                    return H.w[role] * r["mu"], r["sigma"] ** 2, r
                lg = H.at(pid, "legacy", day) if pid is not None else None
                return (lg["mu"] if lg else 0.0), sig0[role] ** 2, None

            scored = []
            for t in teams:
                seats = [seat(t["queen"], "queen")] + [seat(d, "drone") for d in t["drones"]]
                seats += [(0.0, sig0["drone"] ** 2, None)] * max(0, 4 - len(t["drones"]))
                gap = sum(s[0] for s in seats)
                var = sum(s[1] for s in seats) + avg_sig["queen"] ** 2 + 4 * avg_sig["drone"] ** 2
                p = 1 / (1 + math.exp(-gap / math.sqrt(var + 2 * ctx["beta"] ** 2)))
                scored.append((p, t, seats))
            scored.sort(key=lambda x: -x[0])
            rows = []
            for i, (p, t, seats) in enumerate(scored, 1):
                q = seats[0][2]
                qcell = (f'{plink(t["queen"])} <span class="muted">{pct(q["sw"]) if q else "new"}</span>'
                         if t["queen"] is not None else "–")
                dcell = ", ".join(f'{plink(d)} <span class="muted">{pct(s[2]["sw"]) if s[2] else "new"}</span>'
                                  for d, s in zip(t["drones"], seats[1:]))
                if t.get("unlinked"):
                    dcell += f' <span class="muted">+{t["unlinked"]} without an account</span>'
                tname = (f'<a href="../teams/{ctx["team_file"](t["key"])}.html">{e(t["name"])}</a>' if t["key"] else e(t["name"]))
                rows.append([str(i), f'<span class="wrap">{tname}</span>', e(t["finish"]), f"{100 * p:.0f}%", qcell,
                             f'<span class="wrap" style="min-width:30ch">{dcell}</span>', e(t["record"])])
            team_html = ("<h2>Teams as drafted</h2>"
                         + table(["Pred.", "Team", "Finish", "Win vs avg team", "Queen (then)", "Drones (then)", "Games"], rows,
                                 left={1, 2, 4, 5})
                         + '<p class="muted">Teams ordered by their chance to beat an average team in one game, from the ratings going '
                           "into the draft (the Matchup page's model; a player new to a role counts as average with wide uncertainty). "
                           "Drones are the four who played most. Compare the predicted order with the finish to see who drafted well.</p>")

        n_teams = len(teams)
        lead = [f'<p class="kicker">Draft</p><h1>{e(dr["name"])}</h1>']
        facts_ = [e(when), slink(dr["host"])] + ([f"{n_teams} teams"] if n_teams else []) + [f"{len(pool)} players in the pool"]
        if dr["source"] == "hivemind":
            facts_.append(f'<a href="../tournaments/{dr["ref"]}.html">tournament page</a>')
        elif dr["source"] == "legacy":
            facts_.append(f'<a href="../tournaments/legacy/{e(dr["ref"])}.html">tournament page</a>')
        lead.append(f"<p>{' · '.join(f for f in facts_ if f)}</p>")
        if upcoming:
            lead.append(f"<p>Everyone signed up so far, rated as of today ({e(updated)}). Queens are signups with "
                        f"{MIN_QUEEN_GAMES}+ queen games; everyone is listed as a drone.</p>")
            if unmatched:
                lead.append('<p class="muted">Not matched to a HiveMind account yet: '
                            + ", ".join(f'{e(r["signup"])}{f" ({e(r["evidence"])})" if r["evidence"] else ""}' for r in unmatched) + ".</p>")
        else:
            lead.append(f"<p>The draft pool as it stood going into {e(when)}: each player's rating after their last day played "
                        "before the draft, then how it went afterwards.</p>")
        explain = (f'<p class="muted"><b>Overall</b> is the player\'s place on the leaderboard at the time ({BOARD_GAMES}+ games in the role, '
                   f"played in the year before, ranked by the low end of the seat win range). "
                   f"<b>Anchor</b> rows (grey) are players outside this draft at overall ranks {', '.join(f'#{r}' for r in ANCHOR_RANKS)}, for scale. "
                   "<b>6 mo in</b> is the change in seat win (points) over the half year leading in"
                   + ("" if upcoming else "; <b>+1 yr</b> is the change over the year after, and <b>Now</b> today's rating (hover for its games); ▲/▼ mark a move up or down tiers since the draft")
                   + ". The <b>Trend</b> strip runs from a year before"
                   + (" to today, each block the player's tier at that time (hover for the month and seat win); "
                      "faint blocks mean they hadn't played in a year." if upcoming else
                      " to today, each block the player's tier at that time (hover for the month and seat win), with a dark "
                      "tick at the draft; faint blocks mean they hadn't played in a year.")
                   + f" <b>Tiers</b> (the colored squares) place a seat win among established, active players in the role "
                     f"({BOARD_GAMES}+ games, played in the past year) at that date: "
                   + ("today." if upcoming else "the square before <b>Seat win then</b> is the tier going into the draft, "
                      "the one before <b>Now</b> today's tier, so a change of color is a move between tiers.")
                   + " Hover a seat win for its range. <span class=\"bad\">new</span>: no games in that role before.</p>")
        versions = {"Picks": sorted(picks)} if picks else {}
        sheet = Path("data/draft_picks") / f"{dr['key']}.csv"
        if sheet.exists():  # a pasted draft sheet (scripts/import_draft_picks.py): every version of the order
            versions = {}
            for r in csv.DictReader(open(sheet)):
                pid = int(r["user_id"]) if r["user_id"].lstrip("-").isdigit() else None
                versions.setdefault(f"Version {r['version']}", []).append(
                    (int(r["pick"]), int(r["round"]), f"Slot {r['slot']}", r["player"], pid))
            versions = {k: sorted(v) for k, v in versions.items()}
        pick_html = picks_html(versions, H, day, end, cuts_at, plink, e, pct, table) if versions and not upcoming else ""
        body = "\n".join(lead + [pick_html] + sections + [explain, team_html])
        (out / "drafts" / f"{dr['key']}.html").write_text(ctx["page"](dr["name"], body, 1, updated))
        winner = next((t for p_, t, s_ in scored if t.get("rank") == 1), None) if teams else None
        index_rows.append((when, [e(when), f'<a href="drafts/{dr["key"]}.html">{e(dr["name"])}</a>', slink(dr["host"]).replace("../", ""),
                                  str(n_teams or "–"), str(len(pool)), e(winner["name"]) if winner else "–"]))

    index_rows.sort(key=lambda r: "9999" if r[0] == "upcoming" else r[0], reverse=True)
    body = f"""<h1>Drafts</h1>
<p>Major draft tournaments, each with its player pool rated as it stood going into the draft, a few players outside the pool as anchors for scale, and how everyone's rating went afterwards. An upcoming draft lists its signups with today's ratings.</p>
{table(['Date', 'Draft', 'Host', 'Teams', 'Players', 'Winner'], [r for _, r in index_rows], left={0, 1, 2, 5})}
<p class="muted">The list of drafts lives in <a href="https://github.com/rrenaud/KQTrueSkill/blob/master/data/draft_tournaments.csv">data/draft_tournaments.csv</a>.</p>"""
    (out / "drafts.html").write_text(ctx["page"]("Drafts", body, 0, updated).replace('href="../', 'href="'))
    return index_rows
