# Inferred queens for the 2016–2020 teams

827 teams; 2 set by hand in data/legacy_queens.csv.

Slot weights (queen rate per listing slot, relative to first-listed, slots 5+ pooled): 1.00, 0.20, 0.28, 0.17, 0.19.

## Check without HiveMind evidence (5-fold)

247 teams have exactly one member who later queens mostly on HiveMind (5+ games); that member is taken as the queen. Old-sheet evidence only:

| Rule | Right |
|---|---|
| First-listed | 55% |
| Slot weights alone | 55% |
| Slot weights + the player's other old teams (EM) | 69% (log loss 1.43) |

## Confidence of the final assignment

| P(queen) | Teams |
|---|---|
| 0.9–1.0 | 289 |
| 0.8–0.9 | 174 |
| 0.6–0.8 | 207 |
| 0.4–0.6 | 122 |
| 0.0–0.4 | 35 |

First-listed member chosen for 79% of teams.

