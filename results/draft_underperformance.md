# Draft tournaments as a holdout: who underperforms their seed? (`scripts/draft_underperformance.py`)

1469 draft games held out; the model is fit on 25462 other games. Seeds are production ratings frozen at each draft's first game. AUROC: 0.5 is random; 95% CI from a bootstrap over teams.

## Teams (129, 65 underperformed)

| Score | AUROC | If the model were exactly right |
|---|---|---|
| Favorite (seed log-odds) | 0.694 [0.605, 0.778] |  |
| Model: calibration only | 0.694 [0.605, 0.779] | 0.551 [0.463, 0.632] |
| Model: + newcomers | 0.578 [0.478, 0.672] | 0.658 [0.548, 0.759] |
| Model: + familiarity/insularity | 0.559 [0.455, 0.655] | 0.670 [0.564, 0.765] |
| Model: unfamiliarity shrinks skill gaps | 0.321 [0.236, 0.411] | 0.461 [0.375, 0.550] |
| Model: shrinkage + newcomers | 0.548 [0.447, 0.644] | 0.655 [0.547, 0.762] |

For comparison, in non-draft tournaments (seeds frozen the same way, 1481 teams with 5+ games) the favorite score's AUROC is 0.624 [0.593, 0.651].

## Players (866, 444 underperformed; label = their games' residual)

| Score | AUROC |
|---|---|
| Favorite (seed log-odds) | 0.582 [0.498, 0.669] |
| Model: calibration only | 0.577 [0.493, 0.664] |
| Model: + newcomers | 0.542 [0.465, 0.621] |
| Model: + familiarity/insularity | 0.523 [0.443, 0.605] |
| Model: unfamiliarity shrinks skill gaps | 0.431 [0.347, 0.513] |
| Model: shrinkage + newcomers | 0.530 [0.454, 0.607] |
| Own insularity | 0.538 [0.481, 0.595] |
| Own unfamiliarity | 0.519 [0.474, 0.565] |
| Own insularity × unfamiliarity | 0.538 [0.483, 0.595] |
| Own newness (−log days) | 0.505 [0.449, 0.559] |

## By draft (team AUROC)

| Draft | Teams | Games | Favorite (seed log-odds) | Model: calibration only | Model: + newcomers | Model: + familiarity/insularity | Model: unfamiliarity shrinks skill gaps | Model: shrinkage + newcomers |
|---|---|---|---|---|---|---|---|---|
| Camp KQ 2017 | 12 | 102 | 0.64 | 0.67 | 0.75 | 0.72 | 0.33 | 0.72 |
| Camp KQ 2019 | 26 | 197 | 0.47 | 0.46 | 0.47 | 0.42 | 0.52 | 0.47 |
| Camp KQ 2023 | 17 | 206 | 0.90 | 0.90 | 0.61 | 0.59 | 0.10 | 0.53 |
| Camp KQ 2024 | 23 | 385 | 0.65 | 0.65 | 0.52 | 0.58 | 0.35 | 0.51 |
| Camp KQ 2026 | 24 | 408 | 0.80 | 0.78 | 0.72 | 0.66 | 0.24 | 0.69 |
| Fall Harvest 2024 Draft | 7 | 46 | 0.50 | 0.42 | 0.75 | 0.75 | 0.50 | 0.75 |
| Spar Lake City 2025 Draft | 6 | 24 | 0.56 | 0.56 | 0.22 | 0.33 | 0.44 | 0.33 |
| Spring Queening 2025 Sunday Draft | 9 | 79 | 0.65 | 0.70 | 0.40 | 0.40 | 0.20 | 0.35 |
| Spring Queening 2026 Sunday Draft | 5 | 22 | 0.50 | 0.50 | 0.50 | 0.25 | 0.50 | 0.75 |

## How much do seeds predict single games?

| Games | n | Spread of seed log-odds (sd) | Fitted slope on seed log-odds | Log loss (bits) | Favorite won |
|---|---|---|---|---|---|
| non-draft | 25462 | 1.26 | 1.00 | 0.8225 | 69.4% |
| non-draft tournaments, seeds frozen at the event's start | 15763 | 1.30 | 0.74 [0.71, 0.77] | 0.8872 | 65.9% |
| draft | 1469 | 0.81 | 0.45 [0.33, 0.59] | 1.0065 | 58.5% |
| draft, ratings updated game by game | 1469 | 0.75 | 0.69 [0.53, 0.85] | 0.9644 | 60.8% |

Model weights (fit on non-draft games): {'calibration': {'a': 0.997}, 'newcomers': {'a': 0.902, 'new': -0.229, 'new2': -0.021}, 'familiarity': {'a': 0.899, 'new': -0.207, 'new2': -0.023, 'unfam': -0.103, 'q_unfam': -0.126, 'ixu': 0.395, 'q_ixu': -0.385}, 'compression': {'a': 0.886, 'LxU': 0.266}, 'compression + newcomers': {'a': 0.849, 'new': -0.225, 'new2': -0.021, 'LxU': 0.134}}

## Log loss on the held-out draft games

Seeds: 1.0065 bits (a coin flip scores 1). Change from the seeds (95% CI over cabinet-days):

| Model | Δ bits |
|---|---|
| Model: calibration only | -0.0004 [-0.0005, -0.0002] |
| Model: + newcomers | -0.0028 [-0.0136, +0.0066] |
| Model: + familiarity/insularity | -0.0025 [-0.0131, +0.0066] |
| Model: unfamiliarity shrinks skill gaps | +0.0124 [+0.0074, +0.0175] |
| Model: shrinkage + newcomers | +0.0024 [-0.0066, +0.0107] |
