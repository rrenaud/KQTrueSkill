# Warmup check

Games kept out of the ratings as warmups, forfeits or exhibitions (`scripts/warmup_check.py`, list in `data/excluded_games.csv`).

- `no_gates` (warrior gates held < 25% of the game): 94
- `over_score` (first game of a match with more games than its score): 137
- `warmup_match` (game of a HiveMind warmup match): 49
- `no_wing_tags` (nobody tagged a warrior gate, from the event log): 407
- Excluded: 618 (not rated 418, partial 195, tournament 5)
- KQuity quality scores not found (`$KQ_DATA_ROOT/KQuity/quality_cache/game_scores.parquet`)

| Game | Date | Source | Blue | Gold | Length | Gates | KQuity | Flags |
|---|---|---|---|---|---|---|---|---|
| 362320 |  |  | BB5 Afterparty at Todd's House | Philly Philly |  |  |  | warmup_match |
| 362323 |  |  | BB5 Afterparty at Todd's House | Philly Philly |  |  |  | warmup_match |
| 362326 |  |  | BB5 Afterparty at Todd's House | Philly Philly |  |  |  | warmup_match |
| 363528 |  |  | free lads | Nutt Dial |  |  |  | over_score |
| 363586 |  |  | :panic: | Devil's Meat |  |  |  | over_score |
| 363598 |  |  | A-Train | Philly Philly |  |  |  | over_score |
| 363687 |  |  | Old Baes | Wrong Color |  |  |  | over_score |
| 398164 |  |  | Let's do this | Praying Mantis |  |  |  | over_score |
| 419014 | 2022-08-28 |  |  |  | 38s | 0.00 |  | no_gates |
| 426584 | 2022-09-11 |  |  |  | 62s | 0.00 |  | no_gates no_wing_tags |
| 426958 | 2022-09-12 |  | A King? In this economy? | Sausage Queen of Chicago | 51s | 0.93 |  | over_score |
| 430633 |  |  | Infused and Enthused | DAMM'T |  |  |  | over_score |
| 433349 | 2022-09-24 |  | Ham Solo | Wook Culture | 53s | 0.00 |  | no_gates no_wing_tags |
| 433702 | 2022-09-25 |  | Ham Solo | Jedi Vibes | 17s | 0.00 |  | no_gates no_wing_tags |
| 433720 | 2022-09-25 |  | Ham Solo | Jedi Vibes | 18s | 0.00 |  | no_gates |
| 434470 |  | partial |  |  |  |  |  | no_wing_tags |
| 434621 |  |  | Sarlacc Stinch Pit | Stop Flirting or Draw 25 |  |  |  | over_score |
| 434625 |  |  | I'm will never give up on Austin | Wui-Gon Winn |  |  |  | over_score no_wing_tags |
| 434674 |  |  | I'm will never give up on Austin | Sarlacc Stinch Pit |  |  |  | over_score |
| 441362 |  |  |  |  |  |  |  | no_wing_tags |
| 444085 |  |  | Nevada City | The Nightmap Before Christmas |  |  |  | over_score |
| 446164 |  | partial |  |  |  |  |  | no_wing_tags |
| 448381 | 2022-10-23 |  |  |  | 7s | 0.00 |  | no_gates |
| 575040 | 2022-11-01 |  |  |  | 56s | 0.00 |  | no_gates no_wing_tags |
| 581795 | 2022-11-14 |  |  |  | 52s | 0.00 |  | no_gates no_wing_tags |
| 582858 |  | partial |  |  |  |  |  | no_wing_tags |
| 589445 |  | partial |  |  |  |  |  | no_wing_tags |
| 589450 |  | partial |  |  |  |  |  | no_wing_tags |
| 589457 |  | partial |  |  |  |  |  | no_wing_tags |
| 589477 |  | partial |  |  |  |  |  | no_wing_tags |
| 589480 |  | partial |  |  |  |  |  | no_wing_tags |
| 589521 |  | partial |  |  |  |  |  | no_wing_tags |
| 589531 |  | partial |  |  |  |  |  | no_wing_tags |
| 589539 |  | partial |  |  |  |  |  | no_wing_tags |
| 590628 |  | partial |  |  |  |  |  | no_wing_tags |
| 590749 | 2022-12-03 |  |  |  | 125s | 0.00 |  | no_gates |
| 590752 | 2022-12-03 |  |  |  | 102s | 0.00 |  | no_gates |
| 613160 |  | partial |  |  |  |  |  | no_wing_tags |
| 618759 |  |  |  |  |  |  |  | no_wing_tags |
| 618763 |  |  |  |  |  |  |  | no_wing_tags |
| 618764 |  |  |  |  |  |  |  | no_wing_tags |
| 618766 |  |  |  |  |  |  |  | no_wing_tags |
| 618767 |  |  |  |  |  |  |  | no_wing_tags |
| 622457 | 2023-01-22 |  | From Dusk Map Til Dawn | Results May Berry | 43s | 0.00 |  | no_gates over_score |
| 622460 | 2023-01-22 |  | From Dusk Map Til Dawn | Results May Berry | 28s | 0.10 |  | no_gates |
| 622469 | 2023-01-22 |  | The Wanna Bees | Pollen Count | 56s | 0.00 |  | no_gates |
| 622474 | 2023-01-22 |  | Battlehive Apis | Honey Bunnies | 28s | 0.00 |  | no_gates |
| 622476 | 2023-01-22 |  | Battlehive Apis | Honey Bunnies | 66s | 0.22 |  | no_gates |
| 622479 | 2023-01-22 |  | Battlehive Apis | Honey Bunnies | 43s | 0.00 |  | no_gates |
| 622482 | 2023-01-22 |  | Pollen Count | From Dusk Map Til Dawn | 48s | 0.00 |  | no_gates |
| 622486 | 2023-01-22 |  | Pollen Count | From Dusk Map Til Dawn | 40s | 0.00 |  | no_gates |
| 622502 | 2023-01-22 |  | Battlehive Apis | The Wanna Bees | 54s | 0.00 |  | no_gates |
| 622834 | 2023-01-23 |  |  |  | 78s | 0.14 |  | no_gates |
| 622900 | 2023-01-23 |  |  |  | 89s | 0.15 |  | no_gates |
| 627712 |  | partial |  |  |  |  |  | no_wing_tags |
| 628700 |  | partial |  |  |  |  |  | no_wing_tags |
| 630295 |  |  | Iz Dangerous | The Prez |  |  |  | over_score |
| 631839 |  |  | Hanky Panky | Quinn's Angels |  |  |  | over_score |
| 633197 |  | tournament | Battlehive Apis | Pollen Count |  |  |  | no_wing_tags |
| 633303 |  | partial |  |  |  |  |  | no_wing_tags |
| 648048 |  |  | Grimora | Iz Dangerous |  |  |  | over_score |
| 648105 |  | partial | Poundcake | Gideon |  |  |  | no_wing_tags |
| 648724 |  |  |  |  |  |  |  | no_wing_tags |
| 651541 |  |  | Rod (Kevin, Nate, Kunal, Nex) | Vi (Victor, Regan, Skylar, Rob J) |  |  |  | over_score |
| 651592 |  |  | Rob (Gino, Alice, Ilan, Kaliyah) | Vi (Victor, Regan, Skylar, Rob J) |  |  |  | over_score |
| 660286 | 2023-03-20 |  | Hive Nights at Betty's | Tap The Pain Away | 29s | 0.00 |  | no_gates over_score no_wing_tags |
| 673827 | 2023-04-08 |  | Gillotine Grace | Little Grrrmaid | 15s | 0.00 |  | no_gates over_score no_wing_tags |
| 675920 | 2023-04-10 |  |  |  | 53s | 0.00 |  | no_gates no_wing_tags |
| 675939 |  | partial |  |  |  |  |  | no_wing_tags |
| 682006 | 2023-04-17 |  | Pollen Count | The Wanna Bees | 55s | 1.15 |  | over_score |
| 691021 | 2023-04-23 |  |  |  | 58s | 0.00 |  | no_gates |
| 691282 | 2023-04-24 |  | Results May Berry | Take It Beezy | 48s | 1.14 |  | over_score |
| 698951 |  | partial |  |  |  |  |  | no_wing_tags |
| 698955 |  | partial |  |  |  |  |  | no_wing_tags |
| 705788 |  |  | DC Billy | Philly Billy |  |  |  | over_score |
| 705807 |  |  | Sam | Rob |  |  |  | over_score |
| 706428 |  |  | Keith | Shipwash |  |  |  | over_score |
| 708358 |  |  | DC Billy | Alex |  |  |  | over_score no_wing_tags |
| 708372 | 2023-05-07 |  | Daphane | Sebastian | 53s | 1.25 |  | over_score |
| 715278 | 2023-05-14 |  | Boo Bees | Show Me the Honey | 53s | 0.89 |  | over_score |
| 715295 | 2023-05-14 |  | Show Me the Honey | Dëath From Above | 63s | 2.80 |  | over_score |
| 715326 | 2023-05-15 |  | Take It Beezy | The Wanna Bees | 66s | 0.00 |  | no_gates over_score no_wing_tags |
| 715361 | 2023-05-15 |  | Show Me the Honey | Refried Bees | 58s | 1.70 |  | over_score |
| 715391 | 2023-05-15 |  | Take It Beezy | Results May Berry | 45s | 0.35 |  | over_score |
| 715433 | 2023-05-15 |  | Pollen Count | The Wanna Bees | 53s | 0.76 |  | over_score |
| 719012 | 2023-05-19 |  | WORSHIP | Tax Collectors | 45s | 0.00 |  | no_gates over_score |
| 719037 | 2023-05-19 |  | Bee = mc² | One Gold Brain Cell | 61s | 0.45 |  | over_score |
| 723173 |  |  |  |  |  |  |  | no_wing_tags |
| 723435 |  |  |  |  |  |  |  | no_wing_tags |
| 729653 | 2023-05-28 |  |  |  | 56s | 0.00 |  | no_gates no_wing_tags |
| 731625 | 2023-05-28 |  | Show Me the Honey | Honeycomb Heroes | 87s | 2.25 |  | over_score |
| 738195 |  |  | HiveMind | OZ & The Queen Killers |  |  |  | no_wing_tags |
| 738219 |  |  | HiveMind | OZ & The Queen Killers |  |  |  | no_wing_tags |
| 738234 |  |  | HiveMind | OZ & The Queen Killers |  |  |  | no_wing_tags |
| 738248 |  |  | HiveMind | OZ & The Queen Killers |  |  |  | no_wing_tags |
| 738263 |  |  | HiveMind | Lemons |  |  |  | no_wing_tags |
| 738271 |  |  | HiveMind | Lemons |  |  |  | no_wing_tags |
| 738280 |  |  | HiveMind | Lemons |  |  |  | no_wing_tags |
| 738287 |  |  | HiveMind | Lemons |  |  |  | no_wing_tags |
| 738302 |  |  | OZ & The Queen Killers | Lemons |  |  |  | no_wing_tags |
| 738311 |  |  | OZ & The Queen Killers | Lemons |  |  |  | no_wing_tags |
| 738324 |  |  | OZ & The Queen Killers | Lemons |  |  |  | no_wing_tags |
| 738333 |  |  | OZ & The Queen Killers | Lemons |  |  |  | no_wing_tags |
| 738345 |  |  | OZ & The Queen Killers | HiveMind |  |  |  | no_wing_tags |
| 740897 |  |  | Johnmark's Team | Mel B's Team |  |  |  | over_score |
| 740908 |  |  | Johnmark's Team | Mel B's Team |  |  |  | no_wing_tags |
| 743796 |  |  | Daisy Deathwish | Iz Dangerous |  |  |  | over_score |
| 746126 | 2023-06-10 |  | Kubban Midlife Crisis | One away from famine | 115s | 0.00 |  | no_gates no_wing_tags |
| 746188 | 2023-06-10 |  | Roast N Ghost | Don't Die Vi | 104s | 2.79 |  | warmup_match |
| 746197 | 2023-06-10 |  | Roast N Ghost | Don't Die Vi | 49s | 2.33 |  | warmup_match |
| 746202 | 2023-06-10 |  | Roast N Ghost | Don't Die Vi | 45s | 2.42 |  | warmup_match |
| 746206 | 2023-06-10 |  | Roast N Ghost | Don't Die Vi | 104s | 2.93 |  | warmup_match |
| 746303 |  |  | Precious Goddess | Drone Shrugs N' Harmony |  |  |  | warmup_match |
| 746308 |  |  | Precious Goddess | Drone Shrugs N' Harmony |  |  |  | warmup_match |
| 748607 |  | partial |  |  |  |  |  | no_wing_tags |
| 748636 |  | partial |  |  |  |  |  | no_wing_tags |
| 748736 | 2023-06-11 |  | One away from famine | Flower Power 🌻💪 | 49s | 0.00 |  | no_gates no_wing_tags |
| 760947 |  | partial |  |  |  |  |  | no_wing_tags |
| 760964 |  |  | Homer Simpson | Black Eyed Bees |  |  |  | over_score |
| 761135 |  |  | Homer Simpson | Flythagorean Theorem |  |  |  | over_score |
| 765078 | 2023-06-26 |  |  |  | 56s | 0.00 |  | no_gates |
| 773800 |  | partial | Manny's Barmen | Mac n' Bees |  |  |  | no_wing_tags |
| 773816 |  | partial | Manny's Barmen | Mac n' Bees |  |  |  | no_wing_tags |
| 773830 |  |  | Gravi-Bee Waves | Bee-ver Nuggets |  |  |  | no_wing_tags |
| 773840 |  |  | Gravi-Bee Waves | Bee-ver Nuggets |  |  |  | no_wing_tags |
| 773851 |  |  | Beez Nuts | Mac n' Bees |  |  |  | over_score no_wing_tags |
| 773858 |  |  | Beez Nuts | Mac n' Bees |  |  |  | no_wing_tags |
| 773870 |  |  | Beez Nuts | Mac n' Bees |  |  |  | no_wing_tags |
| 773872 |  |  | Beez Nuts | Mac n' Bees |  |  |  | no_wing_tags |
| 773877 |  |  | Beez Nuts | Mac n' Bees |  |  |  | no_wing_tags |
| 773897 |  |  | Beez Nuts | Bee-ver Nuggets |  |  |  | over_score no_wing_tags |
| 773900 |  |  | Beez Nuts | Bee-ver Nuggets |  |  |  | no_wing_tags |
| 773917 |  |  | Beez Nuts | Bee-ver Nuggets |  |  |  | no_wing_tags |
| 773921 |  | partial | Gravi-Bee Waves | Manny's Barmen |  |  |  | no_wing_tags |
| 773951 |  |  | Gravi-Bee Waves | Beez Nuts |  |  |  | no_wing_tags |
| 773960 |  |  | Gravi-Bee Waves | Beez Nuts |  |  |  | no_wing_tags |
| 773981 |  |  | Gravi-Bee Waves | Beez Nuts |  |  |  | no_wing_tags |
| 774012 |  |  | Bee-ver Nuggets | Mac n' Bees |  |  |  | no_wing_tags |
| 774027 |  |  | Bee-ver Nuggets | Mac n' Bees |  |  |  | no_wing_tags |
| 774110 |  |  | Manny's Barmen | Beez Nuts |  |  |  | no_wing_tags |
| 774120 |  |  | Manny's Barmen | Beez Nuts |  |  |  | no_wing_tags |
| 787670 |  | partial | Ursa Marge | The Trinity |  |  |  | no_wing_tags |
| 787678 |  | partial | Ursa Marge | The Trinity |  |  |  | no_wing_tags |
| 787692 |  |  | Beez Nuts | The Bee Team |  |  |  | no_wing_tags |
| 787694 |  |  | Beez Nuts | The Bee Team |  |  |  | no_wing_tags |
| 787701 |  | partial |  |  |  |  |  | no_wing_tags |
| 787706 |  | partial |  |  |  |  |  | no_wing_tags |
| 787725 |  |  | The Bee Team | The Trinity |  |  |  | no_wing_tags |
| 787732 |  |  | The Bee Team | The Trinity |  |  |  | no_wing_tags |
| 787742 |  |  | Ursa Marge | The Bee Team |  |  |  | no_wing_tags |
| 787748 |  |  | Ursa Marge | The Bee Team |  |  |  | no_wing_tags |
| 787759 |  |  | Beez Nuts | The Trinity |  |  |  | no_wing_tags |
| 787771 |  |  | Beez Nuts | The Trinity |  |  |  | no_wing_tags |
| 791337 | 2023-07-13 |  | Bodacious Brethren | Oops All Berries | 111s | 0.00 |  | no_gates no_wing_tags |
| 791347 | 2023-07-13 |  | Bodacious Brethren | Oops All Berries | 283s | 0.00 |  | no_gates no_wing_tags |
| 791355 | 2023-07-13 |  | Bodacious Brethren | Oops All Berries | 176s | 0.00 |  | no_gates no_wing_tags |
| 791363 |  |  | Zolan | HootNoodleNoodleHoodlers |  |  |  | no_wing_tags |
| 791370 |  |  | Zolan | HootNoodleNoodleHoodlers |  |  |  | no_wing_tags |
| 791377 |  |  | Chex Gon Give it to Ya | Oops All Berries |  |  |  | no_wing_tags |
| 791395 |  |  | Chex Gon Give it to Ya | Oops All Berries |  |  |  | no_wing_tags |
| 791405 |  |  | Zolan | Bodacious Brethren |  |  |  | no_wing_tags |
| 791411 |  |  | Zolan | Bodacious Brethren |  |  |  | no_wing_tags |
| 791423 |  |  | Chex Gon Give it to Ya | HootNoodleNoodleHoodlers |  |  |  | no_wing_tags |
| 791429 |  |  | Chex Gon Give it to Ya | HootNoodleNoodleHoodlers |  |  |  | no_wing_tags |
| 791445 | 2023-07-13 |  | Bodacious Brethren | Oops All Berries | 126s | 0.00 |  | no_gates no_wing_tags |
| 791451 | 2023-07-13 |  | Bodacious Brethren | Oops All Berries | 98s | 0.00 |  | no_gates no_wing_tags |
| 791462 |  |  | Oops All Berries | HootNoodleNoodleHoodlers |  |  |  | no_wing_tags |
| 791466 |  |  | Oops All Berries | HootNoodleNoodleHoodlers |  |  |  | no_wing_tags |
| 791484 |  |  | Chex Gon Give it to Ya | Oops All Berries |  |  |  | no_wing_tags |
| 791490 |  |  | Chex Gon Give it to Ya | Oops All Berries |  |  |  | no_wing_tags |
| 798976 |  | partial |  |  |  |  |  | no_wing_tags |
| 801201 |  |  | 𓃼 | Casual Squad |  |  |  | over_score |
| 806757 |  |  | New Bees | Better Bee Ready |  |  |  | no_wing_tags |
| 806764 |  |  | New Bees | Better Bee Ready |  |  |  | no_wing_tags |
| 806777 |  |  | The Bombers | The Trinity |  |  |  | over_score no_wing_tags |
| 806790 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806802 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806809 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806826 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806834 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806858 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806867 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806888 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806901 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 806908 |  |  | The Bombers | The Trinity |  |  |  | no_wing_tags |
| 809973 |  | partial |  |  |  |  |  | no_wing_tags |
| 812128 |  | partial |  |  |  |  |  | no_wing_tags |
| 813488 |  |  | Lev's Team | Ben's Team |  |  |  | over_score |
| 813525 | 2023-07-30 |  | Abby's Team | Ty's Team | 45s | 0.00 |  | no_gates over_score |
| 813587 | 2023-07-30 |  | Heriberto's Team | Ty's Team | 51s | 1.48 |  | over_score |
| 813732 |  | partial |  |  |  |  |  | no_wing_tags |
| 813822 |  |  | Team Funk Town | Honey Badgers |  |  |  | no_wing_tags |
| 813827 |  |  | Team Funk Town | Honey Badgers |  |  |  | no_wing_tags |
| 813846 |  | partial |  |  |  |  |  | no_wing_tags |
| 813853 |  | partial | Mead 4 Speed | Stabbing Spree |  |  |  | no_wing_tags |
| 813859 |  | partial | Mead 4 Speed | Stabbing Spree |  |  |  | no_wing_tags |
| 813870 |  | partial | Mead 4 Speed | Stabbing Spree |  |  |  | no_wing_tags |
| 813875 |  |  | Cesar's Team | Dr00's Team |  |  |  | over_score |
| 813886 |  | partial | Stabbing Spree | Honey Badgers |  |  |  | no_wing_tags |
| 813898 |  | partial | Stabbing Spree | Honey Badgers |  |  |  | no_wing_tags |
| 813905 |  | partial | Stabbing Spree | Honey Badgers |  |  |  | no_wing_tags |
| 813918 |  |  | Mead 4 Speed | Team Funk Town |  |  |  | no_wing_tags |
| 813949 |  |  | Mead 4 Speed | Team Funk Town |  |  |  | no_wing_tags |
| 813960 |  | partial | Mead 4 Speed | Honey Badgers |  |  |  | no_wing_tags |
| 813970 |  | partial | Mead 4 Speed | Honey Badgers |  |  |  | no_wing_tags |
| 813978 |  | partial | Mead 4 Speed | Honey Badgers |  |  |  | no_wing_tags |
| 813989 |  |  | Stabbing Spree | Team Funk Town |  |  |  | no_wing_tags |
| 813997 |  |  | Stabbing Spree | Team Funk Town |  |  |  | no_wing_tags |
| 814003 |  |  | Dr00's Team | Toshi's Team |  |  |  | over_score |
| 816450 |  | partial |  |  |  |  |  | no_wing_tags |
| 816455 |  | partial |  |  |  |  |  | no_wing_tags |
| 816469 |  | partial |  |  |  |  |  | no_wing_tags |
| 816475 |  | partial |  |  |  |  |  | no_wing_tags |
| 816484 |  | partial |  |  |  |  |  | no_wing_tags |
| 816503 |  | partial |  |  |  |  |  | no_wing_tags |
| 816508 |  | partial |  |  |  |  |  | no_wing_tags |
| 816514 |  | partial |  |  |  |  |  | no_wing_tags |
| 818535 |  |  | Heart Fullmetal | Poundcake |  |  |  | over_score |
| 819667 |  | partial |  |  |  |  |  | no_wing_tags |
| 820308 |  |  |  |  |  |  |  | no_wing_tags |
| 825890 |  | partial |  |  |  |  |  | no_wing_tags |
| 830684 | 2023-08-13 |  | Boo Bees | Bee G's | 87s | 0.00 |  | no_gates |
| 833220 |  |  |  |  |  |  |  | no_wing_tags |
| 833233 |  |  |  |  |  |  |  | no_wing_tags |
| 833236 |  |  |  |  |  |  |  | no_wing_tags |
| 833240 |  |  |  |  |  |  |  | no_wing_tags |
| 833273 |  |  |  |  |  |  |  | no_wing_tags |
| 833275 |  |  |  |  |  |  |  | no_wing_tags |
| 833278 |  |  |  |  |  |  |  | no_wing_tags |
| 833315 |  |  |  |  |  |  |  | no_wing_tags |
| 833316 |  |  |  |  |  |  |  | no_wing_tags |
| 833321 |  |  |  |  |  |  |  | no_wing_tags |
| 833354 |  |  |  |  |  |  |  | no_wing_tags |
| 833357 |  |  |  |  |  |  |  | no_wing_tags |
| 833359 |  |  |  |  |  |  |  | no_wing_tags |
| 833360 |  |  |  |  |  |  |  | no_wing_tags |
| 833372 |  |  |  |  |  |  |  | no_wing_tags |
| 833386 |  |  |  |  |  |  |  | no_wing_tags |
| 833387 |  |  |  |  |  |  |  | no_wing_tags |
| 833391 |  |  |  |  |  |  |  | no_wing_tags |
| 833393 |  |  |  |  |  |  |  | no_wing_tags |
| 833394 |  |  |  |  |  |  |  | no_wing_tags |
| 833395 |  |  |  |  |  |  |  | no_wing_tags |
| 833397 |  |  |  |  |  |  |  | no_wing_tags |
| 833398 |  |  |  |  |  |  |  | no_wing_tags |
| 833399 |  |  |  |  |  |  |  | no_wing_tags |
| 833400 |  |  |  |  |  |  |  | no_wing_tags |
| 833402 |  |  |  |  |  |  |  | no_wing_tags |
| 833403 |  |  |  |  |  |  |  | no_wing_tags |
| 833405 |  |  |  |  |  |  |  | no_wing_tags |
| 833406 |  |  |  |  |  |  |  | no_wing_tags |
| 837330 |  | partial |  |  |  |  |  | no_wing_tags |
| 841233 |  |  | Boo Bees | Queen Quartet |  |  |  | over_score |
| 841246 |  |  | Emily & The Revolution | Show Me the Honey |  |  |  | over_score |
| 842808 |  |  |  |  |  |  |  | no_wing_tags |
| 848727 |  |  |  |  |  |  |  | no_wing_tags |
| 849320 |  |  | Daisy Deathwish | Gillotine Grace |  |  |  | over_score |
| 850256 |  |  |  |  |  |  |  | no_wing_tags |
| 866023 | 2023-09-17 |  | Boo Bees | Bee G's | 72s | 1.86 |  | over_score |
| 866226 |  |  | Wake me up when soft famine ends | Y Tu Mamá tambueno |  |  |  | no_wing_tags |
| 866308 | 2023-09-18 |  |  |  | 53s | 0.00 |  | no_gates no_wing_tags |
| 876713 |  |  | Bee Yacht | Honey Bees |  |  |  | over_score |
| 877834 |  | partial |  |  |  |  |  | no_wing_tags |
| 881571 | 2023-10-02 |  |  |  | 48s | 0.00 |  | no_gates no_wing_tags |
| 886389 |  |  |  |  |  |  |  | no_wing_tags |
| 888455 |  | partial |  |  |  |  |  | no_wing_tags |
| 894644 | 2023-10-15 |  | Bee G's | Show Me The Honey | 155s | 2.73 |  | over_score |
| 894874 | 2023-10-16 |  |  |  | 49s | 0.00 |  | no_gates no_wing_tags |
| 898123 | 2023-10-21 |  |  |  | 13s | 0.00 |  | no_gates |
| 898229 | 2023-10-21 |  |  |  | 8s | 0.00 |  | no_gates |
| 902060 |  |  |  |  |  |  |  | no_wing_tags |
| 905357 | 2023-10-31 |  |  |  | 108s | 0.00 |  | no_gates |
| 908005 | 2023-11-04 |  |  |  | 62s | 0.00 |  | no_gates |
| 918046 |  | partial |  |  |  |  |  | no_wing_tags |
| 918526 | 2023-11-11 |  |  |  | 60s | 0.00 |  | no_gates no_wing_tags |
| 918569 | 2023-11-11 |  |  |  | 49s | 0.00 |  | no_gates no_wing_tags |
| 918847 |  | partial |  |  |  |  |  | no_wing_tags |
| 920610 |  | partial |  |  |  |  |  | no_wing_tags |
| 920618 |  | partial |  |  |  |  |  | no_wing_tags |
| 924027 |  |  |  |  |  |  |  | no_wing_tags |
| 938360 |  | partial |  |  |  |  |  | no_wing_tags |
| 954687 |  | partial |  |  |  |  |  | no_wing_tags |
| 990565 | 2024-01-22 |  | Do It, You Cowards! | Pacific MidWest | 92s | 0.00 |  | no_gates over_score no_wing_tags |
| 1115926 | 2024-01-31 |  |  |  | 16s | 0.00 |  | no_gates |
| 1117797 | 2024-02-03 |  |  |  | 53s | 0.00 |  | no_gates |
| 1120733 |  |  |  |  |  |  |  | no_wing_tags |
| 1124455 |  |  | Mickey (Sky, Arv, Nik) | Vee (Max, Lydia, Nessa) |  |  |  | over_score no_wing_tags |
| 1129731 |  |  | Maddawg (Hannah, Ariel, Vera, Gjermund) | Tyler (Alice, Mira, Nate S, Bridget) |  |  |  | no_wing_tags |
| 1148952 | 2024-03-04 |  | Show Me the Honey | Bee Kind Rewind | 58s | 0.00 |  | no_gates no_wing_tags |
| 1155468 |  | partial | Show Me the Honey | Battlehive Apis |  |  |  | no_wing_tags |
| 1160024 |  | partial |  |  |  |  |  | no_wing_tags |
| 1160028 |  | partial |  |  |  |  |  | no_wing_tags |
| 1160035 |  | partial |  |  |  |  |  | no_wing_tags |
| 1160053 |  |  | Bee Lime Pie | Wind Beneath My Wings |  |  |  | no_wing_tags |
| 1160060 |  | partial | Berry Finn | I Don't Care |  |  |  | no_wing_tags |
| 1160075 |  | partial | Wind Beneath My Wings | Fang Forever |  |  |  | no_wing_tags |
| 1160089 |  | partial | Bee Lime Pie | Berry Finn |  |  |  | no_wing_tags |
| 1160105 |  | partial | Berry Finn | Fang Forever |  |  |  | no_wing_tags |
| 1160123 |  |  | Bee Lime Pie | I Don't Care |  |  |  | no_wing_tags |
| 1160130 |  | partial | I Don't Care | Fang Forever |  |  |  | no_wing_tags |
| 1160137 |  | partial | Berry Finn | Wind Beneath My Wings |  |  |  | no_wing_tags |
| 1160170 |  | partial | Bee Lime Pie | Fang Forever |  |  |  | no_wing_tags |
| 1160180 |  |  | Wind Beneath My Wings | I Don't Care |  |  |  | no_wing_tags |
| 1160194 |  | partial |  |  |  |  |  | no_wing_tags |
| 1166267 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167347 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167349 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167353 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167356 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167358 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167360 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167362 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167387 |  | partial |  |  |  |  |  | no_wing_tags |
| 1167392 |  | partial |  |  |  |  |  | no_wing_tags |
| 1173807 |  |  | Richard (Marty, Nate, Fiona, Henry) | Jeffrey (Kunal, Sammi, Mugdha, Fran) |  |  |  | over_score |
| 1174576 | 2024-03-29 |  | Guido | Kelon | 54s | 0.00 |  | no_gates |
| 1174598 |  |  | Joshua | Richard |  |  |  | warmup_match |
| 1174601 |  |  | Joshua | Richard |  |  |  | warmup_match |
| 1174602 |  |  | Joshua | Richard |  |  |  | warmup_match |
| 1174606 |  |  | Joshua | Richard |  |  |  | warmup_match |
| 1174608 |  |  | Joshua | Richard |  |  |  | warmup_match |
| 1175627 |  | tournament | Jo Rogue | Chupaquadra |  |  |  | no_wing_tags |
| 1181628 |  | partial |  |  |  |  |  | no_wing_tags |
| 1182319 | 2024-04-06 |  | UKillLele | Wheelameana Strikesfear | 101s | 0.00 |  | no_gates |
| 1183740 |  |  | Pigeon Rats ReMiX | O Brother, Paul Blart Thou |  |  |  | over_score |
| 1183761 |  |  | Pigeon Rats ReMiX | O Brother, Paul Blart Thou |  |  |  | no_wing_tags |
| 1183809 |  |  | Refried Bees | Hawaii Hive-O |  |  |  | no_wing_tags |
| 1183826 | 2024-04-06 |  | DIE MF | Sweet Heat | 31s | 0.00 |  | no_gates no_wing_tags |
| 1184063 |  | partial | Creatures of the Night Map | Hawaii Hive-O |  |  |  | no_wing_tags |
| 1194731 |  | partial |  |  |  |  |  | no_wing_tags |
| 1198666 |  | tournament | Bee Kind Rewind | Boo Bees |  |  |  | no_wing_tags |
| 1206989 |  | partial |  |  |  |  |  | no_wing_tags |
| 1206998 |  | partial |  |  |  |  |  | no_wing_tags |
| 1206999 |  | partial |  |  |  |  |  | no_wing_tags |
| 1207001 |  | partial |  |  |  |  |  | no_wing_tags |
| 1207002 |  | partial |  |  |  |  |  | no_wing_tags |
| 1209835 |  |  | Afterparty at  Todd's House | Stinging Wasps  |  |  |  | over_score |
| 1209987 |  |  | Buzzkill | Pinched MiPpLeS |  |  |  | over_score |
| 1210037 |  |  | Afterparty at  Todd's House | Yeeee! |  |  |  | over_score no_wing_tags |
| 1210152 |  |  | Baldimore Bawl 😭 | The Snail Made Me Do It |  |  |  | no_wing_tags |
| 1210213 |  |  | Pincers on Blue Crab | My Bee |  |  |  | over_score no_wing_tags |
| 1210518 |  |  | Bee Kind Rewind | Show Me the Honey |  |  |  | over_score warmup_match |
| 1210532 |  |  | Bee Kind Rewind | Show Me the Honey |  |  |  | warmup_match |
| 1210552 |  |  | Bee Kind Rewind | Show Me the Honey |  |  |  | warmup_match |
| 1210557 |  |  | Bee Kind Rewind | Show Me the Honey |  |  |  | warmup_match |
| 1210561 |  |  | Bee Kind Rewind | Show Me the Honey |  |  |  | warmup_match |
| 1220589 | 2024-05-18 |  |  |  | 19s | 0.00 |  | no_gates no_wing_tags |
| 1252270 | 2024-06-22 |  | Wenchwarmers | Dangerous Knights Crew | 63s | 0.00 |  | no_gates no_wing_tags |
| 1254060 |  |  | Medieval Knievels | Quest for the Holy Snail |  |  |  | over_score |
| 1254771 |  | tournament | From Dusk Map til Dawn | Boo Bees |  |  |  | no_wing_tags |
| 1257830 |  |  |  |  |  |  |  | no_wing_tags |
| 1259115 |  |  |  |  |  |  |  | no_wing_tags |
| 1262753 |  |  | Tony (Alex P, Colette, Brandon F, Henry) | Jeffrey (Sky, Alice, Tuna, Katoe) |  |  |  | over_score |
| 1286107 |  |  |  |  |  |  |  | no_wing_tags |
| 1288223 | 2024-07-27 |  | Dr00's Team | Robe Guy's Team | 203s | 2.77 |  | over_score |
| 1288232 | 2024-07-27 |  | Hogan's Team | Imandra's Team | 63s | 0.00 |  | no_gates no_wing_tags |
| 1290449 |  |  | Kevin's Team | Coppola's Team |  |  |  | over_score |
| 1290658 | 2024-07-28 |  | Ryan's Team | Robe Guy's Team | 80s | 1.35 |  | over_score |
| 1290739 | 2024-07-29 |  | Elyse's Team | Ryan's Team | 61s | 2.33 |  | over_score |
| 1290740 | 2024-07-29 |  | Krispy's Team | Dylan Lee's Team | 53s | 0.00 |  | no_gates over_score no_wing_tags |
| 1290760 | 2024-07-29 |  | Elyse's Team | Ryan's Team | 82s | 0.00 |  | no_gates no_wing_tags |
| 1299161 |  |  | Joshua | Eduardo |  |  |  | over_score |
| 1299679 |  |  | Pete of Heat (Miranda, Callie, Kava, Tim) | Tyler (BK, Leo, Ingrid, Robin) |  |  |  | over_score no_wing_tags |
| 1303980 | 2024-08-10 |  |  |  | 65s | 0.00 |  | no_gates |
| 1303983 | 2024-08-10 |  |  |  | 27s | 0.00 |  | no_gates |
| 1303987 | 2024-08-10 |  |  |  | 48s | 0.00 |  | no_gates |
| 1303990 | 2024-08-10 |  |  |  | 22s | 0.00 |  | no_gates |
| 1303996 | 2024-08-10 |  |  |  | 21s | 0.00 |  | no_gates no_wing_tags |
| 1303997 | 2024-08-10 |  |  |  | 60s | 0.00 |  | no_gates |
| 1304025 | 2024-08-11 |  |  |  | 66s | 0.00 |  | no_gates |
| 1305438 |  |  |  |  |  |  |  | no_wing_tags |
| 1306279 |  |  | From Dusk Map til Dawn | Show Me the Honey |  |  |  | over_score |
| 1315610 | 2024-08-24 |  |  |  | 58s | 0.00 |  | no_gates no_wing_tags |
| 1328716 | 2024-09-07 |  | New cake recipe | New York Dolls | 66s | 2.74 |  | over_score |
| 1355233 | 2024-10-12 |  |  |  | 40s | 0.00 |  | no_gates no_wing_tags |
| 1355409 | 2024-10-12 |  |  |  | 41s | 0.08 |  | no_gates |
| 1355684 | 2024-10-12 |  | CHEX AND BALANCES | Campus Ledgers  | 322s | 1.70 |  | over_score |
| 1367039 |  |  | Boo Bees 👻🐝 | Famine Fortune |  |  |  | no_wing_tags |
| 1367263 |  |  | Perfect Strangers | Cowbae Bebump |  |  |  | no_wing_tags |
| 1368800 | 2024-10-27 |  | Absolutely Stinky Winky Monkey | New York Dolls | 168s | 2.65 |  | over_score |
| 1389537 |  |  | Stephen | Timothy |  |  |  | no_wing_tags |
| 1389540 |  |  | Stephen | Timothy |  |  |  | no_wing_tags |
| 1403318 | 2024-12-15 |  |  |  | 35s | 0.00 |  | no_gates |
| 1425850 | 2025-01-15 |  | Richard S | Stephen | 81s | 1.34 |  | warmup_match |
| 1425853 | 2025-01-15 |  | Richard S | Stephen | 466s | 2.96 |  | warmup_match |
| 1425860 | 2025-01-15 |  | Richard S | Stephen | 213s | 2.94 |  | warmup_match |
| 1430015 | 2025-01-20 |  | The Honey Drippers | Luscious Lockouts | 49s | 0.00 |  | no_gates over_score no_wing_tags |
| 1430311 |  |  |  |  |  |  |  | no_wing_tags |
| 1441583 |  |  |  |  |  |  |  | no_wing_tags |
| 1441878 |  |  |  |  |  |  |  | no_wing_tags |
| 1442438 |  |  |  |  |  |  |  | no_wing_tags |
| 1443324 |  |  |  |  |  |  |  | no_wing_tags |
| 1443925 |  |  |  |  |  |  |  | no_wing_tags |
| 1443929 |  |  |  |  |  |  |  | no_wing_tags |
| 1444349 |  |  |  |  |  |  |  | no_wing_tags |
| 1444564 |  |  |  |  |  |  |  | no_wing_tags |
| 1461315 | 2025-02-22 |  | Gulf of [ ] | MUSTAAAAARD | 52s | 0.26 |  | over_score |
| 1461375 | 2025-02-22 |  | Deny, Defend, Depose | KNEE CHOMP OVERDRIVE | 67s | 1.92 |  | over_score |
| 1463403 | 2025-02-23 |  | KNEE CHOMP OVERDRIVE | Get Your Ham-on That Snail! | 472s | 2.92 |  | over_score |
| 1463438 | 2025-02-23 |  | KNEE CHOMP OVERDRIVE | Get Your Ham-on That Snail! | 474s | 0.00 |  | no_gates no_wing_tags |
| 1465323 |  |  |  |  |  |  |  | no_wing_tags |
| 1465366 |  |  |  |  |  |  |  | no_wing_tags |
| 1467908 |  |  | Doing Tricks On It | 🪱 WORM WARS 2025 🪱 |  |  |  | over_score |
| 1468058 |  |  | 🪱: THE MUSICAL ON ICE THE MOVIE | Michael's Foot |  |  |  | over_score |
| 1477028 |  |  |  |  |  |  |  | no_wing_tags |
| 1485029 | 2025-03-18 |  |  |  | 8s | 0.00 |  | no_gates |
| 1492292 |  |  | Leo (Jeffrey, Tuna, Ilan, Alex C) | Regan (Dee, Sammi, Henry, Anni) |  |  |  | warmup_match |
| 1492297 |  |  | Leo (Jeffrey, Tuna, Ilan, Alex C) | Regan (Dee, Sammi, Henry, Anni) |  |  |  | warmup_match |
| 1492306 |  |  | Leo (Jeffrey, Tuna, Ilan, Alex C) | Regan (Dee, Sammi, Henry, Anni) |  |  |  | warmup_match |
| 1494138 | 2025-03-29 |  |  |  | 45s | 0.00 |  | no_gates no_wing_tags |
| 1497253 | 2025-04-02 |  | Stephen | Captain Eric | 50s | 0.62 |  | over_score |
| 1501803 |  |  |  |  |  |  |  | no_wing_tags |
| 1501899 |  |  |  |  |  |  |  | no_wing_tags |
| 1502125 |  |  |  |  |  |  |  | no_wing_tags |
| 1502254 |  |  |  |  |  |  |  | no_wing_tags |
| 1503388 |  | partial |  |  |  |  |  | no_wing_tags |
| 1506956 |  |  |  |  |  |  |  | no_wing_tags |
| 1508020 | 2025-04-19 |  |  |  | 52s | 0.00 |  | no_gates |
| 1511833 | 2025-04-25 |  |  |  | 59s | 0.00 |  | no_gates |
| 1521332 |  |  | Team 9 From Outer Space | Baby Bottle Pops |  |  |  | warmup_match |
| 1521334 |  |  | Team 9 From Outer Space | Baby Bottle Pops |  |  |  | warmup_match |
| 1521338 |  |  | Team 9 From Outer Space | Baby Bottle Pops |  |  |  | warmup_match |
| 1521358 | 2025-05-10 |  | MotherJeffers | BUT MOooOoOOOM | 91s | 2.50 |  | warmup_match |
| 1521363 | 2025-05-10 |  | MotherJeffers | BUT MOooOoOOOM | 144s | 2.60 |  | warmup_match |
| 1521370 | 2025-05-11 |  | MotherJeffers | BUT MOooOoOOOM | 97s | 2.93 |  | warmup_match |
| 1530392 | 2025-05-24 |  | Big Brick Energy | Everythian is Awesome | 18s | 0.00 |  | no_gates no_wing_tags |
| 1531932 | 2025-05-25 |  | Spar Wars: A New Pope | Dice Guys | 141s | 2.81 |  | warmup_match |
| 1531935 | 2025-05-25 |  | Spar Wars: A New Pope | Dice Guys | 185s | 2.75 |  | warmup_match |
| 1531942 | 2025-05-25 |  | Spar Wars: A New Pope | Dice Guys | 48s | 2.92 |  | warmup_match |
| 1533213 |  | tournament | Mark | Woodie |  |  |  | no_wing_tags |
| 1535330 |  |  |  |  |  |  |  | no_wing_tags |
| 1535418 |  |  |  |  |  |  |  | no_wing_tags |
| 1535424 |  |  |  |  |  |  |  | no_wing_tags |
| 1535425 |  |  |  |  |  |  |  | no_wing_tags |
| 1536737 |  |  |  |  |  |  |  | no_wing_tags |
| 1539632 |  |  | Eduardo | Stephen |  |  |  | over_score |
| 1546469 |  | partial |  |  |  |  |  | no_wing_tags |
| 1546475 |  | partial |  |  |  |  |  | no_wing_tags |
| 1546481 |  | partial |  |  |  |  |  | no_wing_tags |
| 1546487 |  | partial |  |  |  |  |  | no_wing_tags |
| 1546499 |  | partial |  |  |  |  |  | no_wing_tags |
| 1546502 |  | partial |  |  |  |  |  | no_wing_tags |
| 1578319 |  |  |  |  |  |  |  | no_wing_tags |
| 1579360 | 2025-06-28 |  | Up on Night to Get Lucky | Hiveful of Asha | 117s | 2.43 |  | over_score |
| 1579423 | 2025-06-28 |  | Intershellar | disco mods | 49s | 1.21 |  | over_score |
| 1579642 | 2025-06-28 |  | Gaijin Storm | 🎶 MDE: Defiant Jazz 🎶 | 74s | 0.00 |  | no_gates over_score no_wing_tags |
| 1581449 | 2025-06-29 |  | Planet Doofus | disco mods | 61s | 0.50 |  | over_score |
| 1581459 | 2025-06-29 |  | Gaijin Storm | Alex, Alex, Alex, Alex, and Associates | 93s | 2.30 |  | over_score |
| 1583560 |  |  | Tyler (Marnie, Tuna, Kava, SUB) | Baltimore |  |  |  | warmup_match |
| 1583563 |  |  | Tyler (Marnie, Tuna, Kava, SUB) | Baltimore |  |  |  | warmup_match |
| 1586457 |  | partial |  |  |  |  |  | no_wing_tags |
| 1586460 |  | partial |  |  |  |  |  | no_wing_tags |
| 1586461 |  | partial |  |  |  |  |  | no_wing_tags |
| 1591237 | 2025-07-14 |  | Hive Five | Boo Bees | 14s | 0.00 |  | no_gates no_wing_tags |
| 1614987 |  |  | From Dusk Map Til Dawn | Dëath From Above |  |  |  | over_score |
| 1620043 | 2025-08-17 |  | Pollen Count | Refried Bees | 285s | 2.63 |  | warmup_match |
| 1620050 | 2025-08-18 |  | Pollen Count | Refried Bees | 369s | 2.77 |  | warmup_match |
| 1620059 | 2025-08-18 |  | Pollen Count | Refried Bees | 129s | 2.72 |  | warmup_match |
| 1620065 | 2025-08-18 |  | Pollen Count | Refried Bees | 86s | 2.46 |  | warmup_match |
| 1623883 | 2025-08-24 |  | Mordecai and the Rigbees | Life Insurance | 49s | 0.00 |  | no_gates |
| 1623901 | 2025-08-24 |  | Tappy to Bee Here | Mordecai and the Rigbees | 80s | 2.49 |  | over_score |
| 1639151 |  |  | Ram (Kunal, Sammi, Nate R, Shelley) | Bmac (Austin, Kenny, Henry C, Mag) |  |  |  | over_score |
| 1640724 | 2025-09-13 |  | 5 Beez In a Trench Coat | 🥒🎉🏠 | 44s | 0.00 |  | no_gates over_score no_wing_tags |
| 1640754 | 2025-09-13 |  | Bees? In THIS Economy?! | Oops! All Queens | 51s | 0.66 |  | over_score |
| 1648648 |  |  |  |  |  |  |  | no_wing_tags |
| 1665743 | 2025-10-18 |  | No Children on Surface | Buzzkills | 45s | 1.63 |  | over_score |
| 1665744 | 2025-10-18 |  | Welcome to the Bumble | Meowdy | 70s | 2.93 |  | over_score |
| 1669315 |  |  |  |  |  |  |  | no_wing_tags |
| 1676522 |  | partial |  |  |  |  |  | no_wing_tags |
| 1676540 |  | partial |  |  |  |  |  | no_wing_tags |
| 1676546 |  | partial |  |  |  |  |  | no_wing_tags |
| 1676549 |  | partial |  |  |  |  |  | no_wing_tags |
| 1676554 |  | partial |  |  |  |  |  | no_wing_tags |
| 1698169 |  | partial |  |  |  |  |  | no_wing_tags |
| 1715435 |  | partial |  |  |  |  |  | no_wing_tags |
| 1717530 |  |  | Hive Five | Bear Minimum |  |  |  | over_score no_wing_tags |
| 1718072 |  | partial |  |  |  |  |  | no_wing_tags |
| 1718143 |  | partial |  |  |  |  |  | no_wing_tags |
| 1718201 |  | partial |  |  |  |  |  | no_wing_tags |
| 1722510 |  | partial |  |  |  |  |  | no_wing_tags |
| 1723114 |  |  | Ram (Kunal, Callie, Eva, Flips) | Regan (BK, Will, Brandon, Andy) |  |  |  | over_score |
| 1723131 |  |  | Rod (Tyler, Tuna, Miles, Aubrey) | Soren (Gino, Paul, M, SUB) |  |  |  | over_score |
| 1726203 |  | partial |  |  |  |  |  | no_wing_tags |
| 1730733 |  |  | Coppola | Alyssa |  |  |  | over_score |
| 1730763 |  | partial |  |  |  |  |  | no_wing_tags |
| 1733675 |  |  | Dëath From Above | From Dusk Map Til Dawn |  |  |  | over_score |
| 1735788 |  | partial |  |  |  |  |  | no_wing_tags |
| 1739147 |  | partial |  |  |  |  |  | no_wing_tags |
| 1739324 |  | partial |  |  |  |  |  | no_wing_tags |
| 1741388 | 2026-02-21 |  | Legion of BOOM | All Catgirls Are Baddies | 54s | 0.24 |  | no_gates over_score |
| 1741396 |  |  | FIGHT MILK! | The Monstars |  |  |  | over_score |
| 1741907 |  | partial |  |  |  |  |  | no_wing_tags |
| 1743805 |  |  | Boxes are People 📦 = 👥 | MJ's Secret Stuff |  |  |  | over_score |
| 1744859 |  | partial |  |  |  |  |  | no_wing_tags |
| 1749925 |  | partial |  |  |  |  |  | no_wing_tags |
| 1754993 |  | partial |  |  |  |  |  | no_wing_tags |
| 1757809 |  | partial |  |  |  |  |  | no_wing_tags |
| 1760044 | 2026-03-17 |  | Guest | Guest | 49s | 0.00 |  | no_gates no_wing_tags |
| 1760051 | 2026-03-17 |  | Guest | Guest | 45s | 0.00 |  | no_gates no_wing_tags |
| 1760056 | 2026-03-17 |  | Guest | Guest | 54s | 0.00 |  | no_gates |
| 1760057 | 2026-03-17 |  | Guest | Guest | 59s | 0.00 |  | no_gates |
| 1760198 |  |  | Jon | Joshua S |  |  |  | over_score |
| 1763067 |  |  | Love Buzz | Claw Game Plushy Toss |  |  |  | over_score |
| 1764799 | 2026-03-22 |  | Seattle | Green Is Not a Creative Color | 199s | 0.81 |  | over_score |
| 1764924 |  |  | 🌼 Spring Beequinox 🌼 | Ball Up Top |  |  |  | over_score |
| 1767901 |  | partial |  |  |  |  |  | no_wing_tags |
| 1770754 |  | partial |  |  |  |  |  | no_wing_tags |
| 1775591 |  |  | Frank | Joyce |  |  |  | over_score |
| 1776968 |  |  | Eric | Stephen |  |  |  | over_score |
| 1777547 |  | partial |  |  |  |  |  | no_wing_tags |
| 1780747 |  | partial |  |  |  |  |  | no_wing_tags |
| 1782795 | 2026-04-18 |  | The Going Berry  | Project Hail Berry | 99s | 2.74 |  | over_score |
| 1782796 | 2026-04-18 |  | From Dusk Map Til Dawn | She-bee He-bees | 81s | 2.95 |  | over_score |
| 1782797 |  |  | FCC | Respectable 2-2 |  |  |  | over_score |
| 1782863 | 2026-04-18 |  | The Going Berry  | Bae Bees | 20s | 0.00 |  | no_gates over_score |
| 1789796 |  | partial |  |  |  |  |  | no_wing_tags |
| 1790186 |  |  | Marshall | Alyssa |  |  |  | over_score |
| 1791451 | 2026-05-02 |  | They Did WHAT With Those Berries? | Queer Hive for the Straight Guy | 57s | 0.83 |  | over_score |
| 1791716 | 2026-05-02 |  | Queer Hive for the Straight Guy | You tellin' me this whole nation is poly? | 49s | 0.63 |  | over_score |
| 1791729 |  | partial |  |  |  |  |  | no_wing_tags |
| 1793800 |  | partial |  |  |  |  |  | no_wing_tags |
| 1793812 |  | partial |  |  |  |  |  | no_wing_tags |
| 1796341 |  |  | Chacko's Team | Johnmark's Team |  |  |  | over_score |
| 1796473 |  | partial |  |  |  |  |  | no_wing_tags |
| 1796485 |  | partial |  |  |  |  |  | no_wing_tags |
| 1796503 |  | partial |  |  |  |  |  | no_wing_tags |
| 1796515 |  | partial |  |  |  |  |  | no_wing_tags |
| 1796530 |  | partial |  |  |  |  |  | no_wing_tags |
| 1800097 |  | partial |  |  |  |  |  | no_wing_tags |
| 1800537 |  |  | Alice (BK, Callie, Ilan, SUB) | Rod (Marian, Will, Kava, Nick) |  |  |  | over_score |
| 1804239 |  | partial |  |  |  |  |  | no_wing_tags |
| 1804265 |  | partial |  |  |  |  |  | no_wing_tags |
| 1804386 |  | partial |  |  |  |  |  | no_wing_tags |
| 1804616 |  | partial |  |  |  |  |  | no_wing_tags |
| 1804656 |  | partial |  |  |  |  |  | no_wing_tags |
| 1804676 |  | partial |  |  |  |  |  | no_wing_tags |
| 1806961 |  |  | Mario | Stephen |  |  |  | over_score |
| 1808961 |  | partial |  |  |  |  |  | no_wing_tags |
| 1815709 |  | partial |  |  |  |  |  | no_wing_tags |
| 1815728 |  | partial |  |  |  |  |  | no_wing_tags |
| 1815753 |  | partial |  |  |  |  |  | no_wing_tags |
| 1815972 |  | partial |  |  |  |  |  | no_wing_tags |
| 1821861 |  |  | Shoulda named your team something you actually wanted to be called | Andrewwww coppolaaaa |  |  |  | over_score |
| 1822766 |  |  | Blue | Gold |  |  |  | over_score |
| 1822967 |  | partial |  |  |  |  |  | no_wing_tags |
| 1822989 |  | partial |  |  |  |  |  | no_wing_tags |
| 1823002 |  | partial |  |  |  |  |  | no_wing_tags |
| 1823035 |  | partial |  |  |  |  |  | no_wing_tags |
| 1823434 |  | partial |  |  |  |  |  | no_wing_tags |
| 1825887 | 2026-07-05 |  | Pollen Count | Battlehive Apis | 14s | 0.00 |  | no_gates |
| 1825889 | 2026-07-05 |  | Pollen Count | Battlehive Apis | 14s | 0.00 |  | no_gates |
| 1825890 | 2026-07-05 |  | Pollen Count | Battlehive Apis | 14s | 0.00 |  | no_gates |
| 1825891 | 2026-07-05 |  | Pollen Count | Battlehive Apis | 14s | 0.00 |  | no_gates |
| 1834615 |  | partial |  |  |  |  |  | no_wing_tags |
| 1834659 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838664 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838677 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838686 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838716 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838734 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838758 |  | partial |  |  |  |  |  | no_wing_tags |
| 1838768 |  | partial |  |  |  |  |  | no_wing_tags |
| 1842000 | 2026-08-01 |  | Elyse's Team | Dan's Team | 174s | 2.79 |  | warmup_match |
| 1842007 | 2026-08-01 |  | Elyse's Team | Dan's Team | 76s | 2.83 |  | warmup_match |
| 1842017 | 2026-08-02 |  | Elyse's Team | Dan's Team | 214s | 2.89 |  | warmup_match |
| 1842029 | 2026-08-02 |  | Elyse's Team | Dan's Team | 205s | 2.98 |  | warmup_match |
| 1844041 |  |  | 🏕️ Camp Kill-a-Queen [Antonio] | 🔥 S’more Victories Plz [Jay R] |  |  |  | over_score |
| 1844528 |  | partial |  |  |  |  |  | no_wing_tags |
| 1844561 |  | partial |  |  |  |  |  | no_wing_tags |
| 1844604 |  | partial |  |  |  |  |  | no_wing_tags |
| 1848756 |  | partial |  |  |  |  |  | no_wing_tags |
| 1848771 |  |  | Heriberto | Richard |  |  |  | over_score |
| 1848975 |  |  | Ophelia (Pete The Heat, Marty, Abigail, Jack) | Tyler (Alex P, Miles, Nick, Vanna) |  |  |  | over_score |
| 1849033 |  |  | Kevin (Regan, Kenny, Aria, Maya) | Bmac (Marnie, Robin, Audrey, SUB) |  |  |  | over_score |
| 1850833 | 2026-08-15 |  | Er | 9MU | 43s | 0.13 |  | no_gates over_score |
| 1852848 |  | partial |  |  |  |  |  | no_wing_tags |
| 1862634 |  | partial |  |  |  |  |  | no_wing_tags |
| 1867092 | 2026-08-30 |  | FRAUDS | beez nutz bee goonin | 52s | 0.95 |  | over_score |
| 1867096 | 2026-08-30 |  | Slim Jim | Pixel Prowlers | 51s | 0.96 |  | over_score |
| 1867097 |  |  | André the Giant Slide | Cab Rats |  |  |  | over_score |
| 1868073 |  | partial |  |  |  |  |  | no_wing_tags |
| 1868171 |  | partial |  |  |  |  |  | no_wing_tags |
| 1873789 |  | partial |  |  |  |  |  | no_wing_tags |
| 1873803 |  | partial |  |  |  |  |  | no_wing_tags |
| 1877279 |  | partial |  |  |  |  |  | no_wing_tags |
| 1879755 |  | partial |  |  |  |  |  | no_wing_tags |
| 1884851 |  |  | Hive Five | Refried Bees |  |  |  | over_score |
| 1888916 |  | partial |  |  |  |  |  | no_wing_tags |
| 1889307 |  | partial |  |  |  |  |  | no_wing_tags |
| 1889432 |  |  | bmac (regan, yasin, miles, jacob) | marnie (woodie, nick, audrey, julia) |  |  |  | over_score |
| 1890606 |  |  | Cowboy Shiiiiii | Spirit Stallion of the Free Agents List |  |  |  | over_score |
| 1890608 |  |  | Horse Generator | The Blucifer Morningstars |  |  |  | over_score |
| 1890703 |  | partial |  |  |  |  |  | no_wing_tags |
| 1893018 |  | partial |  |  |  |  |  | no_wing_tags |
| 1895889 |  | partial |  |  |  |  |  | no_wing_tags |
| 1895897 |  | partial |  |  |  |  |  | no_wing_tags |
| 1897212 |  | partial |  |  |  |  |  | no_wing_tags |
| 1897277 |  | partial |  |  |  |  |  | no_wing_tags |
| 1897748 |  | partial |  |  |  |  |  | no_wing_tags |
| 1900294 |  | partial |  |  |  |  |  | no_wing_tags |
| 1900341 |  | partial |  |  |  |  |  | no_wing_tags |
| 1901753 | 2026-11-08 |  | [Tone: Alyssa] Thank Youuu | Phrog Parasite | 38s | 0.08 |  | no_gates |
| 1902123 | 2026-11-08 |  | CENT'M to Earth | Dice Age | 97s | 2.73 |  | over_score |
| 1903294 | 2026-11-08 |  | Kill Dill: Vol. 2 | Phrog Parasite | 206s | 2.92 |  | warmup_match |
| 1903298 | 2026-11-08 |  | Kill Dill: Vol. 2 | Phrog Parasite | 67s | 2.63 |  | warmup_match |
| 1903300 | 2026-11-08 |  | Kill Dill: Vol. 2 | Phrog Parasite | 348s | 2.97 |  | warmup_match |
| 1903306 | 2026-11-08 |  | Kill Dill: Vol. 2 | Phrog Parasite | 181s | 2.94 |  | warmup_match |
| 1903311 | 2026-11-08 |  | Kill Dill: Vol. 2 | Phrog Parasite | 132s | 2.62 |  | warmup_match |
| 1903444 | 2026-11-09 |  | Dice Age | Red Queen Hypothesis | 63s | 0.00 |  | no_gates over_score no_wing_tags |
| 1904409 |  | partial |  |  |  |  |  | no_wing_tags |
| 1909605 |  | partial |  |  |  |  |  | no_wing_tags |
| 1909624 |  | partial |  |  |  |  |  | no_wing_tags |
| 1909656 |  | partial |  |  |  |  |  | no_wing_tags |
| 1912480 |  | partial |  |  |  |  |  | no_wing_tags |
| 1912515 |  | partial |  |  |  |  |  | no_wing_tags |
| 1912539 |  | partial |  |  |  |  |  | no_wing_tags |
| 1912571 |  | partial |  |  |  |  |  | no_wing_tags |
| 1912914 |  | partial |  |  |  |  |  | no_wing_tags |
