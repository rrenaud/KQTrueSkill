"""Build the static KQ ratings site (for GitHub Pages) from results/.

Pages:
  index.html                 leaderboards (queens, drones) and every tournament
  tournaments/<id>.html      the field: placing, queen, record vs expectation, links
  teams/<key>.html           roster, similar teams, the team's games, links
  players/<id>.html          ratings, aliases, every tournament team
  scenes.html                every scene: players, tournaments hosted, top finishes
  scenes/<code>.html         a scene's major and minor tournaments, top players, best finishes
  drafts.html, drafts/<key>.html   major drafts: the pool rated as of the draft, and after (site_drafts.py)
  cabinets.html              each cabinet's unknown players: how strong whoever didn't log in plays there
  changes.html               how far the last data update moved each rating (results/rating_diff.json)
  method.html                how the ratings are made and checked
  no-clutch-queens.html      write-up: queens don't throw or hero beyond their ratings

Run after export_ratings.py, export_teams.py and export_aliases.py.

    python scripts/build_site.py            # writes site/
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import random
import shutil
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path

from site_drafts import CSS as DRAFT_CSS, History, build_drafts

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kqtrueskill.scenes import HOST_SCENE  # noqa: E402  (standard library only, like this script)


OUT = Path("site")
MIN_BOARD_GAMES = 25
# the leaderboards also need play at majors in the role, so a rating made almost entirely in one local
# pool isn't ranked against everyone (locals still count toward the rating; this is only about mixing)
MIN_BOARD_MAJOR_GAMES, MIN_BOARD_MAJORS = 30, 2
# team names on player pages are cut to this many characters (the 98th percentile of tournament team
# names, so only the rare joke-length name gets an ellipsis; the full name is in the link's tooltip)
TEAM_NAME_MAX = 37
RANK_DRAWS, RANK_Q = 400, 0.8  # plausible rank: middle 80% of ranks over 400 redraws of everyone's skill
NEARBY_DAYS = 60  # rating chart hover: tournaments within this many days of the hovered day
# rating charts mark the seat win that puts a player in the top this-many percent of their role
# (among players with MIN_BOARD_GAMES+ games in the role); 50 is the median
TOP_PCTS = (1, 5, 10, 25, 50)
# familiar rivals on player pages: the same-role opponents a player met most in the last RIVAL_YEARS years,
# counting only close games (pregame win chance within 50% +- RIVAL_CLOSE) for drones; a queen meets one
# other queen per game, too few for that filter, so all queen games count
RIVAL_YEARS, RIVAL_CLOSE, RIVAL_MIN_MEET, RIVAL_SHOW, RIVAL_MIN = 3, 0.15, 2, 15, 8
SIM_NOTE = "Teams sharing two or more of this team's core players (in a quarter or more of its games), closest first."
NO_SIM_NOTE = "No other team shares two of this team's core players."
# a major draws a broad field: this many teams, with rated players from this many scenes
MAJOR_TEAMS, MAJOR_SCENES = 8, 5
TOP_FINISH = 3  # "top finish": a top-three finish (a knockout finish whose best place is 3rd or better)
MAX_MINORS_SHOWN = 10  # scene pages list this many newest minors; the rest sit behind an expander

CSS = """
:root { --bg: #fbfaf7; --fg: #1d1c1a; --muted: #6b675f; --line: #e3ded4; --panel: #ffffff;
  --accent: #8a5a00; --good: #1f7a3f; --bad: #a3322a; --blue: #2f6fd6; --gold: #c18a00;
  --s-queen: #2a78d6; --s-drone: #eb6834; --hl: rgba(193, 138, 0, 0.13);
  --sc1: #257de0; --sc2: #f47230; --sc3: #00b894; --sc4: #f2a600; --sc-other: #9a958c; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #161513; --fg: #ece8e1; --muted: #a29d93; --line: #34312c; --panel: #1f1d1a;
    --accent: #e0b057; --good: #6fcf8f; --bad: #f08a80; --blue: #7aa7f0; --gold: #e3b341;
    --s-queen: #3987e5; --s-drone: #d95926; --hl: rgba(227, 179, 65, 0.14);
    --sc1: #338ced; --sc2: #e76624; --sc3: #00a888; --sc4: #d28e05; --sc-other: #77726a; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
  font-variant-numeric: tabular-nums; }
main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 64px; display: grid; gap: 22px; }
main > *, .grid2 > * { min-width: 0; }
nav { display: flex; gap: 16px; flex-wrap: wrap; font-size: 14px; }
h1 { font-family: Georgia, "Times New Roman", serif; font-weight: 400; font-size: 30px; margin: 0; line-height: 1.2; }
h2 { font-size: 18px; font-weight: 600; margin: 8px 0 0; }
p { margin: 0; max-width: 72ch; }
a { color: inherit; text-decoration: underline; text-decoration-color: var(--line); text-underline-offset: 3px; }
a:hover { text-decoration-color: currentColor; }
.muted { color: var(--muted); font-size: 13px; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { padding: 6px 10px; border-bottom: 1px solid var(--line); text-align: right; white-space: nowrap; }
th { font-weight: 600; color: var(--muted); font-size: 12px; }
th:first-child, td:first-child, .l { text-align: left; }
td.w { white-space: normal; min-width: 18ch; text-align: left; }
.good { color: var(--good); } .bad { color: var(--bad); }
.pill { display: inline-block; padding: 0 6px; border-radius: 999px; font-size: 12px; border: 1px solid var(--line); }
.blue { border-color: var(--blue); } .gold { border-color: var(--gold); }
.links { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 14px; }
.grid2 { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); }
.grid2[hidden] { display: none; }
.stats { display: flex; flex-wrap: wrap; gap: 10px 28px; }
.stat b { display: block; font-size: 22px; font-weight: 500; }
.dropped { border-color: var(--bad); }
.find { display: inline-flex; gap: 8px; align-items: center; flex-wrap: wrap; font-weight: 600; }
.find input { font: inherit; font-weight: 400; padding: 4px 10px; border: 1px solid var(--line); border-radius: 6px;
  background: var(--bg); color: var(--fg); min-width: 16em; max-width: 100%; }
.split { font-size: 14px; }
.dropped-head { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; }
.dropped-head > b { font-size: 44px; line-height: 1; font-weight: 600; color: var(--bad); }
.dropped-head span { max-width: 60ch; }
.meter { height: 10px; border-radius: 5px; background: var(--bad); overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--good); border-right: 2px solid var(--panel); }
input[type=search] { font: inherit; padding: 6px 10px; border: 1px solid var(--line); border-radius: 6px; background: var(--panel); color: var(--fg); width: min(100%, 20em); }
.queen { font-weight: 600; }
.chart { padding: 8px 4px 4px; }
.games { display: grid; gap: 8px; }
.games details { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; }
.games summary { padding: 8px 12px; cursor: pointer; }
.games details .card { border: 0; border-top: 1px solid var(--line); border-radius: 0; }
.doc { display: grid; gap: 14px; max-width: 860px; }
.doc h2 { font-size: 21px; margin-top: 18px; } .doc h3 { font-size: 16px; margin: 6px 0 0; }
.doc p, .doc li { max-width: 76ch; } .doc ul, .doc ol { margin: 0; padding-left: 22px; display: grid; gap: 6px; }
.doc .lede { font-size: 17px; color: var(--muted); }
.doc .toc { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 14px; }
.doc code { font-size: 13px; background: var(--panel); border: 1px solid var(--line); border-radius: 4px; padding: 0 4px; }
tr.inrange td { background: var(--hl); }
tr.focus td { box-shadow: inset 0 1px var(--accent), inset 0 -1px var(--accent); }
.rankhint { min-height: 1.5em; }
.chart .top10 { width: 100%; min-width: 640px; height: 540px; }
.chart .who { display: flex; flex-wrap: wrap; gap: 6px; padding: 6px 8px 4px; font-size: 13px; align-items: center; }
.chart .who button { font: inherit; display: inline-flex; align-items: center; gap: 5px; padding: 1px 9px; border: 1px solid var(--line); border-radius: 999px; background: none; color: var(--fg); cursor: pointer; }
.chart .who button i { width: 8px; height: 8px; border-radius: 50%; }
.chart .who button[aria-pressed="true"] { background: var(--hl); font-weight: 600; }
.tabs { display: inline-flex; border: 1px solid var(--line); border-radius: 6px; overflow: hidden; }
.tabs button { font: inherit; font-size: 14px; border: 0; background: transparent; color: var(--fg); padding: 4px 14px; cursor: pointer; }
.tabs button[aria-pressed="true"] { background: var(--fg); color: var(--bg); }
.note { padding: 14px 16px; display: grid; gap: 8px; }
.note h2 { margin: 0; }
details.explain > summary { cursor: pointer; }
details.explain > summary h2 { display: inline; }
.chart .plot { width: 100%; min-width: 560px; height: 260px; }
.chart .kicker { padding: 0 8px 2px; }
.chart .marks { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding: 0 8px 4px; font-size: 12px; color: var(--muted); }
.chart .marks button { font: inherit; padding: 1px 8px; border: 1px solid var(--line); border-radius: 999px; background: none; color: inherit; cursor: pointer; }
.chart .marks button[aria-pressed="true"] { background: var(--line); color: var(--fg); }
.tag { display: inline-block; padding: 0 6px; border-radius: 4px; font-size: 12px; background: var(--line); color: var(--fg); }
.tag.major { background: var(--accent); color: var(--bg); }
.kicker { font-size: 12px; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.scenes svg { display: block; width: 100%; min-width: 560px; height: auto; }
.scenes svg text { font-size: 11px; fill: var(--muted); }
.scenes svg .col:hover rect.hit { fill: var(--hl); }
.scenes .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; padding: 4px 8px 6px; font-size: 13px; }
.scenes .legend i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
details.more > summary { cursor: pointer; color: var(--muted); font-size: 14px; }
.dbg { border-top: 1px solid var(--line); padding-top: 10px; display: grid; gap: 4px; font-size: 14px; }
.dbg ul { margin: 0; padding-left: 20px; }
details.more[open] > summary { margin-bottom: 8px; }
.names { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 14px; }
.mu-sides { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); }
.mu-side { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 12px 14px; display: grid; gap: 8px; border-top: 4px solid var(--blue); }
.mu-side[data-side="gold"] { border-top-color: var(--gold); }
.mu-side header { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.mu-label { font-weight: 600; font-size: 17px; }
.mu-side button, .mu-actions button { font: inherit; font-size: 13px; padding: 2px 10px; border: 1px solid var(--line); border-radius: 6px; background: none; color: var(--fg); cursor: pointer; }
.mu-side button:hover, .mu-actions button:hover { border-color: var(--muted); }
.mu-field { position: relative; min-width: 0; }
.mu-field input { font: inherit; width: 100%; padding: 5px 9px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--fg); }
.mu-field input:focus { outline: 2px solid var(--accent); outline-offset: -1px; }
.mu-slot { display: grid; grid-template-columns: 4.2em minmax(0, 1fr) 11.5em; gap: 8px; align-items: center; }
.mu-slot .role { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }
.mu-slot.queen .role { color: var(--s-queen); font-weight: 600; }
.mu-info { font-size: 14px; text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mu-list { position: absolute; z-index: 10; left: 0; right: 0; top: 100%; margin: 2px 0 0; padding: 4px 0; list-style: none; background: var(--panel);
  border: 1px solid var(--line); border-radius: 6px; box-shadow: 0 6px 18px rgba(0,0,0,.18); max-height: 320px; overflow-y: auto; }
.mu-list li { padding: 4px 10px; cursor: pointer; font-size: 14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.mu-list li.on { background: var(--hl); }
.mu-result { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 14px 16px; display: grid; gap: 10px; }
.mu-head { display: flex; justify-content: space-between; gap: 8px; }
.mu-row { display: grid; grid-template-columns: 4.5em 1fr 4.5em; gap: 12px; align-items: center; }
.mu-p { font-size: 20px; font-weight: 500; } .mu-p.gold-t { text-align: right; }
.mu-row.big .mu-p { font-size: 34px; font-family: Georgia, "Times New Roman", serif; }
.mu-fmt { font-size: 12px; color: var(--muted); text-align: center; text-transform: uppercase; letter-spacing: .06em; }
.mu-bar { display: flex; height: 12px; border-radius: 999px; overflow: hidden; background: var(--gold); }
.mu-row.big .mu-bar { height: 18px; }
.mu-bar .b { background: var(--blue); border-right: 2px solid var(--panel); }
.mu-bar .g { flex: 1; }
.blue-t { color: var(--blue); } .gold-t { color: var(--gold); }
.mu-scores { display: grid; gap: 4px; max-width: 520px; }
.mu-sc { display: grid; grid-template-columns: 3em 1fr 3.5em; gap: 8px; align-items: center; font-size: 14px; }
.mu-sc-bar { height: 12px; border-radius: 3px; min-width: 2px; } .mu-sc-bar.blue { background: var(--blue); } .mu-sc-bar.gold { background: var(--gold); }
.mu-sc-v { text-align: right; }
#matchup { display: grid; gap: 14px; }
.mu-actions { display: flex; gap: 8px 12px; flex-wrap: wrap; align-items: center; }
.mu-time { display: inline-flex; gap: 6px; align-items: center; font-size: 14px; cursor: pointer; }
.mu-date { display: flex; gap: 8px; align-items: center; } .mu-date[hidden] { display: none; }
.mu-date input { font: inherit; font-size: 13px; padding: 2px 6px; border: 1px solid var(--line); border-radius: 6px; background: var(--bg); color: var(--fg); }
@media (max-width: 520px) { .mu-slot { grid-template-columns: 3.6em minmax(0, 1fr); } .mu-info { grid-column: 2; text-align: left; } }
"""

CHART_JS = """
document.querySelectorAll('.chart .plot').forEach((el) => {
  if (!window.Plotly) return;
  const blob = JSON.parse(el.parentElement.querySelector('script').textContent);
  const series = blob.series, fin = blob.fin || [];
  // per day played: the player's tournament finishes within NEARBY_DAYS days (nearest four, in date order)
  const near = {d: [], t: []};
  if (fin.length) for (const d of [...new Set(series.flatMap((s) => s.d))].sort()) {
    const t = +new Date(d), close = fin.map(([fd, txt]) => [Math.abs(+new Date(fd) - t) / 864e5, fd, txt])
      .filter(([gap]) => gap <= NEARBY_DAYS).sort((a, b) => a[0] - b[0]).slice(0, 4).sort((a, b) => (a[1] < b[1] ? -1 : 1));
    near.d.push(d); near.t.push(close.map((c) => c[2]).join('<br>') || 'none');
  }
  const css = getComputedStyle(document.documentElement), v = (n) => css.getPropertyValue(n).trim();
  const traces = [];
  const seriesIdx = [];
  for (const s of series) {
    const c = v('--s-' + s.role);
    seriesIdx.push(traces.length + 2);
    traces.push({x: s.d, y: s.hi, mode: 'lines', line: {width: 0, shape: 'hv'}, hoverinfo: 'skip', showlegend: false},
      {x: s.d, y: s.lo, mode: 'lines', line: {width: 0, shape: 'hv'}, fill: 'tonexty', fillcolor: c + '26', hoverinfo: 'skip', showlegend: false},
      {x: s.d, y: s.sw, mode: 'lines', name: s.label, line: {color: c, width: 2, shape: 'hv'},
       customdata: s.d.map((_, i) => [s.lo[i], s.hi[i], s.g[i], s.ev[i] ? ' · ' + s.ev[i] : '', '']),
       hovertemplate: '%{y:.1%} (%{customdata[0]:.1%}–%{customdata[1]:.1%}) · %{customdata[2]} games%{customdata[3]}%{customdata[4]}<extra>' + s.label + '</extra>'});
  }
  // tournament finishes near the hovered day, as one more row of the unified hover (an invisible trace)
  const yLow = Math.min(...series.flatMap((s) => s.lo));
  if (near.d.length) traces.push({x: near.d, y: near.d.map(() => yLow), mode: 'markers', marker: {opacity: 0},
    showlegend: false, customdata: near.t, hovertemplate: '<b>Finishes within NEARBY_DAYS days</b><br>%{customdata}<extra></extra>'});
  // hide stretches of 6+ months with no games, so the axis spans only the player's playing periods
  const days = [...new Set(series.flatMap((s) => s.d))].sort();
  const breaks = [];
  for (let i = 1; i < days.length; i++) {
    const a = new Date(days[i - 1]), b = new Date(days[i]);
    if (b - a > 182 * 864e5) breaks.push({bounds: [new Date(+a + 30 * 864e5).toISOString().slice(0, 10), new Date(+b - 30 * 864e5).toISOString().slice(0, 10)]});
  }
  // year ticks, skipping years inside a cut-out gap and any that would crowd the previous tick
  const t0 = new Date(days[0]), t1 = new Date(days[days.length - 1]);
  const cut = breaks.map((b) => b.bounds.map((x) => new Date(x)));
  const shown = (t) => t - t0 - cut.reduce((a, [p, q]) => a + Math.max(0, Math.min(t, q) - p), 0);
  const span = shown(t1), ticks = [];
  for (let y = t0.getUTCFullYear() + 1; y <= t1.getUTCFullYear(); y++) {
    let t = new Date(Date.UTC(y, 0, 1));
    const gap = cut.find(([p, q]) => t > p && t < q);
    if (gap) t = gap[1];  // New Year falls in a gap: tick where play resumes, labelled with that year
    if (t > t1 || (ticks.length && t.getUTCFullYear() === new Date(ticks[ticks.length - 1]).getUTCFullYear())) continue;
    if (ticks.length && shown(t) - shown(new Date(ticks[ticks.length - 1])) < 0.06 * span) {
      if (gap) ticks.pop(); else continue;  // a year that resumes after a gap wins over a crowded earlier tick
    }
    ticks.push(t.toISOString().slice(0, 10));
  }
  // fewer than three years shown: let plotly place month ticks instead
  const xticks = ticks.length >= 3 ? {tickvals: ticks, tickformat: '%Y'} : {nticks: 5, tickformat: '%b %Y'};
  // one faint dotted line: the next percentile cutoff above the player's current seat win (top 1%, 5%, ...
  // of established players in the role, among all players or the player's scene; the buttons switch),
  // or the top cutoff once they are past all of them. The cutoff is as it stood at each month end, so the
  // line moves as the field gets stronger or weaker.
  // cutoffs come from one shared file (marks.json, a few KB, cached across pages): month ends, then per
  // role and label a step list [month index, seat win per mille, ...] holding only the changes
  const LABELS = ['Top 1%', 'Top 5%', 'Top 10%', 'Top 25%', 'Median'];
  // per series, two lines: the next band's cutoff above the player's current seat win ("Next: top 10% of
  // queens") and the floor of the band they are in now ("Now in: top 25% of queens"; none below the median).
  // In the top band there is no next line, just its floor.
  const markTraces = (M, key) => series.map((s) => {
    const none = {lines: [], perDay: s.d.map(() => '')};
    const rec = M && (key === 'scene' ? (M.scene[blob.scene] || {}) : M.global)[s.role];
    if (!rec) return none;
    const steps = (lab) => { const st = rec[lab] || [], out = new Array(M.d.length).fill(null);
      for (let k = 0; k < st.length; k += 2) out.fill(st[k + 1] == null ? null : st[k + 1] / 1000, st[k], st[k + 2] ?? M.d.length);
      return out; };
    const lastDay = s.d[s.d.length - 1], at = Math.max(0, M.d.filter((d) => d <= lastDay).length - 1);
    const cuts = LABELS.map((lab) => [lab, steps(lab)]).filter(([, ys]) => ys[at] != null);
    if (!cuts.length) return none;
    const now = s.sw[s.sw.length - 1];
    const above = cuts.filter(([, ys]) => ys[at] > now), below = cuts.filter(([, ys]) => ys[at] <= now);
    // a rank, in words, so it doesn't read as another win percentage (the axis gives the seat win)
    const band = (label) => (label === 'Median' ? 'top half' : label.toLowerCase())
      + ' of ' + (key === 'scene' ? blob.scene + ' ' : '') + s.role + 's';
    const picks = [];
    if (above.length) picks.push({cut: above[above.length - 1], text: 'Next: ', up: true, color: v('--accent')});
    if (below.length) picks.push({cut: below[0], text: 'Now in: ', up: false, color: v('--muted')});
    // the chart's span, a month either side
    const lo = new Date(+new Date(s.d[0]) - 31 * 864e5).toISOString().slice(0, 10);
    const hi = new Date(+new Date(lastDay) + 31 * 864e5).toISOString().slice(0, 10);
    const idx = M.d.map((d, i) => i).filter((i) => M.d[i] >= lo && M.d[i] <= hi);
    const lines = picks.map(({cut: [label, ys], text, up, color}) => ({
      x: idx.map((i) => M.d[i]), y: idx.map((i) => ys[i]), name: text + band(label), color, label, ys,
      // the next band's label sits above its line, the floor's below, so the two never print on each other
      annotation: {xref: 'paper', x: 1, xanchor: 'right', yref: 'y', y: ys[at], yshift: up ? 8 : -8, showarrow: false,
                   bgcolor: v('--panel'), borderpad: 2, text: text + band(label), font: {size: 10, color}}}));
    // the cutoffs as they stood on each day played (latest month end before it), for the player's hover row
    const perDay = s.d.map((d) => { const j = M.d.filter((md) => md < d).length - 1;
      return lines.map((l) => j >= 0 && l.ys[j] != null ? `<br>${band(l.label)} cutoff then: ${(100 * l.ys[j]).toFixed(1)}%` : '').join(''); });
    return {lines, perDay};
  });
  const markIdx = series.flatMap((_, k) => [traces.length + 2 * k, traces.length + 2 * k + 1]);
  series.forEach(() => traces.push(...[0, 1].map(() => ({x: [], y: [], mode: 'lines', showlegend: false, opacity: 0.75,
    hoverinfo: 'skip', line: {color: v('--accent'), width: 1.5, dash: 'dash', shape: 'hv'}}))));
  Plotly.newPlot(el, traces, {
    // no drag-to-zoom: a drag or swipe over the chart should scroll the page, and taps just show the hover
    margin: {l: 60, r: 12, t: series.length > 1 ? 28 : 8, b: 28}, hovermode: 'x unified', hoverdistance: -1, dragmode: false,
    paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {family: 'system-ui, sans-serif', size: 12, color: v('--muted')},
    hoverlabel: {bgcolor: v('--panel'), bordercolor: v('--line'), font: {color: v('--fg')}},
    showlegend: series.length > 1, legend: {orientation: 'h', x: 0, y: 1.12, traceorder: 'normal'},
    xaxis: {showgrid: false, ...xticks, tickangle: 0, ticks: '', zeroline: false, rangebreaks: breaks, range: [days[0], days[days.length - 1]], fixedrange: true},
    yaxis: {title: {text: 'Seat win', standoff: 6}, tickformat: '.0%', gridcolor: v('--line'), griddash: 'dot', nticks: 5, zeroline: false, fixedrange: true},
  }, {displayModeBar: false, responsive: true, scrollZoom: false, doubleClick: false});
  const buttons = [...el.parentElement.querySelectorAll('.marks button')];
  const showMarks = (M, key) => {
    const ms = markTraces(M, key);
    const ls = ms.flatMap((m) => [0, 1].map((k) => m.lines[k] || {x: [], y: [], name: '', color: v('--accent')}));
    Plotly.restyle(el, {x: ls.map((l) => l.x), y: ls.map((l) => l.y), name: ls.map((l) => l.name), 'line.color': ls.map((l) => l.color)}, markIdx);
    Plotly.restyle(el, {customdata: series.map((s, k) => s.d.map((_, i) => [s.lo[i], s.hi[i], s.g[i], s.ev[i] ? ' · ' + s.ev[i] : '', ms[k].perDay[i]]))}, seriesIdx);
    Plotly.relayout(el, {annotations: ms.flatMap((m) => m.lines.map((l) => l.annotation))});
  };
  (window.kqMarks ||= fetch(el.dataset.marks).then((r) => r.json()).catch(() => null)).then((M) => {
    if (!M) return;
    showMarks(M, 'global');
    for (const b of buttons) b.addEventListener('click', () => {
      buttons.forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      showMarks(M, b.dataset.m);
    });
  });
});
""".replace("NEARBY_DAYS", str(NEARBY_DAYS))

RANK_JS = """
// ranked tables: hovering (or tapping) a row shades the rows where that player plausibly ranks
document.querySelectorAll('table.ranked').forEach((tb) => {
  const rows = [...tb.tBodies[0].rows], hint = document.getElementById(tb.dataset.hint);
  const clear = () => { rows.forEach((x) => x.classList.remove('inrange', 'focus')); if (hint) hint.textContent = hint.dataset.idle; };
  rows.forEach((r, i) => r.addEventListener('mouseenter', () => {
    const lo = +r.dataset.lo, hi = +r.dataset.hi;
    rows.forEach((x, j) => { x.classList.toggle('inrange', j + 1 >= lo && j + 1 <= hi); x.classList.toggle('focus', x === r); });
    if (hint) hint.textContent = `${r.dataset.name} is #${i + 1}; plausibly ` + (lo === hi ? `#${lo}` : `#${lo} to #${hi}`)
      + (hi > rows.length ? ` (the table shows the top ${rows.length})` : '') + '.';
  }));
  tb.addEventListener('mouseleave', clear);
});
// leaderboard scope: active (played in the past year) or all time
document.querySelectorAll('[data-scope]').forEach((b) => b.addEventListener('click', () => {
  document.querySelectorAll('[data-scope]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  document.querySelectorAll('[data-board]').forEach((g) => { g.hidden = g.dataset.board !== b.dataset.scope; });
}));
"""

DEBUG_JS = """
// a link to a player's #data-debug opens it; the "find your games" box goes to a player's data debug
(function () {
  if (location.hash === "#data-debug") { const d = document.getElementById("data-debug"); if (d) d.open = true; }
  document.querySelectorAll("input.find-player").forEach(inp => {
    const go = () => { const m = /#(-?\\d+)$/.exec(inp.value.trim()); if (m) location.href = inp.dataset.base + "players/" + m[1] + ".html#data-debug"; };
    inp.addEventListener("change", go);
    inp.addEventListener("keydown", ev => { if (ev.key === "Enter") go(); });
  });
})();
"""

TOP10_JS = """
// Top 5 over time: every qualifying player on one shared rank axis, so lines cross where one passed another.
// The line is the player's expected rank; highlighting a player (hover, tap, or the name buttons) fades the
// others and shows that player's band of plausible ranks. Data: scripts/export_rank_history.py via build_site.py.
document.querySelectorAll('.chart .top10').forEach((el) => {
  if (!window.Plotly) return;
  const all = JSON.parse(el.parentElement.querySelector('script').textContent);
  const keys = el.parentElement.querySelector('.who');
  const css = getComputedStyle(document.documentElement), v = (n) => css.getPropertyValue(n).trim();
  const rgba = (hex, a) => { const n = parseInt(hex.replace('#', ''), 16); return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`; };
  const dark = matchMedia('(prefers-color-scheme: dark)').matches;
  const PAL = dark ? ['#5b9bf0', '#f08a4b', '#4cc38a', '#e05a5a', '#a68af0', '#d9b23c', '#45c4c4', '#e889c0', '#b8946a', '#9aa5b1']
                   : ['#2a6fd6', '#e8731f', '#1f9e5a', '#cc3333', '#7a4fd6', '#b08a00', '#1f9a9a', '#d0559b', '#8c6239', '#6b7785'];
  const L = Math.log10, esc = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  let role = 'queen', pinned = new Set();
  const draw = () => {
    const d = all[role], ps = d.players, clip = d.clip;
    // colours: greedy, so players whose careers overlap never share one
    const span = ps.map((p) => [d.x[p.m[0]], d.x[p.m[p.m.length - 1]]]), col = [];
    ps.forEach((p, k) => {
      const used = new Set(ps.slice(0, k).map((_, j) => j).filter((j) => span[j][0] <= span[k][1] + 3 && span[k][0] <= span[j][1] + 3).map((j) => col[j]));
      col.push(PAL.find((c) => !used.has(c)) || PAL[k % PAL.length]);
    });
    const traces = [], owner = [], kind = [], notes = [], noteOwner = [];
    ps.forEach((p, k) => {
      // runs of consecutive pool months where the player was in the race: a 10%+ chance of the top 5
      const runs = [];
      let prev = -2;
      p.m.forEach((m, i) => {
        if (p.pk[i] < d.race) return;
        if (prev === i - 1 && d.idx[m] === d.idx[p.m[prev]] + 1 && !d.cut.includes(m)) runs[runs.length - 1].push(i); else runs.push([i]);
        prev = i;
      });
      runs.splice(0, runs.length, ...runs.filter((run) => run.length >= 2));  // a lone month in the race is a blip
      const c = (r) => Math.min(r, clip);
      // drawn line: expected rank smoothed over neighbouring months (1-2-1 on the log scale) within a run,
      // so month-to-month wobble doesn't read as passing; the hover keeps each month's own numbers
      const smooth = (run, f = (t) => p.er[t]) => run.map((i, j) => {
        const w = [[run[j - 1], 1], [i, 2], [run[j + 1], 1]].filter(([t]) => t !== undefined);
        return Math.exp(w.reduce((a, [t, wt]) => a + wt * Math.log(f(t)), 0) / w.reduce((a, [, wt]) => a + wt, 0));
      });
      runs.forEach((run) => {
        const xs = run.length > 1 ? run.map((i) => d.x[p.m[i]]) : [d.x[p.m[run[0]]] - 0.35, d.x[p.m[run[0]]] + 0.35];
        const at = (j) => { const y = smooth(run, (t) => p.q[t][j]).map(c); return run.length > 1 ? y : [y[0], y[0]]; };
        [[0, 8, 0.12], [2, 6, 0.22]].forEach(([lo, hi, a]) => {
          traces.push({x: [...xs, ...xs.slice().reverse()], y: [...at(hi), ...at(lo).reverse()],
            fill: 'toself', fillcolor: rgba(col[k], a), line: {width: 0}, mode: 'lines', hoverinfo: 'skip', visible: false});
          owner.push(k); kind.push('band');
        });
      });
      runs.forEach((run) => {
        const xs = run.map((i) => d.x[p.m[i]]);
        traces.push({x: xs, y: smooth(run).map((r) => (r > clip ? null : r)), mode: run.length > 1 ? 'lines' : 'markers',
          line: {color: col[k], width: 2.2}, marker: {color: col[k], size: 6},
          customdata: run.map((i) => [d.label[p.m[i]], p.er[i], Math.round(p.q[i][2]), Math.round(p.q[i][6]), Math.round(p.q[i][0]),
            Math.round(p.q[i][8]), p.pk[i], p.p1[i], p.sw[i], p.g[i], d.pool[d.idx[p.m[i]]]]),
          hovertemplate: '<b>' + esc(p.name) + '</b> · %{customdata[0]}<br>Expected rank %{customdata[1]:.1f} of %{customdata[10]}'
            + '<br>Half the time %{customdata[2]}–%{customdata[3]}, 9 in 10 %{customdata[4]}–%{customdata[5]}'
            + '<br>Top ' + d.k + ' %{customdata[6]:.0%} · #1 %{customdata[7]:.0%}<br>Seat win %{customdata[8]:.1%} · %{customdata[9]:,} games<extra></extra>'});
        owner.push(k); kind.push('line');
        // name at the end of each stretch of 6+ months, so lines can be read without a legend
        const last = run[run.length - 1], yl = smooth(run)[run.length - 1];
        if (run.length >= 6 && yl <= clip) {
          noteOwner.push(k);
          notes.push({x: d.x[p.m[last]], y: L(yl), xanchor: 'left', xshift: 5, showarrow: false, text: esc(p.name),
            font: {size: 11, color: col[k]}, bgcolor: rgba(v('--panel'), 0.7)});
        }
      });
    });
    d.gaps.forEach(([x0, x1, label]) => { noteOwner.push(-1); notes.push({xref: 'x', yref: 'paper', x: (x0 + x1) / 2, y: 1, yanchor: 'bottom', yshift: 2,
      showarrow: false, text: label, font: {size: 10, color: v('--muted')}}); });
    Plotly.newPlot(el, traces, {
      annotations: notes, showlegend: false, hovermode: 'closest', dragmode: false,
      margin: {l: 34, r: 96, t: 22, b: 28}, paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
      font: {family: 'system-ui, sans-serif', size: 12, color: v('--muted')},
      hoverlabel: {bgcolor: v('--panel'), bordercolor: v('--line'), font: {color: v('--fg')}},
      shapes: [{type: 'rect', xref: 'paper', x0: 0, x1: 1, y0: L(0.75), y1: L(d.k + 0.5), fillcolor: v('--hl'), line: {width: 0}, layer: 'below'},
        ...d.gaps.map(([x0, x1]) => ({type: 'rect', xref: 'x', yref: 'paper', x0, x1, y0: 0, y1: 1, fillcolor: v('--line'), opacity: 0.6, line: {width: 0}, layer: 'below'}))],
      xaxis: {range: [d.xrange[0], d.xrange[1] + 1], tickvals: d.ticks.map((t) => t[0]), ticktext: d.ticks.map((t) => t[1]),
              showgrid: true, gridcolor: v('--line'), zeroline: false, fixedrange: true, ticks: ''},
      yaxis: {type: 'log', range: [L(clip), L(0.75)], tickvals: [1, 2, 3, 4, 5, 7, 10, 15, 20].filter((t) => t < clip),
              showgrid: true, gridcolor: v('--line'), zeroline: false, fixedrange: true, title: {text: 'Rank', standoff: 4}},
    }, {displayModeBar: false, responsive: true, scrollZoom: false, doubleClick: false});
    // highlight: the hovered player, or else the pinned ones; others fade, highlighted players show their bands
    const focus = (hover) => {
      const on = hover >= 0 ? new Set([...pinned, hover]) : pinned;
      Plotly.restyle(el, {opacity: owner.map((k, i) => (kind[i] === 'band' ? 1 : !on.size || on.has(k) ? 1 : 0.13)),
                          visible: owner.map((k, i) => kind[i] === 'line' || on.has(k))});
      const upd = {};
      noteOwner.forEach((k, i) => { if (k >= 0) upd[`annotations[${i}].opacity`] = !on.size || on.has(k) ? 1 : 0.2; });
      Plotly.relayout(el, upd);
      keys.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(pinned.has(+b.dataset.k))));
    };
    el.on('plotly_hover', (ev) => focus(owner[ev.points[0].curveNumber]));
    el.on('plotly_unhover', () => focus(-1));
    el.on('plotly_click', (ev) => { const k = owner[ev.points[0].curveNumber]; pinned.has(k) ? pinned.delete(k) : pinned.add(k); focus(-1); });
    keys.innerHTML = ps.map((p, k) => `<button type="button" data-k="${k}" aria-pressed="false" style="border-color:${col[k]}"><i style="background:${col[k]}"></i>${esc(p.name)}</button>`).join('')
      + ' <a href="#" data-clear>clear</a>';
    keys.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
      const k = +b.dataset.k; pinned.has(k) ? pinned.delete(k) : pinned.add(k); focus(-1);
    }));
    keys.querySelector('[data-clear]').addEventListener('click', (ev) => { ev.preventDefault(); pinned.clear(); focus(-1); });
    if (pinned.size) focus(-1);
  };
  document.querySelectorAll('[data-top10]').forEach((b) => b.addEventListener('click', () => {
    role = b.dataset.top10; pinned = new Set();
    document.querySelectorAll('[data-top10]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    draw();
  }));
  draw();
});
"""

FILTER_JS = """
document.querySelectorAll('input[data-filter]').forEach((inp) => {
  const rows = [...document.querySelectorAll(inp.dataset.filter + ' tbody tr')];
  inp.addEventListener('input', () => {
    const q = inp.value.trim().toLowerCase();
    rows.forEach((r) => { r.hidden = q && !r.textContent.toLowerCase().includes(q); });
  });
});
"""


def clip(name, n: int = TEAM_NAME_MAX) -> str:
    name = "" if name is None else str(name)
    return name if len(name) <= n else name[: n - 1].rstrip() + "…"


def e(x) -> str:
    return escape("" if x is None else str(x))


def pct(x) -> str:
    return "–" if x is None else f"{100 * float(x):.1f}%"


def ordinal(n) -> str:
    if n is None:
        return ""
    n = int(n)
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


def place_of(place, n_teams) -> str:
    """"3rd / 30": a top-three place over the number of teams in the tournament."""
    if place is None:
        return ""
    return f"{ordinal(place)} / {n_teams}" if n_teams else ordinal(place)


def finish_of(t: dict) -> str:
    """"5th–6th / 28": a team's knockout finish over the number of teams in the tournament
    ("Groups" when it didn't reach the knockout bracket); else its top-three place."""
    f = t.get("finish")
    if f:
        return f"{f['label']} / {t['n_teams']}" if t.get("n_teams") else f["label"]
    return place_of(t.get("place"), t.get("n_teams"))


def finish_key(t: dict) -> int:
    f = t.get("finish")
    return f["first"] if f and "first" in f else (t["place"] or 999) if not f else 500


def scene_file(code: str) -> str:
    return "".join(c for c in code.lower() if c.isalnum()) or "x"


def finish_rank(t: dict):
    """Best place a team's finish allows (1 for a winner, 5 for "5th–8th"); None if it went out in groups or is unknown."""
    f = t.get("finish")
    if f:
        return f.get("first")
    return t.get("place")


def team_file(key: str) -> str:
    return key if key.isdigit() else "x" + hashlib.md5(key.encode()).hexdigest()[:10]


def page(title: str, body: str, depth: int, updated: str) -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · KQ Ratings</title><link rel="stylesheet" href="{up}style.css"></head>
<body><main>
<nav><a href="{up}index.html">KQ Ratings</a><a href="{up}index.html#tournaments">Tournaments</a><a href="{up}top10.html">Top 5 over time</a><a href="{up}scenes.html">Scenes</a><a href="{up}cabinets.html">Cabinets</a><a href="{up}drafts.html">Drafts</a><a href="{up}matchup.html">Matchup Win% Calculator</a><a href="{up}method.html">How it works</a></nav>
{body}
<p class="muted">Data from HiveMind (kqhivemind.com) through {e(updated)}. Tournament lineups are inferred from rosters unless all ten players signed in, so a seat can be wrong.</p>
</main><script src="{up}site.js"></script></body></html>
"""


PLOTLY = "https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@2.35.2/plotly-basic.min.js"


SCENE_SLOTS = ["var(--sc1)", "var(--sc2)", "var(--sc3)", "var(--sc4)"]  # then var(--sc-other)


def scene_summary(h: dict) -> str:
    """One brief line: a mover's scenes with dates ("NYC until 2024-01, then SF"), else the scenes they play in
    at home with a tenth or more of their days ("CHI / PDX")."""
    line = h["timeline"]
    if len(line) > 1:
        return ", then ".join(e(sc) + (f" until {e(line[i + 1][0][:7])}" if i + 1 < len(line) else "")
                              for i, (_, sc) in enumerate(line))
    total = {sc: sum(v) for sc, v in h["days"].items() if sum(v)}
    n = sum(total.values()) or 1
    main = [sc for sc in sorted(total, key=lambda sc: -total[sc]) if total[sc] >= 0.1 * n][:3]
    if line and line[-1][1] not in main:
        main.insert(0, line[-1][1])
    return " / ".join(e(sc) for sc in main)


def scene_chart(h: dict) -> str:
    """A multi-scene player's home play by scene, quarter by quarter (stacked bars; majors on top, faint),
    over a strip of the scene the timeline gives them (results/scene_history.json, scripts/export_scene_history.py)."""
    qs, trav, line = h["quarters"], h.get("travel") or [0] * len(h["quarters"]), h["timeline"]
    days = {**{sc: [0] * len(qs) for _, sc in line}, **h["days"]}  # a timeline scene can come from the HiveMind profile alone
    total = {sc: sum(v) for sc, v in days.items()}
    order = sorted({sc for _, sc in line}, key=lambda sc: -total.get(sc, 0))
    order += [sc for sc in sorted(total, key=lambda sc: -total[sc]) if sc not in order]
    color = {sc: SCENE_SLOTS[i] if i < len(SCENE_SLOTS) else "var(--sc-other)" for i, sc in enumerate(order)}
    W, top, plot_h, left, right = 720, 8, 110, 30, 8
    strip_y = top + plot_h + 22
    H = strip_y + 34
    n = len(qs)
    step = (W - left - right) / n
    bw = max(3.0, min(22.0, step - 3))
    ymax = max(sum(days[sc][i] for sc in days) + trav[i] for i in range(n)) or 1
    k = plot_h / ymax
    base = top + plot_h

    def x0(i):
        return left + i * step + (step - bw) / 2

    parts = []
    # recessive grid: a baseline and one line at the max
    parts.append(f'<line x1="{left}" x2="{W - right}" y1="{base}" y2="{base}" stroke="var(--line)"/>')
    parts.append(f'<line x1="{left}" x2="{W - right}" y1="{top}" y2="{top}" stroke="var(--line)" stroke-dasharray="2 3"/>'
                 f'<text x="{left - 4}" y="{top + 4}" text-anchor="end">{ymax}</text><text x="{left - 4}" y="{base}" text-anchor="end">0</text>')
    for i, q in enumerate(qs):
        segs = [(sc, days[sc][i]) for sc in order if days[sc][i]]
        y = base
        rects = []
        stack = [(color[sc], v, 1.0) for sc, v in segs] + ([("var(--muted)", trav[i], 0.35)] if trav[i] else [])
        for j, (c, v, op) in enumerate(stack):
            hgt = v * k
            gap = 2 if j else 0  # 2px surface gap between stacked fills
            r = min(4.0, bw / 2, max(hgt - gap, 0)) if j == len(stack) - 1 else 0  # rounded data end on the top segment
            yy, hh = y - hgt + (0 if j == len(stack) - 1 else 0), max(hgt - gap, 0.8)
            xa = x0(i)
            if r:
                d = (f"M{xa:.1f},{y - gap:.1f} V{yy + r:.1f} Q{xa:.1f},{yy:.1f} {xa + r:.1f},{yy:.1f} H{xa + bw - r:.1f} "
                     f"Q{xa + bw:.1f},{yy:.1f} {xa + bw:.1f},{yy + r:.1f} V{y - gap:.1f} Z")
                rects.append(f'<path d="{d}" fill="{c}" fill-opacity="{op}"/>')
            else:
                rects.append(f'<rect x="{xa:.1f}" y="{yy:.1f}" width="{bw:.1f}" height="{hh:.1f}" fill="{c}" fill-opacity="{op}"/>')
            y -= hgt
        tip = f"{q[:4]} Q{q[-1]}: " + (", ".join(f"{sc} {v} day{'s' * (v != 1)}" for sc, v in segs) or "no home play")
        tip += f" · majors {trav[i]} day{'s' * (trav[i] != 1)}" if trav[i] else ""
        parts.append(f'<g class="col"><title>{e(tip)}</title><rect class="hit" x="{left + i * step:.1f}" y="{top}" '
                     f'width="{step:.1f}" height="{plot_h}" fill="transparent"/>{"".join(rects)}</g>')
        if q.endswith("Q1") or i == 0:
            parts.append(f'<text x="{left + i * step + 1:.1f}" y="{base + 14}">{q[:4]}</text>')
    # the timeline strip: the scene the player counts in, from each move's date
    def xq(d):  # date string -> x within its quarter
        y, m = int(d[:4]), int(d[5:7])
        qi = qs.index(f"{y}Q{(m - 1) // 3 + 1}") if f"{y}Q{(m - 1) // 3 + 1}" in qs else (0 if d < qs[0] else n - 1)
        return left + (qi + ((m - 1) % 3 + int(d[8:10]) / 31) / 3) * step
    starts = [left if not d else max(left, min(W - right, xq(d))) for d, _ in line]
    ends = starts[1:] + [W - right]
    for (d, sc), xa, xb in zip(line, starts, ends):
        parts.append(f'<rect x="{xa:.1f}" y="{strip_y}" width="{max(xb - xa - 2, 1):.1f}" height="10" rx="3" fill="{color[sc]}"/>')
        label = f"{sc}" + (f" from {d[:7]}" if d else "")
        parts.append(f'<text x="{xa + 2:.1f}" y="{strip_y + 24}">{e(label)}</text>')
    svg = (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Home play by scene per quarter">'
           + "".join(parts) + "</svg>")
    legend = "".join(f'<span><i style="background:{color[sc]}"></i>{e(sc)} <span class="muted">'
                     f'{f"{total[sc]} day" + "s" * (total[sc] != 1) if total[sc] else "HiveMind profile scene, no home play"}</span></span>'
                     for sc in order[:len(SCENE_SLOTS)])
    if len(order) > len(SCENE_SLOTS):
        legend += ('<span><i style="background:var(--sc-other)"></i>Other <span class="muted">'
                   + ", ".join(f"{e(sc)} {total[sc]}" for sc in order[len(SCENE_SLOTS):])
                   + (" day" if sum(total[sc] for sc in order[len(SCENE_SLOTS):]) == 1 else " days") + "</span></span>")
    if sum(trav):
        legend += f'<span><i style="background:var(--muted);opacity:.35"></i>majors <span class="muted">{sum(trav)} day{"s" * (sum(trav) != 1)}</span></span>'
    # table view: days by year
    years = sorted({q[:4] for q in qs})
    rows = [[e(sc)] + [str(sum(v for q, v in zip(qs, days[sc]) if q[:4] == y) or "") for y in years] for sc in order]
    if sum(trav):
        rows.append(["majors"] + [str(sum(v for q, v in zip(qs, trav) if q[:4] == y) or "") for y in years])
    tbl = table(["Scene"] + years, rows, left={0})
    return (f'<div class="chart scenes">{svg}<div class="legend">{legend}</div></div>'
            f'<details class="more"><summary>Days by year</summary>{tbl}</details>')


def rating_chart(series: list[dict], finishes: list[tuple[date, str]] = (), scene_marks: bool = False,
                 scene_name: str = "", marks_url: str = "../marks.json") -> str:
    """Seat win % over time with plotly.js: one line per role, a mu±sigma band, unified hover.
    series: [{"label", "role", "pts": [(day number, seat win, lo, hi, games so far, event)]}].
    finishes: (date, "Mar 4 · Event · 3rd / 20 · 9–4") for each of the player's tournament teams; the
    hover lists those near the hovered day.
    The percentile cutoff line is drawn in the browser from the shared marks_url (see marks_file);
    scene_marks says the player's scene has cutoffs for this role, so scene_name labels a button
    that switches to the scene's lines (shown only when the scene has any)."""
    series = [s for s in series if len(s["pts"]) >= 2]
    if not series:
        return ""
    epoch = date(1970, 1, 1)
    data = [{"label": s["label"], "role": s["role"],
             "d": [(epoch + timedelta(days=p[0])).isoformat() for p in s["pts"]],
             "sw": [p[1] for p in s["pts"]], "lo": [p[2] for p in s["pts"]], "hi": [p[3] for p in s["pts"]],
             "g": [p[4] for p in s["pts"]], "ev": [p[5] or "" for p in s["pts"]]} for s in series]
    # finishes once each; the browser lists those near each day in the hover
    fin = [[d.isoformat(), txt] for d, txt in sorted(finishes)]
    data = {"series": data, "fin": fin, "scene": scene_name}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    roles = {s["role"] for s in series}
    toggle = ""
    if scene_marks:
        toggle = ('<div class="marks" role="group" aria-label="Rank among">Rank among '
                  '<button type="button" data-m="global" aria-pressed="true">all players</button>'
                  f'<button type="button" data-m="scene" aria-pressed="false">{e(scene_name)} players</button></div>')
    return (f'<div class="card chart">{toggle}<div class="plot" role="img" aria-label="Seat win over time" data-marks="{marks_url}"></div>'
            f'<script type="application/json">{blob}</script></div><script src="{PLOTLY}"></script>')


def rank_ranges(players: list[dict], seed: int = 7) -> list[tuple[int, int]]:
    """Plausible rank of each player among `players`: redraw every skill from N(mu, sigma) RANK_DRAWS
    times, rank each draw, and keep the middle RANK_Q of each player's ranks. Seeded, so stable."""
    rng = random.Random(seed)
    ranks = [[] for _ in players]
    for _ in range(RANK_DRAWS):
        draw = sorted(((p["mu"] + p["sigma"] * rng.gauss(0, 1), i) for i, p in enumerate(players)), reverse=True)
        for j, (_, i) in enumerate(draw, 1):
            ranks[i].append(j)
    tail = (1 - RANK_Q) / 2
    out = []
    for v in ranks:
        v.sort()
        out.append((v[int(tail * (len(v) - 1))], v[math.ceil((1 - tail) * (len(v) - 1))]))
    return out


def mark_history(hist: list[dict], scene: dict, end: str) -> dict:
    """Percentile cutoffs over time, for the rating charts' reference line: at each month end (and the
    data end) the seat win needed to be in the top TOP_PCTS percent of a role, among players with
    MIN_BOARD_GAMES+ games in it by then (each at their latest rating). Among all players
    (min 20, as top_marks) and within each scene by current scene (min 10).
    -> {"global": {role: {"d": [dates], label: [seat win or None]}}, "scene": {code: {role: {...}}}}"""
    rows = sorted(hist, key=lambda h: h["d"])
    first = date.fromisoformat(rows[0]["d"]) if rows else date.fromisoformat(end)
    grid, y, m = [], first.year, first.month
    while True:  # month ends from the first game to the data end
        y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
        d = (date(y2, m2, 1) - timedelta(days=1)).isoformat()
        if d >= end:
            break
        grid.append(d)
        y, m = y2, m2
    grid.append(end)
    labels = ["Median" if q == 50 else f"Top {q}%" for q in TOP_PCTS]
    out = {"global": {}, "scene": defaultdict(dict)}

    def put(dest, role, d, xs, min_players):
        rec = dest.setdefault(role, {"d": [], **{lab: [] for lab in labels}})
        xs = sorted(xs, reverse=True)
        rec["d"].append(d)
        for q, lab in zip(TOP_PCTS, labels):
            k = len(xs) * q // 100
            rec[lab].append(round(xs[k - 1], 4) if len(xs) >= min_players and k >= 1 else None)

    cur, i = {}, 0  # (id, role) -> latest seat win, once they have MIN_BOARD_GAMES+ games
    for d in grid:
        while i < len(rows) and rows[i]["d"] <= d:
            h = rows[i]
            if h["g"] >= MIN_BOARD_GAMES:
                cur[(h["id"], h["role"])] = h["sw"]
            i += 1
        for role in ("queen", "drone"):
            xs = [(pid, v) for (pid, r), v in cur.items() if r == role]
            put(out["global"], role, d, [v for _, v in xs], 20)
            by_scene = defaultdict(list)
            for pid, v in xs:
                if scene.get(pid):
                    by_scene[scene[pid]].append(v)
            for sc in {sc for sc in scene.values()}:
                put(out["scene"][sc], role, d, by_scene.get(sc, []), 10)
    return out


def marks_file(mh: dict) -> dict:
    """mark_history packed for the browser: {"d": month ends, "global": {role: {label: steps}},
    "scene": {code: {role: {label: steps}}}}, steps = [month index, seat win per mille (or null), ...]
    at each change only. All roles, labels and scenes come to ~15 KB."""
    def pack(rec):
        out = {}
        for lab, vals in rec.items():
            if lab == "d":
                continue
            st, prev = [], "start"
            for i, x in enumerate(vals):
                y = None if x is None else round(x * 1000)
                if y != prev:
                    st += [i, y]
                    prev = y
            if any(y is not None for y in st[1::2]):
                out[lab] = st
        return out

    some = next(iter(mh["global"].values()), {"d": []})
    scenes = {sc: {role: c for role, rec in roles.items() if (c := pack(rec))} for sc, roles in mh["scene"].items()}
    return {"d": some["d"], "global": {role: pack(rec) for role, rec in mh["global"].items()},
            "scene": {sc: v for sc, v in scenes.items() if v}}

def table(headers: list[str], rows: list[list[str]], tid: str = "", left: set[int] = frozenset(),
          row_attrs: list[str] | None = None, cls: str = "", attrs: str = "") -> str:
    th = "".join(f'<th class="l">{h}</th>' if i in left else f"<th>{h}</th>" for i, h in enumerate(headers))
    ra = row_attrs or [""] * len(rows)
    trs = "".join(f"<tr{a}>" + "".join(f'<td class="l">{c}</td>' if i in left else f"<td>{c}</td>"
                                   for i, c in enumerate(r)) + "</tr>" for r, a in zip(rows, ra))
    return f'<div class="card"><table{f" id={tid!r}" if tid else ""}{f" class={cls!r}" if cls else ""}{attrs}><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


KNOWN_QUEENS_EDIT = "https://github.com/rrenaud/KQTrueSkill/edit/master/data/known_queens.csv"


def check_fix(p: dict, t: dict, ts: str) -> str:
    """The fix for one of a team's problems on its data check, as a team sheet edit (`ts`: "the team sheet", linked)."""
    k = p["problem"]
    if k == "queen unknown":
        return (f"If {e(p['likely'])} queened, put 👑 next to their name on {ts}." if p.get("likely")
                else f"Put 👑 next to the queen's name on {ts}.")
    if k == "roster too small":
        return f"List the whole team on {ts}."
    if k == "roster has extra subs":
        return (f"Take players who didn't play off the team on {ts}, and use HiveMind names there "
                "(a name that matches no account can look like an extra player).")
    if k == "queen also logged in as drone":
        return f"Put 👑 next to whoever queened those games on {ts}."
    return ""


def check_body(tid: int, c: dict, has_tour_page: bool, sheets: list[dict] = ()) -> str:
    """tournaments/<id>-check.html: why this tournament's games are missing from the ratings, and how to fix it
    (results/data_check.json, from scripts/export_data_check.py)."""
    missing = c["games"] - c["rated"] + c["unmatched_games"]
    ts = sheet_ref(list(sheets))
    links = [f'<a href="{e(sh["url"])}">Team sheet{f": {e(sh["name"])}" if sh.get("name") else ""} ↗</a>' for sh in sheets] or [NO_SHEET]
    if has_tour_page:
        links.insert(0, f'<a href="{tid}.html">Tournament results</a>')
    parts = [f"""<h1>Data check: {e(c['name'])}</h1>
<p>{e(c['date'])} · {c['games'] + c['unmatched_games']} tournament games recorded · {c['rated']} in the ratings ·
<b>{missing} missing</b></p><div class="links">{''.join(links)}</div>
<div class="card note"><h2>How to help</h2>
<p>A game only counts toward the ratings when we know all ten players and who queened. Games where everyone logged in
at the cabinet are easy. For the rest, we work the lineup out from the team's roster, and this page explains,
team by team, where that broke down.</p>
<p><b>The most useful fix is a 👑 on the queen.</b> If you know who queened for a team below, put 👑 next to
their name on {ts}{"" if sheets else " (" + NO_SHEET + ")"}, and fix the team's players there if they're wrong. The
sheet's changes count once it is downloaded again for a ratings refresh.</p>
<p>With a GitHub account you can also <a href="{KNOWN_QUEENS_EDIT}">add a line to the hand-checked
queen list</a>; each team below shows the exact line.</p></div>"""]
    bad = [t for t in c["teams"] if t["problems"]]
    if bad:
        parts.append("<h2>Teams with missing games</h2>")
    for t in bad:
        roster = ", ".join(e(m["name"]) for m in t["roster"]) or "none"
        head = (f'<h3 style="margin:0">{e(t["name"])}</h3><p class="muted">{t["rated"]} of {t["games"]} games rated'
                + (f' ({t["blocked_by_opponent"]} more lost to the opponent\'s problems)' if t["blocked_by_opponent"] else "")
                + f' · roster: {roster}{" (from cabinet logins: no roster was registered)" if t["roster_from_logins"] else ""}</p>')
        body = []
        for p in t["problems"]:
            if p["problem"] == "queen unknown":
                rules = "".join(f'<li><b>{e(r["label"])}:</b> {e(r["text"])}</li>' for r in p["rules"])
                likely = (f'<p>Likely queen: <b>{e(p["likely"])}</b> <span class="muted">({e(p["likely_why"])}; '
                          f'not used by the ratings until someone confirms)</span></p>') if p.get("likely") else ""
                if p.get("notes"):  # one line per roster player from their dated role history
                    likely += ('<p>The players around this date:</p><ul>'
                               + "".join(f'<li><b>{e(n["name"])}:</b> {e(n["text"])}</li>' for n in p["notes"]) + "</ul>")
                buf = io.StringIO()
                csv.writer(buf, lineterminator="").writerow(
                    [tid, c["name"], t["name"], "", p["likely_id"], p["likely"], "your name and date"]
                    if p.get("likely_id") is not None else
                    [tid, c["name"], t["name"], "", "QUEEN_ID", "QUEEN NAME", "your name and date"])
                line = buf.getvalue()
                ids = ", ".join(f'{e(m["name"])} {m["id"]}' for m in t["roster"])
                body.append(f"""<p><b>Queen unknown in {p['games']} games.</b> {e(p['text'])}</p><ul>{rules}</ul>{likely}
<p><b>Fix:</b> {check_fix(p, t, ts)}</p>
<details class="more"><summary>Line for the hand-checked queen list</summary><pre style="white-space:pre-wrap">{e(line)}</pre>
<p class="muted">Player ids on this roster: {ids or 'none'}. Use the queen's id; a negative id is a roster entry not linked to a HiveMind account.</p></details>""")
            else:
                fx = check_fix(p, t, ts)
                body.append(f"<p><b>{e(p['problem'].capitalize())} in {p['games']} games.</b> {e(p['text'])}</p>"
                            + (f"<p><b>Fix:</b> {fx}</p>" if fx else ""))
        parts.append(f'<div class="card note" id="team-{t["team_id"]}">{head}{"".join(body)}</div>')
    if c["unmatched"]:
        rows = [[e(u["day"]), f'{e(u["blue"])} vs {e(u["gold"])}', str(u["games"]), e(u["text"]),
                 f'<a href="https://kqhivemind.com/game/{u["first_game"]}">game {u["first_game"]}</a>'] for u in c["unmatched"]]
        parts.append("<h2>Games not tied to this tournament</h2>"
                     "<p class=\"muted\">Games the cabinet tagged as tournament games, with a team name that fits this tournament, "
                     "but that couldn't be assigned to it. The maintainer can tie them to the tournament by hand.</p>"
                     + table(["Day", "Teams (as the cabinet recorded them)", "Games", "Why", "Example"], rows,
                             left={0, 1, 3, 4}))
    ok = [t for t in c["teams"] if not t["problems"]]
    if ok:
        rows = [[e(t["name"]), f'{t["rated"]} of {t["games"]}', e(", ".join(f"{k} ({v})" for k, v in t["queen_sources"].items()))]
                for t in ok]
        ok_attrs = [f' id="team-{t["team_id"]}"' for t in ok]
        parts.append("<h2>Teams whose lineups we could work out</h2>"
                     "<p class=\"muted\">Games short of the total were lost to the opponent's problems. "
                     "The last column is how the queen was known, in how many games.</p>"
                     + table(["Team", "Games rated", "Queen known from"], rows, left={0, 2}, row_attrs=ok_attrs))
    return "\n".join(parts)


def find_box(players: list[tuple[int, str, str]], base: str = "") -> str:
    """A name box that jumps to a player's data debug: players (id, name, scene) with one."""
    opts = "".join(f'<option value="{e(n)}{f" ({e(sc)})" if sc else ""} #{pid}">' for pid, n, sc in sorted(players, key=lambda x: x[1].lower()))
    return (f'<label class="find">Find your games: <input class="find-player" list="find-players" data-base="{base}" '
            f'placeholder="type your name" autocomplete="off"></label><datalist id="find-players">{opts}</datalist>')


def check_index_body(checks: dict, finder: str = "") -> str:
    """data-check.html: every tournament with games missing from the ratings, most missing first."""
    rows = []
    for tid, c in sorted(checks.items(), key=lambda kv: -(kv[1]["games"] - kv[1]["rated"] + kv[1]["unmatched_games"])):
        missing = c["games"] - c["rated"] + c["unmatched_games"]
        if missing:
            q = sum(p["games"] for t in c["teams"] for p in t["problems"] if p["problem"] == "queen unknown")
            rows.append([e(c["date"]), f'<a href="tournaments/{tid}-check.html">{e(c["name"])}</a>',
                         str(c["games"] + c["unmatched_games"]), str(c["rated"]), str(missing), str(q or "")])
    return (f"<h1>Data check</h1><p>Tournament games that aren't in the ratings yet, and why. Each tournament's page explains, "
            f"in plain terms, what's missing and how anyone who was there can fix it, usually by putting 👑 next to the "
            "queen's name on the tournament's team sheet.</p>"
            f"<p>Only care about your own games? {finder} Each player's page lists their teams' missing games, "
            "whether their own team or the opponent kept them out, and fixes that count on their own first.</p>"
            + table(["Date", "Tournament", "Games", "Rated", "Missing", "Missing a queen (team-games)"], rows,
                    tid="checks", left={0, 1}))


ROSTER_ADDITIONS_EDIT = "https://github.com/rrenaud/KQTrueSkill/edit/master/data/roster_additions.csv"
DEBUG_ROWS = 25  # tournaments listed in a player's data debug, worst first; the rest are summed up


def player_teams_index(checks: dict) -> dict:
    """player id -> [(tournament id, data-check team)] for every team the player is on the HiveMind roster
    of, or logged in for at the cabinet (results/data_check.json)."""
    out = defaultdict(list)
    for tid, c in checks.items():
        for t in c["teams"]:
            ids = {m["id"] for m in t["roster"]} | {int(u) for u in t.get("logins", {})}
            for pid in ids:
                if pid > 0:
                    out[pid].append((tid, t))
    return out


PLAYER_ALIASES_EDIT = "https://github.com/rrenaud/KQTrueSkill/edit/master/data/player_aliases.csv"


def roster_label(m: dict) -> str:
    """The name a data-check roster entry has on the HiveMind roster ("Ian" of "Ian (HiveMind account: sparrow)")."""
    return m["name"].split(" (HiveMind account:")[0]


def sheet_ref(sheets: list[dict]) -> str:
    """ "the team sheet", linked to the tournament's Google team sheet when there is one."""
    if not sheets:
        return "the team sheet"
    return "the " + " / ".join(f'<a href="{e(sh["url"])}">team sheet{f" ({e(sh["name"])})" if len(sheets) > 1 else ""} ↗</a>'
                               for sh in sheets)


NO_SHEET = '<span class="bad">No team sheet found for this tournament.</span>'


def debug_row(pid: int, tid: int, c: dict, t: dict, counted: int, my_names: set[str] = frozenset(),
              sheets: list[dict] = ()) -> dict:
    """One tournament team in a player's data debug: how many of the team's games count with this player in
    them, and the plain-language reasons and fixes, most useful first (player-specific where it can be).
    Each fix is (kind, text, games it could add); `my_names`: lowercase first words of the player's names."""
    g = t["games"]
    missing = max(g - counted, 0)
    logins, qlogins = t.get("logins", {}).get(str(pid), 0), t.get("queen_logins", {}).get(str(pid), 0)
    me = next((m for m in t["roster"] if m["id"] == pid), None)
    ts = sheet_ref(list(sheets))
    on_roster = me is not None
    why, fix = [], []
    if me and me.get("by_name"):
        why.append(f"You're on this roster because its unlinked entry “{e(roster_label(me))}” matched your name, not "
                   "because the entry is tied to your HiveMind account.")
        fix.append(("identity", f"If that was you, write your name as it is on HiveMind on {ts}; "
                                f"if it wasn't, <a href=\"{PLAYER_ALIASES_EDIT}\">add a line to player_aliases.csv</a> "
                                f"for “{e(roster_label(me))}” at tournament {tid} with the right account.", 0))
    if logins and not on_roster:
        lookalike = [m for m in t["roster"] if m.get("by_name") and m["id"] != pid
                     and (roster_label(m).split() or [""])[0].lower() in my_names]
        if lookalike:
            m = lookalike[0]
            why.append(f"You logged in for {logins} of this team's games. Its roster lists an unlinked “{e(roster_label(m))}”, "
                       f"which we matched by name to another account (#{m['id']}), so you aren't on it.")
            fix.append(("identity", f"Write your HiveMind name in place of “{e(roster_label(m))}” on {ts}, or "
                                    f'<a href="{PLAYER_ALIASES_EDIT}">add a line to player_aliases.csv</a> for it at tournament {tid}.',
                        missing))
        else:
            why.append(f"You logged in for {logins} of this team's games but aren't on its roster, so the "
                       "games nobody logged in can't put you in a seat.")
            fix.append(("roster", f"Add yourself to this team on {ts} "
                        f'(or <a href="{ROSTER_ADDITIONS_EDIT}">add a line to roster_additions.csv</a>).', missing))
    for p in t["problems"]:
        k, n = p["problem"], p["games"]
        if k == "queen unknown":
            if p.get("likely_id") == pid:
                why.append(f"Nobody is known to have queened {n} games. The rules' best guess is you "
                           f"({e(p['likely_why'].replace(' their ', ' your '))}), but a guess isn't enough to count them.")
                fix.append(("crown", f"If you queened, put 👑 next to your name on {ts}; if not, next to whoever did.", n))
            elif p.get("likely"):
                why.append(f"Nobody is known to have queened {n} games; the likely queen is {e(p['likely'])}.")
                fix.append(("crown", f"If {e(p['likely'])} queened, put 👑 next to their name on {ts}.", n))
            else:
                why.append(f"Nobody is known to have queened {n} games, and the roster gives no strong hint.")
                fix.append(("crown", f"Put 👑 next to the queen's name on {ts}.", n))
        elif k == "roster too small":
            src = ", from cabinet logins: no roster was registered" if t.get("roster_from_logins") else ""
            why.append(f"The roster is missing players (only {len(t['roster'])} known{src}), so {n} games have empty seats.")
            fix.append(("roster", f"List the whole team on {ts}.", n))
        elif k == "roster has extra subs":
            why.append(f"The roster lists more players than seats, and logins don't show who sat out ({n} games).")
            fix.append(("subs", f"Take players who didn't play off the team on {ts}, and use HiveMind names there "
                                "(a name that matches no account can look like an extra player).", n))
        elif k == "queen also logged in as drone":
            why.append(f"The likely queen was logged in at drone in {n} games, so someone else queened them.")
            fix.append(("crown", f"Put 👑 next to whoever queened those games on {ts}.", n))
        else:
            why.append(f"{e(k.capitalize())} ({n} games).")
    if t["blocked_by_opponent"]:
        why.append(f"{t['blocked_by_opponent']} games are missing because the opponent's lineup is unknown.")
        fix.append(("opponent", f'Fix the opponents on the <a href="../tournaments/{tid}-check.html">tournament\'s data check</a>.',
                    t["blocked_by_opponent"]))
    if on_roster and t["rated"] > counted:
        why.append(f"The team's lineup is known in {t['rated']} games, but you're in only {counted}: with "
                   f"{len(t['roster'])} players on the roster, the lineup rules seated other roster players in those games.")
        fix.append(("benched", f"If you played those games, take whoever sat out off the team on {ts} "
                               "(logging in at the cabinet settles it for future games).", t["rated"] - counted))
    own = sum(pr["games"] for pr in t["problems"])          # games this team's own lineup kept out
    solo = min(t.get("only_this_team", 0), own)             # ...of which the opponent's lineup was known
    benched = max(t["rated"] - counted, 0) if on_roster else 0  # rated without this player in the lineup
    return dict(tid=tid, c=c, t=t, games=g, counted=counted, missing=missing, logins=logins,
                qlogins=qlogins, on_roster=on_roster, why=why, fix=fix, own=own, solo=solo,
                both=own - solo, opp=t["blocked_by_opponent"], alone=solo + benched)


OWN_FIXES = {"crown", "roster", "subs", "identity"}  # fixes to the player's own team's lineup


def split_line(r: dict) -> str:
    """Whose lineup kept a team's games out: just this team's (fixing it alone counts them), both, the opponents'."""
    parts = []
    if r["own"]:
        parts.append(f'<b>Your team</b> kept out {r["own"]}'
                     + (f': <span class="good">{r["solo"]} count as soon as your team is fixed</span>' if r["solo"] else ""))
    elif r["opp"]:
        parts.append('<b>Your team</b> was fine')
    if r["opp"]:
        parts.append(f'<b>opponents</b> kept out {r["opp"]} more' if r["own"] else f'<b>opponents</b> kept out {r["opp"]}')
    if r["alone"] - r["solo"] > 0:
        parts.append(f'{r["alone"] - r["solo"]} rated without you in the lineup')
    return " · ".join(parts)


def data_debug_html(pid: int, entries: list, counted_of: dict, team_sheets: dict, team_page: dict,
                    my_names: set[str] = frozenset()) -> str:
    """A player page's data debug: the tournaments they played (on a roster or logged in) where the fewest of
    their team's games count toward the ratings, why, and what would fix it. `counted_of`: HiveMind team id ->
    games this player is in the rated lineup (results/teams.json); `team_page`: team id -> its page file."""
    rows = [debug_row(pid, tid, c, t, counted_of.get(t["team_id"], 0), my_names, team_sheets.get(tid, []))
            for tid, c, t in entries]
    rows = [r for r in rows if r["games"]]
    if not rows:
        return ""
    games, counted = sum(r["games"] for r in rows), sum(r["counted"] for r in rows)
    logins = sum(r["logins"] for r in rows)
    # fixes your own team can make count first: games only your team's lineup kept out
    bad = sorted((r for r in rows if r["missing"]),
                 key=lambda r: (-r["alone"], r["counted"] / r["games"], -r["missing"], r["c"]["date"]))
    if not bad:
        return ""
    # the fixes that would add the most games, summed over this player's teams
    gain = defaultdict(lambda: [0, 0])  # kind -> games it could add (each team's capped at its missing games), teams
    for r in bad:
        per = defaultdict(float)
        for k, _, n in r["fix"]:
            # a fix to your own team's lineup only adds the games the opponent's lineup didn't also keep out
            per["subs" if k == "benched" else k] += n * (r["solo"] / r["own"] if k in OWN_FIXES and r["own"] else 1)
        for k, n in per.items():
            if round(n):
                gain[k][0] += round(min(n, r["missing"]))
                gain[k][1] += 1
    label = {"crown": "name the queen (👑 on the team sheet)", "roster": "list the whole team on the team sheet (you or teammates missing)",
             "subs": "take players who didn't play off the team sheet", "opponent": "fix the opponents' lineups",
             "identity": "use HiveMind names on the team sheet"}  # "benched" credits fold into "subs"
    top = "".join(f"<li><b>{label[k]}</b>: up to {n} games on {m} team{'s' * (m > 1)}</li>"
                  for k, (n, m) in sorted(gain.items(), key=lambda kv: -kv[1][0]))
    alone, both, opp = (sum(r[k] for r in bad) for k in ("alone", "both", "opp"))
    n_alone = sum(1 for r in bad if r["alone"])
    cards = []
    for r in bad[:DEBUG_ROWS]:
        c, t, tid = r["c"], r["t"], r["tid"]
        team = e(t["name"])
        if t["team_id"] in team_page:
            team = f'<a href="../teams/{team_page[t["team_id"]]}.html">{team}</a>'
        links = [f'<a href="{e(sh["url"])}">Team sheet: {e(sh.get("name") or "signup sheet")} ↗</a>' for sh in team_sheets.get(tid, [])]
        links = (links or [NO_SHEET]) + [f'<a href="../tournaments/{tid}-check.html#team-{t["team_id"]}">Data check</a>']
        you = f"you logged in for {r['logins']}" + (f" ({r['qlogins']} at queen)" if r["qlogins"] else "")
        if not r["on_roster"]:
            you += ' · <span class="bad">not on the roster</span>'
        fixes = "".join(f"<li>{f}</li>" for f in dict.fromkeys(f for _, f, _ in r["fix"]))
        cards.append(f"""<div class="dbg"><div><b>{team}</b> · {e(c["name"])} · {e(c["date"])}</div>
<div><b class="{"bad" if r["counted"] == 0 else ""}">{r["counted"]} of {r["games"]} games count ({r["counted"] / r["games"]:.0%})</b> <span class="muted">· {you}</span></div>
<div class="split">{split_line(r)}</div>
<div>{" ".join(r["why"]) or "–"}</div>{f"<ul>{fixes}</ul>" if fixes else ""}<div class="links">{"".join(links)}</div></div>""")
    more = len(bad) - DEBUG_ROWS
    ok = len(rows) - len(bad)
    return f"""<details class="card note explain" id="data-debug"><summary><h2>Data debug</h2> <span class="muted">{counted:,} of {games:,} of your teams' tournament games count ({counted / games:.0%}) · {len(bad)} team{'s' * (len(bad) > 1)} with games missing</span></summary>
<p>A tournament game only counts toward the ratings when we know all ten players and who queened, <b>on both teams</b>.
So each team below shows whose lineup kept its games out: yours, the opponent's, or both. Teams where fixing
<b>your own team alone</b> gets games counted come first.</p>
<p class="split">{f"<b>{alone:,} games</b> would count as soon as your teams are fixed ({n_alone} team{'s' * (n_alone != 1)}). " if alone else ""}Fixing
any of your teams' sheets helps: games that also need the opponent fixed count once their sheet is fixed too.{f" {opp:,} games are only the opponents' problem." if opp else ""}</p>
<p><b>What would add the most games right away</b> <span class="muted">(own-team fixes count only games where the opponent was known)</span><b>:</b></p><ul style="margin:0">{top}</ul>
<p>For future tournaments, <b>log in at the cabinet every game</b>: a login always beats roster guesswork, and a
queen login names the queen for the team's other games too. You logged in for {logins:,} of these {games:,} team games ({logins / games:.0%}).</p>
<p class="muted">Teams are ordered by the games fixing your team alone would count, then by the share of games counted;
team games include games you sat out as a sub, so 100% isn't always possible.
A 👑 or a fixed roster on the team sheet counts once the sheet is downloaded again for a ratings refresh. Each
team's data check explains the queen rules that failed and has a ready-made line for the hand-checked queen list.
{f"{ok} more of your tournament teams have every game counted. " if ok else ""}{f"{more} more teams with missing games aren't shown." if more > 0 else ""}</p>
{"".join(cards)}
</details>"""


def dropped_html(checks: dict, updated: str, finder: str = "") -> str:
    """The front page's headline: how many HiveMind tournament games the ratings can't use, and why
    (results/data_check.json)."""
    if not checks:
        return ""
    def tally(cs):
        g = sum(c["games"] + c["unmatched_games"] for c in cs)
        return g, g - sum(c["rated"] for c in cs)
    games, missing = tally(checks.values())
    if not games:
        return ""
    cut = (date.fromisoformat(updated[:10]) - timedelta(days=365)).isoformat()
    yg, ym = tally([c for c in checks.values() if c["date"] >= cut])
    why = Counter()
    for c in checks.values():
        for t in c["teams"]:
            for pr in t["problems"]:
                why[pr["problem"]] += pr["games"]
        why["not tied to a tournament"] += c["unmatched_games"]
    label = {"queen unknown": "nobody knows who queened", "roster too small": "players missing from the roster",
             "roster has extra subs": "more players on the roster than seats", "queen also logged in as drone":
             "the likely queen played drone", "not tied to a tournament": "games not tied to a tournament"}
    reasons = "; ".join(f"{label.get(k, k)} {v:,}" for k, v in why.most_common() if v)
    share = missing / games
    return f"""<div class="card note dropped">
<div class="dropped-head"><b>{share:.0%}</b><span>of HiveMind tournament games are <b>missing from the ratings</b>:
{missing:,} of {games:,}, because we don't know all ten players and who queened.{f" In the past year: {ym / yg:.0%} ({ym:,} of {yg:,})." if yg else ""}</span></div>
<div class="meter" role="img" aria-label="{games - missing:,} rated, {missing:,} missing"><i style="width:{100 * (1 - share):.1f}%"></i></div>
<div class="muted"><span class="good">■</span> {games - missing:,} rated · <span class="bad">■</span> {missing:,} missing.
Main reasons, in team-games: {e(reasons)}.</div>
<p>{finder}</p>
<p><b>Help fill them in:</b> the <a href="data-check.html">data check</a> lists every tournament's missing games, and each
player's page has a <i>Data debug</i> section for their own teams, showing whether their team or the opponent kept them out. The most useful fix is a 👑 next to the queen's
name on the tournament's team sheet; logging in at the cabinet every game prevents the problem.</p></div>
"""


def model_scale(ratings_doc: dict) -> tuple[float, dict]:
    """The seat-win scale the leaderboards use (export_ratings.py), seat_win = logistic(w * mu / c_ref), and an
    "average player" slot's uncertainty per role: an established player's median sigma."""
    w = {"queen": ratings_doc["params"].get("queen_weight", 1.0), "drone": 1.0}
    cs = sorted(w[p["role"]] * p["mu"] / math.log(p["seat_win"] / (1 - p["seat_win"]))
                for p in ratings_doc["players"] if abs(p["mu"]) > 0.2 and 0 < p["seat_win"] < 1)
    avg_sigma = {role: statistics.median([p["sigma"] for p in ratings_doc["players"]
                                          if p["role"] == role and p["games"] >= 20] or [0.3]) for role in w}
    return cs[len(cs) // 2], avg_sigma


PERF_NOTE = ("<b>Played like</b> is the player&#39;s level over the event, judged from their HiveMind stats (kills, deaths, "
             "queen kills, berries, snail, warrior time and win probability added) given the ratings of everyone else "
             "in each game: two queen kills against a top queen count for more than two against a beginner. It starts "
             "from the player&#39;s rating going in and moves as far as the stats support, so a few games barely move "
             "it; the range is an 80% interval, green when all of it is above the rating going in, red when all of it "
             "is below. It ignores who won (the stats carry that) and uses only games where the player logged in at "
             "the cabinet (queens are placed by side), {min_games}+ of them. Stats from {first} to {last}; "
             "<a href=\"https://github.com/rrenaud/KQTrueSkill/blob/master/results/performance_rating.md\">how it&#39;s checked</a>.")


def _perf_cells(r: dict) -> list[str]:
    d = r["sw"] - r["sw_in"]
    cls = "good" if r["sw_lo"] > r["sw_in"] else "bad" if r["sw_hi"] < r["sw_in"] else ""
    return [str(r["games"]), pct(r["sw_in"]), f'<b>{pct(r["sw"])}</b>', f'{pct(r["sw_lo"])}–{pct(r["sw_hi"])}',
            f'<span class="{cls}">{100 * d:+.1f}</span>']


def played_like_tournament(perf_doc: dict, tid: str, plink) -> str:
    rows = perf_doc["tournaments"].get(tid)
    if not rows:
        return ""
    m = perf_doc["model"]
    rows = sorted(rows, key=lambda r: -(r["sw"] - r["sw_in"]))
    body = [[plink(r["id"]), r["role"]] + _perf_cells(r) for r in rows]
    return (f'<h2>Played like</h2><p class="muted">Each logged-in player&#39;s performance over the tournament against '
            f'their rating going in, most above it first. {PERF_NOTE.format(**{k: m[k] for k in ("min_games", "first", "last")})}</p>'
            + table(["Player", "Seat", "Games", "Rating going in", "Played like", "80% range", "Points above"], body, left={0, 1}))


def played_like_player(perf_doc: dict, pid: int, tourlink, tour_pages: set) -> str:
    rows = perf_doc["players"].get(str(pid))
    if not rows:
        return ""
    m = perf_doc["model"]
    body = []
    for r in rows:
        tid = r.get("tournament_id")
        ev = (tourlink(tid, r["event"]) if tid in tour_pages else e(r["event"])) if tid else f'Night at {e(r["cabinet"])}'
        body.append([e(r["date"]), ev, r["role"]] + _perf_cells(r))
    return (f'<details class="card note explain"><summary><h2>Played like</h2> <span class="muted">{len(rows)} events with '
            f'{m["min_games"]}+ logged-in games</span></summary><p class="muted">{PERF_NOTE.format(**{k: m[k] for k in ("min_games", "first", "last")})}</p>'
            + table(["Date", "Event", "Seat", "Games", "Rating going in", "Played like", "80% range", "Points above"], body, left={0, 1, 2})
            + "</details>")


def matchup_body(ratings_doc: dict, teams: list[dict], has_page: set, history: dict) -> str:
    """The Matchup page: its markup plus the ratings and team lineups that site_src/matchup.js predicts from."""
    params = ratings_doc["params"]
    c_ref, avg_sigma = model_scale(ratings_doc)
    by_id: dict = {}
    for p in ratings_doc["players"]:
        r = by_id.setdefault(p["id"], {"name": p["name"], "scene": p.get("scene", ""), "last": p["last_played"]})
        r[p["role"]] = p
        r["last"] = max(r["last"], p["last_played"])
    w = {"queen": params.get("queen_weight", 1.0), "drone": 1.0}

    def rt(r, role):
        x = r.get(role)
        return [round(x["mu"], 4), round(x["sigma"], 4), x["games"]] if x else [0, 0, 0]

    def legacy_mu(pid):  # the 2016-2020 rating a first queen or drone rating starts from
        h = history.get(f"{pid}:legacy")
        return h[-3] if h else 0

    players = [[pid, r["name"], r["scene"], *rt(r, "queen"), *rt(r, "drone"), r["last"], legacy_mu(pid)]
               for pid, r in sorted(by_id.items(), key=lambda kv: kv[0])]
    team_rows = []
    for t in sorted(teams, key=lambda t: (t["date"], t["name"]), reverse=True):
        drones = sorted((m for m in t["members"] if m["role"] == "drone" and m["id"] != t["queen_id"]),
                        key=lambda m: -m["drone"])
        team_rows.append([t["key"], t["name"], t["event"], t["date"], t["queen_id"], [m["id"] for m in drones],
                          t.get("scene", "")])
    data = {"model": {"beta": 1.0, "queen_weight": w["queen"], "c_ref": round(c_ref, 4),
                      "sigma0": {"queen": params.get("sigma0_queen") or params["sigma0"], "drone": params["sigma0"]},
                      "avg_sigma": {k: round(v, 4) for k, v in avg_sigma.items()}, "tau_day": params.get("tau_day", 0.0)},
            "data_end": ratings_doc["data_end"],
            "players": players, "teams": team_rows, "pages": sorted(i for i in by_id if i in has_page)}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    def side(s):
        slots = "".join(
            f'<div class="mu-slot {role}"><span class="role">{role}</span>'
            f'<div class="mu-field"><input type="text" aria-label="{s.title()} {role} {i if role == "drone" else ""}"></div>'
            f'<span class="mu-info"></span></div>'
            for i, role in enumerate(["queen", "drone", "drone", "drone", "drone"]))
        return (f'<section class="mu-side" data-side="{s}"><header><span class="mu-label"></span>'
                f'<span class="muted mu-strength"></span></header>'
                f'<label class="mu-date muted" hidden>Ratings as of <input type="date"></label>'
                f'<div class="mu-field"><input type="search" class="mu-team" placeholder="Load a tournament team…" '
                f'aria-label="Load a tournament team for {s}"></div>{slots}'
                f'<div><button type="button" data-act="clear">Clear</button></div></section>')

    return f"""<h1>Matchup Win% Calculator</h1>
<p>Put any ten players head to head. Type a name into each seat, or load a tournament team's lineup (its queen and the four drones who played the most), then swap players in and out. Blank seats count as an average established player.</p>
<div id="matchup">
<div class="mu-sides">{side("blue")}{side("gold")}</div>
<div class="mu-actions"><button type="button" data-act="swap">⇄ Swap sides</button><button type="button" data-act="copy">Copy link</button>
<label class="mu-time"><input type="checkbox" data-act="then"> Use ratings at the time</label> <span class="muted mu-time-msg"></span></div>
<div class="mu-result"><div class="mu-out" aria-live="polite"></div></div>
<div class="mu-result"><div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><h2 style="margin:0">Series scores</h2>
<div class="tabs" role="group" aria-label="Series length"><button type="button" data-fmt="bo3" aria-pressed="false">Bo3</button><button type="button" data-fmt="bo5" aria-pressed="true">Bo5</button><button type="button" data-fmt="bo7" aria-pressed="false">Bo7</button></div></div>
<div class="mu-scores"></div><p class="muted mu-note"></p></div>
</div>
<div class="card note"><h2>How the odds are worked out</h2>
<p>Each side's strength is its queen's rating{f" (weighted ×{w['queen']:g})" if w['queen'] != 1 else ""} plus its four drones' ratings, using today's queen or drone rating as the seat needs. The game chance is the rating system's own forecast: the strength gap divided by the combined uncertainty of all ten ratings plus the game's own randomness, through a logistic curve. Blue/gold side is ignored: the rating system's side term depends on the map and is small (blue is slightly worse on Day and Night, by up to about 5 points of win chance).</p>
<p>Series odds come from the same ratings. Because the same ten players play every game, an uncertain rating can't even out over a series, so a series is a bit less lopsided than chaining independent games at the per-game chance would suggest.</p>
<p><b>Use ratings at the time</b> rates each side as it stood going into its date: a loaded team's event day, or any date you pick. Each player's rating is taken from the end of their last day played before then, with the uncertainty that builds up while a player is away. Two teams from different years can be pitted against each other this way. For a loaded team's real lineup this reproduces the rating system's own pregame forecast, less its small blue/gold side term.</p>
<p>A player placed in a role they have never played starts as a new player in that role, as the rating system does: from their 2016–2020 rating if they have one, else average, with wide uncertainty (shown as <span class="bad">new</span>). Unless you tick <b>Use ratings at the time</b>, ratings are today's, not as they stood at the loaded team's event. Tournament lineups are inferred from rosters, so a loaded seat can be wrong.</p></div>
<script type="application/json" id="matchup-data">{blob}</script>
<script src="matchup.js" defer></script>"""


def funnel_svg(pts: list[list], title: str, xmax: int) -> str:
    """One panel: each queen's z = (observed - expected) / sd against her opportunities, with the ±1.96 luck band."""
    W, H, L, R, T, B = 400, 250, 30, 12, 28, 30
    ymax = 4.0
    xs = lambda n: L + (W - L - R) * math.log(n / 20) / math.log(xmax / 20)
    ys = lambda z: T + (H - T - B) * (ymax - max(-ymax, min(ymax, z))) / (2 * ymax)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{e(title)}" style="width:100%;height:auto">',
           f'<text x="{L}" y="16" font-size="13" font-weight="600" fill="var(--fg)">{e(title)}</text>',
           f'<rect x="{L}" y="{ys(1.96):.1f}" width="{W - L - R}" height="{ys(-1.96) - ys(1.96):.1f}" fill="var(--hl)"/>']
    for z in (-3, -2, -1, 0, 1, 2, 3):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{ys(z):.1f}" y2="{ys(z):.1f}" stroke="var(--line)" stroke-width="{1.5 if z == 0 else 0.5}"/>'
                   f'<text x="{L - 6}" y="{ys(z) + 4:.1f}" font-size="10" text-anchor="end" fill="var(--muted)">{z:+d}</text>'.replace("+0", "0"))
    for n in (20, 50, 100, 200, 500):
        if n <= xmax:
            out.append(f'<text x="{xs(n):.1f}" y="{H - 14}" font-size="10" text-anchor="middle" fill="var(--muted)">{n}</text>')
    out.append(f'<text x="{(L + W - R) / 2:.0f}" y="{H - 2}" font-size="10" text-anchor="middle" fill="var(--muted)">opportunities (log scale)</text>')
    outside = 0
    for _uid, name, n, O, E, V in pts:
        z = (O - E) / math.sqrt(V) if V > 0 else 0.0
        outside += abs(z) > 1.96
        out.append(f'<circle cx="{xs(n):.1f}" cy="{ys(z):.1f}" r="4" fill="var(--accent)" fill-opacity="0.75" stroke="var(--panel)" stroke-width="1">'
                   f'<title>{e(name)}: {O} vs {E:.1f} expected in {n} (z {z:+.1f})</title></circle>')
    out.append("</svg>")
    note = f'<p class="muted" style="padding:0 8px 6px">{outside} of {len(pts)} queens outside the band ({outside / max(1, len(pts)):.0%}; luck alone: 5%)</p>'
    return f'<div>{"".join(out)}{note}</div>'


def clutch_body(doc: str, c: dict) -> str:
    """The No clutch queens write-up (site_src/no_clutch_queens.html) with its figure and tables from results/clutch.json."""
    P = c["points"]
    xmax = max(r[2] for v in P.values() for r in v)
    T = round(c["T"] * 100)
    panels = "".join(funnel_svg(P[k], t, xmax) for k, t in (
        ("throw_raw", f"Throws, raw (lead of {T}%+)"), ("throw_adj", "Throws, skill-adjusted"),
        ("hero_raw", f"Heroes, raw (down to {100 - T}%)"), ("hero_adj", "Heroes, skill-adjusted")))
    funnel = (f'<div class="card chart"><div style="display:grid;gap:8px 18px;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr))">{panels}</div></div>'
              f'<p class="muted">One dot per queen with {c["min_n"]}+ opportunities. Height: observed minus expected, '
              'in standard deviations (beyond ±4 drawn at the edge); the shaded band is where luck puts 95% of queens. Hover a dot for the counts.</p>')
    rows = []
    for r in c["sweep"]:
        d = r["disp"]
        cell = lambda k: f'{d[k][0]:.2f} <span class="muted">(p {d[k][1]:.2f})</span>'
        rows.append([f'{r["T"]:.0%}', f'{r["opps"]:,}', f'{r["rate"]:.1%}', f'{r["share_games"]:.1%}',
                     cell("throw_raw"), cell("throw_adj"), cell("hero_raw"), cell("hero_adj")])
    sweep = ('<div class="card"><table><thead><tr><th>Nearly won at</th><th>Leads</th><th>Lost from there</th>'
             '<th>Games with a comeback</th><th>Throws, raw</th><th>Throws, adjusted</th><th>Heroes, raw</th>'
             '<th>Heroes, adjusted</th></tr></thead><tbody>'
             + "".join("<tr>" + "".join(f"<td>{x}</td>" for x in row) + "</tr>" for row in rows)
             + '</tbody></table></div><p class="muted">Last four columns: spread between queens as a multiple of '
               'what luck gives (1 = luck), with the share of simulated luck-only seasons at least as spread (p).</p>')
    cal = ('<div class="card"><table><thead><tr><th>Year</th><th>Leads at 90%+</th><th>Lost from there</th>'
           '<th>Model implies</th></tr></thead><tbody>'
           + "".join(f"<tr><td>{y}</td><td>{n:,}</td><td>{a:.1%}</td><td>{m:.1%}</td></tr>" for y, n, a, m in c["calibration"])
           + "</tbody></table></div>")
    return doc.replace("<!--FUNNEL-->", funnel).replace("<!--SWEEP-->", sweep).replace("<!--CALIBRATION-->", cal)


CABINET_MIN_SEATS = 200  # a cabinet's unknown drone seats (or queen seats / 4) to be in the main table


def changes_body(r: dict, has_page: set) -> str:
    """Rating changes page: how far the last data update moved each rating (results/rating_diff.json)."""
    def who(x):
        name = e(x["name"])
        return f'<a href="players/{x["id"]}.html">{name}</a>' if x["id"] in has_page else name

    rows = [[who(x), x["role"].title(), f"{100 * x['seat_win_old']:.1f}%", f"{100 * x['seat_win']:.1f}%",
             f'<span class="{"good" if x["d_seat_win"] > 0 else "bad"}">{100 * x["d_seat_win"]:+.1f}</span>',
             f"{x['games_old']} → {x['games']}", f"{x['d_legacy_games']:+d}" if x["d_legacy_games"] else ""]
            for x in r["top"]]
    gone = [[e(x["name"]), x["role"].title(), str(x["games"]),
             f'merged into {who({"id": x["merged_into"], "name": "#" + str(x["merged_into"])})}' if x["merged_into"] else ""]
            for x in r["gone"]]
    body = (f"<h1>Rating changes</h1><p>The last data update against the ratings before it: {r['games_old']:,} → "
            f"{r['games']:,} games, data through {e(r['data_end'] or '')}. Of {r['compared']:,} ratings in both, the "
            f"biggest seat-win move was <b>{100 * r['max_abs']:.1f} points</b> (median {100 * r['median_abs']:.2f}); "
            f"{r['moved']:,} moved a point or more and {r['unchanged']:,} didn't move.</p>"
            "<h2>Biggest moves</h2>"
            + table(["Player", "Role", "Seat win before", "Now", "Change (points)", "Games", "Old-sheet games added"], rows, left={0, 1})
            + '<p class="muted">New games move ratings, and so do fixes to old data: merged accounts, newly linked '
              "2016–2020 names, corrected lineups. A player with no new games can still move when their opponents' "
              "ratings change.</p>")
    if gone:
        body += f"<h2>Ratings gone ({len(gone)})</h2>" + table(["Player", "Role", "Games", "Why"], gone, left={0, 1, 3})
    if r["new"]:
        body += (f"<h2>New ratings ({len(r['new'])})</h2><p>"
                 + ", ".join(f"{who(x)} <span class=\"muted\">{x['role']}</span>" for x in r["new"][:200]) + "</p>")
    return body


def cabinets_body(doc: dict) -> str:
    """Each cabinet's unknown players (results/cabinets.json, export_ratings.py): the rating that a game with
    empty seats gives whoever sat in them, per role, on the leaderboard's seat-win scale."""
    def cell(r):
        if not r:
            return "–", "–", "–"
        rng = f'{pct(r["seat_win"])} <span class="muted">{pct(r["seat_win_lo"])}–{pct(r["seat_win_hi"])}</span>'
        return rng, f'{round(100 * r["percentile"])}', f'{r["seats"]:,}'

    def trend(r):
        ys = sorted((r or {}).get("by_year", {}).items())
        return " ".join(f'<span class="muted">{y[2:]}</span>&nbsp;{v:+.2f}' for y, v in ys[-5:]) if ys else ""

    def rows(cabs):
        out = []
        for c in cabs:
            d, q = c["roles"].get("drone"), c["roles"].get("queen")
            dc, qc = cell(d), cell(q)
            span = min(r["first"] for r in c["roles"].values())[:4] + "–" + max(r["last"] for r in c["roles"].values())[:4]
            out.append([f'<b>{e(c["name"])}</b>', e(c["scene"]), f'{c["partial_games"]:,}', span,
                        dc[0], dc[1], dc[2], qc[0], qc[1], qc[2], trend(d)])
        return out
    heads = ["Cabinet", "Scene", "Games", "Years", "Unknown drone: seat win", "pctile", "seats",
             "Unknown queen: seat win", "pctile", "seats", "Drone μ by year"]
    big = [c for c in doc["cabinets"] if c["roles"].get("drone", {}).get("seats", 0) >= CABINET_MIN_SEATS
           or 4 * c["roles"].get("queen", {}).get("seats", 0) >= CABINET_MIN_SEATS]
    small = [c for c in doc["cabinets"] if c not in big]
    big.sort(key=lambda c: -c["roles"].get("drone", {}).get("seat_win", 0))
    est = doc["established_players"]
    return f"""<h1>Cabinets: who plays without logging in</h1>
<p>Most HiveMind games have some seats nobody logged in to. Since this update the ratings learn from games with 5 to 9
seats logged in too, and each cabinet gets one <b>unknown player</b> per role: whoever sits in an empty seat there is
rated as that cabinet&#39;s unknown drone (or queen), learned from those games like any player. Those games
count half as much as fully known ones, since their unknown seats make each result say less about who played. That lets the logged-in
players&#39; results count fairly: beating a team of strong regulars who didn&#39;t sign in counts for more than beating
newcomers. Learning from these games improved tournament predictions by about 0.01 bits of log loss
(<a href="https://github.com/rrenaud/KQTrueSkill/blob/master/results/partial_logins.md">the experiment</a>).</p>
<p>This page shows those ratings: how strong the people who don&#39;t log in play at each cabinet. <b>Seat win</b> is the
leaderboard&#39;s scale: how often a team of established average players would win with the unknown player in that seat
(range: ±1 σ). <b>Pctile</b> is where it falls among established rated players of the role (20+ games; {est["drone"]:,} drones,
{est["queen"]:,} queens). It is an average over everyone who played there without logging in, weighted to the recent
past only as much as the rating itself is, so a cabinet where strong regulars skip the login rates high.
<b>Seats</b> counts the seat-games it was learned from; <b>Drone μ by year</b> is the unknown drone&#39;s rating at the
end of each year. Ratings to {e(doc["data_end"])}.</p>
<input type="search" placeholder="Filter cabinets or scenes" data-filter="#cab-table" aria-label="Filter cabinets">
{table(heads, rows(big), "cab-table", left={0, 1, 10})}
<details class="more"><summary>Cabinets with fewer than {CABINET_MIN_SEATS} unknown seats ({len(small)})</summary>
{table(heads, rows(small), left={0, 1, 10})}</details>"""


def main() -> None:
    ratings_doc = json.load(open("results/ratings.json"))
    ratings = ratings_doc["players"]
    updated = ratings_doc["data_end"]
    teams = json.load(open("results/teams.json"))
    games = json.load(open("results/games.json"))
    aliases = {r["id"]: r["aliases"] for r in json.load(open("results/aliases.json"))} \
        if Path("results/aliases.json").exists() else {}
    roles_doc = json.load(open("results/role_profiles.json")) if Path("results/role_profiles.json").exists() else None
    role_prof = {p["id"]: p for p in roles_doc["players"]} if roles_doc else {}
    stats = {(r["id"], r["role"]): r for r in json.load(open("results/player_stats.json"))} \
        if Path("results/player_stats.json").exists() else {}
    # rating over time (scripts/export_player_history.py: one row per player, role and day played)
    history = defaultdict(lambda: defaultdict(list))
    epoch = date(1970, 1, 1)
    for h in json.load(open("results/player_history.json")) if Path("results/player_history.json").exists() else []:
        history[h["id"]][h["role"]].append(((date.fromisoformat(h["d"]) - epoch).days, h["sw"], h["lo"], h["hi"], h["g"], h.get("ev", "")))
    # teammates: games together, record, and wins vs the pregame expectation
    mate_stats = defaultdict(lambda: defaultdict(lambda: [0, 0, 0.0, 0.0]))  # pid -> mate -> games, wins, expected, var
    for g in games:
        for side in ("blue", "gold"):
            p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
            won = g["blue_won"] == (side == "blue")
            ids = [x["id"] for x in g[side] if x["id"] is not None]
            for a in ids:
                for b in ids:
                    if a != b:
                        m = mate_stats[a][b]
                        m[0] += 1
                        m[1] += won
                        m[2] += p
                        m[3] += p * (1 - p)
    # familiar rivals: (player, role) -> same-role opponent -> [games, wins, expected wins, variance]
    rival_stats = defaultdict(lambda: defaultdict(lambda: [0, 0, 0.0, 0.0]))
    rival_since = (date.fromisoformat(max(g["start"] for g in games)[:10]) - timedelta(days=365 * RIVAL_YEARS)).isoformat()
    for g in games:
        if g["start"] < rival_since or g.get("p_blue") is None:
            continue
        close = abs(g["p_blue"] - 0.5) <= RIVAL_CLOSE
        for side, opp in (("blue", "gold"), ("gold", "blue")):
            p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
            won = g["blue_won"] == (side == "blue")
            pairs = [(g[side][0]["id"], g[opp][0]["id"], "queen")]  # queen first on each side
            if close:
                pairs += [(a["id"], b["id"], "drone") for a in g[side][1:] for b in g[opp][1:]]
            for a, b, role in pairs:
                if a is None or b is None or a == b:
                    continue
                m = rival_stats[(a, role)][b]
                m[0] += 1
                m[1] += won
                m[2] += p
                m[3] += p * (1 - p)
    legacy = json.load(open("results/legacy.json")) if Path("results/legacy.json").exists() \
        else {"tournaments": [], "players": {}}
    suspects = defaultdict(list)  # player id -> possible other ids of theirs (scripts/alias_suspects.py)
    for r in json.load(open("results/alias_suspects.json")) if Path("results/alias_suspects.json").exists() else []:
        suspects[r["a"]].append((r["b"], r["name_b"], r["games_b"], r["span_b"], r))
        suspects[r["b"]].append((r["a"], r["name_a"], r["games_a"], r["span_a"], r))
    # bracket winners, for tournaments whose winning team has no rated games (no team page)
    # Google team sheets per HiveMind tournament (scripts/export_tournament_sheets.py)
    perf_doc = json.load(open("results/performance.json")) if Path("results/performance.json").exists() \
        else {"tournaments": {}, "players": {}}  # scripts/performance.py
    checks = {int(k): v for k, v in json.load(open("results/data_check.json")).items()} \
        if Path("results/data_check.json").exists() else {}  # scripts/export_data_check.py
    team_sheets = {int(k): v for k, v in json.load(open("results/tournament_sheets.json")).items()} \
        if Path("results/tournament_sheets.json").exists() else {}
    bracket_winner = {int(k): v for k, v in json.load(open("results/bracket_winners.json")).items()} \
        if Path("results/bracket_winners.json").exists() else {}  # scripts/export_teams.py
    legacy_queen = {(r["code"], r["team"]): r for r in csv.DictReader(open("data/legacy_queens.csv"))} \
        if Path("data/legacy_queens.csv").exists() else {}
    # lineup order: queen first, then drones by warrior score (scripts/export_player_stats.py)
    wscore = {pid: r["warrior_score"] for (pid, role), r in stats.items() if role == "drone" and r.get("warrior_score") is not None}

    def by_warrior(seats):
        return sorted(seats, key=lambda x: -wscore.get(x["id"], 0.0))

    def roster_order(members):
        """Queens first (most queen games), then drones by warrior score, then roster-only names."""
        return sorted(members, key=lambda m: (m["queen"] <= m["drone"], -m["queen"] if m["queen"] > m["drone"] else 0,
                                              m["queen"] + m["drone"] == 0, -wscore.get(m["id"], 0.0)))

    names = {x["id"]: x["name"] for g in games for s in ("blue", "gold") for x in g[s] if x["id"] is not None}
    rating = {(p["id"], p["role"]): p for p in ratings}
    # percentile lines on the rating charts, as they stood at each month end: among all players,
    # and within each player's scene
    hist_all = json.load(open("results/player_history.json")) if Path("results/player_history.json").exists() else []
    marks_doc = marks_file(mark_history(hist_all, {p["id"]: p["scene"] for p in ratings if p.get("scene")}, updated))
    for p in ratings:
        names.setdefault(p["id"], p["name"])
    scene = {p["id"]: p["scene"] for p in ratings if p.get("scene")}
    # multi-scene players: home play by scene per quarter and their scene timeline (scripts/export_scene_history.py)
    scene_hist = {int(k): v for k, v in json.load(open("results/scene_history.json")).items()} \
        if Path("results/scene_history.json").exists() else {}
    scene_moves = {}  # earlier scenes, for the page header
    for pid_, h in scene_hist.items():
        line = h["timeline"]
        if len(line) > 1:
            scene_moves[pid_] = ' <span class="muted">(' + ", ".join(
                f"{e(sc)} until {e(line[i + 1][0][:7])}" for i, (_, sc) in enumerate(line[:-1])) + ")</span>"
    tfile = {t["key"]: team_file(t["key"]) for t in teams}
    tid_of = {t["key"]: t["tournament_id"] for t in teams}
    team_by_ev = {(t["event"], t["name"]): t for t in teams}
    by_tour = defaultdict(list)
    for t in teams:
        by_tour[t["tournament_id"]].append(t)
    tour_pages_set = {int(k) for k in by_tour}
    player_teams = defaultdict(list)
    for t in teams:
        for m in t["members"]:
            if m["id"] > 0:
                player_teams[m["id"]].append((t, m))
    games_by_team = defaultdict(list)
    for g in games:
        for side in ("blue", "gold"):
            t = team_by_ev.get((g["event"], g[f"{side}_team"]))
            if t:
                games_by_team[t["key"]].append((g, side))
    has_page = {pid for pid in names if pid > 0}
    debug_teams = player_teams_index(checks)  # player -> data-check teams, for the data debug on player pages
    debug_players = []  # (id, name, scene) of players with a data debug, for the "find your games" box
    team_page = {int(t["key"]): tfile[t["key"]] for t in teams if t["key"].isdigit()}

    def plink(pid, name=None, depth=1, cls=""):
        name = name or names.get(pid, f"#{pid}")
        if pid is None or pid not in has_page:
            return e(name)
        c = f' class="{cls}"' if cls else ""
        return f'<a{c} href="{"../" * depth}players/{pid}.html">{e(name)}</a>'

    def tlink(t, depth=1, label=None, clipped=False):
        label = label or t["name"]
        title = f' title="{e(label)}"' if clipped and clip(label) != label else ""
        return f'<a href="{"../" * depth}teams/{tfile[t["key"]]}.html"{title}>{e(clip(label) if clipped else label)}</a>'

    def tourlink(tid, label, depth=1):
        return f'<a href="{"../" * depth}tournaments/{tid}.html">{e(label)}</a>'

    scene_codes = {c for c in scene.values()}
    scene_codes |= {lt["scene"] for lt in legacy["tournaments"] if lt["scene"] and lt["teams"]}
    scene_codes |= set(HOST_SCENE.values())

    def slink(code, depth=1):
        """A scene code linked to its scene page ("" for none)."""
        if not code:
            return ""
        return f'<a href="{"../" * depth}scenes/{scene_file(code)}.html">{e(code)}</a>' if code in scene_codes else e(code)

    def host_link(t, depth=1):
        """A tournament's host scene: the player scene code when known, else HiveMind's slug."""
        code = HOST_SCENE.get(t["scene"])
        return slink(code, depth) if code else e(t["scene"])

    if OUT.exists():
        shutil.rmtree(OUT)
    for d in ("teams", "tournaments", "tournaments/legacy", "players", "scenes"):
        (OUT / d).mkdir(parents=True)
    (OUT / "style.css").write_text(CSS + DRAFT_CSS)
    # page scripts, shared by every page (each acts only on the elements it finds) so the browser caches them once
    (OUT / "site.js").write_text(FILTER_JS + CHART_JS + RANK_JS + TOP10_JS + DEBUG_JS)
    (OUT / "marks.json").write_text(json.dumps(marks_doc, separators=(",", ":")))
    (OUT / ".nojekyll").write_text("")

    # ---- team pages
    for t in teams:
        diff = t["won"] - t["expected"]
        summary = f'{tourlink(t["tournament_id"], t["event"])}, {e(t["date"])}{f" ({host_link(t)})" if t["scene"] else ""}. '
        f = t.get("finish")
        if f and "first" in f:
            summary += (f"<b>Finished {f['label']} of {t['n_teams']} teams</b> "
                        f"({e(f['bracket'])}, {f['in_bracket']}-team knockout). ")
        elif f:
            summary += f"<b>Didn't reach the {f['in_bracket']}-team knockout bracket ({e(f['bracket'])}).</b> "
        elif t["place"]:
            summary += f"<b>Placed {ordinal(t['place'])} of {t['n_teams']} teams.</b> "
        summary += (f"Won {t['won']} of {t['games']} rated games, {abs(diff):.1f} {'more' if diff >= 0 else 'fewer'} "
                    "than the pregame predictions expected. ")
        if t["queen_id"]:
            summary += f"Queen {plink(t['queen_id'], t['queen'])}"
            summary += f" (seat win {pct(t['queen_seat_win'])} now)" if t["queen_seat_win"] else ""
            summary += f"; regular drones average {pct(t['drone_seat_win'])}." if t["drone_seat_win"] else "."
        links = []
        if t["team_url"]:
            links.append(f'<a href="{e(t["team_url"])}">Team on HiveMind ↗</a>')
        if t["tournament_url"]:
            links.append(f'<a href="{e(t["tournament_url"])}">Tournament on HiveMind ↗</a>')
        links += [f'<a href="{e(u)}">Challonge: {e(u.split("//")[-1].replace("challonge.com/", ""))} ↗</a>' for u in t["brackets"]]
        roster = [[plink(m["id"], m["name"], cls="queen" if m["queen"] > m["drone"] else ""),
                   "Roster only" if m["queen"] + m["drone"] == 0 else "Queen and drone" if m["queen"] and m["drone"]
                   else "Queen" if m["queen"] else "Drone",
                   str(m["queen"] or ""), str(m["drone"] or ""), pct(m["seat_win"]) if m["seat_win"] else "–",
                   str(len(player_teams.get(m["id"], [])) or "")] for m in roster_order(t["members"])]
        sims = [[e(s["date"]), tourlink(tid_of[s["key"]], s["event"]),
                 f'<a href="../teams/{team_file(s["key"])}.html">{e(s["name"])}</a>'
                 + (' <span class="pill">same queen</span>' if s["same_queen"] else ""),
                 finish_of(s), e(", ".join(s["shared_names"])), f"{100 * s['overlap']:.0f}%"] for s in t["similar"]]
        # games grouped by opponent: most recently played opponent first, newest game first
        by_opp = defaultdict(list)
        for g, side in games_by_team[t["key"]]:
            by_opp[g["gold_team" if side == "blue" else "blue_team"]].append((g, side))
        opp_rows, opp_blocks = [], []
        for oname, gs in sorted(by_opp.items(), key=lambda kv: max(g["start"] for g, _ in kv[1]), reverse=True):
            gs.sort(key=lambda gs_: gs_[0]["start"], reverse=True)
            opp = team_by_ev.get((gs[0][0]["event"], oname))
            w = sum(1 for g, s in gs if g["blue_won"] == (s == "blue"))
            x = sum(g["p_blue"] if s == "blue" else 1 - g["p_blue"] for g, s in gs)
            olabel = tlink(opp) if opp else e(oname or "—")
            res = f'<span class="{"good" if w > len(gs) - w else "bad" if w < len(gs) - w else ""}">{w}–{len(gs) - w}</span>'
            ofin = finish_of(opp) if opp else ""
            opp_rows.append([olabel, e(gs[0][0]["start"]), res, f"{x:.1f}",
                             f'<span class="{"good" if w - x >= 1 else "bad" if w - x <= -1 else ""}">{w - x:+.1f}</span>', ofin])
            rows_g = []
            for g, side in gs:
                won = g["blue_won"] if side == "blue" else not g["blue_won"]
                p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
                seats = [g[side][0]] + by_warrior(g[side][1:])
                lineup = ", ".join(plink(x_["id"], x_["name"]) if x_["id"] else "unknown" for x_ in seats)
                rows_g.append([e(g["start"]), f'<span class="pill {side}">{side.title()}</span> {lineup}', e(g["map"]),
                               f'<span class="{"good" if won else "bad"}">{"Won" if won else "Lost"}</span>', pct(p),
                               "Logged in" if g["source"] == "hm" else "Inferred",
                               f'<a href="https://kqhivemind.com/game/{g["id"]}">game {g["id"]}</a>'])
            opp_blocks.append(f'<details><summary>vs {olabel} · {res} · expected {x:.1f} · last {e(gs[0][0]["start"])}</summary>'
                              + table(['When (PT)', 'Lineup (queen first)', 'Map', 'Result', 'Pregame win', 'Lineup', 'HiveMind'],
                                      rows_g, left={0, 1, 2, 5, 6}) + "</details>")
        body = f"""<h1>{e(t['name'])}</h1><p>{summary}</p><div class="links">{''.join(links)}</div>
<h2>Roster</h2>{table(['Player', 'Played', 'Queen games', 'Drone games', 'Current seat win', 'Tournament teams'], roster, left={0, 1})}
<p class="muted">Seat counts come from rated games. Players listed only on the HiveMind roster show no games.</p>
<h2>Similar teams</h2>
<p class="muted">{SIM_NOTE if sims else NO_SIM_NOTE}</p>
{table(['Date', 'Tournament', 'Team', 'Place', 'Shared players', 'Overlap'], sims, left={0, 1, 2, 4}) if sims else ''}
<h2>Opponents</h2>{table(['Opponent', 'Last played (PT)', 'Games', 'Expected wins', 'Wins vs expected', 'Their finish'], opp_rows, left={0, 1})}
<p class="muted">Most recent opponent first. Games is this team's game wins and losses against them; expected wins sum the pregame win probabilities.</p>
<h2>Games by opponent</h2><div class="games">{''.join(opp_blocks)}</div>"""
        (OUT / "teams" / f"{tfile[t['key']]}.html").write_text(page(t["name"], body, 1, updated))

    # ---- tournament pages
    tour_rows = []
    for tid, ts in by_tour.items():
        t0 = ts[0]
        ts = sorted(ts, key=lambda x: (finish_key(x), -x["won"] / max(x["games"], 1)))
        rows = [[finish_of(x), tlink(x), plink(x["queen_id"], x["queen"]) if x["queen_id"] else "–",
                 str(x["games"]), f"{x['won']}–{x['games'] - x['won']}",
                 f'<span class="{"good" if x["won"] - x["expected"] >= 1 else "bad" if x["won"] - x["expected"] <= -1 else ""}">'
                 f"{x['won'] - x['expected']:+.1f}</span>"] for x in ts]
        links = [f'<a href="{e(t0["tournament_url"])}">Tournament on HiveMind ↗</a>'] if t0["tournament_url"] else []
        links += [f'<a href="{e(u)}">Challonge: {e(u.split("//")[-1].replace("challonge.com/", ""))} ↗</a>' for u in t0["brackets"]]
        sheets = team_sheets.get(int(tid), [])
        links += [f'<a href="{e(sh["url"])}">Team sheet{f": {e(sh["name"])}" if len(sheets) > 1 else ""} ↗</a>' for sh in sheets]
        if int(tid) in checks:
            c = checks[int(tid)]
            miss = c["games"] - c["rated"] + c["unmatched_games"]
            links.append(f'<a href="{tid}-check.html">Data check{f": {miss} games missing" if miss else ""}</a>')
        n_games = sum(x["games"] for x in ts) // 2
        body = f"""<h1>{e(t0['event'])}</h1><p>{e(t0['date'])}{f" · {host_link(t0)}" if t0['scene'] else ''} · {t0['n_teams']} teams ({len(ts)} with rated games) · {n_games} rated games</p>
<div class="links">{''.join(links)}</div>
<h2>Teams</h2>{table(['Place', 'Team', 'Queen', 'Games', 'Won', 'Wins vs expected'], rows, left={0, 1, 2})}
<p class="muted">Finish is where the team went out of the knockout bracket (tied places share a range, "Groups" if it didn't reach it), out of every team in the tournament, where the bracket is known. Wins vs expected compares each team's game wins with the sum of its pregame win probabilities.</p>"""
        body += played_like_tournament(perf_doc, str(tid), plink)
        (OUT / "tournaments" / f"{tid}.html").write_text(page(t0["event"], body, 1, updated))
        winner = next((x for x in ts if x["place"] == 1), None)
        tour_rows.append((t0["date"], [e(t0["date"]), tourlink(tid, t0["event"], 0), host_link(t0, 0), str(t0["n_teams"]),
                                       f'<a href="teams/{tfile[winner["key"]]}.html">{e(winner["name"])}</a>' if winner
                                       else f'{e(bracket_winner[tid])} <span class="muted">(no rated games)</span>' if tid in bracket_winner
                                       else "–"]))

    # ---- player pages
    for pid in sorted(has_page):
        parts = []
        for role in ("queen", "drone"):
            r = rating.get((pid, role))
            if r:
                parts.append(f'<div class="stat">{role.title()} seat win<b>{pct(r["seat_win"])}</b>'
                             f'<span class="muted">{pct(r["seat_win_lo"])}–{pct(r["seat_win_hi"])} · {r["games"]} games · last {e(r["last_played"])}</span></div>')
        ds = stats.get((pid, "drone"))
        if ds and ds.get("first_sw") is not None:
            parts.append(f'<div class="stat">First speed warrior<b>{pct(ds["first_sw"])}</b>'
                         f'<span class="muted">of {ds["stat_games"]} logged drone games · first to take speed {pct(ds.get("first_speed"))} · '
                         f'speed warrior {pct(ds["speed_warrior_share"])} of the time</span></div>')
        rp = role_prof.get(pid)
        if rp:
            mn = roles_doc["means"]
            pts = rp["warrior_points"]
            parts.append(f'<div class="stat">Objective pusher<b>{pct(rp["time"])}</b>'
                         f'<span class="muted">of drone time spent off warrior (average {pct(mn["time"])}) · {rp["berries"]:.1f} berries and {rp["snail"]:.0f} px of snail '
                         f'per drone game (average {mn["berries"]:.1f} and {mn["snail"]:.0f}) · {rp["n"]} logged drone games through '
                         f'{e(roles_doc["through"])}<br>As one of a team&#39;s three warriors, this moves the team&#39;s win chance '
                         f'<b class="{"good" if pts > 0.05 else "bad" if pts < -0.05 else ""}" style="display:inline;font-size:inherit">{pts:+.1f} points</b> '
                         f'in the ratings; as the team&#39;s designated drone (its most berries and snail) it doesn&#39;t count.</span></div>')
        al = aliases.get(pid, [])
        al_txt = ""
        if al:
            def where(a):
                return ", ".join(x for x in (a["roster"] and f"{a['roster']} roster{'s' * (a['roster'] > 1)}",
                                             a["sheet"] and f"{a['sheet']} team sheet{'s' * (a['sheet'] > 1)}",
                                             a["login"] and f"{a['login']} login{'s' * (a['login'] > 1)}") if x)
            al_txt = "<p class=\"muted\">Also appears as " + "; ".join(f"{e(a['name'])} ({where(a)})" for a in al) + ".</p>"
        rows = []
        for t, m in sorted(player_teams.get(pid, []), key=lambda tm: tm[0]["date"], reverse=True):
            seat = "Roster only" if m["queen"] + m["drone"] == 0 else "Queen" if m["queen"] >= m["drone"] else "Drone"
            mates = ", ".join(plink(x["id"], x["name"]) for x in roster_order(t["members"]) if x["id"] != pid and x["queen"] + x["drone"] > 0)
            rows.append([e(t["date"]), tourlink(t["tournament_id"], t["event"]), tlink(t, clipped=True), seat, finish_of(t),
                         f"{t['won']}–{t['games'] - t['won']}", mates])
        top3 = sum(1 for t, _ in player_teams.get(pid, []) if t["place"])
        finishes = []
        for t, m in player_teams.get(pid, []):
            if m["queen"] + m["drone"] == 0:
                continue
            d = date.fromisoformat(t["date"][:10])
            fin = finish_of(t)
            finishes.append((d, " · ".join(x for x in (f"{d:%b %-d}", e(t["event"]), e(clip(t["name"])), fin and e(fin),
                                                         f"{t['won']}–{t['games'] - t['won']}") if x)))
        lg = legacy["players"].get(str(pid))
        for h in lg["history"] if lg else []:
            d = date.fromisoformat(h["date"][:10])
            finishes.append((d, f"{d:%b %-d} · {e(h['tournament'])} · {e(clip(h['team']))} · {h['games_won']}–{h['games_lost']}"))
        # one chart per role, each with its own percentile cutoff
        role_charts = []
        for role in ("queen", "drone"):
            pts = sorted(history[pid].get(role, []))
            if not pts:
                continue
            role_charts.append((role, rating_chart([{"label": role.title(), "role": role, "pts": pts}], finishes,
                                                   role in marks_doc["scene"].get(scene.get(pid, ""), {}),
                                                   scene.get(pid, ""))))
        role_charts = [(r, c) for r, c in role_charts if c]
        chart = "".join(c.replace('<div class="card chart">', f'<div class="card chart"><div class="kicker">{r}</div>', 1)
                        for r, c in role_charts)
        mrows = []
        for b, (n, w, x, v) in sorted(mate_stats[pid].items(), key=lambda kv: -kv[1][0])[:15]:
            if n < 3:
                break
            d, sd = w - x, math.sqrt(v)
            cls = "good" if d >= 2 * sd else "bad" if d <= -2 * sd else ""
            mrows.append([plink(b), str(n), f"{w}–{n - w}", f"{x:.1f}",
                          f'<span class="{cls}">{d:+.1f}</span>', f"±{2 * sd:.1f}"])
        mates_html = (f"<h2>Most frequent teammates</h2>"
                      + table(["Teammate", "Games together", "Record", "Expected wins", "Wins vs expected", "Noise (±2 sd)"],
                              mrows, left={0})
                      + '<p class="muted">Expected wins sum the pregame win probabilities, which already account for both '
                        "players' ratings, so wins vs expected is how the pair did beyond what their ratings predict. "
                        "Colored when it is outside ±2 standard deviations of chance; with 15 teammates shown, about one "
                        "such color is expected by luck alone.</p>") if mrows else ""
        rivals_html = ""
        for role in ("queen", "drone"):
            me = rating.get((pid, role))
            if not me or me["games"] < MIN_BOARD_GAMES:
                continue
            riv = [(b, st) for b, st in sorted(rival_stats[(pid, role)].items(), key=lambda kv: -kv[1][0])
                   if st[0] >= RIVAL_MIN_MEET and (r := rating.get((b, role))) and r["games"] >= MIN_BOARD_GAMES][:RIVAL_SHOW]
            if len(riv) < RIVAL_MIN:
                continue
            ahead = sum(1 for b, _ in riv if me["seat_win"] > rating[(b, role)]["seat_win"])
            rrows = []
            for b, (n, w, x, v) in sorted(riv, key=lambda kv: -rating[(kv[0], role)]["seat_win"]):
                them = rating[(b, role)]
                d, sd = w - x, math.sqrt(v)
                cls = "good" if d >= 2 * sd else "bad" if d <= -2 * sd else ""
                rrows.append([plink(b), slink(scene.get(b, "")) if scene.get(b) else "", pct(them["seat_win"]),
                              str(n), f"{w}–{n - w}", f'<span class="{cls}">{d:+.1f}</span>'])
            # where the player falls among them, as a marker row in seat-win order
            at = sum(1 for b, _ in riv if rating[(b, role)]["seat_win"] > me["seat_win"])
            rrows.insert(at, [f"<b>{e(names.get(pid))}</b> <span class=\"muted\">this player</span>", "", f"<b>{pct(me['seat_win'])}</b>", "", "", ""])
            rivals_html += (f'<h3>{role.title()}: ahead of {ahead} of {len(riv)}</h3>'
                            + table(["Rival", "Scene", "Seat win", "Games against", "Record", "Wins vs expected"], rrows, left={0, 1}))
        if rivals_html:
            rivals_html = ("<h2>Familiar rivals</h2>" + rivals_html
                           + f'<p class="muted">The same-role opponents this player met most in the past {RIVAL_YEARS} years '
                             f"(at least {RIVAL_MIN_MEET} games, {MIN_BOARD_GAMES}+ games in the role), ordered by current seat win, "
                             f"with this player's row placed among them. Drones count only close games, where the pregame win "
                             f"chance was within {100 * RIVAL_CLOSE:.0f} points of even; queens count every game, since a queen "
                             "meets one other queen per game. Record is this player's team against theirs; wins vs expected "
                             "compares it with the pregame win chances, colored when outside ±2 standard deviations of chance. "
                             f"Shown when there are {RIVAL_MIN}+ such rivals.</p>")
        alias_html = ""
        if suspects.get(pid):
            arows = []
            for other, oname, ogames, ospan, r in sorted(suspects[pid], key=lambda x: -x[4]["score"]):
                who = (f'{e(oname)} <span class="muted">old sheets (2016–2020), not linked</span>' if other < 0
                       else plink(other, oname))
                arows.append([who, str(ogames), e(ospan.replace("..", " to ")), e(r["matched"]),
                              f"{r['teammates']:.2f}", e(", ".join(r["shared_mates"][:3]))])
            alias_html = ("<h2>Possibly the same player</h2>"
                          + table(["Other id", "Games", "Dates", "Names", "Shared teammates", "Teammates in common"],
                                  arows, left={0, 2, 3, 5})
                          + '<p class="muted">Flagged by a scan, not confirmed: a similar name, the same teammates, and never '
                            "in one game together, which one person can't be. It may be a second HiveMind account or an old "
                            "spreadsheet name that never got linked; it may also be two people. Shared teammates is the "
                            "cosine similarity of who each played with (1 = the same people, as often). Confirmed pairs are "
                            "merged and their games rated as one player.</p>")
        legacy_html = ""
        if lg:
            lrows = [[e(h["date"]), f'<a href="../tournaments/legacy/{e(h["code"])}.html">{e(h["tournament"])}</a>',
                      f'<span title="{e(h["team"])}">{e(clip(h["team"]))}</span>' if clip(h["team"]) != h["team"] else e(h["team"]),
                      e(h["as"]), f"{h['games_won']}–{h['games_lost']}"] for h in sorted(lg["history"], key=lambda h: h["date"], reverse=True)]
            legacy_html = (f"<h2>Before HiveMind (2016–2020)</h2><p class=\"muted\">From the old KQTrueSkill spreadsheets, "
                           f"where this player is listed as {e(' / '.join(lg['names']))}. Record is the team's game wins and losses.</p>"
                           + table(["Date", "Tournament", "Team", "Listed as", "Team games"], lrows, left={0, 1, 2, 3}))
        scenes_html = ""
        if pid in scene_hist:
            scenes_html = (f'<details class="card note explain"><summary><h2>Scenes</h2> <span class="muted">'
                           f'{scene_summary(scene_hist[pid])}</span></summary>{scene_chart(scene_hist[pid])}'
                           '<p class="muted">Days this player played at home, by scene, each quarter: casual games at the '
                           "cabinet's scene (the scene most of its regulars claim) and local tournaments at the host's. "
                           "Majors, drawing players from five or more scenes, are travel and sit faint on top. The strip "
                           "below is the scene the player counts in: a move needs a clear new home (10+ days, 60% of their "
                           "home play over the past year) two quarters running, or one when it matches the scene they "
                           "picked on HiveMind, and is dated from their first day there. Hover a quarter for its days.</p></details>")
        counted_of = {int(t["key"]): m["queen"] + m["drone"] for t, m in player_teams.get(pid, []) if t["key"].isdigit()}
        my_names = {w.split()[0].lower() for w in [names.get(pid, "")] + [a["name"] for a in aliases.get(pid, [])] if w.split()}
        debug_html = data_debug_html(pid, [(tid, checks[tid], t) for tid, t in debug_teams.get(pid, [])],
                                     counted_of, team_sheets, team_page, my_names)
        if debug_html:
            debug_players.append((pid, names.get(pid, str(pid)), scene.get(pid, "")))
        body = f"""<h1>{e(names.get(pid))}</h1>
<p>{slink(scene.get(pid, ''))}{scene_moves.get(pid, '')}{' · ' if scene.get(pid) else ''}{len(rows)} tournament teams · {top3} top-3 finishes · <a href="https://kqhivemind.com/user/{pid}">HiveMind profile ↗</a> · <a href="../highlights/find.html?player={pid}">Find games</a></p>
{al_txt}<div class="stats">{''.join(parts) or '<p class="muted">Too few games for a rating.</p>'}</div>
<p class="muted">Seat win is the chance this player's team beats an average established team, with everyone else average.{f' Objective pusher is the share of drone time spent off warrior. On each team the drone with the most berries and snail is the designated drone, and the other three are its warriors. Warriors who push objectives more lose more than their ratings predict, so the ratings shift each game&#39;s odds by {roles_doc["b_wtime"]:g} &times; the gap in the two teams&#39; warriors&#39; average objective-pusher share (re-tuned each half-year; <a href="../method.html#model">How it works</a>).' if rp else ''}</p>
{scenes_html}
{f'<h2>Rating over time</h2>{chart}<p class="muted">Seat win after each day played; the shaded band is the rating ± one standard deviation. The dashed lines are ranks, not win chances: the upper one (Next) is the seat win the player needs to reach the next rank band (top half, top 25%, 10%, 5% or 1% of players with {MIN_BOARD_GAMES}+ games in the role), and the lower one (Now in) is the floor of the band they are in now, the seat win they would drop out of it below. Below the median there is no floor; in the top 1% there is no next band. It is drawn as the cutoff stood at the end of each month, ranking everyone who had {MIN_BOARD_GAMES}+ games by then at their rating at the time, so it rises and falls with the strength of the field. The buttons switch between ranking among all players and among the player&#39;s scene (a scene needs 10+ such players in the role, and a band only counts when at least one player is in it). Gaps of six months or more without games are cut out of the time axis. Hover or tap for dates, games and events, plus the player&#39;s tournament finishes (place, record) within {NEARBY_DAYS} days of that day.</p>' if chart else ''}
{rivals_html}
{mates_html}
{alias_html}
<h2>Tournament teams</h2>{table(['Date', 'Tournament', 'Team', 'Seat', 'Place', 'Record', 'Teammates'], rows, left={0, 1, 2, 3}) if rows else '<p class="muted">No tournament teams with rated games.</p>'}
{played_like_player(perf_doc, pid, tourlink, tour_pages_set)}
{debug_html}
{legacy_html}"""
        (OUT / "players" / f"{pid}.html").write_text(page(names.get(pid, str(pid)), body, 1, updated))

    # ---- pre-HiveMind tournaments (old KQTrueSkill spreadsheets, scripts/legacy_import.py)
    legacy_rows = []
    for lt in legacy["tournaments"]:
        if not lt["teams"]:
            continue
        rows = []
        for t in lt["teams"]:
            mem = ", ".join(plink(m["id"], m["name"], depth=2) if m["id"] in has_page else e(m["name"]) for m in t["members"])
            q = legacy_queen.get((lt["code"], t["name"]))
            qcell = f'{e(q["queen"])} <span class="muted">{float(q["p_queen"]):.0%}</span>' if q else "–"
            rows.append([e(t["name"]), qcell, f"{t['sets_won']}–{t['sets_lost']}", f"{t['games_won']}–{t['games_lost']}", mem])
        srows = [[e(x["date"]), e(x["bracket"]), e(x["team1"]), f"{x['w1']}–{x['w2']}", e(x["team2"])] for x in lt["sets"]]
        n_linked = sum(1 for t in lt["teams"] for m in t["members"] if m["id"] in has_page)
        n_members = sum(len(t["members"]) for t in lt["teams"])
        dates = lt["start"] + (f" to {lt['end']}" if lt["end"] and lt["end"] != lt["start"] else "")
        body = f"""<h1>{e(lt['name'])}</h1><p>{e(dates)}{f" · {slink(lt['scene'], 2)}" if lt['scene'] else ''} · {len(lt['teams'])} teams · {len(lt['sets'])} sets · {n_linked} of {n_members} roster spots linked to a current player page</p>
<p class="muted">Before HiveMind: rosters and set scores from the old KQTrueSkill spreadsheets (2016–2020). Teams are ordered by game win rate; there are no placements or per-game details.</p>
<h2>Teams</h2>{table(['Team', 'Likely queen', 'Sets', 'Games', 'Roster (as listed)'], rows, left={0, 1, 4})}
<p class="muted">The sheets don't say who queened. The likely queen and its probability come from listing order, the player's other old teams and, for players with a HiveMind account, how often they queen there.</p>
<h2>Sets</h2>{table(['Date', 'Bracket', 'Team', 'Score', 'Team'], srows, left={0, 1, 2, 4})}"""
        (OUT / "tournaments" / "legacy" / f"{lt['code']}.html").write_text(page(lt["name"], body, 2, updated))
        best = lt["teams"][0]
        legacy_rows.append([e(lt["start"]), f'<a href="tournaments/legacy/{e(lt["code"])}.html">{e(lt["name"])}</a>', slink(lt["scene"], 0),
                            str(len(lt["teams"])), e(best["name"])])
    legacy_rows.reverse()

    # ---- scene pages: tournaments a scene hosted (major or minor), its top players, and its
    # best finishes anywhere by teams with two or more of its players
    cutoff = (date.fromisoformat(updated) - timedelta(days=365)).isoformat()
    tours = {}  # tournament id -> facts for the scene pages
    for tid, ts in by_tour.items():
        t0 = ts[0]
        played = {m["id"] for x in ts for m in x["members"] if m["id"] > 0 and m["queen"] + m["drone"] > 0}
        field = {scene[p] for p in played if scene.get(p)}
        tours[tid] = {"t0": t0, "teams": ts, "scenes": field, "host": HOST_SCENE.get(t0["scene"], ""),
                      "major": t0["n_teams"] >= MAJOR_TEAMS and len(field) >= MAJOR_SCENES,
                      "winner": next((x for x in ts if x["place"] == 1 or finish_rank(x) == 1), None)}
    # play at majors per (id, role): games in the role, and the majors those games were at
    ev_tid = {t["event"]: t["tournament_id"] for t in teams}
    major_games, majors_played = Counter(), defaultdict(set)
    for g in games:
        tid = ev_tid.get(g["event"])
        if tid is None or not tours[tid]["major"]:
            continue
        for side in ("blue", "gold"):
            for i, x in enumerate(g[side]):
                if x["id"] is not None:
                    key = (x["id"], "queen" if i == 0 else "drone")
                    major_games[key] += 1
                    majors_played[key].add(tid)
    # and at 2016-2020 majors (the old spreadsheets: team game counts, queen when inferred as the rater uses it)
    q_cut = ratings_doc["params"].get("legacy_queen_p", 0.8)
    for lt in legacy["tournaments"]:
        if len(lt["teams"]) < MAJOR_TEAMS or len({m["scene"] for t in lt["teams"] for m in t["members"] if m["scene"]}) < MAJOR_SCENES:
            continue
        for t in lt["teams"]:
            lq = legacy_queen.get((lt["code"], t["name"]))
            queen = lq["queen"] if lq and float(lq["p_queen"] or 0) >= q_cut else None
            for m in t["members"]:
                if m["id"] is not None:
                    key = (m["id"], "queen" if m["name"] == queen else "drone")
                    major_games[key] += t["games_won"] + t["games_lost"]
                    majors_played[key].add(lt["code"])

    def mixed(p):
        """Enough play at majors in the role for the leaderboards."""
        key = (p["id"], p["role"])
        return major_games[key] >= MIN_BOARD_MAJOR_GAMES and len(majors_played[key]) >= MIN_BOARD_MAJORS

    def on_board(p, active_only=True):
        return (p["games"] >= MIN_BOARD_GAMES and mixed(p) and p["id"] in has_page
                and (not active_only or p["last_played"] >= cutoff))

    board_rank = {}  # (id, role) -> place on the full leaderboard (same rule as the index boards)
    for role in ("queen", "drone"):
        rs = sorted((p for p in ratings if p["role"] == role and on_board(p)), key=lambda p: -p["seat_win_lo"])
        board_rank.update({(p["id"], role): i for i, p in enumerate(rs, 1)})

    def winner_cell(tid, depth=1):
        w = tours[tid]["winner"]
        if w:
            return tlink(w, depth)
        return f'{e(bracket_winner[tid])} <span class="muted">(no rated games)</span>' if tid in bracket_winner else "–"

    def locals_of(t, code):
        return [m for m in roster_order(t["members"]) if m["id"] > 0 and m["queen"] + m["drone"] > 0 and scene.get(m["id"]) == code]

    scene_rows = []
    for code in sorted(scene_codes):
        people = [p for p in ratings if p.get("scene") == code and p["id"] in has_page]
        pids = {p["id"] for p in people}
        hosted = sorted((tid for tid, x in tours.items() if x["host"] == code), key=lambda tid: tours[tid]["t0"]["date"], reverse=True)
        majors = [tid for tid in hosted if tours[tid]["major"]]
        minors = [tid for tid in hosted if not tours[tid]["major"]]
        # every team, anywhere, that fielded two or more of this scene's players
        squads = [(t, locals_of(t, code)) for t in teams]
        squads = [(t, ms) for t, ms in squads if len(ms) >= 2]
        tops = sorted(((t, ms) for t, ms in squads if (finish_rank(t) or 99) <= TOP_FINISH),
                      key=lambda tm: tm[0]["date"], reverse=True)
        tops.sort(key=lambda tm: (not tours[tm[0]["tournament_id"]]["major"], finish_rank(tm[0])))
        major_tops = [tm for tm in tops if tours[tm[0]["tournament_id"]]["major"]]
        minor_tops = [tm for tm in tops if not tours[tm[0]["tournament_id"]]["major"]]
        wins = sum(1 for t, _ in major_tops if finish_rank(t) == 1)
        majors_attended = {t["tournament_id"] for t, _ in squads if tours[t["tournament_id"]]["major"]} \
            | {tid for tid, x in tours.items() if x["major"] and code in x["scenes"]}
        legacy_hosted = [lt for lt in legacy["tournaments"] if lt["scene"] == code and lt["teams"]]
        active = [p for p in people if p["last_played"] >= cutoff]
        if not (people or hosted or legacy_hosted):
            continue

        def best_local(tid):
            mine = [(t, locals_of(t, code)) for t in tours[tid]["teams"]]
            mine = [(t, ms) for t, ms in mine if ms]
            if not mine:
                return "–"
            t, ms = min(mine, key=lambda tm: (finish_key(tm[0]), -len(tm[1])))
            return f'{tlink(t)} <span class="muted">{e(finish_of(t)) or "–"}</span>'

        def tour_table(tids, major):
            rows = []
            for tid in tids:
                x = tours[tid]
                t0 = x["t0"]
                n_local = sum(1 for t in x["teams"] if locals_of(t, code))
                row = [e(t0["date"]), tourlink(tid, t0["event"]), str(t0["n_teams"])]
                if major:
                    row += [str(len(x["scenes"])), winner_cell(tid), best_local(tid)]
                else:
                    row += [str(n_local), winner_cell(tid)]
                rows.append(row)
            if major:
                return table(["Date", "Tournament", "Teams", "Scenes", "Winner", f"Best {e(code)} team"], rows, left={0, 1, 4, 5})
            return table(["Date", "Tournament", "Teams", f"{e(code)} teams", "Winner"], rows, left={0, 1, 4})

        def finish_table(tms):
            rows = []
            for t, ms in tms:
                x = tours[t["tournament_id"]]
                others = [m for m in roster_order(t["members"]) if m["id"] > 0 and m["queen"] + m["drone"] > 0 and m not in ms]
                lineup = ", ".join(plink(m["id"], m["name"], cls="queen" if m["queen"] > m["drone"] else "") for m in ms)
                if others:
                    lineup += ' <span class="muted">with ' + ", ".join(
                        f'{plink(m["id"], m["name"])}{f" ({slink(scene[m["id"]])})" if scene.get(m["id"]) else ""}' for m in others) + "</span>"
                where = "home" if x["host"] == code else host_link(x["t0"])
                rows.append([f'<b>{e(finish_of(t))}</b>', e(t["date"]), tourlink(t["tournament_id"], t["event"]), where,
                             tlink(t), f"{len(ms)} of {len(ms) + len(others)}", lineup])
            return table(["Finish", "Date", "Tournament", "Host", "Team", f"{e(code)} players", "Lineup"], rows, left={1, 2, 3, 4, 6})

        boards = []
        for role in ("queen", "drone"):
            rs = sorted((p for p in active if p["role"] == role and p["games"] >= MIN_BOARD_GAMES), key=lambda p: -p["seat_win_lo"])[:15]
            label = "Queens" if role == "queen" else "Drones"
            if not rs:
                boards.append(f'<div><h3>{label}</h3><p class="muted">No {role}s with {MIN_BOARD_GAMES}+ games in the role who played in the past year.</p></div>')
                continue
            boards.append(f"<div><h3>{label}</h3>" + table(
                ["#", "Player", "Seat win", "Range", "Games", "Overall"],
                [[str(i), plink(p["id"]), pct(p["seat_win"]), f'{pct(p["seat_win_lo"])}–{pct(p["seat_win_hi"])}', str(p["games"]),
                  f'#{board_rank[(p["id"], role)]}' if (p["id"], role) in board_rank else "–"] for i, p in enumerate(rs, 1)],
                left={0, 1}) + "</div>")
        everyone = sorted({p["id"]: p for p in people}.values(), key=lambda p: e(names.get(p["id"], "")).lower())
        games_of = defaultdict(int)
        for p in people:
            games_of[p["id"]] += p["games"]
        roll = '<div class="names">' + "".join(
            f'<span>{plink(p["id"])} <span class="muted">{games_of[p["id"]]}</span></span>' for p in everyone) + "</div>"
        lrows = [[e(lt["start"]), f'<a href="../tournaments/legacy/{e(lt["code"])}.html">{e(lt["name"])}</a>', str(len(lt["teams"]))]
                 for lt in sorted(legacy_hosted, key=lambda lt: lt["start"], reverse=True)]

        stats_html = "".join(f'<div class="stat">{k}<b>{v}</b></div>' for k, v in (
            ("Players", f"{len(pids):,}"), ("Active in the past year", f"{len({p['id'] for p in active}):,}"),
            ("Majors hosted", len(majors)), ("Minors hosted", len(minors)),
            ("Majors attended", len(majors_attended)), ("Major wins", wins), (f"Major top-{TOP_FINISH}s", len(major_tops))))
        sections = [f'<p class="kicker">Scene</p><h1>{e(code)}</h1>',
                    f'<div class="stats">{stats_html}</div>',
                    f'<p class="muted">A major has {MAJOR_TEAMS}+ teams and rated players from {MAJOR_SCENES}+ scenes; any other tournament is a minor. '
                    "A player's scene is the one they sign in to HiveMind with most, unless they clearly play elsewhere: "
                    "10+ days and 60%+ of their home play in the past two years at another scene's locals and tournaments "
                    "(events drawing players from 5+ scenes don't count as home play). Hosted tournaments are those on this scene's HiveMind page.</p>"]
        sections.append(f"<h2>Major tournaments held</h2>" + (tour_table(majors, True) if majors else f'<p class="muted">{e(code)} hasn&rsquo;t hosted a major with rated games.</p>'))
        if not minors:
            minors_html = '<p class="muted">No minors with rated games.</p>'
        else:
            minors_html = tour_table(minors[:MAX_MINORS_SHOWN], False)
            if len(minors) > MAX_MINORS_SHOWN:
                minors_html += (f'<details class="more"><summary>Show all {len(minors)} minors '
                                f'({len(minors) - MAX_MINORS_SHOWN} older)</summary>{tour_table(minors[MAX_MINORS_SHOWN:], False)}</details>')
        sections.append("<h2>Minor tournaments held</h2>" + minors_html)
        sections.append(f'<h2>Top finishes</h2><p class="muted">Teams with two or more {e(code)} players that finished top {TOP_FINISH} '
                        f"at a major, anywhere. Best finish first, then newest. "
                        f"{e(code)} players are listed first; teammates from elsewhere follow in grey.</p>"
                        + (finish_table(major_tops) if major_tops else '<p class="muted">None yet.</p>'))
        if minor_tops:
            sections.append(f'<details class="more"><summary>Top finishes at minors ({len(minor_tops)})</summary>{finish_table(minor_tops)}</details>')
        sections.append(f'<h2>Top players</h2><p class="muted">Ranked like the leaderboard: by the low end of the seat win range, '
                        f"among players with {MIN_BOARD_GAMES}+ games in the role who played in the past year. "
                        f"Overall is the place on the full leaderboard, which also needs {MIN_BOARD_MAJOR_GAMES}+ games in the role "
                        f"at {MIN_BOARD_MAJORS}+ majors (– if not).</p>"
                        f'<div class="grid2">{"".join(boards)}</div>')
        if lrows:
            sections.append(f'<h2>Before HiveMind (2016–2020)</h2>' + table(["Date", "Tournament", "Teams"], lrows, left={0, 1}))
        if everyone:
            sections.append(f'<details class="more"><summary>Everyone in {e(code)} ({len(everyone)} players, with rated games)</summary>{roll}</details>')
        (OUT / "scenes" / f"{scene_file(code)}.html").write_text(page(f"{code} scene", "\n".join(sections), 1, updated))
        best = min(((p, board_rank[(p["id"], p["role"])]) for p in active if (p["id"], p["role"]) in board_rank),
                   key=lambda pr: pr[1], default=None)
        scene_rows.append(((-len(major_tops), -wins, -len({p["id"] for p in active}), -len(pids)), [
            slink(code, 0), f"<b>{len(major_tops)}</b>", str(wins), str(len(majors)), str(len(minors)),
            f"{len(pids):,}", f"{len({p['id'] for p in active}):,}",
            f'{plink(best[0]["id"], depth=0)} <span class="muted">#{best[1]} {best[0]["role"]}</span>' if best else "–"]))
    scene_rows.sort(key=lambda r: r[0])
    body = f"""<h1>Scenes</h1>
<p>Every local Killer Queen scene with rated players or hosted tournaments, ranked by top-{TOP_FINISH} finishes at majors (then major wins, then active players).</p>
<p class="muted">A major has {MAJOR_TEAMS}+ teams and rated players from {MAJOR_SCENES}+ scenes. A scene's top-{TOP_FINISH} finishes count teams with two or more of its players that finished top {TOP_FINISH} at a major, wherever it was held.</p>
<input type="search" placeholder="Filter scenes" data-filter="#scene-table" aria-label="Filter scenes">
{table(['#', 'Scene', f'Major top-{TOP_FINISH}s', 'Major wins', 'Majors hosted', 'Minors hosted', 'Players', 'Active', 'Top-ranked player'], [[str(i)] + r for i, (_, r) in enumerate(scene_rows, 1)], 'scene-table', left={0, 1, 8})}"""
    (OUT / "scenes.html").write_text(page("Scenes", body, 0, updated).replace('href="../', 'href="'))

    # ---- index
    boards, top_sw, full_board = {"active": [], "all": []}, {}, {}
    for scope in ("active", "all"):
        for role in ("queen", "drone"):
            full = sorted((p for p in ratings if p["role"] == role and on_board(p, scope == "active")),
                          key=lambda p: -p["seat_win_lo"])
            # who'd make the shown 50 but for too little play at majors
            bar = full[49]["seat_win_lo"] if len(full) >= 50 else -1.0
            unmixed = [p for p in ratings if p["role"] == role and p["games"] >= MIN_BOARD_GAMES and p["id"] in has_page
                       and (scope == "all" or p["last_played"] >= cutoff) and not mixed(p) and p["seat_win_lo"] > bar]
            unmixed.sort(key=lambda p: -p["seat_win_lo"])
            if scope == "active":
                full_board[role] = full
            # plausible ranks over the whole board, not just the 50 shown
            rr = rank_ranges(full)
            rs = full[:50]
            if scope == "active":
                top_sw[role] = max((p["seat_win"] for p in rs[:5]), default=None)
            idle = "Hover a player to shade where they plausibly rank."
            heads = ["#", "Player", "Scene", "Seat win", "Range", "Games"] + (["Last"] if scope == "all" else [])
            boards[scope].append(f"<div><h2>{'Queens' if role == 'queen' else 'Drones'}</h2>"
                                 f'<p class="muted rankhint" id="hint-{role}-{scope}" data-idle="{idle}">{idle}</p>' + table(
                heads,
                [[str(i), plink(p["id"], depth=0), slink(p["scene"], 0), pct(p["seat_win"]),
                  f'{pct(p["seat_win_lo"])}–{pct(p["seat_win_hi"])}', str(p["games"])]
                 + ([f'<span class="{"" if p["last_played"] >= cutoff else "muted"}">{e(p["last_played"][:7])}</span>'] if scope == "all" else [])
                 for i, p in enumerate(rs, 1)],
                left={0, 1, 2}, cls="ranked", attrs=f' data-hint="hint-{role}-{scope}"',
                row_attrs=[f' data-lo="{lo}" data-hi="{hi}" data-name="{e(p["name"])}" title="Plausibly #{lo}–#{hi}"'
                           for p, (lo, hi) in zip(rs, rr)])
                                 + (f'<p class="muted">Not ranked for too little play at majors (would make this top 50): ' + ", ".join(
                                     f'{plink(p["id"], depth=0)} ({major_games[(p["id"], role)]} games at '
                                     f'{len(majors_played[(p["id"], role)])} major{"" if len(majors_played[(p["id"], role)]) == 1 else "s"})'
                                     for p in unmixed) + ".</p>" if unmixed else "") + "</div>")
    tour_rows.sort(key=lambda r: r[0], reverse=True)
    body = f"""<h1>KQ Ratings</h1>
{dropped_html(checks, updated, find_box(debug_players))}<p>Separate queen and drone ratings for Killer Queen players, from {ratings_doc['games']:,} HiveMind games: fully logged-in games plus tournament games whose lineups were inferred from team rosters. Ratings start from {ratings_doc['sources'].get('legacy', 0):,} games of 2016–2020 tournaments (see <a href="#before-hivemind">Before HiveMind</a>). Ranked by the low end of each player's seat win range (players with {MIN_BOARD_GAMES}+ games in the role, {MIN_BOARD_MAJOR_GAMES}+ of them at {MIN_BOARD_MAJORS}+ majors, so everyone ranked has been tested against the wider field; local games still count toward every rating; <b>Active</b> shows those who played in the past year, <b>All time</b> everyone).</p>
<details class="card note explain"><summary><h2>Explain Seat Win Percentage</h2></summary>
<p><b>Seat win</b> is the chance a team wins a game with this player in that seat, when the other four teammates and all five opponents are average established players. 50% is average. A 65% drone, dropped into an otherwise even game, makes their team a 65–35 favorite on their own.</p>
<p>It is not the player's win rate: it credits or discounts each result by the strength of the teammates and opponents, so a strong player on a weak team can rate well while losing often, and the reverse.</p>
<p>Queens and drones are rated separately, and a queen swings far more games than any one drone: the best queens are near {pct(top_sw.get('queen'))} while the best drones are near {pct(top_sw.get('drone'))}. Compare queens with queens and drones with drones.</p>
<p>The <b>range</b> is the rating plus or minus one standard deviation, so there is about a two-in-three chance the player's true seat win is inside it. It narrows as they play more and widens a little while they are away. The tables rank by the low end, so a few lucky games aren't enough to reach the top.</p></details>
<p><b><a href="top10.html">Top 5 over time →</a></b> <span class="muted">Everyone who spent real time near the top, and when.</span></p>
<p><b><a href="data-check.html">Data check →</a></b> <span class="muted">Tournament games missing from the ratings, and how to help add them.</span></p>
{'<p><b><a href="changes.html">Rating changes →</a></b> <span class="muted">How much the last data update moved everyone&#39;s ratings.</span></p>' if Path("results/rating_diff.json").exists() else ''}
<p><b><a href="drafts.html">Drafts →</a></b> <span class="muted">Each major draft's pool, rated as it stood going in, and how everyone did after.</span></p>
<p><b><a href="matchup.html">Matchup Win% Calculator →</a></b> <span class="muted">Pit any two lineups against each other: chances to win a game, a Bo3 or a Bo5.</span></p>
<div><div class="tabs" role="group" aria-label="Players shown"><button type="button" data-scope="active" aria-pressed="true">Active (past year)</button><button type="button" data-scope="all" aria-pressed="false">All time</button></div></div>
<div class="grid2" data-board="active">{''.join(boards['active'])}</div>
<div class="grid2" data-board="all" hidden>{''.join(boards['all'])}</div>
<p class="muted">Hover a row (or tap it) to shade the ranks that player plausibly holds: the middle {RANK_Q:.0%} of their ranks when every listed player's skill is redrawn {RANK_DRAWS} times from their rating and its uncertainty. Wide shading means the order there is mostly noise.</p>
<h2 id="tournaments">Tournaments</h2>
<input type="search" placeholder="Filter tournaments" data-filter="#tour-table" aria-label="Filter tournaments">
{table(['Date', 'Tournament', 'Scene', 'Teams', 'Winner'], [r for _, r in tour_rows], 'tour-table', left={0, 1, 2, 4})}
<h2 id="before-hivemind">Before HiveMind (2016–2020)</h2>
<p class="muted">Set results and rosters from the old KQTrueSkill spreadsheets. These {ratings_doc['sources'].get('legacy', 0):,} games feed the ratings above as a warm start (with an inferred queen per team), but they are never scored.</p>
{table(['Date', 'Tournament', 'Scene', 'Teams', 'Best game record'], legacy_rows, 'legacy-table', left={0, 1, 2, 4})}"""
    (OUT / "index.html").write_text(page("Leaderboard", body, 0, updated).replace('href="../', 'href="'))

    # ---- top 5 over time: everyone who plausibly spent real time in the top 5 (scripts/export_rank_history.py)
    rank_doc = json.load(open("results/rank_history.json")) if Path("results/rank_history.json").exists() else {}
    top10, top_k = {}, 5
    for role, rd in rank_doc.items():
        top_k = rd["top_k"]
        months = rd["months"]
        mi = lambda m: int(m[:4]) * 12 + int(m[5:]) - 1
        gap_w = 4  # a cut-out gap keeps this many months of width: room for its label, and plainly a cut
        xs, shift, cut, gaps = {}, 0, [], []
        for i, m in enumerate(months):
            a = months[i - 1] if i else None
            if a and mi(m) - mi(a) >= 6:
                shift += mi(m) - mi(a) - gap_w
                cut.append(m)
                gaps.append([xs[a] + 0.5, mi(m) - shift - 0.5, f"no games {a[:4]}–{m[:4]}" if a[:4] != m[:4] else "no games"])
            xs[m] = mi(m) - shift
        ticks = []
        for m in months:  # one tick per year, at its first month with games, unless it crowds the last
            if (not ticks or m[:4] != ticks[-1][2]) and (not ticks or xs[m] - ticks[-1][0] >= 5):
                ticks.append([xs[m], m[:4], m[:4]])
        label = {m: date(int(m[:4]), int(m[5:]), 1).strftime("%b %Y") for m in months}
        players = [{**p, "href": f"players/{p['id']}.html"} for p in rd["players"]]
        top10[role] = {"x": xs, "idx": {m: i for i, m in enumerate(months)}, "pool": rd["pool"], "cut": cut, "gaps": gaps,
                       "ticks": [t[:2] for t in ticks], "label": label, "xrange": [xs[months[0]] - 0.5, xs[months[-1]] + 0.5],
                       "k": top_k, "clip": 20.5, "race": 0.2, "players": players}
    blob = json.dumps(top10, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    body = f"""<h1>Top {top_k} over time</h1>
<p>Every queen and drone who spent at least six months as a real contender for the top {top_k}, and where each probably ranked at the end of every month, among everyone with {MIN_BOARD_GAMES}+ games in the role who had played in the past year.</p>
<div class="tabs" role="group" aria-label="Role"><button type="button" data-top10="queen" aria-pressed="true">Queens</button><button type="button" data-top10="drone" aria-pressed="false">Drones</button></div>
<div class="card chart"><div class="top10" role="img" aria-label="Expected monthly rank of players who spent real time in the top {top_k}"></div><div class="who" aria-label="Highlight players"></div><script type="application/json">{blob}</script></div>
<p class="muted">A rating is a best guess with an uncertainty, so a rank is too. Each month every player&#39;s skill is redrawn 4,000 times from their rating and its uncertainty, and the whole pool is ranked each time. The line is the player&#39;s expected rank over those draws (averaged on the log scale the axis uses, and lightly smoothed with the months either side), so where two lines cross, one player passed the other; a player the ratings are unsure of drifts toward the middle rather than sitting at a precise spot. Hover or tap a line, or press names under the chart, to pick out players: the rest fade and the picked players get their shading, darkest over the middle half of their ranks and paler out to nine draws in ten. A player keeps the same draw from month to month, so each draw is one believable history rather than noise. The tinted strip is the top {top_k}; the axis is stretched near the top so moves among the top few show, and a player&#39;s line only runs while they were in the race, with at least a 20% chance of the top {top_k} for two months or more in a row. A player earns a line with six or more months as a real contender, at least a 40% chance of the top {top_k}, counting only months with 20+ players in the pool. The stretch with no games (COVID) is cut out of the time axis and doesn&#39;t count as time away. Drones get wider shading than queens: there are three to four times as many of them, so neighbouring ratings crowd closer.</p>
<script src="{PLOTLY}"></script>"""
    (OUT / "top10.html").write_text(page(f"Top {top_k} over time", body, 0, updated).replace('href="../', 'href="'))

    # ---- matchup: pick two lineups (or load tournament teams) and predict games and series, in the browser
    (OUT / "matchup.js").write_text(Path("site_src/matchup.js").read_text())
    # every player's rating by day (scripts/export_matchup_history.py), fetched by the page when
    # "Use ratings at the time" is ticked; else the per-day history kept for players with 10+ games
    if Path("results/matchup_history.json").exists():
        mh = json.load(open("results/matchup_history.json"))["ratings"]
    else:
        epoch, mh = date(1970, 1, 1), defaultdict(list)
        for h in hist_all:
            mh[h["key"]] += [(date.fromisoformat(h["d"]) - epoch).days, h["mu"], h["sg"], h["g"]]
    (OUT / "matchup_history.json").write_text(json.dumps(mh, separators=(",", ":")))
    roster_additions = defaultdict(list)  # (tournament id, team) -> [(id, name)], incl. rows a refresh hasn't applied yet
    for r in csv.DictReader(open("data/roster_additions.csv")) if Path("data/roster_additions.csv").exists() else []:
        if r["tournament_id"].isdigit() and r["user_id"].lstrip("-").isdigit():
            roster_additions[(int(r["tournament_id"]), r["team"])].append((int(r["user_id"]), r["player"]))
    # ---- drafts: each major draft's pool rated as it stood going in, and where everyone went after (site_drafts.py)
    params = ratings_doc["params"]
    c_ref, avg_sigma = model_scale(ratings_doc)
    build_drafts(OUT, {
        "history": History(mh, c_ref, params.get("tau_day", 0.0), params.get("queen_weight", 1.0)),
        "names": names, "has_page": has_page, "scene": scene, "updated": updated, "by_tour": by_tour,
        "legacy": legacy, "legacy_queen": legacy_queen, "scene_codes": scene_codes, "scene_file": scene_file,
        "team_file": team_file, "finish_rank": finish_rank, "clip": clip, "e": e, "pct": pct, "table": table,
        "checks": checks, "bracket_winner": bracket_winner, "roster_additions": roster_additions,
        "page": page, "finish_of": finish_of, "beta": 1.0, "avg_sigma": avg_sigma,
        "sigma0": {"queen": params.get("sigma0_queen") or params["sigma0"], "drone": params["sigma0"]}})
    # ---- data check: per tournament, why games are missing and how to fix them
    tour_pages = {int(t["tournament_id"]) for t in teams}
    for tid, c in checks.items():
        (OUT / "tournaments" / f"{tid}-check.html").write_text(page(f"Data check: {c['name']}",
                                                                    check_body(tid, c, tid in tour_pages, team_sheets.get(tid, [])), 1, updated))
    (OUT / "data-check.html").write_text(page("Data check", check_index_body(checks, find_box(debug_players)), 0, updated))
    (OUT / "matchup.html").write_text(page("Matchup Win% Calculator", matchup_body(ratings_doc, teams, has_page, mh), 0, updated)
                                      .replace('href="../', 'href="'))

    if Path("results/rating_diff.json").exists():  # scripts/rating_diff.py: this update against the last committed ratings
        (OUT / "changes.html").write_text(page("Rating changes", changes_body(json.load(open("results/rating_diff.json")), has_page),
                                               0, updated).replace('href="../', 'href="'))
    if Path("results/cabinets.json").exists():
        (OUT / "cabinets.html").write_text(page("Cabinets", cabinets_body(json.load(open("results/cabinets.json"))), 0, updated)
                                           .replace('href="../', 'href="'))
    # How it works (site_src/how_it_works.html): the one explainer page, public as written
    doc = Path("site_src/how_it_works.html").read_text()
    (OUT / "method.html").write_text(page("How it works", doc, 0, updated).replace('href="../', 'href="'))
    # write-ups linked from How it works' Null results
    if Path("results/clutch.json").exists():
        body = clutch_body(Path("site_src/no_clutch_queens.html").read_text(), json.load(open("results/clutch.json")))
        (OUT / "no-clutch-queens.html").write_text(page("No clutch queens", body, 0, updated).replace('href="../', 'href="'))
    # the former separate Methodology page now lives in How it works
    (OUT / "methodology.html").write_text('<!doctype html><meta charset="utf-8"><title>How it works</title>'
                                          '<meta http-equiv="refresh" content="0; url=method.html">'
                                          '<link rel="canonical" href="method.html"><a href="method.html">How it works</a>')
    # Teammate gaps data check: a self-contained page built by analysis/teammate_gaps/check.py, copied as is
    gaps = Path("analysis/teammate_gaps/data_check.html")
    if gaps.exists():
        shutil.copyfile(gaps, OUT / "teammate_gaps.html")
    # The highlights viewer is a prebuilt static snapshot with its chapter data.
    shutil.copytree("site_src/highlights", OUT / "highlights", dirs_exist_ok=True)
    from build_highlights_index import main as build_highlights_index
    build_highlights_index()
    n = sum(1 for _ in OUT.rglob("*.html"))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"wrote {OUT}/: {n} pages ({len(teams)} teams, {len(by_tour)} tournaments, {len(has_page)} players, "
          f"{len(scene_rows)} scenes), {size:.1f} MB")


if __name__ == "__main__":
    main()
