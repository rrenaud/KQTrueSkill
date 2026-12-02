# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games. Log loss is in bits: a coin flip scores 1, lower is better.

Tournament lineup inference: 40763 of 45485 tournament games matched to a HiveMind tournament; 14663 with a complete lineup (queens: {'known queen': 1177, 'sheet crown': 1074, 'login': 28949, 'map vote': 5865, 'team vote': 413, 'queen history': 1438, 'elimination': 1179}; drones: {'exact roster': 32690, 'anonymous filler': 4908, 'subs by appearances': 2497}).

## All test periods pooled

Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over cabinet-day sessions.

| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |
|---|---|---|---|---|---|
| hm | SideRate (global) | 1.0021 (n=2592) | +0.0000 [+0.0000, +0.0000] | – | – |
| hm | Elo, one rating per player | 0.9108 (n=2592) | -0.0914 [-0.1161, -0.0665] | – | – |
| hm | Elo, queen/drone split | 0.9053 (n=2592) | -0.0968 [-0.1208, -0.0730] | – | – |
| hm | Weng-Lin, one rating per player | 0.9051 (n=2592) | -0.0970 [-0.1238, -0.0707] | – | – |
| hm | Weng-Lin, queen/drone split | 0.8958 (n=2592) | -0.1063 [-0.1325, -0.0807] | – | – |
| hm | Rolling logistic, queen/drone split | 0.9226 (n=2592) | -0.0795 [-0.1023, -0.0559] | – | – |
| hm | Weng-Lin, production (fixed) | 0.8929 (n=2592) | -0.1092 [-0.1348, -0.0836] | – | – |
| hm+tourn | SideRate (global) | 1.0016 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9996 (n=12860) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.8712 (n=2592) | -0.1304 [-0.1584, -0.1032] | 0.8576 (n=12860) | -0.1420 [-0.1592, -0.1260] |
| hm+tourn | Elo, queen/drone split | 0.8662 (n=2592) | -0.1355 [-0.1619, -0.1087] | 0.8553 (n=12860) | -0.1443 [-0.1605, -0.1288] |
| hm+tourn | Weng-Lin, one rating per player | 0.8649 (n=2592) | -0.1368 [-0.1646, -0.1100] | 0.8483 (n=12860) | -0.1513 [-0.1683, -0.1351] |
| hm+tourn | Weng-Lin, queen/drone split | 0.8581 (n=2592) | -0.1435 [-0.1726, -0.1141] | 0.8485 (n=12860) | -0.1511 [-0.1683, -0.1347] |
| hm+tourn | Rolling logistic, queen/drone split | 0.8709 (n=2592) | -0.1308 [-0.1576, -0.1041] | 0.8582 (n=12860) | -0.1415 [-0.1581, -0.1253] |
| hm+tourn | Weng-Lin, production (fixed) | 0.8587 (n=2592) | -0.1430 [-0.1722, -0.1138] | 0.8483 (n=12860) | -0.1513 [-0.1687, -0.1344] |
| hm+tourn, no legacy | SideRate (global) | 1.0016 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9996 (n=12860) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.8748 (n=2592) | -0.1268 [-0.1560, -0.0988] | 0.8644 (n=12860) | -0.1353 [-0.1520, -0.1198] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.8697 (n=2592) | -0.1319 [-0.1594, -0.1046] | 0.8616 (n=12860) | -0.1380 [-0.1541, -0.1228] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.8701 (n=2592) | -0.1316 [-0.1598, -0.1042] | 0.8580 (n=12860) | -0.1416 [-0.1583, -0.1251] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.8628 (n=2592) | -0.1388 [-0.1679, -0.1094] | 0.8512 (n=12860) | -0.1484 [-0.1658, -0.1324] |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.8744 (n=2592) | -0.1272 [-0.1540, -0.1013] | 0.8594 (n=12860) | -0.1402 [-0.1563, -0.1244] |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.8632 (n=2592) | -0.1385 [-0.1670, -0.1100] | 0.8506 (n=12860) | -0.1491 [-0.1662, -0.1330] |

## By period

### HM (10-login) games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm | Elo, one rating per player | 0.918 | 0.950 | 0.885 | 0.885 | 0.926 | 0.914 | 0.842 | 0.973 |
| hm | Elo, queen/drone split | 0.918 | 0.951 | 0.887 | 0.850 | 0.919 | 0.900 | 0.863 | 0.979 |
| hm | Rolling logistic, queen/drone split | 0.933 | 0.969 | 0.929 | 0.886 | 0.910 | 0.935 | 0.862 | 0.949 |
| hm | SideRate (global) | 1.009 | 1.003 | 1.000 | 0.998 | 1.003 | 1.001 | 0.998 | 0.997 |
| hm | Weng-Lin, one rating per player | 0.909 | 0.954 | 0.888 | 0.872 | 0.910 | 0.909 | 0.831 | 0.990 |
| hm | Weng-Lin, production (fixed) | 0.899 | 0.946 | 0.885 | 0.847 | 0.901 | 0.884 | 0.837 | 0.961 |
| hm | Weng-Lin, queen/drone split | 0.895 | 0.955 | 0.893 | 0.846 | 0.902 | 0.876 | 0.840 | 0.990 |
| hm+tourn | Elo, one rating per player | 0.886 | 0.921 | 0.871 | 0.853 | 0.842 | 0.855 | 0.808 | 0.933 |
| hm+tourn | Elo, queen/drone split | 0.882 | 0.921 | 0.878 | 0.830 | 0.841 | 0.857 | 0.802 | 0.906 |
| hm+tourn | Rolling logistic, queen/drone split | 0.897 | 0.931 | 0.892 | 0.832 | 0.825 | 0.861 | 0.814 | 0.887 |
| hm+tourn | SideRate (global) | 1.004 | 1.002 | 1.001 | 1.002 | 0.999 | 0.999 | 1.004 | 1.004 |
| hm+tourn | Weng-Lin, one rating per player | 0.883 | 0.928 | 0.863 | 0.837 | 0.847 | 0.848 | 0.797 | 0.886 |
| hm+tourn | Weng-Lin, production (fixed) | 0.869 | 0.926 | 0.867 | 0.820 | 0.837 | 0.840 | 0.799 | 0.903 |
| hm+tourn | Weng-Lin, queen/drone split | 0.864 | 0.931 | 0.872 | 0.817 | 0.837 | 0.834 | 0.794 | 0.913 |
| hm+tourn, no legacy | Elo, one rating per player | 0.879 | 0.937 | 0.879 | 0.848 | 0.845 | 0.862 | 0.818 | 0.941 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.884 | 0.932 | 0.886 | 0.826 | 0.842 | 0.855 | 0.808 | 0.920 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.897 | 0.950 | 0.895 | 0.830 | 0.823 | 0.866 | 0.816 | 0.891 |
| hm+tourn, no legacy | SideRate (global) | 1.004 | 1.002 | 1.001 | 1.002 | 0.999 | 0.999 | 1.004 | 1.004 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.883 | 0.945 | 0.863 | 0.836 | 0.851 | 0.861 | 0.805 | 0.891 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.872 | 0.933 | 0.875 | 0.816 | 0.844 | 0.836 | 0.809 | 0.925 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.866 | 0.938 | 0.884 | 0.818 | 0.844 | 0.836 | 0.808 | 0.897 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.854 | 0.901 | 0.839 | 0.867 | 0.851 | 0.871 | 0.831 | 0.849 |
| hm+tourn | Elo, queen/drone split | 0.851 | 0.910 | 0.846 | 0.868 | 0.842 | 0.861 | 0.826 | 0.845 |
| hm+tourn | Rolling logistic, queen/drone split | 0.856 | 0.916 | 0.840 | 0.880 | 0.846 | 0.856 | 0.831 | 0.846 |
| hm+tourn | SideRate (global) | 1.004 | 1.000 | 1.001 | 1.000 | 1.000 | 0.999 | 0.998 | 0.998 |
| hm+tourn | Weng-Lin, one rating per player | 0.836 | 0.898 | 0.833 | 0.864 | 0.841 | 0.851 | 0.827 | 0.835 |
| hm+tourn | Weng-Lin, production (fixed) | 0.827 | 0.903 | 0.832 | 0.868 | 0.837 | 0.854 | 0.816 | 0.841 |
| hm+tourn | Weng-Lin, queen/drone split | 0.839 | 0.908 | 0.834 | 0.865 | 0.837 | 0.855 | 0.812 | 0.840 |
| hm+tourn, no legacy | Elo, one rating per player | 0.874 | 0.907 | 0.848 | 0.873 | 0.862 | 0.872 | 0.834 | 0.852 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.876 | 0.906 | 0.853 | 0.874 | 0.851 | 0.867 | 0.826 | 0.850 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.903 | 0.913 | 0.837 | 0.878 | 0.851 | 0.858 | 0.820 | 0.843 |
| hm+tourn, no legacy | SideRate (global) | 1.004 | 1.000 | 1.001 | 1.000 | 1.000 | 0.999 | 0.998 | 0.998 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.871 | 0.915 | 0.841 | 0.867 | 0.847 | 0.863 | 0.828 | 0.851 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.862 | 0.902 | 0.835 | 0.867 | 0.841 | 0.856 | 0.812 | 0.838 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.861 | 0.904 | 0.841 | 0.868 | 0.841 | 0.851 | 0.808 | 0.842 |
| hm+tourn | *games* | 713 | 1010 | 1730 | 2485 | 2186 | 1990 | 1102 | 1644 |
| hm+tourn, no legacy | *games* | 713 | 1010 | 1730 | 2485 | 2186 | 1990 | 1102 | 1644 |

