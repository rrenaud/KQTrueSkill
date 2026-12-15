# Tier-weighted tournament updates

Asher's idea: tournament games count more in rating updates, scaled by tier. Production Weng-Lin (`grids.PRODUCTION`) with each tournament game's update (mean and variance steps and the side step, like `partial_weight`) times its tier's weight; casual and pre-HiveMind games keep weight 1. Weights are written local / regional / major. Log loss in bits, lower is better. Made by `scripts/tier_weights.py`.

Tiers (`kqtrueskill/tiers.py`): **major** = 8+ teams with rated games and 5+ scenes, each sending 3+ rated players; **regional** = 2+ such scenes; **local** = one (leagues included). Tournaments: {'local': 458, 'regional': 68, 'major': 45}. Scored games from 2023 on: regional + major 11,364, major 9,168, regional 2,196, local tournaments 5,175, casual (logged-in, no tournament) 465.

## Weights chosen per half-year

Each half-year's weights are the best of 252 triples (local [0.5, 0.75, 1, 1.5, 2, 3], regional [0.75, 1, 1.5, 2, 3, 4], major [0.75, 1, 1.5, 2, 3, 4, 6]) by log loss on the regional and major games of the preceding 365 days; then scored on the next half-year. Δ = tiered minus production on the same games, 95% CI over cabinet-day sessions.

| Games (2023+) | n | Tiered LL | Production LL | Δ [95% CI] |
|---|---|---|---|---|
| regional + major | 11,364 | 0.8219 | 0.8202 | +0.0017 [+0.0005, +0.0030] |
| major | 9,168 | 0.8263 | 0.8241 | +0.0023 [+0.0010, +0.0036] |
| regional | 2,196 | 0.8035 | 0.8040 | -0.0006 [-0.0036, +0.0024] |
| local tournaments | 5,175 | 0.8775 | 0.8759 | +0.0015 [-0.0018, +0.0048] |
| casual (logged-in, no tournament) | 465 | 0.9395 | 0.9326 | +0.0069 [-0.0080, +0.0301] |

| Half-year | Weights chosen | Regional + major n | Tiered LL | Production LL | Δ [95% CI] |
|---|---|---|---|---|---|
| 2023H1 | 1.5 / 0.75 / 0.75 | 546 | 0.7938 | 0.7866 | +0.0072 [+0.0022, +0.0141] |
| 2023H2 | 3 / 0.75 / 2 | 994 | 0.9110 | 0.9004 | +0.0106 [+0.0013, +0.0197] |
| 2024H1 | 1.5 / 0.75 / 1.5 | 1,494 | 0.8278 | 0.8246 | +0.0031 [-0.0013, +0.0075] |
| 2024H2 | 1 / 1 / 1 | 2,136 | 0.8449 | 0.8449 | +0.0000 [+0.0000, +0.0000] |
| 2025H1 | 1.5 / 1.5 / 1 | 1,870 | 0.7892 | 0.7899 | -0.0007 [-0.0024, +0.0010] |
| 2025H2 | 1 / 1.5 / 1 | 1,617 | 0.8271 | 0.8268 | +0.0004 [-0.0022, +0.0026] |
| 2026H1 | 0.5 / 1.5 / 1 | 1,206 | 0.7496 | 0.7491 | +0.0005 [-0.0024, +0.0033] |
| 2026H2 | 0.5 / 1 / 1 | 1,501 | 0.8278 | 0.8275 | +0.0003 [-0.0013, +0.0019] |

## Fixed weights over 2023+ (no selection)

The best 15 triples by regional + major log loss over all of 2023+, with what they do to local tournament and casual games. Chosen with hindsight, so optimistic.

| Weights | Regional + major | Local tourn. | Casual |
|---|---|---|---|
| 1 / 1 / 1 (production) | 0.8202 | 0.8759 | 0.9326 |
| 1 / 1.5 / 1 | 0.8201 | 0.8763 | 0.9334 |
| 0.75 / 1.5 / 1 | 0.8202 | 0.8791 | 0.9328 |
| 1.5 / 1.5 / 1 | 0.8203 | 0.8757 | 0.9364 |
| 0.75 / 1 / 1 | 0.8203 | 0.8785 | 0.9320 |
| 1.5 / 1 / 1 | 0.8204 | 0.8755 | 0.9357 |
| 0.5 / 1.5 / 1 | 0.8204 | 0.8850 | 0.9335 |
| 0.5 / 1 / 1 | 0.8205 | 0.8842 | 0.9326 |
| 2 / 1.5 / 1 | 0.8207 | 0.8784 | 0.9407 |
| 1 / 0.75 / 1 | 0.8208 | 0.8759 | 0.9322 |
| 0.75 / 0.75 / 1 | 0.8208 | 0.8784 | 0.9316 |
| 1.5 / 1.5 / 1.5 | 0.8209 | 0.8764 | 0.9368 |
| 1 / 1.5 / 1.5 | 0.8209 | 0.8774 | 0.9338 |
| 2 / 1 / 1 | 0.8209 | 0.8783 | 0.9400 |
| 1 / 2 / 1 | 0.8209 | 0.8770 | 0.9342 |

One weight at a time (the others 1): change in regional + major log loss over 2023+ vs production.

| Tier | weight: Δ |
|---|---|
| local | 0.5: +0.0003, 0.75: +0.0001, 1: +0.0000, 1.5: +0.0002, 2: +0.0007, 3: +0.0024 |
| regional | 0.75: +0.0006, 1: +0.0000, 1.5: -0.0001, 2: +0.0007, 3: +0.0039, 4: +0.0084 |
| major | 0.75: +0.0010, 1: +0.0000, 1.5: +0.0010, 2: +0.0039, 3: +0.0124, 4: +0.0225, 6: +0.0451 |

## Scaling only the mean step

The same weights on the mean and side steps only, the variance step unweighted (fixed weights, 2023+). Production scores 0.8202 on regional + major, 0.8759 on local.

| Weights | Regional + major | Local tourn. |
|---|---|---|
| major 1.5 | 0.8219 | 0.8769 |
| major 2 | 0.8269 | 0.8784 |
| regional 1.5, major 1.5 | 0.8220 | 0.8772 |
| regional 2, major 2 | 0.8279 | 0.8791 |
| local 1.5, regional 1.5, major 1.5 | 0.8222 | 0.8767 |

## Re-choosing the other settings too (--joint)

The queen/drone grid from `grids.FULL` (1728 settings) times 24 weight triples (41,472 configs, 417s), against the same 1728 with weights 1, both chosen per half-year on the preceding year's regional + major games.

| Games (2023+) | n | Tiered LL | Untiered LL | Δ [95% CI] |
|---|---|---|---|---|
| regional + major | 11,364 | 0.8213 | 0.8211 | +0.0002 [-0.0021, +0.0026] |
| major | 9,168 | 0.8261 | 0.8258 | +0.0003 [-0.0021, +0.0028] |
| regional | 2,196 | 0.8013 | 0.8013 | +0.0000 [-0.0061, +0.0060] |
| local tournaments | 5,175 | 0.8792 | 0.8769 | +0.0023 [-0.0017, +0.0062] |
| casual (logged-in, no tournament) | 465 | 0.9484 | 0.9419 | +0.0064 [-0.0077, +0.0228] |

Weights chosen: 2023H1 2 / 1 / 1, 2023H2 2 / 1 / 3, 2024H1 2 / 1 / 2, 2024H2 2 / 1 / 1, 2025H1 2 / 3 / 2, 2025H2 2 / 3 / 2, 2026H1 1 / 2 / 1, 2026H2 1 / 2 / 2.
