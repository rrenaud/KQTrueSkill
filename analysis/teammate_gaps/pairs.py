import json, re, collections, itertools, math, sys
import numpy as np, networkx as nx
import os
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'results') + '/'
teams = json.load(open(R+'teams.json'))
leg = json.load(open(R+'legacy.json'))['tournaments']
rat = {p['id']: p for p in json.load(open(R+'ratings.json'))['players']}

ASSIGNED = re.compile(r'mixer|draft|taps|thunderdome|camp|league|season|fpkql|honey|open hive|social|takeover|3 queens|nerf war|preseason|bottle|cup|swarm|sleuth|beeday|reckoning|grindfest|halloween|weekly|retreat|reunion|bumble slam', re.I)
# Events kept are bring-your-own-team: majors, circuits, BYOTs, Competitive Clash.
events = {}   # eid -> dict(name,date,scene,teams=[set])
name_of, scene_of, role_ct = {}, {}, collections.defaultdict(lambda: [0, 0])
excluded = collections.Counter()
listed_scene = {}  # (eid, pid) -> scene written on that event's roster
all_events = []  # every event seen, kept or not, for the coverage table
for t in teams:
    all_events.append((t['tournament_id'], t['event'], t['date'], t['scene'], t.get('n_teams'), not ASSIGNED.search(t['event'])))
    if ASSIGNED.search(t['event']):
        excluded[t['event']] += 1; continue
    e = events.setdefault(('hm', t['tournament_id']), dict(name=t['event'], date=t['date'], scene=t['scene'], teams=[], names=[], tids=[], n_teams=t.get('n_teams')))
    mem = []
    for m in t['members']:
        pid = m['id']; mem.append(pid)
        name_of.setdefault(pid, m['name'])
        role_ct[pid][0] += m['queen']; role_ct[pid][1] += m['drone']
    e['teams'].append(frozenset(mem)); e['names'].append(t['name']); e['tids'].append(t['team_id'])
for tour in leg:
    if re.search(r'camp', tour['name'], re.I): excluded[tour['name']] += 1; continue
    e = events.setdefault(('leg', tour['code']), dict(name=tour['name'], date=tour['start'], scene=tour['scene'], teams=[], names=[], tids=[], n_teams=None))
    for tm in tour['teams']:
        mem = []
        for m in tm['members']:
            pid = m['id'] if m['id'] is not None else 'L:' + m['name'].strip()
            mem.append(pid); name_of.setdefault(pid, m['name'].strip())
            if pid not in scene_of and m.get('scene'): scene_of[pid] = m['scene'].upper()
            if m.get('scene'): listed_scene[(('leg', tour['code']), pid)] = m['scene'].upper()
        e['teams'].append(frozenset(mem)); e['names'].append(tm['name']); e['tids'].append(None)
for pid, p in rat.items():
    name_of[pid] = p['name']
    if p.get('scene'): scene_of[pid] = p['scene'].upper()
    role_ct[pid]  # ensure
def is_queen(pid):
    p = rat.get(pid)
    if p: return p['role'] == 'queen'
    q, d = role_ct[pid]; return q > d

# player -> list of (eid, team)
plays = collections.defaultdict(list)
for eid, e in events.items():
    for tm in e['teams']:
        for p in tm: plays[p].append((eid, tm))
nev = {p: len({eid for eid, _ in v}) for p, v in plays.items()}
core = {p for p, n in nev.items() if n >= 4}
print('events', len(events), 'players', len(plays), 'core', len(core), file=sys.stderr)

# co-team graph
G = nx.Graph()
co = collections.Counter(); co_events = collections.defaultdict(list)
for eid, e in events.items():
    for tm in e['teams']:
        for a, b in itertools.combinations(sorted(tm, key=str), 2):
            co[(a, b)] += 1; co_events[(a, b)].append(eid)
for (a, b), w in co.items(): G.add_edge(a, b, weight=w)
mates = {p: collections.Counter() for p in plays}
for (a, b), w in co.items(): mates[a][b] += w; mates[b][a] += w

def key(a, b): return (a, b) if str(a) < str(b) else (b, a)
# pair-event observations among core players attending same event
obs = collections.defaultdict(list)  # pair -> list of (eid, same_team)
for eid, e in events.items():
    att = {}
    for tm in e['teams']:
        for p in tm:
            if p in core: att[p] = tm
    ps = sorted(att, key=str)
    for a, b in itertools.combinations(ps, 2):
        obs[(a, b)].append((eid, att[a] is att[b] or b in att[a]))

def common_mates(a, b):
    # teammates shared, counting only teams the pair did not play on together
    ma = collections.Counter(mates[a]); mb = collections.Counter(mates[b])
    for eid in co_events.get(key(a, b), []):
        for tm in events[eid]['teams']:
            if a in tm and b in tm:
                for k in tm:
                    ma[k] -= 1; mb[k] -= 1
    return {k for k in ma if ma[k] > 0 and k != b and mb.get(k, 0) > 0 and k != a}

MU0 = float(np.mean([p['mu'] for p in rat.values()]))
def mu(x): return rat[x]['mu'] if x in rat else MU0
pairs = list(obs)
print('pairs', len(pairs), file=sys.stderr)
X, y, rows = [], [], []
feat = {}
for (a, b) in pairs:
    cn = common_mates(a, b)
    sa, sb = scene_of.get(a), scene_of.get(b)
    same = 1.0 if sa and sa == sb else 0.0
    qq = 1.0 if is_queen(a) and is_queen(b) else 0.0
    f = dict(cn=len(cn), cn_names=cn, same=same, qq=qq)
    feat[(a, b)] = f
    for eid, s in obs[(a, b)]:
        e = events[eid]
        size = sum(len(t) for t in e['teams'])
        X.append([1, same, math.log1p(len(cn)), qq, math.log(size), same*math.log1p(len(cn)),
                  math.log(nev[a]) + math.log(nev[b]), 1.0 if eid[0] == 'leg' else 0.0,
                  abs(mu(a)-mu(b)), mu(a)+mu(b), 0.0 if (a in rat and b in rat) else 1.0])
        y.append(1.0 if s else 0.0); rows.append(((a, b), eid))
X = np.array(X); y = np.array(y)
w = np.zeros(X.shape[1])
for it in range(30):  # IRLS with tiny ridge
    p = 1/(1+np.exp(-X@w)); W = p*(1-p)
    H = X.T@(X*W[:, None]) + 1e-3*np.eye(len(w)); g = X.T@(y-p) - 1e-3*w
    w += np.linalg.solve(H, g)
p = 1/(1+np.exp(-X@w))
print('coef', dict(zip(['icpt','same_scene','log1p_cn','queen_queen','log_size','same*cn','log_nev','legacy','skill_gap','skill_sum','unrated'], w.round(3))), file=sys.stderr)
print('base rate', y.mean(), 'obs', len(y), file=sys.stderr)
# calibration
dec = np.quantile(p, np.linspace(0, 1, 11)); calib = []
for lo, hi in zip(dec[:-1], dec[1:]):
    m = (p >= lo) & (p <= hi); calib.append((float(p[m].mean()), float(y[m].mean()), int(m.sum())))

E = collections.Counter(); O = collections.Counter(); P0 = collections.defaultdict(lambda: 1.0)
per_event = collections.defaultdict(list)
for (pr, eid), pi, yi in zip(rows, p, y):
    E[pr] += pi; O[pr] += yi; P0[pr] *= (1-pi); per_event[pr].append((eid, float(pi)))

def pinfo(x):
    r = rat.get(x, {})
    return dict(id=str(x), name=name_of.get(x, str(x)).strip(), scene=scene_of.get(x, '?'), queen=is_queen(x),
                linked=not str(x).startswith('L:'), n_events=nev[x], mu=r.get('mu'), last=r.get('last_played'))
def evinfo(eid): e = events[eid]; return dict(name=e['name'], date=e['date'], scene=e['scene'])

missing = []
for pr in pairs:
    if O[pr] == 0 and co.get(key(*pr), 0) == 0 and E[pr] >= 0.8:
        a, b = pr; f = feat[pr]
        cnl = sorted(f['cn_names'], key=lambda k: -(mates[a][k] + mates[b][k]))
        evs = sorted(per_event[pr], key=lambda t: events[t[0]]['date'])
        missing.append(dict(a=pinfo(a), b=pinfo(b), expected=round(float(E[pr]), 2), p_none=float(P0[pr]),
            shared_events=len(evs), cn=f['cn'], same_scene=bool(f['same']), qq=bool(f['qq']),
            common=[dict(name=name_of.get(k, str(k)).strip(), wa=mates[a][k], wb=mates[b][k]) for k in cnl[:8]],
            events=[dict(**evinfo(eid), p=round(pi, 3)) for eid, pi in evs],
            span=[events[evs[0][0]]['date'][:4], events[evs[-1][0]]['date'][:4]]))
# global excess: pairs with zero co-teams and P0<t, vs expected under the model
glob = []
for t in [0.5, 0.2, 0.1, 0.05, 0.02, 0.01]:
    obs_n = sum(1 for pr in pairs if O[pr] == 0 and P0[pr] < t)
    exp_n = sum(P0[pr] for pr in pairs if P0[pr] < t)
    glob.append((t, obs_n, round(exp_n, 1)))
print('glob', glob, file=sys.stderr)
# per-player: missing count vs expected
pl_obs = collections.Counter(); pl_exp = collections.Counter()
for pr in pairs:
    if P0[pr] < 0.2:
        for x in pr: pl_exp[x] += P0[pr]; pl_obs[x] += (O[pr] == 0)
missing.sort(key=lambda m: -m['expected'])
print('missing with E>=0.8', len(missing), sum(1 for m in missing if not m['qq']), file=sys.stderr)

# breakups: teamed >=3 times, then both attended >=3 events afterwards without teaming
breakups = []
for (a, b), w_ in co.items():
    if w_ < 3 or a not in core or b not in core: continue
    pr = key(a, b) if key(a, b) in obs else (b, a)
    ob = sorted(obs.get(pr, []), key=lambda t: events[t[0]]['date'])
    last = max(i for i, (_, s) in enumerate(ob) if s)
    after = [eid for eid, s in ob[last+1:]]
    if len(after) >= 3:
        breakups.append(dict(a=pinfo(a), b=pinfo(b), together=w_, last_together=evinfo(ob[last][0]),
                             apart=len(after), apart_events=[evinfo(e) for e in after],
                             before_rate=round(sum(s for _, s in ob[:last+1])/(last+1), 2)))
breakups.sort(key=lambda x: (-x['apart']*x['together']))

# graph stats & communities on core subgraph
H = G.subgraph(core).copy()
comms = nx.community.louvain_communities(H, weight='weight', seed=7, resolution=1.0)
comm_of = {p: i for i, c in enumerate(comms) for p in c}
comm_info = []
for i, c in enumerate(sorted(comms, key=len, reverse=True)):
    sc = collections.Counter(scene_of.get(p, '?') for p in c)
    top = sorted(c, key=lambda p: -H.degree(p, weight='weight'))[:6]
    comm_info.append(dict(size=len(c), scenes=sc.most_common(4), top=[name_of[p].strip() for p in top]))
for m in missing:
    for side in 'ab':
        pid = m[side]['id']; pid = int(pid) if not pid.startswith('L:') and pid.lstrip('-').isdigit() else pid
        m[side]['comm'] = comm_of.get(pid)
stats = dict(events=len(events), hm_events=sum(1 for e in events if e[0]=='hm'), leg_events=sum(1 for e in events if e[0]=='leg'),
    teams=sum(len(e['teams']) for e in events.values()), players=len(plays), core=len(core),
    edges=G.number_of_edges(), core_edges=H.number_of_edges(), obs=len(y), base_rate=float(y.mean()),
    core_pairs=len(pairs), clustering=nx.average_clustering(H), modularity=nx.community.modularity(H, comms, weight='weight'),
    n_missing=len(missing), n_missing_nonqq=sum(1 for m in missing if not m['qq']),
    coef=dict(zip(['intercept','same_scene','log1p_common','queen_queen','log_event_size','same_x_common','log_events_ab','legacy','skill_gap','skill_sum','unrated'], map(float, w))),
    calib=calib, excluded=sorted(excluded), n_breakups=len(breakups),
    expected_total=float(sum(E[pr] for pr in pairs)), observed_total=float(sum(O[pr] for pr in pairs)))
# degree / top hubs
hubs = sorted(core, key=lambda p: -H.degree(p))[:15]
stats['glob'] = glob
stats['avoiders'] = sorted([dict(name=name_of[x].strip(), scene=scene_of.get(x,'?'), obs=pl_obs[x], exp=round(pl_exp[x],1), events=nev[x]) for x in pl_exp if pl_obs[x] >= 3], key=lambda r: -(r['obs']-r['exp']))[:20]
stats['hubs'] = [dict(name=name_of[p].strip(), scene=scene_of.get(p, '?'), partners=H.degree(p), events=nev[p]) for p in hubs]
stats['comms'] = comm_info[:12]
if __name__ == '__main__': json.dump(dict(stats=stats, missing=missing[:150], breakups=breakups[:60]), open(sys.argv[1], 'w'), default=str)
