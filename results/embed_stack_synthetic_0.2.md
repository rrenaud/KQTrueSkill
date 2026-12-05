# Synthetic check: planted teammate synergy, sd 0.2 logit per game

Each half-year predicted by models fit on all earlier non-legacy games. Δ vs Weng-Lin, 95% bootstrap over cabinet-days.

| Model | Games | n | LL | Δ vs Weng-Lin [95% CI] |
|---|---|---|---|---|
| linear | all | 13,518 | 0.8436 | +0.0068 [+0.0048, +0.0090] |
| linear | logged-in | 2,592 | 0.8706 | +0.0130 [+0.0074, +0.0193] |
| linear | tournament | 10,926 | 0.8372 | +0.0053 [+0.0033, +0.0075] |
| + synergy (FM) | all | 13,518 | 0.8456 | +0.0088 [+0.0064, +0.0114] |
| + synergy (FM) | logged-in | 2,592 | 0.8747 | +0.0172 [+0.0096, +0.0251] |
| + synergy (FM) | tournament | 10,926 | 0.8387 | +0.0068 [+0.0044, +0.0095] |
| oracle (true synergy) | all | 13,518 | 0.8294 | -0.0074 [-0.0098, -0.0052] |
| oracle (true synergy) | logged-in | 2,592 | 0.8504 | -0.0072 [-0.0132, -0.0018] |
| oracle (true synergy) | tournament | 10,926 | 0.8244 | -0.0075 [-0.0100, -0.0051] |

Against the linear model, all scored games:

- + synergy (FM): +0.0020 [+0.0005, +0.0037]
- oracle (true synergy): -0.0142 [-0.0177, -0.0111]

Chosen settings:

- linear: 2023H1 {'lam': 0.0}; 2023H2 {'lam': 0.0}; 2024H1 {'lam': 0.0}; 2024H2 {'lam': 0.0}; 2025H1 {'lam': 0.0}; 2025H2 {'lam': 0.0}; 2026H1 {'lam': 0.0}; 2026H2 {'lam': 0.0}
- + synergy (FM): 2023H1 {'lam': 300.0}; 2023H2 {'lam': 300.0}; 2024H1 {'lam': 100.0}; 2024H2 {'lam': 10.0}; 2025H1 {'lam': 100.0}; 2025H2 {'lam': 300.0}; 2026H1 {'lam': 300.0}; 2026H2 {'lam': 300.0}
