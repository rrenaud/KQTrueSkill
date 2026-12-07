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

## Data

**No HiveMind download needed to fit or evaluate:** `data/corpus/` holds the whole rating
stream (every rated game with lineups, results, inferred-queen confidence and first speed
warrior; ~0.6 MB, refreshed by `scripts/export_corpus.py`). When neither the HiveMind export
nor its slim snapshot (below) is on disk, or without the tournament sheets,
`kqtrueskill.stream.load_stream()` reads it instead (force with `KQ_CORPUS=1`), so
`scripts/progressive.py`, `try_wl_variants.py` and `decay_sweep.py` run from a plain clone.

**No HiveMind download needed for data prep either (fast mode):** `data/hivemind_slim/` (~5 MB
of parquet, `kqtrueskill/hivemind.py`) holds the export's games the ratings can use (those with
a tournament match, and those with 8+ logged-in seats), their logins with stale ones removed,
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
2,586 games, Nov 2021 – Dec 2025, 547 players, ~75% tournament games.
Positions: 1 = gold queen, 2 = blue queen, odd = gold, even = blue.

**Per-game stats from HiveMind:** `data/game_stats/` (committed, sharded parquet) holds each rated
game's per-seat totals (kills, deaths, queen kills, bump assists, berries, snail, warrior uptime,
signed-in user), game facts and labelled timelines (win probability after each event, kills,
gates, snail), from HiveMind's `/api/game/game/{id}/stats/`, one request a game.
`scripts/fetch_game_stats.py` fetches them (2/s, cached, resumable from the committed tables).
They feed the "played like X" performance ratings (`scripts/performance.py`, plan and status in
`docs/performance_rating_plan.md`).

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

## Ideas not yet tried

- Margin of victory: win condition and duration (`game.csv`), or averaged in-game win
  probability from the KQuity LightGBM model, as a soft outcome.
- Per-player event stats (queen kills/deaths, berries, snail distance) as extra
  per-role observations. A "played like X" performance rating built on them is planned in
  `docs/performance_rating_plan.md`.
- A shared per-user skill plus a role offset instead of fully independent role ratings.
- TrueSkill Through Time, refit on a rolling basis.

## Games with empty seats (experiment, 2026-12-07)

`kqtrueskill/partial.py` and `scripts/partial_logins.py` (report: `results/partial_logins.md`) add the
HiveMind games outside the stream with 5-9 seats logged in (17k in fast mode) to the rating stream.
An empty seat is a mixture over who was at the cabinet: people logged in to the session's other games
(kernel on the time gap, ~20 min), the cabinet's regulars (an EMA of earlier days' presence), times their
queen/drone share, plus a per-cabinet anonymous rating for "someone else". The prediction looks only at
the session's earlier games, since who stays on depends on who won. Over 2024+, with production settings:

- Learning from these games improves tournament-game log loss by 0.011 [0.007, 0.015] bits and the
  partial games themselves by 0.031. Logged-in casual games: −0.001 to −0.004, inside the noise.
- Nearly all of that comes from the logged-in seats. Guessing who sat in the empty ones beats a plain
  per-cabinet anonymous seat by only 0.0005 [−0.0005, +0.0015] on the stream and 0.0013 [−0.0039, +0.0062]
  on partial games. The anonymous seat's best prior is average (mu 0), not weaker.
- Fast mode only has pre-2026 casual games with 8+ logins. A full-export run would add the
  rest, and the regulars EMA would see every login.

Not in production yet: the Rust kernel, corpus and exports handle only fully known lineups.

## Publishing

The site (https://rrenaud.github.io/KQTrueSkill/) is built by GitHub Actions
(`.github/workflows/pages.yml`): `scripts/build_site.py` runs on the committed `results/*.json`
and the result deploys to Pages. A refresh publishes by committing `results/` and pushing
`master` (from the laptop or a Claude Code on the web branch merged to `master`).
`scripts/publish_pages.sh` just re-runs the workflow. The `gh-pages` branch is no longer used.
