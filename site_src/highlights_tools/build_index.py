#!/usr/bin/env python3
"""Build a compact search index from the viewer's shipped chapter files."""
import csv, gzip, json, sys
from pathlib import Path
root=Path(sys.argv[1]); target=Path(sys.argv[2]); raw=Path(sys.argv[3]) if len(sys.argv)>3 else Path('/home/rrenaud/projects/KQ_hivemind_data/raw_exports/export_20261209_081718/game.csv')
files=sorted(root.glob('chapters/**/*.json.gz')); docs=[]; ids=set()
for f in files:
 with gzip.open(f,'rt') as h: d=json.load(h)
 docs.append((f,d));ids.update(c['game_id'] for c in d['chapters'])
dates={}
with raw.open() as f:
 for r in csv.DictReader(f):
  if int(r['id']) in ids:dates[int(r['id'])]=r['start_time']
games=[]
for f,d in docs:
 cs=d['chapters']; sets=list(dict.fromkeys(str(c.get('set_number')) for c in cs)); is_tour=bool(d.get('tournament_id'))
 for c in cs:
  timeline=c.get('win_timeline') or []; weighted=duration=0
  for a,b in zip(timeline,timeline[1:]):
   dt=max(0,min(float(b['t'])-float(a['t']),30));duration+=dt
   if .35<=float(a['p'])<=.65:weighted+=dt
  people=[]
  for pos,uid in c.get('users',{}).items():
   u=d.get('users',{}).get(str(uid));
   if not u:continue
   ev=[e for e in c.get('player_events',[]) if int(pos) in e.get('positions',[])]
   impact=sum(float(e['delta']) for e in ev)*(-1 if int(pos)%2 else 1)
   kills=sum(e.get('killer')==int(pos) for e in c.get('kill_events',[]));deaths=sum(e.get('victim')==int(pos) for e in c.get('kill_events',[]))
   people.append({'id':str(uid),'name':u['name'],'pos':int(pos),'impact':round(impact,3) if ev else None,'k':kills if c.get('kill_events') is not None else None,'d':deaths if c.get('kill_events') is not None else None})
  games.append({'id':c['game_id'],'map':c.get('map'),'winner':c.get('winner'),'win':c.get('win_condition'),'date':dates.get(c['game_id'],''),'dataset':str(f.relative_to(root)),'event':d.get('tournament_name') or f.stem.replace('.json',''),'tournament':is_tour,'late':is_tour and sets.index(str(c.get('set_number')))>=len(sets)*2/3,'set':c.get('set_number'),'teams':c.get('match_info'),'close':round(weighted/duration,3) if duration>=30 else None,'duration':round(c.get('duration',0)),'players':people})
target.write_text(json.dumps({'games':games},separators=(',',':')))
print(f'{len(games)} games, {sum(len(x["players"]) for x in games)} logged-in player appearances')
