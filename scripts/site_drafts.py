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
import json
import math
import re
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
.top { color: var(--muted); font-size: 11.5px; display: block; white-space: nowrap; line-height: 1.2; }
.spark { display: block; overflow: visible; }
.spark .grid { stroke: var(--line); stroke-width: 1; }
.spark .ev { stroke: var(--fg); stroke-width: 1.5; opacity: .55; }
.spark .ln { fill: none; stroke: var(--blue); stroke-width: 1.6; stroke-linejoin: round; stroke-linecap: round; }
.spark .ln.away { stroke-dasharray: 2 2; opacity: .6; }
.spark circle { fill: var(--blue); }
.wrap { white-space: normal; display: inline-block; min-width: 16ch; }
.picks { width: 100%; min-width: 520px; height: auto; display: block; font-size: 11px; }
.picks text { fill: var(--muted); } .picks .grid { stroke: var(--line); stroke-width: 1; }
.picks .avg { fill: none; stroke: var(--muted); stroke-width: 2; stroke-linejoin: round; }
.picks circle { fill: var(--line); stroke: var(--panel); stroke-width: 1.5; }
.picks circle.t0, .picks circle.t1, .picks circle.t2, .picks circle.t3, .picks circle.t4, .picks circle.t5 { fill: var(--blue); }
.bumpfig, .teamfig { margin: 18px 0 8px; }
.bumpfig figcaption, .teamfig figcaption { font-weight: 600; margin-bottom: 4px; }
.bump { width: 100%; max-width: 680px; min-width: 520px; height: auto; display: block; font-size: 12px; }
.bump text { fill: var(--fg); } .bump .hd { fill: var(--muted); font-size: 11px; } .bump .rk { fill: var(--muted); }
.bump .grid, .tchart .grid { stroke: var(--line); stroke-width: 1; }
.bump .ln, .tchart .ln { stroke: var(--muted); stroke-width: 2; fill: none; stroke-linecap: round; stroke-linejoin: round; }
.bump .ln.away { stroke-dasharray: 3 3; }
.bump .ax { fill: var(--muted); font-size: 10px; stroke: var(--bg); stroke-width: 3px; paint-order: stroke; } .bump .lead { fill: none; stroke: var(--line); stroke-width: 1; }
.bump .bg .ln { stroke: var(--line); stroke-width: 1.5; } .bump:hover .bg { opacity: .5; }
.movers { margin: 6px 0 4px; padding-left: 18px; } .movers li { margin: 2px 0; }
.bump circle, .tchart circle { fill: var(--muted); }
.bump .up .ln { stroke: var(--good); } .bump .up circle { fill: var(--good); }
.bump .down .ln { stroke: var(--bad); } .bump .down circle { fill: var(--bad); }
.bump .hit, .tchart .hit { fill: none; stroke: transparent; stroke-width: 12; }
.bump:hover .p, .tchart:hover .p { opacity: .18; }
.bump .p:hover, .tchart .p:hover { opacity: 1; }
.bump .p:hover .ln, .tchart .p:hover .ln { stroke-width: 3; }
.teamgrid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 4px 20px; }
.teamfig { margin: 10px 0; } .teamfig figcaption { font-size: 14px; }
.tchart { width: 100%; height: auto; display: block; font-size: 10.5px; }
.tchart text { fill: var(--fg); } .tchart .ax { fill: var(--muted); font-size: 9.5px; }
.tchart .q .ln { stroke: var(--s-queen); } .tchart .q circle { fill: var(--s-queen); }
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


TOP_MIN = 0.5  # the percentile axes run from the top 0.5% (the very best) down to 100%, on a log scale
TOP_GRID = (1, 5, 10, 25, 50)


class Standing:
    """Where a seat win stands among the leaderboard (established, active players in the role) at a date,
    as a top-percent: 1 = top 1%. Boards are cached by month; tier cutoffs come from the same boards."""

    def __init__(self, H: "History"):
        self.H, self.boards, self._cuts = H, {}, {}

    def _month(self, d: int) -> int:
        dd = EPOCH + timedelta(days=d)
        return (date(dd.year, dd.month, 1) - EPOCH).days

    def board(self, role: str, d: int) -> list[tuple[int, dict]]:
        m = self._month(d)
        if (role, m) not in self.boards:
            b = self.H.board(role, m)
            # right after a long gap in play (2020-21) almost nobody was active: then all established players
            self.boards[(role, m)] = b if len(b) >= TIER_MIN_PLAYERS else self.H.board(role, m, active=False)
        return self.boards[(role, m)]

    def cuts(self, role: str, d: int):
        m = self._month(d)
        if (role, m) not in self._cuts:
            self._cuts[(role, m)] = tier_cuts(self.board(role, d))
        return self._cuts[(role, m)]

    def top(self, role: str, d: int, sw: float) -> float | None:
        m = self._month(d)
        key = ("sorted", role, m)
        if key not in self.boards:
            self.boards[key] = sorted(r["sw"] for _, r in self.board(role, d))
        s = self.boards[key]
        if len(s) < TIER_MIN_PLAYERS:
            return None
        better = len(s) - bisect.bisect_right(s, sw)
        return min(max(100 * (better + 1) / len(s), TOP_MIN), 100.0)

    def tag(self, role: str, d: int, sw: float, when: str) -> str:
        t = self.top(role, d, sw)
        return f' <span class="top" title="among established {role}s {when}">{top_label(t)}</span>' if t else ""


def top_label(t: float) -> str:
    return "top 1%" if t <= 1 else f"top {t:.0f}%" if t <= 50 else f"bottom {max(100 - t, 1):.0f}%"


def top_y(t: float, y0: float, y1: float) -> float:
    """Log scale: top 0.5% at y0, 100% at y1."""
    f = (math.log(t) - math.log(TOP_MIN)) / (math.log(100) - math.log(TOP_MIN))
    return y0 + f * (y1 - y0)


SPARK_POINTS = 40


def strip(H: "History", pid, role: str, start: int, event: int, end: int, S: Standing) -> str:
    """The trend as a sparkline of the player's leaderboard percentile from `start` to `end`, on a log scale
    (higher is better; faint guides at the top 1%, 10% and 50%), dashed while they hadn't played for a year,
    nothing before their first game; a dark tick marks the draft."""
    w, h, pad = 112, 40, 3
    span = max(end - start, 1)
    pts = []
    for i in range(SPARK_POINTS):
        d = start + round(i * span / (SPARK_POINTS - 1))
        r = H.at(pid, role, d)
        t = S.top(role, d, r["sw"]) if r else None
        if t is not None:
            pts.append((w * (d - start) / span, top_y(t, pad, h - pad), r["last"] < d - BOARD_DAYS, t, d))
    if not pts:
        return ""
    out = [f'<line class="grid" x1="0" x2="{w}" y1="{top_y(g, pad, h - pad):.1f}" y2="{top_y(g, pad, h - pad):.1f}"/>' for g in (1, 10, 50)]
    if start <= event < end:
        x = w * (event - start) / span
        out.append(f'<line class="ev" x1="{x:.1f}" x2="{x:.1f}" y1="0" y2="{h}"/>')
    seg = [pts[0]]
    for p in pts[1:] + [None]:
        if p is not None and p[2] == seg[-1][2]:
            seg.append(p)
            continue
        if p is not None:
            seg.append(p)  # join the pieces: the boundary point belongs to both
        cls = "ln away" if seg[0][2] else "ln"
        out.append(f'<polyline class="{cls}" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, *_ in seg)}"/>')
        seg = [p] if p is not None else []
    x, y = pts[-1][0], pts[-1][1]
    out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2"/>')
    first = (EPOCH + timedelta(days=pts[0][4])).strftime("%b %Y")
    ev = next((q for q in pts if q[4] >= event), None)
    title = f"{top_label(pts[0][3])} in {first}" + (f", {top_label(ev[3])} at the draft" if ev and ev is not pts[0] else "") + f", {top_label(pts[-1][3])} now"
    return (f'<svg class="spark" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{title}">'
            f'<title>{title}</title>{"".join(out)}</svg>')


TEAMS_SHOWN = 9  # the Teams tab shows the best finishers; the rest fold away
RANK_STEP = 182  # rank charts sample every half year after the draft


def _samples(day: int, end: int) -> list[int]:
    ds = list(range(day, end, RANK_STEP))
    if end - ds[-1] < RANK_STEP / 3 and len(ds) > 1:
        ds.pop()
    return ds + [end]


def _spread(ys: list[float], gap: float) -> list[float]:
    """Nudge label positions apart so none sit closer than `gap` (keeps their order)."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = list(ys)
    for a, b in zip(order, order[1:]):
        out[b] = max(out[b], out[a] + gap)
    return out


def short(name: str, n: int = 16) -> str:
    """A chart label: drop a "(HiveMind account: ...)" note, cut long names with an ellipsis."""
    name = re.sub(r"\s*\((?:hivemind )?account[^)]*\)", "", name, flags=re.I).strip() or name
    return name if len(name) <= n else name[:n - 1].rstrip() + "…"


CLIMB = 1.5  # an unhighlighted chart: green when the top-percent shrank by this factor or more, red when it grew as much
MIN_SINCE = 50  # a riser or faller must have played this many games in the role since the draft


def movers(H: "History", pids, role: str, day: int, end: int) -> list[tuple[float, int, dict, dict]]:
    """(seat-win change since the draft, pid, rating then, rating now) for players with MIN_SINCE+ games since, biggest gain first."""
    out = []
    for pid in pids:
        a, b = H.at(pid, role, day), H.at(pid, role, end)
        if a and b and b["games"] - a["games"] >= MIN_SINCE:
            out.append((b["sw"] - a["sw"], pid, a, b))
    return sorted(out, key=lambda m: -m[0])


def standouts(H, pids, role, day, end, n_up: int, n_down: int) -> dict:
    """pid -> "up"/"down" for the biggest risers and fallers among `pids`."""
    ms = movers(H, pids, role, day, end)
    up = [m[1] for m in ms if m[0] > 0][:n_up]
    down = [m[1] for m in ms[::-1] if m[0] < 0][:n_down]
    return {**{p: "up" for p in up}, **{p: "down" for p in down}}


def bump(H: "History", S: "Standing", members: list[tuple[int, str]], role: str, day: int, end: int, e, title: str,
         highlight: dict | None = None, zoom: bool = False) -> str:
    """A fixed group of players, each one's place on the whole leaderboard (top percent in `role`) every half year
    from the draft to today, names at their real height at both ends. With `highlight` (pid -> "up"/"down") only
    those players are colored and labeled, everyone else a faint line for context (hover still names them). With
    `zoom` the scale fits the group's range instead of running from the top 0.5% to 100%."""
    ds = _samples(day, end)
    W, lw, rw, top, ph = 680, 150, 150, 22, 230
    X = lambda i: lw + (W - lw - rw) * i / max(len(ds) - 1, 1)
    series = []
    for pid, name in members:
        pts = []
        for i, d in enumerate(ds):
            r = H.at(pid, role, d)
            v = S.top(role, d, r["sw"]) if r else None
            if v is not None:
                pts.append([X(i), 0.0, v, r["last"] < d - BOARD_DAYS, i])
        if pts:
            series.append((pid, name, pts))
    if len(series) < 2:
        return ""
    lo, hi = TOP_MIN, 100.0
    if zoom:
        vs = [p[2] for _, _, pts in series for p in pts]
        lo, hi = max(min(vs) / 1.2, TOP_MIN), min(max(vs) * 1.2, 100.0)
    shift = TEAM_SHIFT
    if zoom:  # spread the scale where the group starts: a low group gets a flatter (more linear) scale
        starts = sorted(pts[0][2] for _, _, pts in series)
        shift = max(TEAM_SHIFT, starts[len(starts) // 2] / 2)
    f = lambda v: math.log(v + shift)
    Y = lambda v: top + (f(v) - f(lo)) / max(f(hi) - f(lo), 1e-9) * ph
    for _, _, pts in series:
        for p in pts:
            p[1] = Y(p[2])
    if highlight is None:
        cls_of = {pid: ("up" if pts[-1][2] * CLIMB <= pts[0][2] else "down" if pts[-1][2] >= pts[0][2] * CLIMB else "flat")
                  for pid, _, pts in series}
        labeled = series
    else:
        cls_of = {pid: highlight.get(pid, "bg") for pid, _, _ in series}
        labeled = [x for x in series if x[0] in highlight]
        series = [x for x in series if x[0] not in highlight] + labeled  # highlighted lines drawn on top
    gap = 14
    ly = dict(zip((x[0] for x in labeled), _spread([x[2][0][1] for x in labeled], gap)))
    ry = dict(zip((x[0] for x in labeled), _spread([x[2][-1][1] for x in labeled], gap)))
    Hv = max(top + ph + 10, max(list(ly.values()) + list(ry.values()) + [0]) + 8)
    out = [f'<text class="hd" x="{lw}" y="12">at the draft</text>',
           f'<text class="hd" x="{W - rw}" y="12" text-anchor="end">today</text>']
    grid = [g for g in (1, 2, 5, 10, 15, 25, 35, 50, 75, 100) if lo <= g <= hi] if zoom else list(TOP_GRID) + [100]
    keep = []  # gridlines closer than 14px to the one above are dropped
    for g in grid:
        if not keep or Y(g) - Y(keep[-1]) >= 14:
            keep.append(g)
    grid = keep
    for g in grid:
        out.append(f'<line class="grid" x1="{lw}" x2="{W - rw}" y1="{Y(g):.1f}" y2="{Y(g):.1f}"/>')
    for pid, name, pts in series:
        a, b = pts[0][2], pts[-1][2]
        g = [f'<g class="p {cls_of[pid]}"><title>{e(name)}: {top_label(a)} at the draft → {top_label(b)} today</title>']
        g.append(f'<polyline class="hit" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, *_ in pts)}"/>')
        for p0, p1 in zip(pts, pts[1:]):
            g.append(f'<line class="ln{" away" if p1[3] else ""}" x1="{p0[0]:.1f}" y1="{p0[1]:.1f}" x2="{p1[0]:.1f}" y2="{p1[1]:.1f}"/>')
        if pid in ly:
            g += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5"/>' for x, y, *_ in pts]
            x0, y0, x1, y1 = pts[0][0], pts[0][1], pts[-1][0], pts[-1][1]
            g.append(f'<polyline class="lead" points="{x0 - 3:.1f},{y0:.1f} {x0 - 10:.1f},{ly[pid]:.1f} {x0 - 13:.1f},{ly[pid]:.1f}"/>'
                     f'<polyline class="lead" points="{x1 + 3:.1f},{y1:.1f} {x1 + 10:.1f},{ry[pid]:.1f} {x1 + 13:.1f},{ry[pid]:.1f}"/>')
            new_ = "" if pts[0][4] == 0 else " (new)"
            g.append(f'<text x="{x0 - 16:.1f}" y="{ly[pid] + 4:.1f}" text-anchor="end">{e(short(name))}{new_}</text>')
            g.append(f'<text x="{x1 + 16:.1f}" y="{ry[pid] + 4:.1f}">{e(short(name))}</text>')
        g.append("</g>")
        out.append("".join(g))
    for gv in grid:  # percent labels last, so no line covers them
        out.append(f'<text class="ax" x="{W - rw - 2}" y="{Y(gv) - 3:.1f}" text-anchor="end">{"top " if gv == grid[0] else ""}{gv}%</text>')
    return (f'<figure class="bumpfig"><figcaption>{e(title)}</figcaption>'
            f'<svg class="bump" viewBox="0 0 {W} {Hv:.0f}" role="img" aria-label="{e(title)}: leaderboard standing over time">'
            f'{"".join(out)}</svg></figure>')


TEAM_SHIFT = 3  # team charts: log(top% + 3), so the bottom half keeps room (a pure log squeezes it to a sliver)


def team_y(t: float, y0: float, y1: float) -> float:
    lo, hi = math.log(TOP_MIN + TEAM_SHIFT), math.log(100 + TEAM_SHIFT)
    return y0 + (math.log(t + TEAM_SHIFT) - lo) / (hi - lo) * (y1 - y0)


def team_chart(H: "History", S: Standing, team: dict, day: int, end: int, e, names: dict) -> str:
    """One team as drafted: each player's leaderboard percentile (in the role they played there) from the
    draft to today, log scale, queen in the queen color."""
    ds = _samples(day, end)
    W, Hh, l, r, t, b = 300, 200, 30, 92, 8, 10
    X = lambda i: l + (W - l - r) * i / max(len(ds) - 1, 1)
    Y = lambda v: team_y(v, t, Hh - b)
    out = []
    for g in TOP_GRID + (100,):
        out.append(f'<line class="grid" x1="{l}" x2="{W - r}" y1="{Y(g):.1f}" y2="{Y(g):.1f}"/>'
                   f'<text class="ax" x="{l - 4}" y="{Y(g) + 3:.1f}" text-anchor="end">{g}%</text>')
    lines, ends = [], []
    for pid, role in [(team["queen"], "queen")] + [(d, "drone") for d in team["drones"]]:
        if pid is None:
            continue
        pts = []
        for i, d in enumerate(ds):
            rr = H.at(pid, role, d)
            v = S.top(role, d, rr["sw"]) if rr else None
            if v is not None:
                pts.append((X(i), Y(v), v))
        if not pts:
            continue
        nm = names.get(pid, f"#{pid}")
        cls = "q" if role == "queen" else "d"
        lines.append(f'<g class="p {cls}"><title>{e(nm)} ({role}): {top_label(pts[0][2])} at the draft, {top_label(pts[-1][2])} today</title>'
                     f'<polyline class="hit" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)}"/>'
                     f'<polyline class="ln" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)}"/>'
                     f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="2.5"/>')
        ends.append((pts[-1][1], nm, len(lines) - 1))
    if not lines:
        return ""
    ys = _spread([y for y, _, _ in ends], 11)
    for (y, nm, k), ly in zip(ends, ys):
        lines[k] += f'<text x="{W - r + 6}" y="{ly + 3.5:.1f}">{e(short(nm, 13))}</text></g>'
    Hv = max(Hh, max(ys) + 8)
    return (f'<figure class="teamfig"><figcaption>{e(team["name"])}'
            + (f' <span class="muted">· {e(team["finish"])}</span>' if team.get("finish") and team["finish"] != "–" else "")
            + f'</figcaption><svg class="tchart" viewBox="0 0 {W} {Hv:.0f}" role="img" aria-label="{e(team["name"])}: percentile over time">'
            f'{"".join(out)}{"".join(lines)}</svg></figure>')


PICK_WINDOW = 2  # a pick is compared with this many picks either side of it


def pick_section(picks, H: "History", day: int, end: int, upcoming: bool, S, plink, e, pct, table,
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
        tc = (pct(t["sw"]) + S.tag(role, day, t["sw"], "then")) if t else '<span class="muted">no rating</span>'
        nc = (pct(n["sw"]) + S.tag(role, end, n["sw"], "now")) if n and (not t or n["games"] != t["games"]) else              ('<span class="muted">no games since</span>' if t else "–")
        rows.append([str(pk), str(rd), e(cap), f'<span class="wrap">{plink(pid, name) if pid is not None else e(name)}</span>',
                     tc, moved, signed(vs_neighbors(then, i)), nc, signed(vs_neighbors(now, i)),
                     strip(H, pid, role, day - 365, day, end, S) if pid is not None else ""])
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
        k = tier_of(sw, S.cuts(role, day))
        d = vs_neighbors(then, i)
        svg.append(f'<circle cx="{X(pk):.1f}" cy="{Y(sw):.1f}" r="4.5" class="t{k}"><title>Pick {pk}: {e(name)}, '
                   f'{100 * sw:.1f}%{f" ({100 * d:+.1f} vs neighbors)" if d is not None else ""}</title></circle>')
    scatter = (f'<div class="card chart"><svg class="picks" viewBox="0 0 {W} {Hh}" role="img" '
               f'aria-label="Pick number against seat win going in">{"".join(svg)}</svg></div>')
    return scatter + table_html


def picks_html(versions: dict, H: "History", day: int, end: int, S, plink, e, pct, table) -> str:
    """The "Pick order vs rating" section: one pick_section per version of the order, behind tabs when there
    are several, plus the players the versions disagree on."""
    names = list(versions)
    panes = [pick_section(versions[v], H, day, end, False, S, plink, e, pct, table) for v in names]
    intro = (f'<h2>Pick order vs rating</h2>'
             f'<p class="muted">Every drafted player in pick order, rated as a drone going into the draft. <b>Rating rank</b> is where '
             f"their seat win ranked among the drafted players with a rating (in brackets: how many spots later than that they "
             f"went, so a plus is a player taken later than their rating suggested). <b>vs neighbors</b> is their seat win minus "
             f"the average of the rated picks within {PICK_WINDOW} either side of them, in points: going in, and again with "
             f"today's ratings, which shows who outplayed their draft slot. In the chart each dot is a pick and "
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
                       (pct(r["sw"]) + S.tag("drone", day, r["sw"], "then")) if r else '<span class="muted">no rating</span>'])
    cmp_html = ""
    if rows:
        cmp_html = (f'<details class="more"><summary>Where the {len(names)} versions disagree ({len(rows)} players)</summary>'
                    + table(["Player"] + [e(v) for v in names] + ["Spread", "Seat win then"], rows, left={0})
                    + '<p class="muted">Each player\'s overall pick number in every version of the order, biggest spread '
                      "first. A dash: not picked in that version.</p></details>")
    return intro + tabs + body + cmp_html + js


def since_html(H: "History", S: Standing, pool: dict, teams: list, picks: list, day: int, end: int, e, names: dict,
               scene: dict) -> str:
    """"Since the draft": rank charts over fixed, meaningful groups of the pool, behind tabs."""
    nm = lambda pid: (pool.get(pid, {}).get("name") or names.get(pid) or f"#{pid}")
    drones = [pid for pid, p in pool.items() if not p["queen"]]
    then = {pid: H.at(pid, "drone", day) for pid in drones}
    rated = sorted((pid for pid in drones if then[pid]), key=lambda pid: -then[pid]["sw"])
    tabs = []
    if teams:
        ordered = sorted(teams, key=lambda t: (t.get("rank") is None, t.get("rank") or 0))
        figs = [f for f in (team_chart(H, S, t, day, end, e, names) for t in ordered) if f]
        if len(figs) > TEAMS_SHOWN:
            figs = figs[:TEAMS_SHOWN] + [f'</div><details class="more"><summary>The other {len(figs) - TEAMS_SHOWN} teams</summary>'
                                         '<div class="teamgrid">' + "".join(figs[TEAMS_SHOWN:]) + "</div></details><div>"]
        if figs:
            tabs.append(("Teams", '<p class="muted">Each team as drafted: where each player stood on the leaderboard '
                         "(top percent in the role they played there, log scale), every half year from the draft to today, best finish first. "
                         "The queen's line is blue.</p><div class=\"teamgrid\">" + "".join(figs) + "</div>"))
    def chart(pids, role, title, n_up=3, n_down=2):
        hl = standouts(H, pids, role, day, end, n_up, n_down)
        return bump(H, S, [(pid, nm(pid)) for pid in pids], role, day, end, e, title, highlight=hl, zoom=True)

    if len(rated) >= 12:
        half = (len(rated) + 1) // 2
        parts = []
        for label, g in (("Upper half", rated[:half]), ("Lower half", rated[half:])):
            hl = standouts(H, g, "drone", day, end, 5, 3)
            ms = {m[1]: m for m in movers(H, g, "drone", day, end)}
            items = []
            for kind, word in (("up", "Rose"), ("down", "Fell")):
                for pid in sorted((p for p, k in hl.items() if k == kind), key=lambda p: -abs(ms[p][0])):
                    gain, _, a_, b_ = ms[pid]
                    items.append(f'<li><span class="{"good" if kind == "up" else "bad"}">{word}</span> <b>{e(short(nm(pid), 40))}</b>: '
                                 f'{top_label(S.top("drone", day, a_["sw"]) or 100)} → {top_label(S.top("drone", end, b_["sw"]) or 100)} '
                                 f'<span class="muted">({100 * gain:+.1f} pts, {b_["games"] - a_["games"]} games since)</span></li>')
            lo_, hi_ = then[g[0]], then[g[-1]]
            title = f"{label} of the pool going in: {len(g)} drones, {top_label(S.top('drone', day, lo_['sw']) or 100)} to {top_label(S.top('drone', day, hi_['sw']) or 100)}"
            parts.append((f'<ul class="movers">{"".join(items)}</ul>' if items else "")
                         + bump(H, S, [(pid, nm(pid)) for pid in g], "drone", day, end, e, title, highlight=hl, zoom=True))
        tabs.insert(0, ("Risers & fallers", f'<p class="muted">The drones who changed most since the draft, in each half of the pool: '
                        f"the biggest gains and losses in seat win (points), among players with {MIN_SINCE}+ drone games since. "
                        "Grey lines are the rest of that half, for context; each chart is zoomed to its own range.</p>" + "".join(parts)))
    if picks:
        rounds = defaultdict(list)
        for pk, rd, cap, name, pid in sorted(picks):
            if pid is not None:
                rounds[rd].append(pid)
        if len(rounds) > 1:
            tabs.append(("By round", "".join(chart(ps, "drone", f"Round {rd} picks") for rd, ps in sorted(rounds.items()))))
    by_scene = defaultdict(list)
    for pid in rated:
        if scene.get(pid):
            by_scene[scene[pid]].append(pid)
    sc = sorted(((c, ps) for c, ps in by_scene.items() if len(ps) >= 3), key=lambda x: -len(x[1]))
    if sc:
        tabs.append(("By scene", "".join(chart(ps, "drone", f"{c}: {len(ps)} players") for c, ps in sc)))
    exp = sorted(rated, key=lambda pid: then[pid]["games"])
    if len(exp) >= 20:
        n = 10
        new_, vet = exp[:n], exp[-n:][::-1]
        tabs.append(("By experience", chart(new_, "drone", f"Newest: the {n} with the fewest drone games going in "
                                                          f"({then[new_[0]]['games']}–{then[new_[-1]]['games']})")
                     + chart(vet, "drone", f"Veterans: the {n} with the most drone games going in "
                                           f"({then[vet[-1]]['games']}–{then[vet[0]]['games']})")))
    queens = sorted((pid for pid, p in pool.items() if p["queen"] and H.at(pid, "queen", day)),
                    key=lambda pid: -H.at(pid, "queen", day)["sw"])
    if len(queens) >= 3:
        tabs.append(("Queens", chart(queens, "queen", f"The {len(queens)} queens, by queen rating")))
    tabs = [(k, v) for k, v in tabs if v]
    if not tabs:
        return ""
    bar = ('<div class="tabs" role="group" aria-label="Group">'
           + "".join(f'<button type="button" data-rt="{i}" aria-pressed="{str(i == 0).lower()}">{e(k)}</button>' for i, (k, _) in enumerate(tabs))
           + "</div>")
    panes = "".join(f'<div data-rt-pane="{i}"{"" if i == 0 else " hidden"}>{v}</div>' for i, (_, v) in enumerate(tabs))
    js = ("<script>document.querySelectorAll('[data-rt]').forEach((b) => b.addEventListener('click', () => {"
          "document.querySelectorAll('[data-rt]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));"
          "document.querySelectorAll('[data-rt-pane]').forEach((p) => { p.hidden = p.dataset.rtPane !== b.dataset.rt; });"
          "}));</script>")
    intro = ('<h2>Since the draft</h2><p class="muted">How the pool moved after the draft. In the line charts each line is a '
             "player's place on the whole leaderboard (top percent among established, active players), every half year from the "
             "draft (left) to today (right). <span class=\"good\">Green</span> and <span class=\"bad\">red</span> lines are the "
             f"group's biggest risers and fallers in seat win ({MIN_SINCE}+ games since); grey lines are everyone else. Dashed: "
             "not playing for a year. Hover any line to name it.</p>")
    return intro + bar + panes + js


def _compact(s: str) -> str:
    return "".join(c for c in (s or "").lower() if c.isalnum())


def pick_fixes(key: str) -> dict:
    """Hand-matched pick sheet names (data/draft_pick_matches.csv): compact name -> HiveMind id."""
    path = Path("data/draft_pick_matches.csv")
    if not path.exists():
        return {}
    return {_compact(r["player"]): int(r["user_id"]) if r["user_id"].strip().lstrip("-").isdigit() else None
            for r in csv.DictReader(open(path)) if r["key"] == key}


def pick_order_fixes(key: str) -> dict:
    """data/draft_pick_order_fixes.csv: pick number -> who was really drafted there (the pick list shows final rosters)."""
    path = Path("data/draft_pick_order_fixes.csv")
    if not path.exists():
        return {}
    return {int(r["pick"]): {"player": r["player"], "captain": r["captain"],
                             "user_id": int(r["user_id"]) if r["user_id"].strip().lstrip("-").isdigit() else None}
            for r in csv.DictReader(open(path)) if r["key"] == key}


def _surname_fits(player: str, pid: int, known: dict, strict: bool = True) -> bool:
    """A loose (first-name) match is kept only if a known name for `pid` agrees with the sheet's surname as far as both
    go: "Jason Galginaitis" fits "Jason G", "Jason Mann" doesn't fit "Jason G". Single-word sheet names always fit."""
    ws = re.sub(r"[^a-z0-9 ]", " ", player.lower()).split()
    if len(ws) < 2:
        return True
    seconds = [re.sub(r"[^a-z0-9 ]", " ", n.lower()).split()[1:2] for n in known.get(pid, ())]
    seconds = [w[0] for w in seconds if w]
    if any(w.startswith(ws[1]) or ws[1].startswith(w) for w in seconds):
        return True
    # not strict (the sheet's matcher had a single candidate): only a known, different surname rules it out
    return not strict and not seconds


_KNOWN: dict[int, set] = {}


def known_names() -> dict:
    """Every name a player is known by: current names (results/ratings.json) and aliases (results/aliases.json)."""
    if not _KNOWN:
        for p in json.load(open("results/ratings.json"))["players"]:
            _KNOWN.setdefault(p["id"], set()).add(p["name"])
        if Path("results/aliases.json").exists():
            for a in json.load(open("results/aliases.json")):
                _KNOWN.setdefault(a["id"], set()).update(x["name"] for x in a["aliases"])
    return _KNOWN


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

    S = Standing(H)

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
                key_ = _compact(r["player"])
                if key_ in fixes:  # a hand fix wins over the sheet's own match
                    pid = fixes[key_]
                else:
                    pid = int(float(r["id"])) if r["id"] else None
                    # the sheet's matcher guessed some first names among several players: keep a guess only if the surname fits
                    how = r.get("match", "")
                    if pid is not None and how.startswith(("first-name", "exact-ambiguous")) and not _surname_fits(
                            r["player"], pid, known_names(), strict="ambiguous" in how):
                        pid = None
                by_cap[r["captain"]].append((r, pid))
                if r["is_captain"] != "1" and r["pick"]:
                    picks.append((int(float(r["pick"])), int(r["round"]), r["captain"], r["player"], pid))
                if pid is not None:
                    pool[pid] = {"name": r["player"], "queen": r["is_captain"] == "1", "team": f"Team {r['captain']}",
                                 "team_key": None, "finish": "", "pick": None if r["is_captain"] == "1" else int(float(r["pick"] or 0)) or None}
            # the pick list shows the final rosters; where a player was swapped in after the draft, the pick itself
            # belongs to whoever was really drafted there (data/draft_pick_order_fixes.csv)
            swaps = pick_order_fixes(dr["key"])
            if swaps:
                picks = [(pk, rd, swaps[pk]["captain"] or cap, swaps[pk]["player"], swaps[pk]["user_id"]) if pk in swaps
                         else (pk, rd, cap, name, pid) for pk, rd, cap, name, pid in picks]
                drafted_at = {pid: pk for pk, _, _, _, pid in picks if pid is not None}
                for pid, p in pool.items():
                    if not p["queen"]:
                        p["pick"] = drafted_at.get(pid)  # None: joined after the draft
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
        then_word = "now" if upcoming else "then"

        sp_start = day - 365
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
                    cells += [f'<span title="{pct(then["lo"])}–{pct(then["hi"])}">{pct(then["sw"])}</span>'
                              + S.tag(role, day, then["sw"], then_word), str(then["games"]),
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
                        cells.append(f'<span title="{now["games"]} games">{pct(now["sw"])}</span>' + S.tag(role, end, now["sw"], "now"))
                    elif then:
                        cells.append('<span class="muted">no games since</span>')
                    else:
                        cells.append("–")
                else:
                    cells.append(e(EPOCH + timedelta(days=then["last"])) if then else "–")
                cells.append(strip(H, pid, role, sp_start, day, end, S))
                body.append(cells)
                attrs.append(' class="anchor"' if anchor else "")
            heads = ["#", "Player", "Signed up as" if upcoming else "Team"]
            heads += ["Seat win now" if upcoming else "Seat win then", "Games", "Overall", "6 mo in"]
            heads += [lab for _, lab in after] + (["Last played"] if upcoming else ["Now"])
            heads += ["Trend"]
            label = "Queens" if role == "queen" else "Drones"
            sections.append(f"<h2>{label}</h2>" + table(heads, body, left={0, 1, 2}, row_attrs=attrs))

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
                   + ("" if upcoming else "; <b>+1 yr</b> is the change over the year after, and <b>Now</b> today's rating (hover for its games)")
                   + (". The <b>Trend</b> line is the player's place on the leaderboard from a year before to today "
                      "(top percent among established, active players in the role, on a log scale so the top is spread out; "
                      "faint guides at the top 1%, 10% and 50%"
                      + ("" if upcoming else ", a dark tick at the draft")
                      + "), dashed while they hadn't played for a year; hover it for the numbers. "
                      "<b>top N%</b> next to a seat win is the same standing at that date.")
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
        pick_html = picks_html(versions, H, day, end, S, plink, e, pct, table) if versions and not upcoming else ""
        since = since_html(H, S, pool, teams, picks, day, end, e, names, scene) if not upcoming else ""
        body = "\n".join(lead + [pick_html] + sections + [explain, since, team_html])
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
