# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games. Log loss is in bits: a coin flip scores 1, lower is better.

Tournament lineup inference: 46021 of 46201 tournament games matched to a HiveMind tournament; 17140 with a complete lineup (queens: {'known queen': 1311, 'sheet crown': 1497, 'login': 33834, 'map vote': 6049, 'team vote': 406, 'match seat': 650, 'queen history': 1366, 'elimination': 1262}; drones: {'exact roster': 35376, 'anonymous filler': 5480, 'subs by appearances': 5519}).

## All test periods pooled

Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over cabinet-day sessions.

| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |
|---|---|---|---|---|---|
| hm | SideRate (global) | 1.0021 (n=2597) | +0.0000 [+0.0000, +0.0000] | – | – |
| hm | Elo, one rating per player | 0.9111 (n=2597) | -0.0911 [-0.1150, -0.0677] | – | – |
| hm | Elo, queen/drone split | 0.9056 (n=2597) | -0.0965 [-0.1211, -0.0731] | – | – |
| hm | Weng-Lin, one rating per player | 0.9055 (n=2597) | -0.0966 [-0.1229, -0.0723] | – | – |
| hm | Weng-Lin, queen/drone split | 0.8962 (n=2597) | -0.1060 [-0.1327, -0.0808] | – | – |
| hm | Weng-Lin, production (fixed) | 0.8932 (n=2597) | -0.1090 [-0.1355, -0.0836] | – | – |
| hm+tourn | SideRate (global) | 1.0003 (n=2597) | +0.0000 [+0.0000, +0.0000] | 0.9995 (n=14620) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.8650 (n=2597) | -0.1353 [-0.1634, -0.1082] | 0.8568 (n=14620) | -0.1428 [-0.1583, -0.1289] |
| hm+tourn | Elo, queen/drone split | 0.8563 (n=2597) | -0.1440 [-0.1693, -0.1198] | 0.8519 (n=14620) | -0.1476 [-0.1612, -0.1348] |
| hm+tourn | Weng-Lin, one rating per player | 0.8597 (n=2597) | -0.1406 [-0.1646, -0.1170] | 0.8483 (n=14620) | -0.1513 [-0.1650, -0.1386] |
| hm+tourn | Weng-Lin, queen/drone split | 0.8528 (n=2597) | -0.1475 [-0.1725, -0.1231] | 0.8468 (n=14620) | -0.1528 [-0.1660, -0.1405] |
| hm+tourn | Weng-Lin, production (fixed) | 0.8452 (n=2597) | -0.1551 [-0.1844, -0.1273] | 0.8403 (n=14620) | -0.1592 [-0.1741, -0.1453] |
| hm+tourn, no legacy | SideRate (global) | 1.0003 (n=2597) | +0.0000 [+0.0000, +0.0000] | 0.9995 (n=14620) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.8639 (n=2597) | -0.1364 [-0.1641, -0.1099] | 0.8599 (n=14620) | -0.1397 [-0.1546, -0.1260] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.8576 (n=2597) | -0.1427 [-0.1688, -0.1184] | 0.8551 (n=14620) | -0.1445 [-0.1580, -0.1318] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.8598 (n=2597) | -0.1405 [-0.1644, -0.1175] | 0.8520 (n=14620) | -0.1476 [-0.1608, -0.1352] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.8539 (n=2597) | -0.1463 [-0.1727, -0.1212] | 0.8479 (n=14620) | -0.1516 [-0.1647, -0.1390] |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.8473 (n=2597) | -0.1530 [-0.1822, -0.1255] | 0.8418 (n=14620) | -0.1577 [-0.1722, -0.1440] |
| hm+tourn, no partial | SideRate (global) | 1.0015 (n=2597) | +0.0000 [+0.0000, +0.0000] | 0.9998 (n=14620) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no partial | Elo, one rating per player | 0.8652 (n=2597) | -0.1363 [-0.1647, -0.1088] | 0.8617 (n=14620) | -0.1381 [-0.1541, -0.1232] |
| hm+tourn, no partial | Elo, queen/drone split | 0.8619 (n=2597) | -0.1396 [-0.1670, -0.1127] | 0.8584 (n=14620) | -0.1413 [-0.1567, -0.1270] |
| hm+tourn, no partial | Weng-Lin, one rating per player | 0.8600 (n=2597) | -0.1415 [-0.1697, -0.1138] | 0.8545 (n=14620) | -0.1453 [-0.1617, -0.1304] |
| hm+tourn, no partial | Weng-Lin, queen/drone split | 0.8530 (n=2597) | -0.1485 [-0.1788, -0.1188] | 0.8521 (n=14620) | -0.1477 [-0.1636, -0.1322] |
| hm+tourn, no partial | Weng-Lin, production (fixed) | 0.8545 (n=2597) | -0.1470 [-0.1776, -0.1178] | 0.8526 (n=14620) | -0.1472 [-0.1630, -0.1322] |

## By period

### HM (10-login) games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm | Elo, one rating per player | 0.918 | 0.950 | 0.885 | 0.885 | 0.926 | 0.914 | 0.842 | 0.977 |
| hm | Elo, queen/drone split | 0.918 | 0.951 | 0.887 | 0.850 | 0.919 | 0.900 | 0.863 | 0.983 |
| hm | SideRate (global) | 1.009 | 1.003 | 1.000 | 0.998 | 1.003 | 1.001 | 0.998 | 0.998 |
| hm | Weng-Lin, one rating per player | 0.909 | 0.954 | 0.888 | 0.872 | 0.910 | 0.909 | 0.831 | 0.996 |
| hm | Weng-Lin, production (fixed) | 0.899 | 0.946 | 0.885 | 0.847 | 0.901 | 0.884 | 0.837 | 0.963 |
| hm | Weng-Lin, queen/drone split | 0.895 | 0.955 | 0.893 | 0.846 | 0.902 | 0.876 | 0.840 | 0.993 |
| hm+tourn | Elo, one rating per player | 0.887 | 0.912 | 0.868 | 0.834 | 0.844 | 0.852 | 0.824 | 0.870 |
| hm+tourn | Elo, queen/drone split | 0.880 | 0.904 | 0.860 | 0.824 | 0.838 | 0.845 | 0.795 | 0.882 |
| hm+tourn | SideRate (global) | 1.000 | 1.000 | 1.000 | 1.001 | 0.999 | 1.000 | 1.002 | 1.002 |
| hm+tourn | Weng-Lin, one rating per player | 0.881 | 0.916 | 0.862 | 0.831 | 0.845 | 0.851 | 0.778 | 0.879 |
| hm+tourn | Weng-Lin, production (fixed) | 0.858 | 0.913 | 0.858 | 0.810 | 0.830 | 0.813 | 0.772 | 0.885 |
| hm+tourn | Weng-Lin, queen/drone split | 0.867 | 0.904 | 0.862 | 0.823 | 0.843 | 0.837 | 0.784 | 0.876 |
| hm+tourn, no legacy | Elo, one rating per player | 0.877 | 0.911 | 0.868 | 0.832 | 0.847 | 0.859 | 0.828 | 0.871 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.880 | 0.908 | 0.856 | 0.821 | 0.843 | 0.850 | 0.800 | 0.885 |
| hm+tourn, no legacy | SideRate (global) | 1.000 | 1.000 | 1.000 | 1.001 | 0.999 | 1.000 | 1.002 | 1.002 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.881 | 0.905 | 0.862 | 0.829 | 0.853 | 0.856 | 0.779 | 0.885 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.861 | 0.910 | 0.860 | 0.806 | 0.837 | 0.812 | 0.781 | 0.899 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.870 | 0.905 | 0.861 | 0.823 | 0.847 | 0.830 | 0.791 | 0.882 |
| hm+tourn, no partial | Elo, one rating per player | 0.881 | 0.912 | 0.870 | 0.836 | 0.859 | 0.843 | 0.791 | 0.919 |
| hm+tourn, no partial | Elo, queen/drone split | 0.878 | 0.919 | 0.876 | 0.821 | 0.850 | 0.848 | 0.782 | 0.901 |
| hm+tourn, no partial | SideRate (global) | 1.003 | 1.002 | 1.001 | 1.002 | 0.999 | 1.000 | 1.003 | 1.003 |
| hm+tourn, no partial | Weng-Lin, one rating per player | 0.889 | 0.923 | 0.866 | 0.817 | 0.846 | 0.846 | 0.770 | 0.881 |
| hm+tourn, no partial | Weng-Lin, production (fixed) | 0.866 | 0.926 | 0.875 | 0.799 | 0.841 | 0.835 | 0.776 | 0.908 |
| hm+tourn, no partial | Weng-Lin, queen/drone split | 0.862 | 0.928 | 0.883 | 0.799 | 0.841 | 0.825 | 0.770 | 0.896 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 132 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 132 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 132 |
| hm+tourn, no partial | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 132 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.869 | 0.889 | 0.825 | 0.871 | 0.848 | 0.872 | 0.807 | 0.867 |
| hm+tourn | Elo, queen/drone split | 0.871 | 0.902 | 0.822 | 0.867 | 0.838 | 0.861 | 0.802 | 0.858 |
| hm+tourn | SideRate (global) | 1.001 | 1.000 | 1.000 | 0.999 | 1.000 | 0.999 | 0.999 | 0.999 |
| hm+tourn | Weng-Lin, one rating per player | 0.857 | 0.900 | 0.825 | 0.863 | 0.835 | 0.857 | 0.804 | 0.848 |
| hm+tourn | Weng-Lin, production (fixed) | 0.839 | 0.893 | 0.813 | 0.860 | 0.823 | 0.846 | 0.794 | 0.849 |
| hm+tourn | Weng-Lin, queen/drone split | 0.865 | 0.893 | 0.826 | 0.866 | 0.829 | 0.853 | 0.799 | 0.848 |
| hm+tourn, no legacy | Elo, one rating per player | 0.877 | 0.894 | 0.829 | 0.872 | 0.854 | 0.875 | 0.810 | 0.868 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.880 | 0.897 | 0.826 | 0.871 | 0.847 | 0.863 | 0.804 | 0.858 |
| hm+tourn, no legacy | SideRate (global) | 1.001 | 1.000 | 1.000 | 0.999 | 1.000 | 0.999 | 0.999 | 0.999 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.881 | 0.895 | 0.830 | 0.865 | 0.843 | 0.859 | 0.803 | 0.851 |
| hm+tourn, no legacy | Weng-Lin, production (fixed) | 0.861 | 0.891 | 0.815 | 0.861 | 0.827 | 0.846 | 0.791 | 0.848 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.874 | 0.889 | 0.823 | 0.868 | 0.837 | 0.852 | 0.799 | 0.848 |
| hm+tourn, no partial | Elo, one rating per player | 0.846 | 0.907 | 0.836 | 0.873 | 0.861 | 0.871 | 0.814 | 0.870 |
| hm+tourn, no partial | Elo, queen/drone split | 0.849 | 0.912 | 0.839 | 0.875 | 0.849 | 0.862 | 0.809 | 0.864 |
| hm+tourn, no partial | SideRate (global) | 1.004 | 1.000 | 1.000 | 1.000 | 1.000 | 0.999 | 0.999 | 0.998 |
| hm+tourn, no partial | Weng-Lin, one rating per player | 0.840 | 0.902 | 0.834 | 0.866 | 0.849 | 0.855 | 0.814 | 0.867 |
| hm+tourn, no partial | Weng-Lin, production (fixed) | 0.831 | 0.902 | 0.829 | 0.869 | 0.846 | 0.858 | 0.805 | 0.862 |
| hm+tourn, no partial | Weng-Lin, queen/drone split | 0.835 | 0.906 | 0.826 | 0.868 | 0.846 | 0.854 | 0.803 | 0.865 |
| hm+tourn | *games* | 817 | 1338 | 1830 | 2713 | 2247 | 2288 | 1406 | 1981 |
| hm+tourn, no legacy | *games* | 817 | 1338 | 1830 | 2713 | 2247 | 2288 | 1406 | 1981 |
| hm+tourn, no partial | *games* | 817 | 1338 | 1830 | 2713 | 2247 | 2288 | 1406 | 1981 |

