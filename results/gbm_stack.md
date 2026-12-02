# Boosted vs linear corrections on top of Weng-Lin (log loss in bits, 2023+)

Each half-year predicted by models fit on all earlier non-legacy games. Δ vs Weng-Lin, 95% bootstrap over cabinet-days.

| Model | Games | n | LL | Δ vs Weng-Lin [95% CI] |
|---|---|---|---|---|
| recalibrated | all | 13,518 | 0.8520 | +0.0008 [+0.0001, +0.0016] |
| recalibrated | logged-in | 2,592 | 0.8669 | +0.0013 [-0.0007, +0.0034] |
| recalibrated | tournament | 10,926 | 0.8485 | +0.0007 [-0.0001, +0.0016] |
| linear | all | 13,518 | 0.8493 | -0.0019 [-0.0044, +0.0006] |
| linear | logged-in | 2,592 | 0.8607 | -0.0049 [-0.0094, -0.0003] |
| linear | tournament | 10,926 | 0.8466 | -0.0012 [-0.0040, +0.0016] |
| LightGBM | all | 13,518 | 0.8494 | -0.0018 [-0.0038, +0.0003] |
| LightGBM | logged-in | 2,592 | 0.8604 | -0.0052 [-0.0088, -0.0013] |
| LightGBM | tournament | 10,926 | 0.8468 | -0.0010 [-0.0033, +0.0012] |

Weng-Lin as is: all 0.8512, logged-in 0.8656, tournament 0.8478

LightGBM vs linear, all scored games: +0.0001 [-0.0018, +0.0021]

Settings per half-year: 2023H1: {'C': 0.1, 'rounds': 134}; 2023H2: {'C': 0.01, 'rounds': 55}; 2024H1: {'C': 0.1, 'rounds': 82}; 2024H2: {'C': 0.1, 'rounds': 148}; 2025H1: {'C': 0.1, 'rounds': 309}; 2025H2: {'C': 0.01, 'rounds': 1}; 2026H1: {'C': 0.1, 'rounds': 438}; 2026H2: {'C': 1.0, 'rounds': 194}

LightGBM gain share (mean over half-years): s_q_sd 0.10, d_q_sd 0.10, d_q_mu 0.09, d_d_bot 0.08, d_min_n 0.08, d_q_n 0.08, d_d_sd 0.07, d_d_spread 0.07, s_sd 0.05, d_d_top 0.05
