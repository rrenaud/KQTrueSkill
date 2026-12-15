# KQTrueSkill

Pregame rating systems for Killer Queen (arcade), compared by progressive log loss:
each game is predicted from earlier games only, scored, then used to update.

A fresh start. The 2020–21 KQTrueSkill it replaces (TrueSkill over hand-scrubbed
tournament spreadsheets) is kept under `old/`.

## Before HiveMind: the old spreadsheets

`scripts/legacy_import.py` reads `old/KQTrueSkill/datasets/` (2016–2020 rosters and set
scores; tournament names in `data/legacy_tournaments.csv`) and links each full name to a
HiveMind account by name, scene and shared teammates. Wrong or missing links go in
`data/legacy_link_overrides.csv`. Report: `results/legacy_links.md`. The site shows the old
tournaments and each linked player's pre-HiveMind teams. `kqtrueskill/legacy.py` turns every
old set into games (made-up sides) that warm the production
rating stream (`kqtrueskill/stream.py`); they are never scored. The
old sheets don't mark queens: `scripts/legacy_queens.py` infers one per team (listing slot,
the player's other old teams, later HiveMind seats) into `data/legacy_queens.csv`, where
rows marked `manual` are hand-set. Weng-Lin uses the inferred queen when its probability
clears the tuned `legacy_queen_p`, and otherwise one equal-weight rating per player.

## One player, two ids

`data/account_merges.csv` folds a person's second HiveMind account into their main one
(alias id -> id); the login tables and the tournament rosters (`hivemind_players()` in
`kqtrueskill/tournament.py`) both apply it. `scripts/alias_suspects.py` (reports stage) looks for
more: ids that never shared a game but have similar names (0.85+) and the same teammates
(log-damped cosine 0.15+), including old-sheet names that never got linked. It writes the review
list `results/alias_suspects.md` and `results/alias_suspects.json`, which player pages show as
"Possibly the same player". Two different people go in `data/alias_not_same.csv` to drop them.

## Data

**No HiveMind download needed to fit or evaluate:** `data/corpus/` holds the whole rating
stream (every rated game with lineups, results, inferred-queen confidence and first speed
warrior; ~0.6 MB, refreshed by `scripts/export_corpus.py`). When neither the HiveMind export
nor its slim snapshot (below) is on disk, or without the tournament sheets,
`kqtrueskill.stream.load_stream()` reads it instead (force with `KQ_CORPUS=1`), so
`scripts/progressive.py`, `try_wl_variants.py` and `decay_sweep.py` run from a plain clone.

**No HiveMind download needed for data prep either (fast mode):** `data/hivemind_slim/` (~5 MB
of parquet, `kqtrueskill/hivemind.py`) holds the export's games the ratings can use (those with
a tournament match, and those with 5+ logged-in seats), their logins with stale ones removed,
per-player totals over every HiveMind login (queen and login games, login names, scenes), the
event-log seat roles of the kept games, and the export's last game id. With `KQ_HM=slim`, or
when the export isn't on disk, the loaders read it instead of the export; prep then writes the
same `data/corpus/` as from the full export. `scripts/scan_hivemind.py` rewrites it (one pass,
a few seconds), and a full-mode prep does so each time. Reports that count every login can
differ a little in fast mode (speed-warrior shares in `missing_players.py` and
`match_signups.py`, `export_player_stats.py`), and `tournament_gaps.py`, `trace_player.py`,
`team_effects.py` and `seat_roles.py` need the full export.

`kqtrueskill/data.py` loads games from `~/projects/KQ_hivemind_data/unfiltered_partitioned`
(`game.csv` + `usergame.csv`) where all 10 seats have a distinct logged-in user:
2,586 games, Nov 2021 – Dec 2025, 547 players, ~75% tournament games. `load_partial_games` adds
the games with 5-9 seats logged in (source `partial`, ~44k): each empty seat is its cabinet's
unknown player (see "Games with empty seats" below).
Positions: 1 = gold queen, 2 = blue queen, odd = gold, even = blue.

**Per-game stats from HiveMind:** `data/game_stats/` (committed, sharded parquet) holds each rated
game's per-seat totals (kills, deaths, queen kills, bump assists, berries, snail, warrior uptime,
signed-in user), game facts and labelled timelines (win probability after each event, kills,
gates, snail), from HiveMind's `/api/game/game/{id}/stats/`, one request a game.
`scripts/fetch_game_stats.py` fetches them (2/s, cached, resumable from the committed tables).
They feed the "played like X" performance ratings: `scripts/performance.py` (reports stage) fits
them, writes the checks to `results/performance_rating.md` and the site's numbers to
`results/performance.json` (a *Played like* table on tournament pages and a section on player
pages). Plan and status in `docs/performance_rating_plan.md`. An online refresh fetches the stats
of newly rated games in the reports stage.

## Refresh: fetch, prep, fit, reports

`scripts/refresh_all.sh` runs four stages; name one or more to run just those
(`scripts/refresh_all.sh fetch prep`, `scripts/refresh_all.sh fit`). Pick the interpreter with `PY=...`.

- **fetch** (standard library, network): `scripts/fetch.py` (code in `kqtrueskill/fetch/`) brings
  `kq_tournament_sheets` up to date from where its cache ends: every HiveMind game past the newest
  cached game page, the tournament list, rosters of active, upcoming, recent and new tournaments,
  the match lists of tournaments up to today that aren't final, and the Challonge brackets they
  link; then it rebuilds `hivemind/tournaments.csv`, `rosters.csv` and `challonge/matches.csv`,
  `placements.csv`. Read once and rate limited (HiveMind 2/s, Challonge 1 per 3 s); cached HTTP
  failures aren't asked for again. The HiveMind export is frozen at 2026-01-15, so this is the
  only source of newer games. Leave it out to refresh offline from the cache.
- **prep** (numpy + pandas, needs the sheets and the HiveMind export or its slim snapshot):
  API games, aliases, the old spreadsheets, lineup checks, and finally `data/corpus/`. Fits
  nothing. `KQ_HM=slim scripts/refresh_all.sh prep` runs it from the snapshot.
- **fit** (+ the Rust kernel `kqfast`): `progressive.py` grid-searches every rater, then the
  production Weng-Lin (fixed settings, `PRODUCTION` in `kqtrueskill/grids.py`) runs once over the stream for `ratings.json`, `games.json` and the
  histories. Stops if `kqfast` isn't built, unless `KQ_ALLOW_SLOW=1`. The grid search also
  runs from the corpus alone (`KQ_CORPUS=1`).
- **reports**: player stats, teams, worklists, KQ50, the dashboard JSON.

scipy and scikit-learn are only needed for the benchmark-only `RollingLogistic`; without
them `progressive.py` leaves it out of the comparison and its test is skipped.

## Evaluation

`kqtrueskill/harness.py`. Chronological split: first 20% warms ratings (unscored),
20–50% tunes hyperparameters by grid search, 50–100% is the reported test window.
Confidence intervals come from a paired bootstrap over cabinet-day sessions,
since games within a night (and a tournament set) are correlated.
The "warm" slice is test games where every seat has ≥10 earlier games in its role.

```bash
~/envs/pytorch/bin/python scripts/benchmark.py            # ~15s on 30 cores
~/envs/pytorch/bin/python scripts/benchmark.py --quick --limit 400   # smoke test
~/envs/pytorch/bin/python -m pytest -q tests
```

Results go to `results/benchmark.{md,json}` and per-game predictions to
`results/benchmark_preds.npz`.

## Raters (`kqtrueskill/raters.py`)

All key skill by `(user_id, role)`; `split_roles=False` gives one rating per player.

- `SideRate`: baseline running blue win rate, optionally per map.
- `Elo`: online logistic regression on summed ratings, separate `k_queen` / `k_drone`.
- `WengLin`: OpenSkill's Bradley-Terry update (implemented here), with a queen weight in
  the team sum, per-game `tau`, and per-day inactivity variance growth `tau_day`.
- `RollingLogistic`: L2 logistic regression on ±1 seat indicators, refit every 10 games,
  recency-weighted.

Each has an optional per-map side term learned online (`k_side`); tuning turned it off.

Grid runs (`harness.run_grids`) send Elo and Weng-Lin to a Rust kernel (`fast/`, used through
`kqtrueskill/fast.py`) that runs every config of a grid in parallel and matches the Python
raters bit for bit (`tests/test_fast.py`). Without it they fall back to the Python raters in a
process pool, which is ~100x slower. Build it once, and again after changing either rater:

```bash
curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --no-modify-path   # Rust, into ~/.cargo
~/envs/pytorch/bin/pip install maturin
cd fast && PATH=~/.cargo/bin:$PATH VIRTUAL_ENV=~/envs/pytorch ~/envs/pytorch/bin/maturin develop --release
```

## Production settings

The published ratings use one fixed Weng-Lin configuration, `PRODUCTION` in `kqtrueskill/grids.py`
(`sigma0` 0.5, `sigma0_queen` 0.5, `tau` 0, `tau_day` 0, queen weight 2, `k_side` 0.01,
`legacy_queen_p` 0.8, no decay, `b_wtime` 2), not the latest half-year's grid choice. The loss
surface is flat: forcing any single value moves 2023+ log loss by under 0.002 bits, except a few
values that are clearly worse and were pruned from the grid. Re-choosing every half-year picked
queen weights 1-4 and `sigma0_queen` 0.25-1 with no pattern. Frozen over 2023+, the fixed settings
score the same as re-choosing: +0.0005 [-0.0042, +0.0052] on logged-in games and -0.0002
[-0.0027, +0.0023] on tournament games. Fixed settings also keep ratings from shifting between
refreshes for reasons unrelated to games. `progressive.py` scores them as
"Weng-Lin, production (fixed)" next to the tuned rater. Change them only for a gain beyond the
confidence interval. Evidence: `results/hparam_profile.md` (`scripts/hparam_profile.py`); modeling
breaks and COVID didn't help either (`results/breaks_and_covid.md`).

## First results (2026-11-26)

Test window: 1,293 games, 187 sessions. Log loss in nats (this early benchmark predates the switch to bits; current reports use bits, where a coin flip scores 1); lower is better.

| Rater | Test LL | Warm LL |
|---|---|---|
| Blue win rate baseline | 0.6934 | 0.6934 |
| Elo, one rating per player | 0.6197 | 0.6039 |
| Elo, queen/drone split | 0.6093 | 0.5870 |
| Weng-Lin, one rating per player | 0.6138 | 0.5910 |
| Weng-Lin, queen/drone split | 0.6087 | 0.5867 |
| Rolling logistic, split | 0.6309 | 0.6106 |

- The queen/drone split helps: −0.011 [−0.021, −0.001] for Elo, −0.005 [−0.013, +0.004]
  for Weng-Lin (paired, 95% CI).
- Queens dominate team strength. Tuned Elo moves queen ratings ~4× faster than drone
  ratings (k 0.15 vs 0.035). (This early run also picked a 4× queen weight for Weng-Lin; later
  sweeps show any weight from 0.5 to 4 scores the same, see `results/queen_weight_sweep.md`.)
- Elo and Weng-Lin (split) are tied: −0.0001 [−0.0035, +0.0033].
- Side advantage is negligible (blue 50.5%); per-map side terms don't help.
- The rolling logistic model is clearly worse (+0.027 vs Weng-Lin), probably because a
  single L2 penalty over 4 years of data can't track changing skill as well as online updates.

## Inferred tournament games (2026-11-26)

`kqtrueskill/tournament.py` infers lineups for HiveMind tournament games that weren't fully
logged in. It matches the game's team names to HiveMind tournament teams
(`~/projects/kq_tournament_sheets/hivemind/raw/{team,player}.json`) within a few days of the
tournament date. Then it fills each queen from that game's logins, the team's usual queen at
the event, a crown on the signup sheet (`kq_tournament_sheets/sheets`), or the roster
member with by far the most queen games. Drones come from the remaining roster.
Of 36,821 tournament games, 33,088 match one tournament and 9,769 get a full lineup.
Unlinked roster names ("Rob", "Ian") are tied to accounts with care, since first names repeat across
scenes: a player who logged in for the team under a fitting name takes the entry; otherwise the
one matching account from the team's scene at the time (its linked players' majority, else the host's) does,
and a common name whose only exact match plays in another scene stays unlinked (a name only one
account has, like "Asher", still links). A name-only link to someone who logged in for another
team at that tournament, never this one, is undone. Signup-sheet 👑s match short names ("👑 Josh"
for JoshB) by the teammates listed next to them.
Scenes change as people move: `kqtrueskill/scenes.py` tracks each player's home scene quarter by
quarter from where they log in to play (cabinet scenes, local events; majors are travel), slow to
change (a new home must hold two quarters, or one when it matches the player's HiveMind scene; a
home unconfirmed for two years gives way to the HiveMind scene). Signup-sheet scene columns are
never read, since people put joke scenes there; HiveMind sign-up scene codes only place a player
with no home play when two agree. Player pages show earlier scenes (`scene_history` in ratings.json).
On logged-in tournament games with their logins hidden, 98.4% of inferred queens and
92.5% of inferred drones are right (`scripts/validate_inference.py`).

Seats hold through a match: in 96% of matches with 2+ fully logged games, a team's four drones sit in the same
seats every game (sides swap, seats don't). `load_tournament_games` (`match_fill`, on since 2026-12-15) fills a
seat nobody signed into with the one user the team's other games in that match had there. It is nearly always
right (hidden-login check on the same 1,354 games: queens 98.2% → 99.5%, drones 93.3% → 99.8%), but it reaches
little real data, because sign-in is a habit of the person, not the game: over a match a team seat is signed
into every game (41%) or never (56%), so only 3.5% of unsigned seat-games have a login elsewhere in their match.
On the slim snapshot it keeps a net 51 more games (13,495 → 13,546) and changes 65 of ~27k kept sides.

Roles change over the years, so the queen-history rule ("the roster member who usually queens") judges how
much each player queens by their share weighted toward the event's date (one-year half-life, before and after,
the event's own days left out; `kqtrueskill/role_history.py`), not career totals; game counts stay career
totals. On 2,061 teams whose queen is clear from sign-ins (drone sign-ins at the event ruling players out, as in
use), it names a queen for 999 teams, 989 right, against 924 and 916 with career shares; where the two differ,
97 gained right, 2 wrong, 24 dropped. In use it now declines some players who used to queen and now drone, so it
fills slightly fewer sides (1,248 → 1,220 on the slim snapshot). Who took queen when two teammates shared a side
(pair history) is right only about 3 times in 4 on those teams, so it isn't a rule: the data check uses it for
the likely queen of a team with two queens, and lists each roster player's queen share around the date, by
year, and with whom they queened or droned, for whoever labels the queen.

The site's **Data check** pages (`data-check.html`, `tournaments/<id>-check.html`, from
`scripts/export_data_check.py`) explain each tournament's missing games in plain language for
organizers and players: which queen rule failed for each team and why, the likely queen, and
the fix (a 👑 on the queen's HiveMind roster name, or a `data/known_queens.csv` line; when a roster
lists subs who sat out, a `data/known_lineups.csv` entry naming who played each day). The fetch
rechecks the rosters of flagged tournaments (`results/roster_recheck.json`, up to 60 per run, each
weekly), so a fix made on HiveMind is picked up on the next refresh. Signup sheets aren't
re-downloaded automatically (Google returns 410 to scripted exports from prune), so a 👑 added to a
sheet needs a manual re-download. `python scripts/export_data_check.py --show <tournament id>`
prints one tournament's check as text.

`scripts/progressive.py` scores each half-year of 2023–2025 with settings picked from
the 12 months before it, separately for logged-in (HM) and inferred tournament games:

| Trained on | System | HM games LL | Tournament games LL |
|---|---|---|---|
| HM only | Weng-Lin, queen/drone | 0.6218 | – |
| HM + tournament | Side-rate baseline | 0.6972 | 0.6934 |
| HM + tournament | Elo, queen/drone | 0.6034 | 0.5996 |
| HM + tournament | Weng-Lin, one rating | 0.6058 | 0.5931 |
| HM + tournament | Weng-Lin, queen/drone | 0.6009 | 0.5953 |

- Adding inferred tournament games improves HM-game log loss by 0.021 [0.012, 0.030]
  (Weng-Lin, paired over sessions).
- The queen/drone split helps on HM games (−0.005 [−0.011, +0.002]) but not on tournament
  games (+0.002 [−0.001, +0.005]). Tournament teams play fixed lineups all weekend,
  so a single rating per player may already capture them.

`scripts/export_ratings.py` and `scripts/export_dashboard.py` write the leaderboard and
validation data used by the KQ Ratings Lab dashboard (`dashboard/index.html`).

## Tournament games weighted by tier: tried, no gain (2026-12-15)

Asher's idea: tournament games move ratings more, scaled by tier. `kqtrueskill/tiers.py` labels each
tournament local (one scene), regional (2+ scenes) or major (8+ teams, 5+ scenes; a scene counts when it
sends 3+ rated players), and Weng-Lin's `local_weight`, `regional_weight`, `major_weight` (default 1, in
`raters.WengLin` and the Rust kernel alike) scale a game's update the way `partial_weight` does.
`scripts/tier_weights.py` picks the weights per half-year on the previous year's regional and major games
and scores the next half-year's (2023+): 252 triples on top of production are worse than production,
+0.0017 [+0.0005, +0.0030] bits; re-choosing the other settings jointly ties (+0.0002 [-0.0021, +0.0026]).
Fixed weights show the optimum sits at 1 for every tier (major 2 costs +0.004, 3 costs +0.012), and scaling
only the mean step, not the variance, is no better. Production keeps every weight at 1. Report:
`results/tier_weights.md`.

## Warmups, forfeits and exhibitions are not rated (2026-12-15)

`scripts/warmup_check.py` (prep, before the corpus) lists games that aren't real games in
`data/excluded_games.csv`, and `load_stream` leaves them out (the performance model's extra training seats too).
Four signals: nobody held the warrior gates (blue + gold gate control under 25% of the game length in HiveMind's
per-game stats, where real games sit at about 2x; this also catches forfeits and exhibition sets); nobody tagged a
warrior gate in the event log (`data/no_warrior_gate_games.csv`, from `scripts/quality_vs_warmup.py` over the
event logs in `KQ_hivemind_data`; it reaches games without per-game stats, mostly ones with empty seats); the
first game of a HiveMind match with more recorded games than its score (the bracket's auto-warmup attached to
the match, e.g. game 1903444 in the KQ50 grand final, 3-4 with 8 games); and games of matches HiveMind marks as
warmups. Hand-added lines go in `data/excluded_games_manual.csv` (`game_id,reason`). 383 rated games are out.
It's about correctness, not accuracy: the first 183 scored 1.10 bits (worse than a coin flip), and leaving
them out moves 2023+ log loss by -0.0001 [-0.0006, +0.0004] bits. Report: `results/warmup_check.md`.

KQuity's quality filter lets some warmups through (`results/quality_vs_warmup.md`): of 1.1M finished games,
67k have no warrior-gate tag; 496 of them are in the quality-filtered set (0.18% of it, against 8% of the games
it drops), game 1903444 among them. They look like 1903444: about 53 s, mostly military wins, the speed gate
tagged and no berries deposited.

A warmup-aware quality filter (warmup classifier flags as negatives, KQuity branch
`claude/dazzling-einstein-aoba7h`, `game_quality_classifier/warmup_aware_report.md`) halves that leak out of
sample (72% to 36% of known warmups pass at 99% tournament recall) at no cost elsewhere. It was not shipped:
warmups are under 1% of the quality set, and the ratings already drop them by rule.

## Ideas not yet tried

- Margin of victory: win condition and duration (`game.csv`), or averaged in-game win
  probability from the KQuity LightGBM model, as a soft outcome.
- Per-player event stats (queen kills/deaths, berries, snail distance) as extra
  per-role observations. The "played like X" performance ratings built on them (see
  `docs/performance_rating_plan.md`) don't yet improve next-game prediction (CI just overlaps 0).
- A shared per-user skill plus a role offset instead of fully independent role ratings.
- TrueSkill Through Time, refit on a rolling basis.

## Games with empty seats

The rating stream includes the HiveMind games with 5-9 seats logged in (`data.load_partial_games`,
source `partial`, ~44k games). Each empty seat is its cabinet's **unknown player**: user id
`CABINET_ANON_BASE - cabinet_id` (`data.cabinet_anon`), one rating per role, learned like anyone
(it starts at the usual prior). A partial game updates at half strength (`partial_weight` 0.5 in
`grids.PRODUCTION`: Weng-Lin's mean and variance steps and the side bias, in `raters.WengLin` and the
Rust kernel alike). These ids are below `tournament.ANON_BASE`, so `is_anonymous` keeps
them off leaderboards; `games.json` leaves partial games out (it would triple), `ratings.json` counts each
player's `partial_games`, and `results/cabinets.json` (`export_ratings.py`) holds every cabinet's
unknown players for the site's Cabinets page. The Rust kernel and corpus need nothing new: these
are ordinary games with placeholder ids. `progressive.py` also grades the stream without them
(`hm+tourn, no partial`).

Why: learning from these games improves tournament log loss over 2024+ by 0.012 [0.007, 0.018] bits
(production Weng-Lin, same games scored with and without them), and at half strength by about 0.002
more (logged-in games 0.005; `progressive.py` pooled over 2023+: tournament 0.8514 without them, 0.8421
at full strength, 0.8394 at half). The half comes from `scripts/partial_quality.py` and
`scripts/partial_buckets.py` (fitted on 2022-2023, tested on 2024+): a flat x0.5 does as well as any
weighting by KQuity's game quality score (powers, soft thresholds, deciles, monotone quintiles with a
threshold) or by login count, and needs no extra data. 5 logins is the best cutoff (3, 4, 6 and 7 are
worse at x1). How the empty seats are estimated
barely matters, so production uses the simplest version. The experiment
(`kqtrueskill/partial.py`, `kqtrueskill/sets.py`, `scripts/partial_logins.py`, report
`results/partial_logins.md`; full export) compared, on the stream's fully known games:

- **Anonymous seats** (production): per-cabinet unknown players. -0.0110 bits vs not learning.
- **Set fills** (`sets.py`): consecutive games on a cabinet with one lineup (gap under 2 minutes, logins
  consistent, one tournament match; 84% precise, 96% recall on every year's tournaments). An empty
  seat is probably the set's login for it (56-95% by where that login is, `FILL_P`).
- **Set unknowns**: one unknown player per seat for the whole set. Worse (+0.002).
- **Presence guess**: a mixture over who was at the cabinet that night and its regulars.
- **Occupancy** (`scripts/seat_occupancy.py`): spawn events flag bots; newer cabinets fill unjoined
  drone seats with them (11% of non-logged-in drone seats), and 2% had nobody. Bot and nobody get
  their own global ratings. Helps the partial games with such seats (-0.012), not the stream.
- **Batched per set** (`BatchSetWengLin`): fit a set's unknown seats jointly when it ends, then
  update the logged-in players. No better.

The best (presence + set fills + set unknowns + occupancy) beats anonymous seats by 0.0010
[-0.0029, +0.0009]: inside the noise. Plan and status: `docs/partial_logins_plan.md`;
`scripts/partial_sweeps.py` sweeps min logins, the unknown players' prior and scope, and the guesser.

## Publishing

The site (https://rrenaud.github.io/KQTrueSkill/) is built by GitHub Actions
(`.github/workflows/pages.yml`): `scripts/build_site.py` runs on the committed `results/*.json`
and the result deploys to Pages. A refresh publishes by committing `results/` and pushing
`master` (from the laptop or a Claude Code on the web branch merged to `master`).
`scripts/publish_pages.sh` just re-runs the workflow. The `gh-pages` branch is no longer used.
