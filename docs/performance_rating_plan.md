# Plan: "played like X" performance ratings

The KQ counterpart of chess.com's "you played like X Elo": after a game, estimate the rating that
best explains one player's stat line (kills, deaths, queen kills, berries, snail, bump assists,
warrior time), **given the ratings of the other 9 players**. Two queen kills against a top queen
should say more than two against a beginner. Shown per game with an interval, and averaged over
a set, a night and a tournament. The averages are the headline, because one game is noisy.

## Status (2026-12-06)

The fetch has every rated game: 17,601 games (Nov 2021 to Nov 2026) in `data/game_stats/`, one
HiveMind failure in `failed.csv`. The ~28,000 unrated kept games (8-9 logins) are not fetched;
`python scripts/fetch_game_stats.py --every 500 --git-commit` (without `--rated-only`) continues
with them.

| Piece | State |
|---|---|
| Per-game stats from HiveMind: `scripts/fetch_game_stats.py`, `kqtrueskill/fetch/game_stats.py` | **Built.** All rated games fetched. An online refresh fetches newly rated games in the reports stage |
| Ratings around each game, seats, WPA, stat models, inversion, aggregation: `kqtrueskill/performance.py` | **Built** |
| Fit, variants, tempering, checks, site export: `scripts/performance.py` → `results/performance_rating.md`, `results/performance.json`, `results/game_performance.parquet` | **Built**, in the reports stage of `refresh_all.sh` |
| Site: *Played like* on tournament pages and player pages (`scripts/build_site.py`) | **Built** |
| Win probability added (phase 2) | **Built** as one more stat (Gaussian) |
| Unrated games as training seats | **Built** (`unrated_seats`, variant "+ unrated games"); waits for their stats |

### Picking up from a web session

Everything below runs from a plain clone. No HiveMind export, event logs or synth repo are needed.

```bash
pip install "pandas>=2.2,<3" pyarrow
KQ_CORPUS=1 python scripts/performance.py                       # fit + report on the stats committed so far
KQ_DATA_ROOT=.. python scripts/fetch_game_stats.py --every 500 --git-commit   # continue the fetch
python -m pytest -q tests/test_game_stats.py tests/test_performance.py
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
4. **Inversion** (`performance.curves`, `invert`): hold the 9 other ratings fixed and score a grid
   of own ratings (one grid per role) by Σ_stats temper × quasi-log-likelihood. With the role's
   population prior this gives the per-game posterior: mean ("played like"), 80% interval, and
   each stat's expected value at the seat's own rating, for "3 queen kills vs 1.4 expected".
5. **Win probability added** (`performance.wpa`): HiveMind's win probability after each event,
   each change that lands with labelled events credited in full to every player named in them,
   from their own side's view (a killer gains what the victim loses). Changes with no labelled
   event at that moment are not credited. It enters as one more stat, Gaussian since it can be
   negative.
6. **Aggregation** (`performance.aggregate`): a player's curves over a set, night (UTC day of
   start − 10 h) or tournament are added, then a prior. Two priors:
   - `perf`: the role's population. What the stats say on their own, shrunk toward the average
     seat, so weak players look like they overperformed and strong ones the reverse.
   - `form`, which the site shows: N(rating going into the event, sigma² + tau²). It starts at the
     player's rating and moves as far as the stats support, so the gap to the rating is unbiased.
     tau, the night-to-night form spread, is fitted per role by the marginal likelihood of the
     tune split's nights (`estimate_tau`).
7. **Tempering:** stats overlap (kills and military kills, uptime and kills) and a player's style
   repeats from game to game, so the summed likelihood is overconfident. Each role's temper is
   chosen on the tune split to maximize the log score of each player's rating 20 role games
   later, given their stats-only performance over a night.
8. **Splits and variants** (`scripts/performance.py`): games are split by time into fit (50%),
   tune (20%) and test (30%). Variants (no WPA, sigma ≤ 0.3, the later rating as the label, +
   unrated games) are fitted on fit and scored on tune; the simplest within 0.005 nats of the best
   is chosen, refitted on fit + tune for the report and on every game for the site.

Why invert rather than regress rating on stats: the regression's per-game answer collapses toward
the average, so everyone would "play like" a median player. The forward model keeps the spread,
gives an interval, and explains itself stat by stat.

## Checks (`results/performance_rating.md`)

- Calibration against the later rating on the test split, per game, night and event: the gain in
  log score over the prior, the spread of standardized errors (z sd, 1 when intervals are right),
  coverage and correlations.
- Per player, performance over all test seats vs mean rating (slope 1 = no shrinkage left).
- **Predictive value:** each player's trailing step (summed stat score over their last 10 games
  ÷ (information + prior precision), a one-step estimate of rating minus truth), averaged per
  team and added to the Weng-Lin logit. Fit on tune, scored on test, 95% CI resampling days
  (`harness.block_bootstrap_diff`). Production changes only for a gain beyond the CI.

### Full run (17,601 rated games, 2026-12-06)

- **Variant:** the later rating as label edges out the plain model on tune (queen 0.197 vs 0.184
  nats, drone 0.101 vs 0.098) and is chosen. WPA helps every variant a little (base without it:
  0.169 / 0.092). Training only on sigma ≤ 0.3 doesn't help.
- **Tempering:** queen 0.3, drone 0.15. A drone's 10-game night counts about as much as 1.5
  independent games.
- **Effects are small:** +0.1 own rating moves a stat's rate by 2-7% (warrior queen kills +6.4%,
  runner kicks +7.3%, runner warrior time +7.2%, queen deaths −2.8%). Better drones fight more,
  even as runners: fewer berries and less snail.
- **Calibration (test, 5,281 games):** z sd 0.89-0.98 at game, night and event level, so intervals
  are about right, slightly wide. Correlation with the later rating: one game 0.26 / 0.28 (queen /
  drone), a night 0.64 / 0.47, an event 0.65 / 0.49. Gain per night is ~8× that of one game.
- **Form spread tau:** queen 0.02 (the grid's floor), drone 0.4. A queen's night is consistent
  with her rating going in, so the site's queen *played like* rarely leaves it (median shift 0.0
  seat-win points; 3.7% of queen events have an interval clear of the rating, against 15.6% for
  drones).
- **Predictive value:** −0.0031 bits per game (95% CI −0.0061 to +0.0003). Close to a gain,
  carried by drones (trailing step × 0.37; queens × 0.03), but not clear. No change to production.

## Next steps

1. **Queen form on the site.** With tau ≈ 0 the queen *played like* is nearly her rating. Either
   accept it (the data says queen nights don't stray), show the stats-only `perf` for queens, or
   fit temper and tau jointly (tau's marginal likelihood uses the tempered curves).
2. **Fetch the unrated games** (~28k, ~6 h) and score the "+ unrated games" variant.
3. **Predictive check, drones:** the drone trailing step is near significance. Retry with more
   games (after 2) or as a per-drone extra observation in the rater, through `harness.py`.
4. **Per-player style.** The low drone temper says residuals repeat across a player's games. A
   per-player, per-stat random effect would let a night count more than a flat temper allows.
5. **Correlated stats:** a per-job covariance of the stat residuals instead of one temper.
6. **Game rows:** a "played like" line per seat on team pages' game lists
   (`results/game_performance.parquet` has it).
7. **Fetch follow-ups:** `--retry-failed` for `failed.csv`; HiveMind games newer than the last
   refresh are fetched by the next online refresh.

## Open questions

1. Drones in inferred tournament lineups can't be scored unless they logged in. Accept this, or
   place them by name from `signed_in`'s player names?
2. Speed vs vanilla warriors: grade them as one job or split them? Decide once the residuals are
   visible.
3. Display scale: raw mu, percentile, or seat win rate. The seat-win-rate scale matches the
   leaderboard.
