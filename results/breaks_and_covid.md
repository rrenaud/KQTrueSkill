# Modeling breaks and COVID: a negative result (2026-12-01)

**Question.** Ratings carry each player's pre-2020 skill across the COVID gap at full strength.
Should they treat the break specially: a global shock at the gap, a per-player adjustment by how soon
each player came back, or a "rust" penalty after any long break?

**Answer: no.** Nothing tried beats doing nothing by a margin worth the complexity. Every variant that
changes ratings by a meaningful amount hurts, and hurts most on the games right after COVID. The
existing Weng-Lin updates already absorb returning players within a few games.

## Setup

- **Stream:** the production stream (old spreadsheets + HiveMind logged-in + inferred tournament games).
  The gap is clean: the spreadsheets end in 2020Q1 (418 games), and the next game is in 2021Q4.
  HiveMind volume picks up in 2022Q2.
- **Base rater:** Weng-Lin with fixed settings: `sigma0` 0.5, `sigma0_queen` 0.5, `tau` 0, `tau_day` 0,
  `queen_weight` 2, `k_side` 0.01, `legacy_queen_p` 0.8, no skill decay. It doesn't include the
  warriors-who-drone terms added to production in 29be544f.
- **Scoring:** log loss in bits; Δ is against the base on the same games (negative = better).
  The 95% intervals come from a paired bootstrap over cabinet-day sessions.
- **Windows:** "2021–22" is the 597 games right after the gap (244 logged-in, 353 tournament).
  "2023+" is the scored test window (2,592 logged-in, 12,860 tournament games).

## 1. A global COVID shock (`scripts/covid_shock.py`)

At the first game after 2021-01-01, the shock does one or both of these to every rating:
- raises its uncertainty by a bump c
- pulls its skill toward average by a factor s

| Shock | 2021–22 logged-in | 2021–22 tournament | 2023+ tournament |
|---|---|---|---|
| uncertainty bump 0.25 | −0.000 | −0.000 | +0.0001 [−.0006, +.0007] |
| uncertainty bump 0.5 | +0.000 | +0.001 | **+0.0018 [+.0002, +.0032]** |
| uncertainty bump 1.0 | −0.000 | +0.004 | **+0.0075 [+.0045, +.0105]** |
| skill × 0.75 | −0.005 [−.017, +.006] | +0.006 [−.001, +.014] | −0.0009 [−.0021, +.0001] |
| skill × 0.5 | −0.007 [−.030, +.016] | **+0.016 [+.003, +.032]** | +0.0002 |

- Pulling skill toward average helps logged-in games and hurts tournament games right after the gap.
  Neither effect is significant on logged-in games.
- Large uncertainty bumps cost significant accuracy for years afterward.
- The same pattern holds with inactivity drift (`tau_day` 0.01) and a 4-year skill-decay half-life
  in the background. Decay alone cost **+0.015 [+0.006, +0.029]** on 2021–22 tournament games.

## 2. Per-player COVID span (`scripts/covid_span.py`)

**Hypothesis.** Players who came back sooner were more dedicated, so their pre-COVID ratings should
regress less toward the mean.

**Groups.**
- 176 returners: players with both spreadsheet and HiveMind-era games, out of 3,519 HiveMind-era players.
- span = first HiveMind-era game − last spreadsheet game. It is essentially the return date
  (correlation 0.94).
- Quintiles of span; Q1 is the first 20% back (760–931 days, back by Aug 2022).
- Early returners did play more before the gap: median 249 pre-gap games in Q1 vs. 39 in Q5.

**A. Regression to the mean.** For each returner's first 20 games back, I regressed the team's
residual (won − predicted) on the player's pre-gap rating, in standard deviations.

| Group | Slope per SD [95% CI] | Mean residual |
|---|---|---|
| All returners | **−0.023 [−0.039, −0.006]** | −0.009 |
| Q1 (first 20% back) | −0.010 [−0.051, +0.034] | −0.009 |
| Q2–Q5 | **−0.028 [−0.043, −0.009]** | −0.009 |
| Q5 (last back) | −0.027 [−0.063, +0.005] | −0.037 |

- There is real but small regression to the mean: about 2 points of win chance per SD of pre-gap rating.
- Q1 regresses less, which is the hypothesized direction, but its interval overlaps Q2–Q5.
- The queen/drone breakdown points in contradictory directions on 16–28 queens per group, so it
  is treated as noise.

**B. Turning it into predictions.** At each returner's first game back, I scaled their pre-gap skill
by a factor per quintile. I tried 18 combinations.

| Scale factors, Q1 … Q5 | First period back (2021–23, games with a returner) | 2023+ all games |
|---|---|---|
| 1, 0.85, 0.7, 0.6, 0.5 (graded) | −0.0007 [−.0037, +.0021] | **−0.0012 [−.0021, −.0004]** |
| 1, 0.7, 0.7, 0.7, 0.7 (keep Q1 only) | −0.0003 [−.0037, +.0030] | **−0.0011 [−.0019, −.0002]** |
| 0.85 for everyone | −0.0001 | −0.0007 [−.0012, −.0001] |
| 0.5 for Q1 only | **+0.0056 [+.0002, +.0105]** | **+0.0017 [+.0004, +.0029]** |

Shrinking the early returners clearly hurts, which is consistent with the hypothesis. Shrinking
later returners gives about 0.001 bits on 2023+. It isn't adopted, for three reasons:
- **It doesn't help where it should.** It isn't significant in the window it targets, the first
  period back.
- **It's the best of 18 tries.** Picking the best of many comparisons inflates its apparent effect.
- **It isn't stable.** The same run on the stream from earlier the same day (10,926 tournament
  games) showed no gain beyond −0.0007 [−0.0013, −0.0000].

## 3. A rust penalty after any break (`scripts/rust_penalty.py`)

After a gap of 60+ days in a role, the model subtracts r × f(gap) from the player's rating in that role.
- **f:** linear in years, capped at 3, or log₂(1 + gap/180 days).
- **Fade:** the penalty halves every h = 5 or 20 games back, or never fades.
- **Grid:** r from 0.05 to 0.8, 30 variants in all.

| Penalty | 2023+ tournament | 2023+ games with someone ≤20 games back from a 180d+ break | 2021–22 |
|---|---|---|---|
| r 0.05–0.2, fading over 5 games | −0.0003 to −0.0006 (borderline) | ≈ 0 | **+0.002 to +0.015** |
| r 0.2, never fades | **+0.006 to +0.011** | **+0.006 to +0.011** | **+0.035** |
| r 0.4–0.8 | **up to +0.15** | **up to +0.16** | **up to +0.34** |

- Choosing the penalty each half-year from the previous 365 days, as `progressive.py` does, gives
  +0.0005 [−0.0015, +0.0026] on logged-in games and −0.0002 [−0.0011, +0.0007] on tournament games.
- Returning players were not measurably worse than their old ratings. The Q5 shortfall in section 2
  (34 players) doesn't carry over to long breaks in general.

## Conclusion

- **No change to the rater.** Breaks are already handled well by not modeling them: `tau_day` 0
  and no decay, as the hyperparameter grid keeps choosing.
- **The one weak lead:** later returners regress to the mean more than early ones. The predictive
  gain is about 0.001 bits and unstable, so it isn't worth a special case.
- **Reproduce:** run each script as `python scripts/<name>.py results/<name>.json`, with
  `<name>` one of `covid_shock`, `covid_span`, `rust_penalty`. Each takes seconds on CPU.
- **Outputs:** each script prints its tables; `covid_shock.py` also compares fixed
  settings against re-tuning every half-year: the hand-picked fixed settings above tie with
  re-tuning (Δ −0.0003 [−0.0026, +0.0020] on tournament games).
