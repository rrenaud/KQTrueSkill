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
| hm | Weng-Lin, production (fixed) | 0.8929 (n=2592) | -0.1092 [-0.1348, -0.0836] | – | – |
| hm+tourn | SideRate (global) | 1.0003 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9996 (n=14412) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.8647 (n=2592) | -0.1356 [-0.1631, -0.1097] | 0.8559 (n=14412) | -0.1436 [-0.1588, -0.1294] |
| hm+tourn | Elo, queen/drone split | 0.8561 (n=2592) | -0.1442 [-0.1687, -0.1195] | 0.8513 (n=14412) | -0.1483 [-0.1621, -0.1356] |
| hm+tourn | Weng-Lin, one rating per player | 0.8597 (n=2592) | -0.1406 [-0.1649, -0.1172] | 0.8474 (n=14412) | -0.1521 [-0.1662, -0.1397] |
| hm+tourn | Weng-Lin, queen/drone split | 0.8519 (n=2592) | -0.1483 [-0.1727, -0.1236] | 0.8463 (n=14412) | -0.1533 [-0.1666, -0.1415] |
| hm+tourn | Weng-Lin, production (fixed) | 0.8450 (n=2592) | -0.1553 [-0.1843, -0.1268] | 0.8394 (n=14412) | -0.1602 [-0.1752, -0.1464] |
| hm+tourn, no legacy | SideRate (global) | 1.0003 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9996 (n=14412) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.8636 (n=2592) | -0.1367 [-0.1641, -0.1110] | 0.8593 (n=14412) | -0.1403 [-0.1548, -0.1268] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.8572 (n=2592) | -0.1431 [-0.1688, -0.1178] | 0.8544 (n=14412) | -0.1452 [-0.1583, -0.1325] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.8596 (n=2592) | -0.1407 [-0.1647, -0.1176] | 0.8514 (n=14412) | -0.1482 [-0.1612, -0.1361] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.8531 (n=2592) | -0.1472 [-0.1731, -0.1212] | 0.8476 (n=14412) | -0.1519 [-0.1652, -0.1395] |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.8469 (n=2592) | -0.1534 [-0.1819, -0.1253] | 0.8410 (n=14412) | -0.1586 [-0.1733, -0.1447] |
| hm+tourn, no partial | SideRate (global) | 1.0014 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9998 (n=14412) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no partial | Elo, one rating per player | 0.8661 (n=2592) | -0.1353 [-0.1640, -0.1078] | 0.8608 (n=14412) | -0.1390 [-0.1549, -0.1244] |
| hm+tourn, no partial | Elo, queen/drone split | 0.8616 (n=2592) | -0.1398 [-0.1670, -0.1127] | 0.8583 (n=14412) | -0.1415 [-0.1566, -0.1270] |
| hm+tourn, no partial | Weng-Lin, one rating per player | 0.8618 (n=2592) | -0.1396 [-0.1674, -0.1129] | 0.8532 (n=14412) | -0.1466 [-0.1627, -0.1311] |
| hm+tourn, no partial | Weng-Lin, queen/drone split | 0.8536 (n=2592) | -0.1478 [-0.1773, -0.1178] | 0.8525 (n=14412) | -0.1473 [-0.1634, -0.1317] |
| hm+tourn, no partial | Weng-Lin, production (fixed) | 0.8542 (n=2592) | -0.1472 [-0.1767, -0.1175] | 0.8514 (n=14412) | -0.1484 [-0.1644, -0.1332] |

## By period

### HM (10-login) games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm | Elo, one rating per player | 0.918 | 0.950 | 0.885 | 0.885 | 0.926 | 0.914 | 0.842 | 0.973 |
| hm | Elo, queen/drone split | 0.918 | 0.951 | 0.887 | 0.850 | 0.919 | 0.900 | 0.863 | 0.979 |
| hm | SideRate (global) | 1.009 | 1.003 | 1.000 | 0.998 | 1.003 | 1.001 | 0.998 | 0.997 |
| hm | Weng-Lin, one rating per player | 0.909 | 0.954 | 0.888 | 0.872 | 0.910 | 0.909 | 0.831 | 0.990 |
| hm | Weng-Lin, production (fixed) | 0.899 | 0.946 | 0.885 | 0.847 | 0.901 | 0.884 | 0.837 | 0.961 |
| hm | Weng-Lin, queen/drone split | 0.895 | 0.955 | 0.893 | 0.846 | 0.902 | 0.876 | 0.840 | 0.990 |
| hm+tourn | Elo, one rating per player | 0.887 | 0.912 | 0.868 | 0.835 | 0.844 | 0.853 | 0.822 | 0.866 |
| hm+tourn | Elo, queen/drone split | 0.879 | 0.904 | 0.861 | 0.824 | 0.839 | 0.843 | 0.794 | 0.878 |
| hm+tourn | SideRate (global) | 1.000 | 1.000 | 1.000 | 1.001 | 0.999 | 1.000 | 1.002 | 1.002 |
| hm+tourn | Weng-Lin, one rating per player | 0.880 | 0.915 | 0.862 | 0.833 | 0.845 | 0.851 | 0.778 | 0.876 |
| hm+tourn | Weng-Lin, production (fixed) | 0.858 | 0.912 | 0.860 | 0.812 | 0.830 | 0.812 | 0.773 | 0.875 |
| hm+tourn | Weng-Lin, queen/drone split | 0.866 | 0.902 | 0.862 | 0.824 | 0.843 | 0.836 | 0.784 | 0.869 |
| hm+tourn, no legacy | Elo, one rating per player | 0.876 | 0.910 | 0.868 | 0.834 | 0.847 | 0.860 | 0.827 | 0.867 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.880 | 0.908 | 0.856 | 0.821 | 0.843 | 0.849 | 0.800 | 0.881 |
| hm+tourn, no legacy | SideRate (global) | 1.000 | 1.000 | 1.000 | 1.001 | 0.999 | 1.000 | 1.002 | 1.002 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.880 | 0.904 | 0.863 | 0.831 | 0.852 | 0.857 | 0.779 | 0.881 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.861 | 0.910 | 0.862 | 0.807 | 0.836 | 0.812 | 0.781 | 0.888 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.869 | 0.905 | 0.860 | 0.822 | 0.847 | 0.830 | 0.791 | 0.875 |
| hm+tourn, no partial | Elo, one rating per player | 0.884 | 0.912 | 0.874 | 0.837 | 0.859 | 0.845 | 0.791 | 0.914 |
| hm+tourn, no partial | Elo, queen/drone split | 0.881 | 0.915 | 0.880 | 0.816 | 0.851 | 0.847 | 0.782 | 0.903 |
| hm+tourn, no partial | SideRate (global) | 1.003 | 1.001 | 1.000 | 1.002 | 0.999 | 1.000 | 1.003 | 1.004 |
| hm+tourn, no partial | Weng-Lin, one rating per player | 0.900 | 0.920 | 0.869 | 0.818 | 0.844 | 0.847 | 0.771 | 0.877 |
| hm+tourn, no partial | Weng-Lin, production (fixed) | 0.867 | 0.924 | 0.878 | 0.799 | 0.840 | 0.837 | 0.774 | 0.900 |
| hm+tourn, no partial | Weng-Lin, queen/drone split | 0.861 | 0.928 | 0.888 | 0.799 | 0.840 | 0.832 | 0.769 | 0.892 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no partial | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.870 | 0.887 | 0.827 | 0.872 | 0.845 | 0.871 | 0.808 | 0.863 |
| hm+tourn | Elo, queen/drone split | 0.872 | 0.899 | 0.825 | 0.869 | 0.837 | 0.860 | 0.803 | 0.853 |
| hm+tourn | SideRate (global) | 1.001 | 1.000 | 1.000 | 0.999 | 1.000 | 0.999 | 0.999 | 0.999 |
| hm+tourn | Weng-Lin, one rating per player | 0.856 | 0.899 | 0.826 | 0.864 | 0.832 | 0.856 | 0.806 | 0.845 |
| hm+tourn | Weng-Lin, production (fixed) | 0.839 | 0.890 | 0.817 | 0.861 | 0.821 | 0.845 | 0.795 | 0.843 |
| hm+tourn | Weng-Lin, queen/drone split | 0.867 | 0.891 | 0.830 | 0.867 | 0.828 | 0.852 | 0.801 | 0.843 |
| hm+tourn, no legacy | Elo, one rating per player | 0.880 | 0.893 | 0.831 | 0.873 | 0.851 | 0.874 | 0.811 | 0.864 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.883 | 0.895 | 0.829 | 0.872 | 0.846 | 0.862 | 0.805 | 0.853 |
| hm+tourn, no legacy | SideRate (global) | 1.001 | 1.000 | 1.000 | 0.999 | 1.000 | 0.999 | 0.999 | 0.999 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.883 | 0.893 | 0.832 | 0.866 | 0.840 | 0.857 | 0.805 | 0.847 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.864 | 0.889 | 0.819 | 0.862 | 0.825 | 0.844 | 0.793 | 0.842 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.878 | 0.887 | 0.825 | 0.870 | 0.835 | 0.850 | 0.801 | 0.844 |
| hm+tourn, no partial | Elo, one rating per player | 0.850 | 0.904 | 0.837 | 0.874 | 0.859 | 0.870 | 0.816 | 0.864 |
| hm+tourn, no partial | Elo, queen/drone split | 0.849 | 0.912 | 0.841 | 0.872 | 0.849 | 0.861 | 0.812 | 0.864 |
| hm+tourn, no partial | SideRate (global) | 1.005 | 1.000 | 1.000 | 1.000 | 1.000 | 0.999 | 0.998 | 0.999 |
| hm+tourn, no partial | Weng-Lin, one rating per player | 0.841 | 0.902 | 0.830 | 0.867 | 0.846 | 0.853 | 0.816 | 0.863 |
| hm+tourn, no partial | Weng-Lin, production (fixed) | 0.830 | 0.898 | 0.832 | 0.871 | 0.846 | 0.856 | 0.806 | 0.853 |
| hm+tourn, no partial | Weng-Lin, queen/drone split | 0.837 | 0.904 | 0.834 | 0.869 | 0.845 | 0.855 | 0.806 | 0.858 |
| hm+tourn | *games* | 734 | 1303 | 1780 | 2726 | 2287 | 2279 | 1412 | 1891 |
| hm+tourn, no legacy | *games* | 734 | 1303 | 1780 | 2726 | 2287 | 2279 | 1412 | 1891 |
| hm+tourn, no partial | *games* | 734 | 1303 | 1780 | 2726 | 2287 | 2279 | 1412 | 1891 |

