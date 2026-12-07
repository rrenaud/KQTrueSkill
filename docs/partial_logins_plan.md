# Plan: rating games with empty seats (laptop)

Goal: learn from the many HiveMind games where only some seats are logged in. The point is not to
recover who sat in an empty seat but to estimate **how strong** they were (a mean and a spread), so
the logged-in players in the game get a fair update. The measure that decides everything is log loss
on the stream's fully known games (`stream, all` in the report), with the partial games' own log loss
as a second check.

## Status (2026-12-07, laptop, full export)

| Piece | State |
|---|---|
| Partial-game loader, presence guesser, mixture Weng-Lin: `kqtrueskill/partial.py` | Built |
| Set inference and in-set fills: `kqtrueskill/sets.py` | Built; `FILL_P` refit on every year's tournaments |
| Step 1, full-export run | **Done**: 45.7k partial games, `results/partial_logins.{md,json}`, ~7 min, 11 GB |
| Step 2, sweeps: `scripts/partial_sweeps.py` | Script built and smoke-tested; full run (and min_logins 3) in progress |
| Step 3, batch update per set: `BatchSetWengLin` | **Done**: no stream gain (+0.0007 vs anonymous seats) |
| Step 4, occupancy: `scripts/seat_occupancy.py` | **Done**: spawn events carry an is-bot flag; bot/nobody ratings help partial games with such seats, not the stream |
| Step 5, sign-in sessions: `data/hivemind_api/play_session.csv` | **Done** for set boundaries (no change); not used in `stale.py` |
| Step 6, production | **Done** with plain per-cabinet anonymous seats (the decision rule below): `data.load_partial_games`, unknown players as placeholder ids, Cabinets page |
| Weighting (after step 6) | **Done**: partial games update at x0.5 (`partial_weight`), from `scripts/partial_quality.py` / `partial_buckets.py`; quality-score weights add nothing beyond the overall level; min logins 5 stays |

Step 1's decision: no estimation variant beats anonymous seats on `stream, all` beyond its CI (best:
presence + set fills + set unknowns + occupancy, -0.0010 [-0.0029, +0.0009]), so production uses plain
per-cabinet unknown seats. They are ordinary `Game`s whose empty seats carry the id
`data.CABINET_ANON_BASE - cabinet_id`, so the corpus, the Rust kernel and the exports needed no new
format (step 6's mixture-seat items aren't needed for this variant). Production Weng-Lin with them:
tournament log loss over 2024+ -0.0119 [-0.0175, -0.0067].

## Step 1: full-export run

```bash
git fetch origin ccr-6d541a00-uo90nf && git checkout ccr-6d541a00-uo90nf
pip install "pandas>=2.2,<3" pyarrow
python -m pytest -q tests/test_partial.py tests/test_sets.py tests/test_raters.py
python scripts/build_api_games.py            # 2026 games from the API cache (if not fresh)
python scripts/partial_logins.py             # full mode: the export is on disk, KQ_HM unset
python scripts/partial_logins.py --min-logins 3
python scripts/partial_logins.py --hidden-games 3000   # optional: the guesser's identity checks
```

Things to watch:

- [ ] **Run time and memory.** In fast mode the whole run took ~2.5 min on 4 cores. In full mode
  `_logins()` reads all 1.1M games and 641k logins, and `infer_sets` loops over every game in
  Python. That should still be minutes. If `from_partial` (the guesser) is slow, it is the
  per-game `_elsewhere` checks: cache them per (user, play day).
- [ ] **Counts.** Expect several thousand more partial games (2022–25 casual games with 5–7 logins)
  and many more set fills. Record the report's header numbers here.
- [ ] **Set checks on pre-2026 tournaments.** The boundary check uses only 2026 games now, because only
  those have every game of a cabinet. In full mode, extend `set_checks` to every tournament game
  (drop the `id > last_game_id` filter) and check that the 2-minute gap still wins.
- [ ] **Fill probabilities.** Compare the report's "right" column with `FILL_P` in `sets.py`. They were
  fitted on 2026 tournaments against inferred lineups (~92% right on drones). Refit if the full
  data disagrees by more than ~5 points, and consider adding casual evidence. A fill that a later
  login in the same seat confirms is right by construction, so this has to stay a tournament-only check.
- [ ] Commit `results/partial_logins.{md,json}` from the full run. Per CLAUDE.md, this report stands
  alone (no other result file depends on it), so regenerating it doesn't make other pages inconsistent.

**Decision after step 1:** if `stream, all` for the best estimation variant beats `anonymous seats` by
more than its CI, keep that variant for production. Otherwise production uses plain per-cabinet
unknown seats (simplest, and nearly all of the gain).

## Step 2: cheap sweeps (same script, small edits)

- [ ] `min_logins` 3 / 4 / 5 / 6: does adding thinner games still help the stream, or only add noise?
- [ ] Unknown-player prior: `anon_sigma0` 0.25 / 0.5 / 1, and scope per cabinet vs. per scene
  (cabinet → scene from `cabinet_scenes()`; old cabinets missing from the API cache fall back to the cabinet).
- [ ] Guesser: `session_tau_min` 10/20/40, `w_cab` 0/0.003/0.01/0.03, `halflife_days` 30/60/180,
  `w_other` 0.5/2/5. Choose by the tuning year's stream loss, not by hidden-seat accuracy.
- [ ] Set gap 1.5 / 2 / 3 min, as it affects the ratings, not just the boundary check.

## Step 3: batch update per set (the most direct form of the idea)

Online, each game of a set updates everyone in turn, and the "one unknown player per seat and set"
variant scored slightly worse on the stream (0.8372 vs 0.8365). It may take credit from the logged-in
players before the set has shown how strong the unknown is. Instead:

- [ ] Predict every game of a set from the ratings before the set (still causal: a set's games come
  before any later set's predictions).
- [ ] After the set ends, fit each unknown seat's strength (one value per seat for the set, prior = the
  cabinet's unknown-player rating) jointly with the set's results, holding the known players fixed:
  a few Newton steps on the Bradley-Terry likelihood with a Gaussian prior.
- [ ] Then update the logged-in players game by game with the unknown seats at their fitted means and
  posterior spreads, and fold the seats' estimates back into the cabinet's unknown rating.
- [ ] Compare with online on the stream. Watch for prediction lag: within a long set, ratings stop
  moving until it ends. Sets are short (median ~4 games), so this should cost little.

## Step 4: occupancy, an empty seat with nobody in it

`player_count` is not reliable for this. On rated games, many with player_count 8–9 show activity in all 10 seats.
Today every empty seat counts as a person of average-ish strength, but a seat nobody played is a
real handicap.

- [ ] In `scripts/seat_roles.py` (event logs, every game with at least one login), add per position
  whether it had any event: spawn, kill or death, berry, maiden, snail. Check it against
  `data/game_stats/seats` activity on rated games.
- [ ] Carry an `occupied` flag per seat into `PartialGame`. Model an unoccupied drone seat as a learned
  "nobody" rating per role (one global key, e.g. `("empty", "drone")`), not as an unknown player.
- [ ] Re-run step 1's comparison with occupancy on.

## Step 5: login freshness (`play_session`)

API logins carry a `play_session` id (when the sign-in started). It identifies nobody new, but it
separates a fresh sign-in from one carried over from earlier games.

- [ ] Keep `play_session` in `build_api_games.py`'s usergame supplement (and in the export, if it has it).
- [ ] Use it in `infer_sets` (a new play_session in a seat is a lineup change) and in `stale.py`.
- [ ] Check whether fills "from earlier" improve when the earlier login's session is still open.

## Step 6: production integration (after step 1's decision)

- [ ] **Data:** raise the slim snapshot's coverage so fast mode sees the partial games. In
  `kqtrueskill/hivemind.py`, lower `MIN_SEATS` (8 → the chosen min_logins) for kept non-tournament
  games, or keep a compact logins-only table for presence and sets. Check the snapshot size (now ~5 MB).
  Rerun `scripts/scan_hivemind.py`.
- [ ] **Stream and game model:** `Game` holds `Team(queen, drones)` of user ids. Add mixture seats
  (`MixGame`-style, or keep `Game` with per-seat candidate tuples), and make `stream.load_stream`
  include the partial games with `source = "partial"`.
- [ ] **Corpus:** `scripts/export_corpus.py` / `kqtrueskill/corpus.py` need a column format for
  mixture seats (per seat: candidate ids and probabilities, plus the anonymous key).
- [ ] **Rust kernel** (`fast/`): Weng-Lin over mixture seats, bit-for-bit with `MixtureWengLin`
  (extend `tests/test_fast.py`). Until then, the fit stage can run the production config in Python:
  it is a single pass (~5 s).
- [ ] **Exports and site:** `export_ratings.py` games counts (show partial games separately),
  `games.json` (mark empty seats), and player history pages (a game where they were logged in with
  unknown teammates). The unknown-player ratings (`("anon", cabinet, role)` / set keys) must not appear
  on leaderboards.
- [ ] `scripts/progressive.py`: score the stream with and without partial games, as it does for legacy games.
- [ ] README: replace the "experiment" section with the production description.
- [ ] Full refresh (`scripts/refresh_all.sh`), so every `results/*.json` agrees with the new ratings.
