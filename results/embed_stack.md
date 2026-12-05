# Player embeddings on top of Weng-Lin (log loss in bits, 2023+)

Each half-year predicted by models fit on all earlier non-legacy games. Δ vs Weng-Lin, 95% bootstrap over cabinet-days.

| Model | Games | n | LL | Δ vs Weng-Lin [95% CI] |
|---|---|---|---|---|
| linear | all | 13,518 | 0.8519 | +0.0007 [-0.0023, +0.0037] |
| linear | logged-in | 2,592 | 0.8668 | +0.0011 [-0.0054, +0.0084] |
| linear | tournament | 10,926 | 0.8484 | +0.0006 [-0.0029, +0.0042] |
| + player bias | all | 13,518 | 0.8552 | +0.0040 [-0.0001, +0.0082] |
| + player bias | logged-in | 2,592 | 0.8726 | +0.0070 [-0.0031, +0.0183] |
| + player bias | tournament | 10,926 | 0.8511 | +0.0033 [-0.0009, +0.0080] |
| + synergy (FM) | all | 13,518 | 0.8553 | +0.0041 [-0.0001, +0.0083] |
| + synergy (FM) | logged-in | 2,592 | 0.8725 | +0.0069 [-0.0032, +0.0181] |
| + synergy (FM) | tournament | 10,926 | 0.8512 | +0.0034 [-0.0008, +0.0081] |
| + matchups | all | 13,518 | 0.8555 | +0.0042 [+0.0001, +0.0085] |
| + matchups | logged-in | 2,592 | 0.8725 | +0.0068 [-0.0034, +0.0178] |
| + matchups | tournament | 10,926 | 0.8514 | +0.0036 [-0.0006, +0.0083] |
| set network | all | 13,518 | 0.8944 | +0.0432 [+0.0294, +0.0591] |
| set network | logged-in | 2,592 | 0.9420 | +0.0764 [+0.0448, +0.1106] |
| set network | tournament | 10,926 | 0.8830 | +0.0353 [+0.0221, +0.0509] |

Against the linear model, all scored games:

- + player bias: +0.0033 [+0.0012, +0.0057]
- + synergy (FM): +0.0034 [+0.0012, +0.0058]
- + matchups: +0.0036 [+0.0014, +0.0060]
- set network: +0.0425 [+0.0290, +0.0577]

Chosen settings:

- linear: 2023H1 {'lam': 0.0}; 2023H2 {'lam': 0.0}; 2024H1 {'lam': 0.0}; 2024H2 {'lam': 0.0}; 2025H1 {'lam': 0.0}; 2025H2 {'lam': 0.0}; 2026H1 {'lam': 0.0}; 2026H2 {'lam': 0.0}
- + player bias: 2023H1 {'lam': 10.0}; 2023H2 {'lam': 10.0}; 2024H1 {'lam': 300.0}; 2024H2 {'lam': 100.0}; 2025H1 {'lam': 100.0}; 2025H2 {'lam': 300.0}; 2026H1 {'lam': 300.0}; 2026H2 {'lam': 30.0}
- + synergy (FM): 2023H1 {'lam': 10.0}; 2023H2 {'lam': 10.0}; 2024H1 {'lam': 100.0}; 2024H2 {'lam': 100.0}; 2025H1 {'lam': 100.0}; 2025H2 {'lam': 300.0}; 2026H1 {'lam': 300.0}; 2026H2 {'lam': 30.0}
- + matchups: 2023H1 {'lam': 10.0}; 2023H2 {'lam': 10.0}; 2024H1 {'lam': 100.0}; 2024H2 {'lam': 100.0}; 2025H1 {'lam': 100.0}; 2025H2 {'lam': 300.0}; 2026H1 {'lam': 300.0}; 2026H2 {'lam': 30.0}
- set network: 2023H1 {'lam': 10.0}; 2023H2 {'lam': 300.0}; 2024H1 {'lam': 3.0}; 2024H2 {'lam': 100.0}; 2025H1 {'lam': 100.0}; 2025H2 {'lam': 100.0}; 2026H1 {'lam': 300.0}; 2026H2 {'lam': 100.0}
