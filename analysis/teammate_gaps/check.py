"""Build the teammate-gap data-check page.

    python3 analysis/teammate_gaps/check.py ROSTER_DIR analysis/teammate_gaps/data_check.html

ROSTER_DIR holds one <tournament_id>.json per kept HiveMind event, written by
fetch_rosters.py ({"team": [...], "player": [...]} from /api/tournament/{team,player}/).
Runs pairs.py for the model, then adds data-quality flags per pair and writes one
self-contained HTML file (data inlined), so it opens from disk with no server.
"""
import collections, json, os, re, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import kqtrueskill.tournament as T
from kqtrueskill.data import account_merges

roster_dir, out_html = Path(sys.argv[1]), Path(sys.argv[2])
sys.argv = ['pairs.py', os.devnull]
G = runpy.run_path(str(HERE / 'pairs.py'), run_name='pairs')
events, core, pairs, feat = G['events'], G['core'], G['pairs'], G['feat']
E, O, P0, per_event = G['E'], G['O'], G['P0'], G['per_event']
name_of, scene_of, is_queen, rat = G['name_of'], G['scene_of'], G['is_queen'], G['rat']
mates, nev, listed_scene, stats = G['mates'], G['nev'], G['listed_scene'], G['stats']
plays = G['plays']
norm = T.norm_name
merges = account_merges()

# ---- HiveMind rosters -> our player ids (same identity rules as kqtrueskill.tournament) ----
users_by_name = collections.defaultdict(set)
for uid, nm in T.user_tables()['user_names'][['user_id', 'name']].itertuples(index=False):
    users_by_name[norm(nm)].add(int(uid))
rost = {}
for f in roster_dir.glob('*.json'):
    rost[int(f.stem)] = json.load(open(f))
for r in rost.values():
    for p in r['player']:
        if p['user'] and p['name']: users_by_name[norm(p['name'])].add(int(p['user']))
aliases = T._player_aliases()
def identity(p):
    if p['user']: u = int(p['user'])
    else:
        key = norm(p['name'] or '')
        u = aliases.get((key, int(p['tournament']))) or aliases.get((key, None))
        if u is None:
            c = users_by_name.get(key, set()); u = next(iter(c)) if len(c) == 1 else -int(p['id'])
    return merges.get(u, u)

roster_team = {}   # hm team id -> set(ids)
roster_tname = {}  # hm team id -> name
roster_scene = {}  # (eid, pid) -> scene listed on HiveMind roster
on_roster = collections.defaultdict(dict)  # eid -> pid -> hm team id
for tid, r in rost.items():
    eid = ('hm', tid)
    for t in r['team']: roster_tname[t['id']] = t['name']
    by_team = collections.defaultdict(list)
    for p in r['player']:
        if p['team'] is not None: by_team[p['team']].append(p)
    for team, ents in by_team.items():
        ids, seen = set(), {}
        for p in sorted(ents, key=lambda p: not p['user']):
            k = norm(p['name'] or ''); u = seen.get(k) or identity(p); seen.setdefault(k, u)
            ids.add(u); on_roster[eid][u] = team
            if p.get('scene'): roster_scene[(eid, u)] = p['scene'].upper()
        roster_team[team] = ids

rated_tids = {t['team_id'] for t in G['teams']}

# ---- events table ----
ev_rows, ev_idx = [], {}
seen_t = set()
for tid, nm, date, sc, n_teams, kept in sorted(G['all_events'], key=lambda r: r[2]):
    if tid in seen_t: continue
    seen_t.add(tid)
    eid = ('hm', tid); e = events.get(eid)
    rated = sum(1 for r in G['teams'] if r['tournament_id'] == tid)
    r = rost.get(tid)
    has_r = bool(r and r['player'])
    ev_idx[eid] = len(ev_rows)
    ev_rows.append(dict(name=nm, date=date, scene=sc, kept=kept, rated=rated, hm_teams=n_teams,
                        roster=('yes' if has_r else ('no players listed' if r else 'not fetched')) if kept else '',
                        legacy=False))
for eid, e in sorted(events.items(), key=lambda kv: kv[1]['date']):
    if eid[0] != 'leg': continue
    ev_idx[eid] = len(ev_rows)
    ev_rows.append(dict(name=e['name'], date=e['date'], scene=e['scene'], kept=True, rated=len(e['teams']),
                        hm_teams=None, roster='legacy sheet', legacy=True))
for code, nm in [(t['code'], t['name']) for t in G['leg'] if re.search('camp', t['name'], re.I)]:
    ev_rows.append(dict(name=nm, date=next(t['start'] for t in G['leg'] if t['code'] == code), scene='', kept=False,
                        rated=None, hm_teams=None, roster='legacy sheet', legacy=True))

# ---- teams table (only teams that appear at shared events of listed pairs get written) ----
team_rows, team_idx = [], {}
def team_ref(eid, a):
    e = events[eid]
    for i, tm in enumerate(e['teams']):
        if a in tm:
            k = (eid, i)
            if k not in team_idx:
                tid = e['tids'][i]
                r_ids = roster_team.get(tid) if tid is not None else None
                team_idx[k] = len(team_rows)
                team_rows.append(dict(name=e['names'][i], members=[pid_ref(x) for x in sorted(tm, key=str)],
                    roster=None if r_ids is None else [pid_ref(x) for x in sorted(r_ids, key=str)],
                    url=f'https://kqhivemind.com/tournament-team/{tid}' if tid else None))
            return team_idx[k]
    return None

# ---- players ----
pl_rows, pl_idx = [], {}
def pid_ref(x):
    if x not in pl_idx:
        pl_idx[x] = len(pl_rows)
        pl_rows.append(dict(id=str(x), name=(name_of.get(x) or str(x)).strip(), scene=scene_of.get(x, '?'),
                            queen=bool(is_queen(x)) if x in plays else None, n=nev.get(x, 0)))
    return pl_idx[x]

def scene_history(x):
    h = collections.Counter()
    for eid, _ in plays.get(x, []):
        s = roster_scene.get((eid, x)) or listed_scene.get((eid, x))
        if s: h[(s, events[eid]['date'][:4])] += 1
    return h
moved = {}
for x in core:
    h = scene_history(x); by = collections.Counter()
    for (s, _), n in h.items(): by[s] += n
    cur = scene_of.get(x)
    other = {s: n for s, n in by.items() if s != cur}
    tot = sum(by.values())
    if tot and sum(other.values()) / tot >= 0.25 and sum(other.values()) >= 2:
        yrs = sorted({(s, y) for (s, y) in h if s != cur})
        moved[x] = f"{name_of[x].strip()} is listed as {', '.join(sorted(other))} at {sum(other.values())} of {tot} events (home scene now {cur}; {yrs[0][1]}–{yrs[-1][1]})"

all_names = collections.defaultdict(set)
for x in core:
    all_names[x].add(norm(name_of.get(x) or ''))
try:
    for a in json.load(open(ROOT / 'results/aliases.json')):
        if a['id'] in core:
            for al in a['aliases']: all_names[a['id']].add(norm(al['name']))
except FileNotFoundError:
    pass

def similar_names(a, b):
    for na in all_names[a]:
        for nb in all_names[b]:
            if na and nb and T.same_person_name(na, nb): return (na, nb)
    return None

# ---- flag every never-teamed pair worth looking at ----
MIN_E = 0.5
out_pairs, flag_counts = [], collections.Counter()
for pr in pairs:
    if O[pr] or E[pr] < MIN_E: continue
    a, b = pr; f = feat[pr]
    evs = sorted(per_event[pr], key=lambda t: events[t[0]]['date'])
    flags, notes = [], []
    # identity
    sn = similar_names(a, b)
    if sn: flags.append(['alias', f'Names read as one person: “{sn[0]}” / “{sn[1]}”. Check for a duplicate account or a mislinked roster entry.'])
    for x in pr:
        if str(x).startswith('L:'):
            m = users_by_name.get(norm(name_of[x]), set())
            if m: flags.append(['alias', f'{name_of[x]} is an unlinked name from the old sheets that matches HiveMind account(s) {sorted(m)}: possibly the same person under two ids.'])
            else: notes.append(f'{name_of[x]} is an unlinked name from the old sheets (identity not verified).')
        elif isinstance(x, int) and x < 0:
            notes.append(f'{name_of[x].strip()} has no HiveMind account (roster-only id {x}); the same person under another spelling would get a different id.')
    # scenes
    for x in pr:
        if x in moved: flags.append(['scene', moved[x] + '.'])
    if f['same']:
        diff = [events[eid]['name'] for eid, _ in evs
                if (sa := roster_scene.get((eid, a)) or listed_scene.get((eid, a))) and (sb := roster_scene.get((eid, b)) or listed_scene.get((eid, b))) and sa != sb]
        if len(diff) >= max(2, len(evs) / 3): flags.append(['scene', f'Model treats them as one scene, but rosters list different scenes at {len(diff)} shared event(s), e.g. {diff[0]}.'])
    # rosters: teamed on HiveMind, or met at events the rated data misses
    together, hidden = [], []
    for eid, ros in on_roster.items():
        if a in ros and b in ros:
            if ros[a] == ros[b]:
                rated_team = ros[a] in rated_tids
                together.append(f"{events[eid]['name'] if eid in events else eid[1]} ({roster_tname.get(ros[a], '?')}; {'rated lineups put them on different teams' if rated_team else 'team has no rated games'})")
            elif eid not in dict(evs): hidden.append(events[eid]['name'] if eid in events else str(eid[1]))
    if together: flags.append(['teamed', f'HiveMind roster has them on the same team at {"; ".join(together)}. Not a real gap unless the roster is wrong.'])
    if hidden: notes.append(f'Both were also on HiveMind rosters, on different teams, at {len(hidden)} event(s) the model never saw because a team had no rated games: {", ".join(hidden[:5])}{"…" if len(hidden) > 5 else ""}.')
    same_tn = [events[eid]['name'] for eid, _ in evs if (ta := team_ref(eid, a)) is not None and (tb := team_ref(eid, b)) is not None
               and T.same_person_name(norm(team_rows[ta]['name']), norm(team_rows[tb]['name']))]
    if same_tn: flags.append(['roster', f'Their two teams have near-identical names at {", ".join(same_tn)}: possibly one team split into two records.'])
    short = sum(1 for eid, _ in evs for x in pr if (t := team_ref(eid, x)) is not None and len(team_rows[t]['members']) < 5)
    if short >= max(2, len(evs) // 2): flags.append(['roster', f'{short} of their team listings at shared events have fewer than 5 players; rosters may be incomplete.'])
    lowcov = [events[eid]['name'] for eid, _ in evs if eid[0] == 'hm' and events[eid]['n_teams'] and len(events[eid]['teams']) / events[eid]['n_teams'] < 0.5]
    if len(lowcov) >= 2: flags.append(['coverage', f'{len(lowcov)} shared events have under half their teams rated, so the model sees a smaller event and overstates p there.'])
    for k in {k for k, _ in flags}: flag_counts[k] += 1
    cnl = sorted(f['cn_names'], key=lambda k: -(mates[a][k] + mates[b][k]))[:8]
    out_pairs.append(dict(a=pid_ref(a), b=pid_ref(b), E=round(float(E[pr]), 3), P0=float(f'{P0[pr]:.4g}'),
        n=len(evs), cn=f['cn'], same=bool(f['same']), qq=bool(f['qq']), flags=flags, notes=notes,
        common=[[pid_ref(k), mates[a][k], mates[b][k]] for k in cnl],
        ev=[[ev_idx[eid], team_ref(eid, a), team_ref(eid, b), round(p, 3)] for eid, p in evs]))
out_pairs.sort(key=lambda r: -r['E'])

brk = []
for r in G['breakups']:
    brk.append(dict(a=r['a']['name'], b=r['b']['name'], together=r['together'], last=r['last_together'], apart=r['apart'],
                    apart_events=[x['name'] for x in r['apart_events']]))

data = dict(stats={k: v for k, v in stats.items() if k not in ('excluded',)}, events=ev_rows, teams=team_rows,
            players=pl_rows, pairs=out_pairs, breakups=brk, flag_counts=flag_counts, min_e=MIN_E,
            moved=[[pid_ref(x), t] for x, t in sorted(moved.items(), key=lambda kv: name_of[kv[0]].lower())])
payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'), default=str).replace('</', '<\\/')
tpl = (HERE / 'data_check.template.html').read_text()
out_html.write_text(tpl.replace('__DATA__', payload))
print(f'{len(out_pairs)} pairs, {len(team_rows)} teams, {len(pl_rows)} players, flags {dict(flag_counts)}, {len(payload)//1024} KB', file=sys.stderr)
