"""Fetch HiveMind team and player rosters for the kept (bring-your-own-team) events.

    python3 analysis/teammate_gaps/fetch_rosters.py analysis/teammate_gaps/rosters

Cached per tournament; 2 requests a second."""
import json, re, sys, time, urllib.request, os
OUT = sys.argv[1]
teams = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'results', 'teams.json')))

ASSIGNED = re.compile(r'mixer|draft|taps|thunderdome|camp|league|season|fpkql|honey|open hive|social|takeover|3 queens|nerf war|preseason|bottle|cup|swarm|sleuth|beeday|reckoning|grindfest|halloween|weekly|retreat|reunion|bumble slam', re.I)
tids = sorted({t['tournament_id'] for t in teams if not ASSIGNED.search(t['event'])})
last = [0.0]
def get(url):
    wait = 0.5 - (time.time() - last[0])
    if wait > 0: time.sleep(wait)
    last[0] = time.time()
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'kq-data-check'}), timeout=60) as r:
        return json.load(r)
def paged(url):
    out = []
    while url:
        d = get(url); out += d['results']; n = d.get('next')
        url = n and (n if n.startswith('http') else 'https://kqhivemind.com' + n)
    return out
for tid in tids:
    p = f'{OUT}/{tid}.json'
    if os.path.exists(p): continue
    rec = {}
    for kind in ('team', 'player'):
        rows = paged(f'https://kqhivemind.com/api/tournament/{kind}/?format=json&tournament_id={tid}')
        if kind == 'player':
            rows = [{k: r.get(k) for k in ('id', 'name', 'tournament', 'team', 'scene', 'user')} for r in rows]
        else:
            rows = [{k: r.get(k) for k in ('id', 'name', 'tournament')} for r in rows]
        rec[kind] = rows
    json.dump(rec, open(p, 'w'))
    print(tid, len(rec['team']), len(rec['player']), flush=True)
print('done', len(tids))
