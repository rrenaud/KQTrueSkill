# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games. Log loss is in bits: a coin flip scores 1, lower is better.

Tournament lineup inference: 45636 of 45818 tournament games matched to a HiveMind tournament; 16932 with a complete lineup (queens: {'known queen': 1318, 'sheet crown': 1497, 'login': 33547, 'map vote': 6616, 'team vote': 441, 'queen history': 1269, 'elimination': 1224}; drones: {'exact roster': 35132, 'anonymous filler': 5400, 'subs by appearances': 5380}).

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
| hm+tourn | SideRate (global) | 1.0014 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9998 (n=14412) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.8661 (n=2592) | -0.1353 [-0.1640, -0.1078] | 0.8608 (n=14412) | -0.1390 [-0.1549, -0.1243] |
| hm+tourn | Elo, queen/drone split | 0.8616 (n=2592) | -0.1398 [-0.1670, -0.1126] | 0.8583 (n=14412) | -0.1415 [-0.1567, -0.1270] |
| hm+tourn | Weng-Lin, one rating per player | 0.8604 (n=2592) | -0.1410 [-0.1685, -0.1146] | 0.8534 (n=14412) | -0.1464 [-0.1628, -0.1310] |
| hm+tourn | Weng-Lin, queen/drone split | 0.8544 (n=2592) | -0.1471 [-0.1761, -0.1170] | 0.8521 (n=14412) | -0.1477 [-0.1639, -0.1320] |
| hm+tourn | Rolling logistic, queen/drone split | 0.8673 (n=2592) | -0.1341 [-0.1605, -0.1077] | 0.8605 (n=14412) | -0.1393 [-0.1553, -0.1251] |
| hm+tourn | Weng-Lin, production (fixed) | 0.8541 (n=2592) | -0.1474 [-0.1770, -0.1177] | 0.8513 (n=14412) | -0.1485 [-0.1646, -0.1333] |
| hm+tourn, no legacy | SideRate (global) | 1.0014 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9998 (n=14412) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.8707 (n=2592) | -0.1307 [-0.1601, -0.1029] | 0.8667 (n=14412) | -0.1331 [-0.1485, -0.1191] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.8651 (n=2592) | -0.1363 [-0.1648, -0.1080] | 0.8635 (n=14412) | -0.1363 [-0.1509, -0.1222] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.8658 (n=2592) | -0.1356 [-0.1643, -0.1084] | 0.8603 (n=14412) | -0.1395 [-0.1549, -0.1247] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.8571 (n=2592) | -0.1443 [-0.1733, -0.1149] | 0.8550 (n=14412) | -0.1448 [-0.1605, -0.1297] |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.8677 (n=2592) | -0.1337 [-0.1610, -0.1075] | 0.8623 (n=14412) | -0.1375 [-0.1530, -0.1233] |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.8580 (n=2592) | -0.1434 [-0.1720, -0.1144] | 0.8531 (n=14412) | -0.1467 [-0.1620, -0.1317] |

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
| hm+tourn | Elo, one rating per player | 0.884 | 0.912 | 0.874 | 0.837 | 0.859 | 0.845 | 0.791 | 0.914 |
| hm+tourn | Elo, queen/drone split | 0.881 | 0.916 | 0.880 | 0.816 | 0.851 | 0.847 | 0.782 | 0.902 |
| hm+tourn | Rolling logistic, queen/drone split | 0.900 | 0.916 | 0.902 | 0.812 | 0.832 | 0.862 | 0.797 | 0.885 |
| hm+tourn | SideRate (global) | 1.003 | 1.001 | 1.000 | 1.002 | 0.999 | 1.000 | 1.003 | 1.004 |
| hm+tourn | Weng-Lin, one rating per player | 0.892 | 0.920 | 0.869 | 0.818 | 0.844 | 0.847 | 0.771 | 0.877 |
| hm+tourn | Weng-Lin, production (fixed) | 0.867 | 0.924 | 0.878 | 0.799 | 0.839 | 0.837 | 0.774 | 0.901 |
| hm+tourn | Weng-Lin, queen/drone split | 0.861 | 0.932 | 0.888 | 0.799 | 0.839 | 0.832 | 0.769 | 0.892 |
| hm+tourn, no legacy | Elo, one rating per player | 0.879 | 0.935 | 0.879 | 0.830 | 0.863 | 0.851 | 0.800 | 0.922 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.884 | 0.931 | 0.887 | 0.809 | 0.851 | 0.846 | 0.787 | 0.911 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.894 | 0.933 | 0.909 | 0.800 | 0.831 | 0.865 | 0.796 | 0.887 |
| hm+tourn, no legacy | SideRate (global) | 1.003 | 1.001 | 1.000 | 1.002 | 0.999 | 1.000 | 1.003 | 1.004 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.881 | 0.946 | 0.869 | 0.815 | 0.858 | 0.856 | 0.782 | 0.882 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.870 | 0.932 | 0.886 | 0.795 | 0.844 | 0.833 | 0.780 | 0.918 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.865 | 0.939 | 0.892 | 0.796 | 0.844 | 0.832 | 0.777 | 0.887 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.850 | 0.904 | 0.836 | 0.874 | 0.859 | 0.870 | 0.816 | 0.864 |
| hm+tourn | Elo, queen/drone split | 0.849 | 0.912 | 0.841 | 0.872 | 0.849 | 0.861 | 0.812 | 0.864 |
| hm+tourn | Rolling logistic, queen/drone split | 0.856 | 0.922 | 0.837 | 0.877 | 0.852 | 0.860 | 0.822 | 0.858 |
| hm+tourn | SideRate (global) | 1.005 | 1.000 | 1.000 | 1.000 | 1.000 | 0.999 | 0.998 | 0.999 |
| hm+tourn | Weng-Lin, one rating per player | 0.844 | 0.902 | 0.830 | 0.867 | 0.846 | 0.853 | 0.816 | 0.863 |
| hm+tourn | Weng-Lin, production (fixed) | 0.828 | 0.898 | 0.831 | 0.871 | 0.846 | 0.856 | 0.806 | 0.853 |
| hm+tourn | Weng-Lin, queen/drone split | 0.837 | 0.900 | 0.833 | 0.869 | 0.845 | 0.855 | 0.806 | 0.858 |
| hm+tourn, no legacy | Elo, one rating per player | 0.872 | 0.911 | 0.845 | 0.877 | 0.869 | 0.872 | 0.819 | 0.865 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.876 | 0.908 | 0.849 | 0.878 | 0.858 | 0.866 | 0.813 | 0.863 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.899 | 0.923 | 0.833 | 0.877 | 0.857 | 0.863 | 0.812 | 0.856 |
| hm+tourn, no legacy | SideRate (global) | 1.005 | 1.000 | 1.000 | 1.000 | 1.000 | 0.999 | 0.998 | 0.999 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.868 | 0.913 | 0.837 | 0.871 | 0.855 | 0.862 | 0.817 | 0.864 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.862 | 0.900 | 0.832 | 0.870 | 0.850 | 0.857 | 0.804 | 0.848 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.861 | 0.902 | 0.837 | 0.872 | 0.850 | 0.854 | 0.802 | 0.861 |
| hm+tourn | *games* | 734 | 1303 | 1780 | 2726 | 2287 | 2279 | 1412 | 1891 |
| hm+tourn, no legacy | *games* | 734 | 1303 | 1780 | 2726 | 2287 | 2279 | 1412 | 1891 |

