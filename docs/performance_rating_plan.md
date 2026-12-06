# Plan: "played like X" performance ratings

The KQ counterpart of chess.com's "you played like X Elo": after a game, estimate the rating that
best explains one player's stat line (kills, deaths, queen kills, berries, snail, bump assists,
warrior time), **given the ratings of the other 9 players**. Two queen kills against a top queen
should say more than two against a beginner. Shown per game with an interval, and averaged over
a set, a night and a tournament. The averages are the headline, because one game is noisy.

## Status (2026-12-06)

**The code and data named below are on branch `ccr-ad819a14-4hrn9b`, not yet on master.** It
holds the stats fetcher, its tests, `kqtrueskill/performance.py`, `scripts/performance.py`, the
first report and `data/game_stats/` with the 585 newest rated games. The fetch was stopped there
to continue on the laptop: merge the branch, then run
`python scripts/fetch_game_stats.py --every 500 --git-commit` (it skips games already committed).

| Piece | State |
|---|---|
| Per-game stats from HiveMind: `scripts/fetch_game_stats.py`, `kqtrueskill/fetch/game_stats.py` | **Built.** Fetch in progress; batches are committed to `data/game_stats/` as they land |
| Before-game ratings, seat table, stat models, inversion: `kqtrueskill/performance.py` | **Built** (first version) |
| Fit, calibration, checks: `scripts/performance.py` → `results/performance_rating.md`, `results/game_performance.parquet` | **Built.** First run on a few hundred games; rerun as the fetch fills in |
| Site pages | Not started |
| Win-probability-added (phase 2) | Not started; its data is in `data/game_stats/timeline/` |

### Picking up from a web session

Everything below runs from a plain clone. No HiveMind export, event logs or synth repo are needed.

```bash
pip install "pandas>=2.2,<3" pyarrow
KQ_CORPUS=1 python scripts/performance.py                       # fit + report on the stats committed so far
KQ_DATA_ROOT=.. python scripts/fetch_game_stats.py --every 500 --git-commit   # continue the fetch
python -m pytest -q tests/test_game_stats.py
```

The fetch skips every game already in `data/game_stats/`, so a new session carries on where the
last one stopped even though the raw cache (`../kq_tournament_sheets/cache/hivemind/game_stats/`)
is gone.

## Data: HiveMind's per-game stats endpoint

`GET https://kqhivemind.com/api/game/game/{id}/stats/` returns what HiveMind's game page shows, computed
by HiveMind from the event log, in **one request a game**. The raw `game-event` endpoint serves 20
events a page, about 20 requests a game.

- `by_player` (positions 1-10): kills, deaths, queen_kills, military_kills, military_deaths,
  kills_as_queen / warrior / speed / vanilla, bump_assists, berries, berries_kicked,
  berries_kicked_for_opp, snail_meters, snail_distance, eaten_by_snail, warrior_uptime,
  speed_ and vanilla_warrior_uptime, queen_time (ms).
- `signed_in`: the user at each position.
- Team totals: gate control seconds, berries used, map facts.
- Labelled timelines: `win_probability` after each event (HiveMind's own model: y = (p_blue − 0.5)
  × 1000), queen deaths with their killer, warriors up and down, gate uses, berry deposits and
  kick-ins, snail rides and eats.

`scripts/fetch_game_stats.py` fetches at most 2 requests/s through the shared `Cache` throttle and
caches each raw response gzipped (~6 KB). It condenses the cache into committed tables, sharded
by `game_id // 100000` so a batch rewrites only the shards it touches:

| Table | Rows | Columns |
|---|---|---|
| `data/game_stats/seats/` | game × position | user_id, every `by_player` stat |
| `data/game_stats/games/` | game | start, length, map, win condition, winner, berries, gate seconds |
| `data/game_stats/timeline/` | labelled point | t, kind ("{a} killed by {b}", "winprob", ...), a, b (positions), y |
| `data/game_stats/failed.csv` | game | HTTP status of games HiveMind would not serve |

Order: the ~17,600 rated games (`results/games.json`) newest first, then the slim snapshot's other
~28,000 kept games (8+ logins). At about 1.7 games/s that takes ~3 h for the rated games and
~7.5 h in all. The timeline is most of the size, about 2.5 KB a game.

**Follow-up for the fetch:**
- Newer games: after a `fetch` refresh, run `fetch_game_stats.py` with the new game ids. Add
  them to `targets()`, from the game pages cache, so the refresh's `fetch` stage keeps the tables
  current.
- `failed.csv` games are not retried. If HiveMind 500s turn out to be transient, add
  `--retry-failed`.

## Method (phase 1, built)

1. **Before-game ratings** (`performance.pregame`): run the production Weng-Lin over the stream
   and record each rated seat's (mu, sigma, earlier games) going into the game. A game never
   informs its own label.
2. **Seats** (`performance.seat_table`): join the stats to the rated lineup. Queens are placed by
   side. A drone is placed only by a login at its position that matches a drone of that side's
   rated lineup. Context comes from the lineup, which is always complete: own queen, mean of the
   other drones, opposing queen, mean opposing drone.
   **Job per game:** the drone with the most work (berries, kicks and snail, each relative to
   the average drone seat) is the team's runner; the other three are warriors.
3. **Stat models** (`performance.fit`): per job and stat, a quasi-Poisson regression on own
   rating, context and map, with game length as exposure. Seats are weighted by 1/sigma², so
   well-known ratings teach the most. Each stat's dispersion phi scales its log-likelihood.
   Win/loss is deliberately left out: the stats should carry the signal, and military wins are
   mostly queen kills, which would count them twice.
4. **Inversion** (`performance.invert`): hold the 9 other ratings fixed and score a grid of own
   ratings by Σ_stats temper × quasi-log-likelihood, plus a normal prior (the job's population
   of seats). Output: posterior mean ("played like"), 80% interval, and each stat's expected
   value at the seat's own rating, for "3 queen kills vs 1.4 expected".
5. **Tempering:** stats overlap (kills and military kills, uptime and kills), so the summed
   likelihood is overconfident. `temper` is chosen on the fit split so that the 80% interval
   holds the player's rating 20 role-games later 80% of the time.

Why invert rather than regress rating on stats: the regression's per-game answer collapses toward
the average, so everyone would "play like" a median player. The forward model keeps the spread,
gives an interval, and explains itself stat by stat.

## Checks (`results/performance_rating.md`)

- Coverage of the later rating on the test split, per job.
- corr(perf, mu) per seat; per player, mean perf vs mean rating (slope should approach 1 as
  games accumulate; shrinkage keeps it below).
- **Predictive value:** does each player's trailing mean of (perf − mu) over their last 10 games
  improve next-game log loss on top of the Weng-Lin probability? A clear gain (with a paired
  bootstrap CI over sessions, as in `harness.py`) is the case for feeding event stats into the
  rater, the README's untried "per-player event stats as extra observations". Production changes
  only for a gain beyond the CI.

### First run (390 games, Nov 2026 only)

The pipeline runs end to end. One game says little about a drone: +0.1 drone rating moves its
stat rates by only 2-5%, so a single game's drone interval is wide (about 1.2 in mu, against a
drone population sd of ~0.2-0.5). Queens are more informative. The numbers mean little until the
fetch covers more seasons. Rerun once the rated games are in.

## Next steps

1. **Rerun on the full rated set and read the report.** Check the signs of the `own` coefficients
   per stat, the tempering, coverage per job, and the queen coverage (only 0.32 on the first
   small test split, so queen intervals are too narrow or biased).
2. **Errors in the label.** Own mu is a noisy measure of skill, which flattens its slope
   (attenuation). Remedies: train only on sigma < 0.3 seats; use the later rating as the label;
   or fit skill and stat models jointly.
3. **More training seats:** the ~28k unrated kept games (8-9 logins) can train the stat models
   with each player's rating at that date, filling a missing seat with the population mean.
4. **Correlated stats:** replace the single temper with a per-job covariance of the stat
   residuals (a multivariate normal on Anscombe residuals), if coverage differs a lot by job.
5. **Aggregates and site:** per set, night and tournament (multiply the per-game likelihoods,
   same temper). Add a tournament table (each player's performance vs their rating going in), a
   section on the player page, and a "played like" line on game rows. Show values on the
   leaderboard's seat-win-rate scale. Add `scripts/performance.py` to the reports stage of
   `refresh_all.sh`, so `results/` stays consistent with `ratings.json`.
6. **Phase 2, win-probability added:** `timeline/` has HiveMind's win probability after every
   event plus labelled kills, gates, berries and snail. Credit each change in win probability to
   the players in the nearest labelled event (killer +, victim −, depositor, rider), sum per seat,
   and treat WPA as one more stat in the same model. That is the true chess.com analog: a queen
   kill at 2 eggs counts for more than one at 3.

## Open questions

1. Drones in inferred tournament lineups can't be scored unless they logged in. Accept this, or
   place them by name from `signed_in`'s player names?
2. Speed vs vanilla warriors: grade them as one job or split them? Decide once the residuals are
   visible.
3. Display scale: raw mu, percentile, or seat win rate. The seat-win-rate scale matches the
   leaderboard.
