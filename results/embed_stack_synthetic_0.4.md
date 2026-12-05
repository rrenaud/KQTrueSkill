# Synthetic check: planted teammate synergy, sd 0.4 logit per game

Each half-year predicted by models fit on all earlier non-legacy games. Δ vs Weng-Lin, 95% bootstrap over cabinet-days.

| Model | Games | n | LL | Δ vs Weng-Lin [95% CI] |
|---|---|---|---|---|
| linear | all | 13,518 | 0.8536 | +0.0073 [+0.0055, +0.0094] |
| linear | logged-in | 2,592 | 0.8781 | +0.0093 [+0.0036, +0.0149] |
| linear | tournament | 10,926 | 0.8478 | +0.0068 [+0.0048, +0.0089] |
| + synergy (FM) | all | 13,518 | 0.8588 | +0.0126 [+0.0094, +0.0158] |
| + synergy (FM) | logged-in | 2,592 | 0.8852 | +0.0164 [+0.0080, +0.0247] |
| + synergy (FM) | tournament | 10,926 | 0.8526 | +0.0117 [+0.0083, +0.0153] |
| oracle (true synergy) | all | 13,518 | 0.8233 | -0.0229 [-0.0278, -0.0183] |
| oracle (true synergy) | logged-in | 2,592 | 0.8426 | -0.0261 [-0.0393, -0.0143] |
| oracle (true synergy) | tournament | 10,926 | 0.8187 | -0.0222 [-0.0274, -0.0172] |

Against the linear model, all scored games:

- + synergy (FM): +0.0052 [+0.0026, +0.0079]
- oracle (true synergy): -0.0303 [-0.0357, -0.0254]

Chosen settings:

- linear: 2023H1 {'lam': 0.0}; 2023H2 {'lam': 0.0}; 2024H1 {'lam': 0.0}; 2024H2 {'lam': 0.0}; 2025H1 {'lam': 0.0}; 2025H2 {'lam': 0.0}; 2026H1 {'lam': 0.0}; 2026H2 {'lam': 0.0}
- + synergy (FM): 2023H1 {'lam': 300.0}; 2023H2 {'lam': 300.0}; 2024H1 {'lam': 3.0}; 2024H2 {'lam': 10.0}; 2025H1 {'lam': 100.0}; 2025H2 {'lam': 300.0}; 2026H1 {'lam': 300.0}; 2026H2 {'lam': 300.0}
