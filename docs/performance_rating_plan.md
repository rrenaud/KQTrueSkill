# Plan: "played like" performance ratings

Status: plan only, nothing built yet (2026-12-06). Written in a cloud session that could not reach
the per-player event stats (see "Inputs" below), so it could not prototype.

## Goal

The KQ counterpart of chess.com's "you played like X Elo": after a game, estimate the rating that
best explains one player's stat line (kills, deaths, queen kills, berries, snail, bump assists,
warrior time), **given the ratings of the other 9 players**. Two queen kills against a top queen
should say more than two against a beginner. Report it per game with an interval, and averaged
over a set, a night and a tournament (the averages are the headline: one game is noisy).

## Approach

Chess.com scores each move by how much it changes an engine's evaluation, then maps accuracy to
Elo. We do this in two phases:

1. **Phase 1, box-score model (this plan).** Model the stat line you'd expect for a rating in a
   given context, then invert it: which own rating best explains what happened?
2. **Phase 2, win-probability added (later).** Score every event by how much it moved the
   in-game win probability (KQuity LightGBM model, `KQ_DATA_ROOT/KQuity`), and credit that change
   to the players involved. This is the true chess.com analog: a queen kill at 2 eggs is worth
   more than one at 3 eggs.

### Why invert instead of regressing rating on stats

Regressing μ on stats gives the posterior mean for one game. That pulls hard toward the average:
nearly everyone would "play like" a median player, and the number would hide how well people
actually played. The forward model (stats given ratings), inverted with a weak prior, keeps the
spread and gives an honest interval. It also explains the number for free: "queen kills 3 vs
1.4 expected".

## Inputs

| Need | Source | Available? |
|---|---|---|
| Per-seat event stats | `player_games.parquet` (`KQ_SYNTH_DIR`, killer-queen-synth-data-gen) | Laptop only. The GitHub repo is an empty stub and `data/` is gitignored |
| ″ | `scripts/seat_roles.py` over the export's event shards (`KQ_hivemind_data/logged_in_games/gameevents_*.csv.gz`) | Full export only (laptop) |
| ″ | `data/hivemind_slim/seat_roles.parquet` | Here, but partial: drones 3-10 only, 34,265 games; warrior time, warrior kills, speed-warrior queen kills, berries, kicks, snail px. **No deaths, no queen-seat stats, no bumps** |
| Ratings of all 10 seats before each game | Re-run production Weng-Lin over `load_stream()`, recording `(mu, sigma)` per seat before `update` | Yes (corpus is in the repo) |
| Seat → player | fresh logins (`kqtrueskill.data.fresh_logins`), plus the rated queen for inferred tournament lineups, as `scripts/export_player_stats.py` does | Yes in slim mode for kept games |
| Drone job per game (runner vs warrior) | `kqtrueskill/roles.py` designated drone; or per game from warrior uptime | Yes |
| Events after 2026-01-15 (export freeze) | Not fetched today: `kqtrueskill/fetch/` pulls game pages, not event logs | **No.** See open question 1 |

## Steps

### 1. One event-stats table owned by this repo

Extend `scripts/seat_roles.py` rather than depend on the synth repo. It already walks every
event shard. Add per seat (all 10 positions, queens included):

- `kills`, `deaths`, `queen_kills`, `military_kills`, `drone_kills`. `playerKill` carries killer
  and victim positions and the victim's type; count the victim side too, for deaths.
- `bumps` and `bump_assists`. Bump events are `glance` in the HiveMind log (verify). The assist
  rule should match HiveMind's: a bump followed within N seconds by a kill of the bumped player.
- `eaten_by_snail` and `snail_eats` (`snailEat`).
- Queen-seat lives (`queen_deaths` = eggs used).

Check the totals against `player_games.parquet` on the laptop (both come from the same logs), the
way `export_player_stats.py` was checked against HiveMind's own stats. Then regenerate
`data/hivemind_slim/seat_roles.parquet` through `scripts/scan_hivemind.py`, so fast mode and cloud
sessions get the full columns. Size check: 34k games × 10 seats × ~20 small ints is a few MB.

### 2. Before-game ratings per seat: `scripts/pregame_seats.py`

Run `WengLin(**production_params())` over `load_stream()`. Before each `update`, write one row per
seat: `game_id, side, position (when known), user_id, role, mu, sigma`. Write it to
`results/pregame_seats.parquet` (or fold it into the corpus export). The ratings must come from
**before** the game, or the graded game leaks into its own label.

### 3. Training table: `kqtrueskill/performance.py`

One row per (game, seat) that has event stats and a known player:

- Context: own `mu, sigma`; mean teammate drone `mu`; own queen `mu` (for drones); opposing queen
  `mu`; mean opposing drone `mu`; map; game length (exposure); win condition.
- Role: queen / designated drone / warrior (from step 1 uptimes, not just `roles.py`'s running
  profile, so a game where the player ran gets graded as running).
- Stats: the step-1 columns.
- Leave **win/loss out of the features.** The stats should carry the signal, and military
  results come almost entirely from queen kills, so including the result would count them twice.

Filters: games with all 10 ratings known; seats whose own sigma is below a cutoff for *training*
(trustworthy labels); every seat for *scoring*.

### 4. Forward model: expected stat line

For each role and stat, fit `log E[stat] = log(length) + b0 + b1*own + b2*team + b3*opp_queen +
b4*opp_drones + map`. Use negative binomial for counts (kills, deaths, berries, bumps); Gaussian on
`log1p` or a Tweedie GLM for snail px and uptimes. Start linear so the coefficients can be read and
checked ("does a better opposing queen lower your kills?"). Try LightGBM only if residual plots
show it's needed.

Stats are correlated (kills and warrior uptime, berries and snail). Two options:

- (a) Treat them as independent but temper the combined likelihood (raise it to a power < 1,
  chosen so that the intervals are calibrated in step 6). Simpler; start here.
- (b) Fit a multivariate Gaussian on transformed residuals with a shared covariance.

Time split as in `harness.py`: fit on the first 50% of games, judge on the rest.

### 5. Inversion: the performance rating

For each scored seat, fix the 9 other ratings and evaluate the log-likelihood of the observed stat
line on a grid of own `mu` (for example 200 points spanning the role's 1st-99th percentile). Add a
weak normal prior at the role's population mean. Report:

- `perf_mu` (MAP), `perf_lo` / `perf_hi` (80% interval);
- the same on the site's display scale (percentile among active players of that role, and
  seat win rate against an average lineup, as `export_ratings.py` already does for `mu`);
- the per-stat breakdown: observed, expected at the player's own `mu`, and the z-score.

Aggregates: a set, a night or a tournament multiplies the per-game likelihoods (with the same
tempering), so the interval narrows as games accumulate. This is the "tournament performance
rating".

### 6. Validation: `results/performance_rating.md`

- **Calibration:** among high-sigma-excluded seats, how often does the 80% interval contain the
  player's *later* rating (for example their μ 3 months on)? Tune the tempering power until the
  answer is 80%.
- **Tracking:** correlation between a player's season-average `perf_mu` and their production μ,
  per role.
- **Predictive value** (the README's "per-player event stats as extra per-role observations"):
  does a recency-weighted average of `perf_mu` predict the next games better than μ alone?
  Measure by progressive log loss with paired bootstrap CIs over sessions (`harness.py`). A real
  gain is a case for feeding the stats into the rater itself. That is a separate decision under
  the README's rule: change production only for a gain beyond the CI.
- **Sanity checks:** a winning team's players should average above their μ. The model shouldn't
  systematically favour one map, side or cabinet.

### 7. Outputs and site

- `scripts/export_performance.py` writes `results/game_performance.json` (per game and seat:
  `perf_mu`, interval, breakdown) and `results/player_performance.json` (per player: recent and
  per-tournament aggregates).
- `scripts/build_site.py`: a "played like" line on game rows, a per-tournament table (each
  player's performance rating vs their rating going in), and a section on each player page.
- Add the export to the **reports** stage of `scripts/refresh_all.sh`. Keep `results/`
  consistent: produce it from the same refresh as `ratings.json` (CLAUDE.md).

### 8. Phase 2: win-probability added (later)

Replay each game's events through the KQuity model, take the change in blue's win probability at
each event, and split it among the players involved (killer +, victim −; depositor; snail rider
per meter). Sum per seat for WPA. Map WPA to a rating with the same expected-given-context and
invert approach as phase 1 (WPA becomes one more "stat", or replaces the box score). Needs the
KQuity feature pipeline running per event, which is the main cost.

## Open questions

1. **Events after the export freeze.** Does the HiveMind API serve a game's event log (for
   example a game-event endpoint by `game_id`)? If it does, add it to `scripts/fetch.py` (rate
   limit 2/s, cached like game pages) and run step 1's parser on it. Otherwise performance
   ratings stop at 2026-01-15, and recent tournaments get none.
2. **Inferred lineups:** drone positions are unknown unless the drone logged in, so drones in
   many tournament games can't be scored. Accept this, or infer seats (risky)?
3. **Speed vs vanilla warriors:** grade them as one warrior role, or split them? Decide once the
   residuals are visible.
4. **Display scale:** raw μ, percentile, or the site's seat-win-rate scale? The seat-win-rate
   scale matches the leaderboard.

## Order of work and rough size

| Step | Where it can run | Size |
|---|---|---|
| 1. Extend `seat_roles.py`, check against `player_games`, refresh slim | laptop (needs the export) | half a day |
| 2. Before-game seat ratings | anywhere (corpus) | small |
| 3-5. Training table, forward models, inversion | anywhere once step 1's slim parquet is committed | 1-2 days |
| 6. Validation report | anywhere | 1 day |
| 7. Exports and site | anywhere | 1 day |
| Open question 1 (fetching events) | network | half a day once the endpoint is known |

Quickest start: do step 1 on the laptop and commit the refreshed slim `seat_roles.parquet`. A
cloud session can then build steps 2-7 from a plain clone.
