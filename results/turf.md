# On someone else's turf

A turf game: 6–9 of the 10 seats are players whose home scene is the venue's (tournament host, or the cabinet's scene for casual play). Rated non-legacy games.

| Games | n | Venue known | All 10 local | 6–9 local (turf) | ≤5 local | Turf with uneven sides |
|---|---|---|---|---|---|---|
| all | 14,022 | 97% | 13.1% | 19.4% (2,715) | 64.4% | 16.7% (2,340) |
| logged-in casual | 1,385 | 96% | 70.4% | 19.1% (265) | 6.9% | 15.6% (216) |
| tournament | 12,637 | 97% | 6.8% | 19.4% (2,450) | 70.7% | 16.8% (2,124) |

## Turf games by year

| Year | Turf games | Share of rated games | Of which tournament |
|---|---|---|---|
| 2021 | 2 | 100.0% | 0% |
| 2022 | 178 | 35.5% | 48% |
| 2023 | 579 | 23.4% | 84% |
| 2024 | 674 | 16.6% | 92% |
| 2025 | 797 | 19.0% | 97% |
| 2026 | 485 | 17.4% | 99% |

## How the locals split in turf games (more-local side vs less-local side)

| Split | Games | Share |
|---|---|---|
| 5–4 | 887 | 33% |
| 5–1 | 383 | 14% |
| 4–3 | 329 | 12% |
| 5–3 | 314 | 12% |
| 4–4 | 259 | 10% |
| 5–2 | 223 | 8% |
| 4–2 | 204 | 8% |
| 3–3 | 116 | 4% |

Turf venues: DFW 914, PDX 905, NYC 232, MPLS 208, SF 158, SEA 113, CHI 47, INDY 42, JAX 39, SFL 17

## Worth on top of Weng-Lin

b in P(blue) = sigmoid(Weng-Lin logit + b × x), fit over the games listed; logit units (0.1 ≈ 2.5 points of win probability in an even game). Positive = the more-local team does better than its ratings say. 95% bootstrap over cabinet-days.

| Feature | Games | n | b [95% CI] | Mean pred. Weng-Lin vs actual, more-local side |
|---|---|---|---|---|
| locals, blue minus gold | turf, all | 2,340 | +0.006 [-0.034, +0.050] | 48.1% vs 48.2% |
| locals, blue minus gold | turf, tournament | 2,124 | -0.003 [-0.052, +0.039] | 48.0% vs 47.6% |
| locals, blue minus gold | turf, casual | 216 | +0.223 [+0.050, +0.492] | 48.4% vs 54.2% |
| locals, blue minus gold | any venue known | 8,110 | -0.013 [-0.035, +0.009] | 47.7% vs 46.8% |
| sign of that (more-local team) | turf, all | 2,340 | +0.008 [-0.082, +0.105] | 48.1% vs 48.2% |
| sign of that (more-local team) | turf, tournament | 2,124 | -0.020 [-0.114, +0.080] | 48.0% vs 47.6% |
| sign of that (more-local team) | turf, casual | 216 | +0.258 [-0.004, +0.625] | 48.4% vs 54.2% |
| sign of that (more-local team) | any venue known | 8,110 | -0.043 [-0.090, +0.004] | 47.7% vs 46.8% |
| local queen, blue minus gold | turf, all | 914 | +0.102 [-0.043, +0.248] | 47.5% vs 49.5% |
| local queen, blue minus gold | turf, tournament | 846 | +0.073 [-0.097, +0.234] | 47.0% vs 48.3% |
| local queen, blue minus gold | turf, casual | 68 | +0.407 [-0.260, +1.209] | 53.7% vs 63.2% |
| local queen, blue minus gold | any venue known | 3,542 | +0.004 [-0.073, +0.082] | 47.5% vs 47.6% |
