# Drone work and warriors who drone (log loss in bits, 2023+)

Averages per drone seat: 0.59 of game time not as a warrior, 1.07 berries, 107 px of snail. Drone work = berries and snail relative to those averages (1 = average). Each variant's betas are tuned per half-year; production Weng-Lin otherwise.

| Variant | Games | n | Weng-Lin | With terms | Δ [95% CI] |
|---|---|---|---|---|---|
| warriors' time | logged-in | 2,592 | 0.8654 | 0.8595 | -0.0059 [-0.0111, -0.0004] |
| warriors' time | tournament | 12,860 | 0.8517 | 0.8479 | -0.0038 [-0.0058, -0.0018] |
| drone work | logged-in | 2,592 | 0.8654 | 0.8661 | +0.0007 [-0.0006, +0.0022] |
| drone work | tournament | 12,860 | 0.8517 | 0.8523 | +0.0006 [+0.0000, +0.0011] |
| drone work + warriors' time | logged-in | 2,592 | 0.8654 | 0.8596 | -0.0058 [-0.0109, -0.0002] |
| drone work + warriors' time | tournament | 12,860 | 0.8517 | 0.8484 | -0.0034 [-0.0055, -0.0013] |
| drone work + drone time + warriors' time | logged-in | 2,592 | 0.8654 | 0.8591 | -0.0063 [-0.0120, -0.0002] |
| drone work + drone time + warriors' time | tournament | 12,860 | 0.8517 | 0.8484 | -0.0033 [-0.0057, -0.0011] |
| no productive drone (penalty) | logged-in | 2,592 | 0.8654 | 0.8657 | +0.0003 [-0.0000, +0.0007] |
| no productive drone (penalty) | tournament | 12,860 | 0.8517 | 0.8518 | +0.0001 [-0.0001, +0.0004] |

warriors' time, chosen per half-year: 2023H1 b_wtime=3; 2023H2 b_wtime=3; 2024H1 b_wtime=3; 2024H2 b_wtime=2; 2025H1 b_wtime=2; 2025H2 b_wtime=2; 2026H1 b_wtime=3; 2026H2 b_wtime=3

drone work, chosen per half-year: 2023H1 b_dwork=0.1; 2023H2 b_dwork=0; 2024H1 b_dwork=0; 2024H2 b_dwork=0; 2025H1 b_dwork=0; 2025H2 b_dwork=0; 2026H1 b_dwork=0; 2026H2 b_dwork=0

drone work + warriors' time, chosen per half-year: 2023H1 b_dwork=0.1, b_wtime=3; 2023H2 b_dwork=0, b_wtime=3; 2024H1 b_dwork=0, b_wtime=3; 2024H2 b_dwork=0, b_wtime=2; 2025H1 b_dwork=0, b_wtime=2; 2025H2 b_dwork=0, b_wtime=2; 2026H1 b_dwork=0, b_wtime=3; 2026H2 b_dwork=0, b_wtime=3

drone work + drone time + warriors' time, chosen per half-year: 2023H1 b_dwork=0.1, b_dtime=0, b_wtime=4; 2023H2 b_dwork=0.1, b_dtime=1, b_wtime=4; 2024H1 b_dwork=0.1, b_dtime=1, b_wtime=3; 2024H2 b_dwork=0, b_dtime=0, b_wtime=2; 2025H1 b_dwork=0, b_dtime=0, b_wtime=2; 2025H2 b_dwork=0, b_dtime=0, b_wtime=2; 2026H1 b_dwork=0.1, b_dtime=1, b_wtime=3; 2026H2 b_dwork=0.1, b_dtime=1, b_wtime=3

no productive drone (penalty), chosen per half-year: 2023H1 b_duty=0.5, threshold=1.5; 2023H2 b_duty=0.25, threshold=0.5; 2024H1 b_duty=0, threshold=0.5; 2024H2 b_duty=0, threshold=0.5; 2025H1 b_duty=0, threshold=0.5; 2025H2 b_duty=0, threshold=0.5; 2026H1 b_duty=0, threshold=0.5; 2026H2 b_duty=0, threshold=0.5

Designated drone's work: median 3.31, middle half 2.21–4.74. Warriors' time not as a warrior: median 0.54, middle half 0.50–0.58.
