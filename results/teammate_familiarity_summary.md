# Teammate familiarity and insularity: a negative result (2026-12-03)

**Question.** Some players mostly play with the same few people (the example given was Sam Beckman);
others have played with nearly everyone (Asher Toback). Insular players' ratings may include chemistry
with their usual partners. If so, they should underperform their rating when they play with strangers,
and widely exposed players shouldn't. Can we model this and use it to predict games with new lineups?

**Answer: no, not with this data.** Once two simpler corrections are in place, no familiarity or
insularity term improves predictions. The pooled effects are small and their intervals include zero.
Numbers: `results/teammate_familiarity.md`, from `scripts/teammate_familiarity.py` (runs from the
corpus in a few seconds).

## Measures (counted in days played together, strictly before the game's day)

- **Unfamiliarity** of a player in a game: the share of their 4 teammates they have never played with.
  This uses the old spreadsheets and every HiveMind-era rated game.
- **Insularity** of a player: the share of their past teammate-days spent with their top 4
  partners, shrunk toward the typical 0.25. Among players with 20+ days it ranges 0.10–0.69 (median
  0.24). It tracks the other measures I tried: network clustering (r 0.67), share of
  teammates from the player's own scene (0.58) and number of scenes played with (−0.70).
- **Hypothesis term:** insularity × unfamiliarity, summed over a team; also a queen-only version.

## Results (2023+ test window, refit each half-year on earlier games only)

| Step | Δ log loss, all games (bits) |
|---|---|
| Calibrate production (shrink its log-odds ×0.87) | −0.0013 [−0.0022, −0.0004] |
| + count of newcomers (< 3 / 3–9 earlier days) on each team | −0.0023 [−0.0034, −0.0011] |
| + any familiarity or insularity term | +0.0001 to +0.0010: none helps |

Pooled over every rated game, in log-odds per unit:

- Queen unfamiliarity: −0.10 [−0.27, +0.10]
- Queen insularity × unfamiliarity: −0.47 [−1.21, +0.33]
- Team-wide terms are centered on 0, ±0.2–0.35

The queen terms point the way the hypothesis predicts: insular queens with strangers do a little
worse. Take a queen at the insular end (+0.15 above typical) with no familiar teammates. On the
point estimates, she loses 0.07 log-odds more than a typical queen would (under 2 points of win
probability), and 0.17 log-odds in all. Effects this size are below what this data can detect
(`results/shot_calling_power.md`: effects under ~0.2 log-odds don't show up in log loss). The
intervals still rule out a large effect. At the far ends of both intervals, the loss is about 0.45
log-odds (~11 points).

Residuals of established players (10+ earlier days) show no pattern by insularity tercile and number
of teammates known: every cell is within ±0.012 of the prediction.

## The two example players

The data does not show Sam Beckman as more insular than Asher Toback:

- **Sam Beckman** has 43 distinct partners in 41 days. Top-4 share is 0.28.
- **Asher Toback** has 45 partners in 28 days. Top-4 share is 0.29.

Both sit around the 70th percentile.

Over the HiveMind era only, Sam is somewhat more scene-bound: 76% of his teammates are from NYC,
against 58% SF for Asher, and he played with 4 scenes against Asher's 6. Network clustering is
0.59 vs 0.49. As queens with 0–1 known teammates:

- Sam's teams do as predicted: +0.005, n=30.
- Asher's teams beat the prediction by 6.8 points (n=92). They beat it by the same 6.6 points with
  familiar teams, so that is general underrating, not adaptability.

The corpus only sees rated games: logged-in cabinet nights and tournaments. Casual play that
built someone's familiarity off-line is invisible.

## What did help: newcomers

Teams with players in their first few days are overrated. Each player with under 3 earlier days costs
0.13 log-odds [0.09, 0.17], and one with 3–9 days costs 0.05. This is a new player's starting rating
being too high, not chemistry. It is the one actionable finding. A lower starting `mu` for new
players in production Weng-Lin is worth testing in `progressive.py`.

## Not tried

- Per-player "adaptability" coefficients, one learned sensitivity to strangers per player.
  An exploratory ridge version scored worse or the same at every shrinkage tried; the data per
  player is too thin.
- Familiarity built up within an event, game by game. Weng-Lin updates each game anyway.
