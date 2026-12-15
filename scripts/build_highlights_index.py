"""Combine the ratings site's game corpus with the available video chapters."""
import gzip
import json
from pathlib import Path

def main():
    recorded = json.loads(Path('site_src/highlights/games-index.json').read_text())['games']
    videos = {g['id']: g for g in recorded}
    games = []
    for g in json.loads(Path('results/games.json').read_text()):
        recorded_game = videos.pop(g['id'], None)
        logged = {p['id']: p for p in (recorded_game or {}).get('players', [])}
        players = []
        for side in ('blue', 'gold'):
            for i, p in enumerate(g[side]):
                if p['id'] is None:
                    continue
                uid = str(p['id'])
                player = dict(logged.pop(uid, {}))
                player.update(id=uid, name=p['name'], side=side,
                              role='queen' if i == 0 else 'drone',
                              identity='logged in' if player else ('roster inferred' if g['source'] == 'tournament' else 'logged in'))
                players.append(player)
        # A recorded login can differ from the inferred roster; preserve both identities.
        players.extend({**p, 'identity': 'logged in', 'side': 'gold' if p['pos'] % 2 else 'blue',
                        'role': 'queen' if p['pos'] in (1, 2) else 'drone'} for p in logged.values())
        rec = recorded_game or {}
        games.append({'id':g['id'],'date':g['start'],'map':g['map'].title(), 'event':g['event'] or g['cabinet'],
                      'tournament':g['source']=='tournament', 'teams':{'blue':g['blue_team'],'gold':g['gold_team']} if g['blue_team'] or g['gold_team'] else None,
                      'players':players, 'p_blue':g.get('p_blue'), 'source':g['source'],
                      'dataset':rec.get('dataset'), 'close':rec.get('close'), 'late':rec.get('late',False)})
    # Some recorded chapters are absent from the fully-known-lineup ratings corpus.
    for rec in videos.values():
        for p in rec['players']:
            p.update(identity='logged in',side='gold' if p['pos']%2 else 'blue',role='queen' if p['pos'] in (1,2) else 'drone')
        rec['p_blue'] = None
        rec['source'] = 'video only'
        games.append(rec)
    out = Path('site/highlights/catalog.json.gz')
    with gzip.open(out, 'wt', encoding='utf-8') as f:
        json.dump({'games':games},f,ensure_ascii=False,separators=(',',':'))
    print(f'Highlights catalog: {len(games)} games; {sum(bool(g.get("dataset")) for g in games)} with recording')

if __name__ == '__main__':
    main()
