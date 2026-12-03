# Teammate familiarity and insularity (`scripts/teammate_familiarity.py`)

Generated; see the hand-written summary in `results/teammate_familiarity_summary.md`.

Test window 2023+: 2592 logged-in, 14412 tournament games. Δ log loss in bits (negative = better), 95% CI over cabinet-days.

| Model | Logged-in | Tournament | All | Last weights |
|---|---|---|---|---|
| calibration only (vs production) | +0.0006 [-0.0016, +0.0025] | -0.0016 [-0.0026, -0.0006] | -0.0013 [-0.0022, -0.0004] |  |
| + newcomers (vs calibration only) | -0.0016 [-0.0033, +0.0001] | -0.0024 [-0.0037, -0.0010] | -0.0023 [-0.0034, -0.0011] | {'new': -0.135, 'new2': -0.049} |
| + unfam (vs newcomers) | +0.0003 [-0.0006, +0.0011] | +0.0003 [-0.0002, +0.0009] | +0.0003 [-0.0002, +0.0008] | {'new': -0.131, 'new2': -0.048, 'unfam': -0.036} |
| + q_unfam (vs newcomers) | +0.0002 [-0.0007, +0.0011] | +0.0001 [-0.0003, +0.0005] | +0.0001 [-0.0003, +0.0005] | {'new': -0.129, 'new2': -0.048, 'q_unfam': -0.058} |
| + ixu (vs newcomers) | +0.0005 [-0.0003, +0.0013] | +0.0002 [-0.0000, +0.0004] | +0.0002 [-0.0000, +0.0004] | {'new': -0.134, 'new2': -0.048, 'ixu': -0.063} |
| + q_ixu (vs newcomers) | +0.0003 [-0.0000, +0.0006] | +0.0002 [-0.0001, +0.0005] | +0.0002 [-0.0000, +0.0005] | {'new': -0.134, 'new2': -0.048, 'q_ixu': -0.505} |
| + unfam + ixu (vs newcomers) | +0.0006 [-0.0006, +0.0019] | +0.0006 [-0.0001, +0.0014] | +0.0006 [-0.0001, +0.0013] | {'new': -0.13, 'new2': -0.047, 'unfam': -0.034, 'ixu': -0.058} |
| + q_unfam + q_ixu (vs newcomers) | +0.0005 [-0.0005, +0.0015] | +0.0003 [-0.0002, +0.0008] | +0.0003 [-0.0001, +0.0008] | {'new': -0.127, 'new2': -0.047, 'q_unfam': -0.064, 'q_ixu': -0.53} |
| + unfam + q_unfam + ixu + q_ixu (vs newcomers) | +0.0018 [-0.0001, +0.0037] | +0.0009 [+0.0000, +0.0017] | +0.0010 [+0.0002, +0.0018] | {'new': -0.13, 'new2': -0.048, 'unfam': 0.033, 'q_unfam': -0.086, 'ixu': 0.059, 'q_ixu': -0.586} |

Pooled fit over every rated game (log-odds per unit, 95% CI):

| Term | Coef | CI |
|---|---|---|
| a | +0.851 | [+0.814, +0.885] |
| new | -0.127 | [-0.167, -0.086] |
| new2 | -0.047 | [-0.086, -0.012] |
| unfam | +0.030 | [-0.201, +0.246] |
| q_unfam | -0.101 | [-0.265, +0.099] |
| ixu | +0.042 | [-0.343, +0.361] |
| q_ixu | -0.468 | [-1.206, +0.332] |

Established players (10+ earlier days): mean residual (won − predicted) of their team:

| Role | Insularity | 0-1 teammates known | 2 known | 3-4 known |
|---|---|---|---|---|
| queen | broad | +0.009 (n=2815) | +0.011 (n=2254) | +0.007 (n=7093) |
| queen | middle | -0.008 (n=2118) | -0.012 (n=1396) | +0.001 (n=5085) |
| queen | insular | +0.000 (n=2046) | -0.004 (n=1185) | +0.001 (n=5801) |
| drone | broad | +0.009 (n=6786) | +0.001 (n=5100) | +0.010 (n=18452) |
| drone | middle | +0.000 (n=7774) | -0.001 (n=6750) | -0.000 (n=19227) |
| drone | insular | +0.009 (n=7230) | +0.002 (n=4780) | -0.000 (n=21360) |

| Player | Days | Partners | Top-4 share | Insularity percentile | As queen: residual by teammates known |
|---|---|---|---|---|---|
| Sam Beckman | 41 | 43 | 0.28 | 69% | 0-1 known: +0.005 (n=30); 2 known: +0.052 (n=35); 3-4 known: +0.006 (n=173) |
| Asher Toback | 28 | 45 | 0.29 | 70% | 0-1 known: +0.068 (n=92); 2 known: -0.087 (n=11); 3-4 known: +0.066 (n=206) |
