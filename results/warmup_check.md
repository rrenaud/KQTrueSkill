# Warmup check

Rated games that look like warmups, forfeits or exhibitions (`scripts/warmup_check.py`).

- Rated games: 61,729; with HiveMind stats: 17,545
- `no_gates` (warrior gates held < 25% of the game): 93
- `over_score` (first game of a match with more games than its score): 66
- `warmup_match` (game of a HiveMind warmup match): 38
- Flagged: 183 (tournament 115, hm 42, partial 26)

All of them update ratings today; skipping them doesn't change prediction (see the script).

| Game | Date | Source | Blue | Gold | Length | Gates | Flags |
|---|---|---|---|---|---|---|---|
| 419014 | 2022-08-28 | tournament | Passive Aggro | Trash Daddy | 38s | 0.00 | no_gates |
| 426584 | 2022-09-11 | hm |  |  | 62s | 0.00 | no_gates |
| 426958 | 2022-09-12 | tournament | A King? In this economy? | Sausage Queen of Chicago | 51s | 0.93 | over_score |
| 433349 | 2022-09-24 | tournament | Ham Solo | Wook Culture | 53s | 0.00 | no_gates |
| 433702 | 2022-09-25 | tournament | Ham Solo | Jedi Vibes | 17s | 0.00 | no_gates |
| 433720 | 2022-09-25 | tournament | Ham Solo | Jedi Vibes | 18s | 0.00 | no_gates |
| 448381 | 2022-10-23 | hm |  |  | 7s | 0.00 | no_gates |
| 575040 | 2022-11-01 | tournament | Wrapnaphobia | Despicable Bee | 56s | 0.00 | no_gates |
| 581795 | 2022-11-14 | hm |  |  | 52s | 0.00 | no_gates |
| 590749 | 2022-12-03 | hm |  |  | 125s | 0.00 | no_gates |
| 590752 | 2022-12-03 | hm |  |  | 102s | 0.00 | no_gates |
| 622457 | 2023-01-22 | tournament | From Dusk Map Til Dawn | Results May Berry | 43s | 0.00 | no_gates over_score |
| 622460 | 2023-01-22 | tournament | From Dusk Map Til Dawn | Results May Berry | 28s | 0.10 | no_gates |
| 622469 | 2023-01-22 | tournament | The Wanna Bees | Pollen Count | 56s | 0.00 | no_gates |
| 622474 | 2023-01-22 | tournament | Battlehive Apis | Honey Bunnies | 28s | 0.00 | no_gates |
| 622476 | 2023-01-22 | tournament | Battlehive Apis | Honey Bunnies | 66s | 0.22 | no_gates |
| 622479 | 2023-01-22 | tournament | Battlehive Apis | Honey Bunnies | 43s | 0.00 | no_gates |
| 622482 | 2023-01-22 | tournament | Pollen Count | From Dusk Map Til Dawn | 48s | 0.00 | no_gates |
| 622486 | 2023-01-22 | tournament | Pollen Count | From Dusk Map Til Dawn | 40s | 0.00 | no_gates |
| 622502 | 2023-01-22 | tournament | Battlehive Apis | The Wanna Bees | 54s | 0.00 | no_gates |
| 622834 | 2023-01-23 | hm |  |  | 78s | 0.14 | no_gates |
| 622900 | 2023-01-23 | hm |  |  | 89s | 0.15 | no_gates |
| 660286 | 2023-03-20 | tournament | Hive Nights at Betty's | Tap The Pain Away | 29s | 0.00 | no_gates over_score |
| 673827 | 2023-04-08 | tournament | Gillotine Grace | Little Grrrmaid | 15s | 0.00 | no_gates over_score |
| 675920 | 2023-04-10 | hm |  |  | 53s | 0.00 | no_gates |
| 682006 | 2023-04-17 | tournament | Pollen Count | The Wanna Bees | 55s | 1.15 | over_score |
| 691021 | 2023-04-23 | hm |  |  | 58s | 0.00 | no_gates |
| 691282 | 2023-04-24 | hm | Results May Berry | Take It Beezy | 48s | 1.14 | over_score |
| 708358 | 2023-05-07 | partial | DC Billy | Alex |  |  | over_score |
| 708372 | 2023-05-07 | tournament | Daphane | Sebastian | 53s | 1.25 | over_score |
| 715278 | 2023-05-14 | hm | Boo Bees | Show Me the Honey | 53s | 0.89 | over_score |
| 715295 | 2023-05-14 | hm | Show Me the Honey | Dëath From Above | 63s | 2.80 | over_score |
| 715326 | 2023-05-15 | hm | Take It Beezy | The Wanna Bees | 66s | 0.00 | no_gates over_score |
| 715361 | 2023-05-15 | hm | Show Me the Honey | Refried Bees | 58s | 1.70 | over_score |
| 715391 | 2023-05-15 | hm | Take It Beezy | Results May Berry | 45s | 0.35 | over_score |
| 715433 | 2023-05-15 | hm | Pollen Count | The Wanna Bees | 53s | 0.76 | over_score |
| 719012 | 2023-05-19 | hm | WORSHIP | Tax Collectors | 45s | 0.00 | no_gates over_score |
| 719037 | 2023-05-19 | tournament | Bee = mc² | One Gold Brain Cell | 61s | 0.45 | over_score |
| 729653 | 2023-05-28 | tournament | Last Minute Scramble 🍳 | BDE (Big Drone Ego) | 56s | 0.00 | no_gates |
| 731625 | 2023-05-28 | hm | Show Me the Honey | Honeycomb Heroes | 87s | 2.25 | over_score |
| 740897 | 2023-06-06 | partial | Johnmark's Team | Mel B's Team |  |  | over_score |
| 746126 | 2023-06-10 | tournament | Kubban Midlife Crisis | One away from famine | 115s | 0.00 | no_gates |
| 746188 | 2023-06-10 | tournament | Roast N Ghost | Don't Die Vi | 104s | 2.79 | warmup_match |
| 746197 | 2023-06-10 | tournament | Roast N Ghost | Don't Die Vi | 49s | 2.33 | warmup_match |
| 746202 | 2023-06-10 | tournament | Roast N Ghost | Don't Die Vi | 45s | 2.42 | warmup_match |
| 746206 | 2023-06-10 | tournament | Roast N Ghost | Don't Die Vi | 104s | 2.93 | warmup_match |
| 748736 | 2023-06-11 | tournament | One away from famine | Flower Power 🌻💪 | 49s | 0.00 | no_gates |
| 760964 | 2023-06-23 | partial | Homer Simpson | Black Eyed Bees |  |  | over_score |
| 761135 | 2023-06-23 | partial | Homer Simpson | Flythagorean Theorem |  |  | over_score |
| 765078 | 2023-06-26 | hm |  |  | 56s | 0.00 | no_gates |
| 791337 | 2023-07-13 | tournament | Bodacious Brethren | Oops All Berries | 111s | 0.00 | no_gates |
| 791347 | 2023-07-13 | tournament | Bodacious Brethren | Oops All Berries | 283s | 0.00 | no_gates |
| 791355 | 2023-07-13 | tournament | Bodacious Brethren | Oops All Berries | 176s | 0.00 | no_gates |
| 791445 | 2023-07-13 | tournament | Bodacious Brethren | Oops All Berries | 126s | 0.00 | no_gates |
| 791451 | 2023-07-13 | tournament | Bodacious Brethren | Oops All Berries | 98s | 0.00 | no_gates |
| 801201 | 2023-07-20 | partial | 𓃼 | Casual Squad |  |  | over_score |
| 813488 | 2023-07-30 | tournament | Lev's Team | Ben's Team |  |  | over_score |
| 813525 | 2023-07-30 | tournament | Abby's Team | Ty's Team | 45s | 0.00 | no_gates over_score |
| 813587 | 2023-07-30 | tournament | Heriberto's Team | Ty's Team | 51s | 1.48 | over_score |
| 813875 | 2023-07-30 | partial | Cesar's Team | Dr00's Team |  |  | over_score |
| 818535 | 2023-08-05 | tournament | Heart Fullmetal | Poundcake |  |  | over_score |
| 830684 | 2023-08-13 | tournament | Boo Bees | Bee G's | 87s | 0.00 | no_gates |
| 841233 | 2023-08-25 | partial | Boo Bees | Queen Quartet |  |  | over_score |
| 849320 | 2023-09-02 | partial | Daisy Deathwish | Gillotine Grace |  |  | over_score |
| 866023 | 2023-09-17 | hm | Boo Bees | Bee G's | 72s | 1.86 | over_score |
| 866308 | 2023-09-18 | hm |  |  | 53s | 0.00 | no_gates |
| 881571 | 2023-10-02 | hm |  |  | 48s | 0.00 | no_gates |
| 894644 | 2023-10-15 | hm | Bee G's | Show Me The Honey | 155s | 2.73 | over_score |
| 894874 | 2023-10-16 | hm |  |  | 49s | 0.00 | no_gates |
| 898123 | 2023-10-21 | hm |  |  | 13s | 0.00 | no_gates |
| 898229 | 2023-10-21 | hm |  |  | 8s | 0.00 | no_gates |
| 905357 | 2023-10-31 | hm |  |  | 108s | 0.00 | no_gates |
| 908005 | 2023-11-04 | tournament | GRIMora | Jo Rouge | 62s | 0.00 | no_gates |
| 918526 | 2023-11-11 | tournament | Trash Bandicoot 2: Skip-Tech Strikes Back | 🐧 Feathers McGraw 🐔 | 60s | 0.00 | no_gates |
| 918569 | 2023-11-11 | tournament | SCAMS | Salty Beavers 🧂 🦫 | 49s | 0.00 | no_gates |
| 1115926 | 2024-01-31 | hm |  |  | 16s | 0.00 | no_gates |
| 1117797 | 2024-02-03 | hm |  |  | 53s | 0.00 | no_gates |
| 1148952 | 2024-03-04 | hm | Show Me the Honey | Bee Kind Rewind | 58s | 0.00 | no_gates |
| 1174576 | 2024-03-29 | tournament | Guido | Kelon | 54s | 0.00 | no_gates |
| 1174598 | 2024-03-29 | partial | Joshua | Richard |  |  | warmup_match |
| 1174601 | 2024-03-29 | partial | Joshua | Richard |  |  | warmup_match |
| 1174602 | 2024-03-29 | partial | Joshua | Richard |  |  | warmup_match |
| 1174606 | 2024-03-29 | partial | Joshua | Richard |  |  | warmup_match |
| 1174608 | 2024-03-29 | partial | Joshua | Richard |  |  | warmup_match |
| 1182319 | 2024-04-06 | hm | UKillLele | Wheelameana Strikesfear | 101s | 0.00 | no_gates |
| 1183740 | 2024-04-06 | partial | Pigeon Rats ReMiX | O Brother, Paul Blart Thou |  |  | over_score |
| 1183826 | 2024-04-06 | tournament | DIE MF | Sweet Heat | 31s | 0.00 | no_gates |
| 1210532 | 2024-05-05 | partial | Bee Kind Rewind | Show Me the Honey |  |  | warmup_match |
| 1210552 | 2024-05-05 | partial | Bee Kind Rewind | Show Me the Honey |  |  | warmup_match |
| 1210557 | 2024-05-05 | partial | Bee Kind Rewind | Show Me the Honey |  |  | warmup_match |
| 1210561 | 2024-05-05 | partial | Bee Kind Rewind | Show Me the Honey |  |  | warmup_match |
| 1220589 | 2024-05-18 | tournament | The Carpal Tunnel of Love | Will The Real Slim J-team Please Form Up? | 19s | 0.00 | no_gates |
| 1252270 | 2024-06-22 | tournament | Wenchwarmers | Dangerous Knights Crew | 63s | 0.00 | no_gates |
| 1288223 | 2024-07-27 | tournament | Dr00's Team | Robe Guy's Team | 203s | 2.77 | over_score |
| 1288232 | 2024-07-27 | tournament | Hogan's Team | Imandra's Team | 63s | 0.00 | no_gates |
| 1290449 | 2024-07-28 | partial | Kevin's Team | Coppola's Team |  |  | over_score |
| 1290658 | 2024-07-28 | tournament | Ryan's Team | Robe Guy's Team | 80s | 1.35 | over_score |
| 1290739 | 2024-07-29 | tournament | Elyse's Team | Ryan's Team | 61s | 2.33 | over_score |
| 1290740 | 2024-07-29 | tournament | Krispy's Team | Dylan Lee's Team | 53s | 0.00 | no_gates over_score |
| 1290760 | 2024-07-29 | tournament | Elyse's Team | Ryan's Team | 82s | 0.00 | no_gates |
| 1303980 | 2024-08-10 | tournament | Yeehawdouken | The DripSticks | 65s | 0.00 | no_gates |
| 1303983 | 2024-08-10 | tournament | Yeehawdouken | The DripSticks | 27s | 0.00 | no_gates |
| 1303987 | 2024-08-10 | tournament | Yeehawdouken | The DripSticks | 48s | 0.00 | no_gates |
| 1303990 | 2024-08-10 | tournament | Yeehawdouken | The DripSticks | 22s | 0.00 | no_gates |
| 1303996 | 2024-08-10 | tournament | Yeehawdouken | The DripSticks | 21s | 0.00 | no_gates |
| 1303997 | 2024-08-10 | tournament | Yeehawdouken | The DripSticks | 60s | 0.00 | no_gates |
| 1304025 | 2024-08-11 | tournament | Yeehawdouken | The DripSticks | 66s | 0.00 | no_gates |
| 1306279 | 2024-08-12 | partial | From Dusk Map til Dawn | Show Me the Honey |  |  | over_score |
| 1315610 | 2024-08-24 | tournament | Incornito | Kid Friendly Mugging | 58s | 0.00 | no_gates |
| 1328716 | 2024-09-07 | tournament | New cake recipe | New York Dolls | 66s | 2.74 | over_score |
| 1355233 | 2024-10-12 | partial | (BILLY) AH GEEZ, YOU GOT THE STINK LINES AND EVERYTHING | (RICHARD) KQ UN | 40s | 0.00 | no_gates |
| 1355409 | 2024-10-12 | tournament | (SEB) GO BIRDS | (ABBY) YOU MAY NOT BE THE COOLEST PERSON HERE | 41s | 0.08 | no_gates |
| 1368800 | 2024-10-27 | tournament | Absolutely Stinky Winky Monkey | New York Dolls | 168s | 2.65 | over_score |
| 1403318 | 2024-12-15 | tournament | Saved by the Mell | KQ STOLE MY KIDNEY | 35s | 0.00 | no_gates |
| 1425850 | 2025-01-15 | tournament | Richard S | Stephen | 81s | 1.34 | warmup_match |
| 1425853 | 2025-01-15 | tournament | Richard S | Stephen | 466s | 2.96 | warmup_match |
| 1425860 | 2025-01-15 | tournament | Richard S | Stephen | 213s | 2.94 | warmup_match |
| 1430015 | 2025-01-20 | tournament | The Honey Drippers | Luscious Lockouts | 49s | 0.00 | no_gates over_score |
| 1461315 | 2025-02-22 | tournament | Gulf of [ ] | MUSTAAAAARD | 52s | 0.26 | over_score |
| 1461375 | 2025-02-22 | hm | Deny, Defend, Depose | KNEE CHOMP OVERDRIVE | 67s | 1.92 | over_score |
| 1463403 | 2025-02-23 | hm | KNEE CHOMP OVERDRIVE | Get Your Ham-on That Snail! | 472s | 2.92 | over_score |
| 1463438 | 2025-02-23 | tournament | KNEE CHOMP OVERDRIVE | Get Your Ham-on That Snail! | 474s | 0.00 | no_gates |
| 1485029 | 2025-03-18 | hm |  |  | 8s | 0.00 | no_gates |
| 1494138 | 2025-03-29 | tournament | With Hives Wide Open | 👗 Say Dress to the Jess 👗 | 45s | 0.00 | no_gates |
| 1497253 | 2025-04-02 | tournament | Stephen | Captain Eric | 50s | 0.62 | over_score |
| 1508020 | 2025-04-19 | tournament | Tutu | Vishus$amiLishus | 52s | 0.00 | no_gates |
| 1511833 | 2025-04-25 | tournament | Tom's Team | Mikio's Team | 59s | 0.00 | no_gates |
| 1521332 | 2025-05-10 | partial | Team 9 From Outer Space | Baby Bottle Pops |  |  | warmup_match |
| 1521334 | 2025-05-10 | partial | Team 9 From Outer Space | Baby Bottle Pops |  |  | warmup_match |
| 1521338 | 2025-05-10 | partial | Team 9 From Outer Space | Baby Bottle Pops |  |  | warmup_match |
| 1521358 | 2025-05-10 | tournament | MotherJeffers | BUT MOooOoOOOM | 91s | 2.50 | warmup_match |
| 1521363 | 2025-05-10 | tournament | MotherJeffers | BUT MOooOoOOOM | 144s | 2.60 | warmup_match |
| 1521370 | 2025-05-11 | tournament | MotherJeffers | BUT MOooOoOOOM | 97s | 2.93 | warmup_match |
| 1530392 | 2025-05-24 | tournament | Big Brick Energy | Everythian is Awesome | 18s | 0.00 | no_gates |
| 1531932 | 2025-05-25 | tournament | Spar Wars: A New Pope | Dice Guys | 141s | 2.81 | warmup_match |
| 1531935 | 2025-05-25 | tournament | Spar Wars: A New Pope | Dice Guys | 185s | 2.75 | warmup_match |
| 1531942 | 2025-05-25 | tournament | Spar Wars: A New Pope | Dice Guys | 48s | 2.92 | warmup_match |
| 1579423 | 2025-06-28 | tournament | Intershellar | disco mods | 49s | 1.21 | over_score |
| 1579642 | 2025-06-28 | tournament | Gaijin Storm | 🎶 MDE: Defiant Jazz 🎶 | 74s | 0.00 | no_gates over_score |
| 1581449 | 2025-06-29 | tournament | Planet Doofus | disco mods | 61s | 0.50 | over_score |
| 1581459 | 2025-06-29 | tournament | Gaijin Storm | Alex, Alex, Alex, Alex, and Associates | 93s | 2.30 | over_score |
| 1591237 | 2025-07-14 | tournament | Hive Five | Boo Bees | 14s | 0.00 | no_gates |
| 1620043 | 2025-08-17 | hm | Pollen Count | Refried Bees | 285s | 2.63 | warmup_match |
| 1620050 | 2025-08-18 | hm | Pollen Count | Refried Bees | 369s | 2.77 | warmup_match |
| 1620059 | 2025-08-18 | hm | Pollen Count | Refried Bees | 129s | 2.72 | warmup_match |
| 1620065 | 2025-08-18 | hm | Pollen Count | Refried Bees | 86s | 2.46 | warmup_match |
| 1623883 | 2025-08-24 | tournament | Mordecai and the Rigbees | Life Insurance | 49s | 0.00 | no_gates |
| 1623901 | 2025-08-24 | tournament | Tappy to Bee Here | Mordecai and the Rigbees | 80s | 2.49 | over_score |
| 1640724 | 2025-09-13 | tournament | 5 Beez In a Trench Coat | 🥒🎉🏠 | 44s | 0.00 | no_gates over_score |
| 1640754 | 2025-09-13 | tournament | Bees? In THIS Economy?! | Oops! All Queens | 51s | 0.66 | over_score |
| 1665743 | 2025-10-18 | tournament | No Children on Surface | Buzzkills | 45s | 1.63 | over_score |
| 1665744 | 2025-10-18 | tournament | Welcome to the Bumble | Meowdy | 70s | 2.93 | over_score |
| 1733675 | 2026-02-08 | partial | Dëath From Above | From Dusk Map Til Dawn |  |  | over_score |
| 1741388 | 2026-02-21 | tournament | Legion of BOOM | All Catgirls Are Baddies | 54s | 0.24 | no_gates over_score |
| 1760044 | 2026-03-17 | tournament | Guest | Guest | 49s | 0.00 | no_gates |
| 1760051 | 2026-03-17 | tournament | Guest | Guest | 45s | 0.00 | no_gates |
| 1760056 | 2026-03-17 | tournament | Guest | Guest | 54s | 0.00 | no_gates |
| 1760057 | 2026-03-17 | tournament | Guest | Guest | 59s | 0.00 | no_gates |
| 1760198 | 2026-03-18 | partial | Jon | Joshua S |  |  | over_score |
| 1764799 | 2026-03-22 | tournament | Seattle | Green Is Not a Creative Color | 199s | 0.81 | over_score |
| 1782797 | 2026-04-18 | tournament | FCC | Respectable 2-2 |  |  | over_score |
| 1782863 | 2026-04-18 | tournament | The Going Berry  | Bae Bees | 20s | 0.00 | no_gates over_score |
| 1791451 | 2026-05-02 | tournament | They Did WHAT With Those Berries? | Queer Hive for the Straight Guy | 57s | 0.83 | over_score |
| 1791716 | 2026-05-02 | tournament | Queer Hive for the Straight Guy | You tellin' me this whole nation is poly? | 49s | 0.63 | over_score |
| 1825887 | 2026-07-05 | tournament | Pollen Count | Battlehive Apis | 14s | 0.00 | no_gates |
| 1825889 | 2026-07-05 | tournament | Pollen Count | Battlehive Apis | 14s | 0.00 | no_gates |
| 1825890 | 2026-07-05 | tournament | Pollen Count | Battlehive Apis | 14s | 0.00 | no_gates |
| 1825891 | 2026-07-05 | tournament | Pollen Count | Battlehive Apis | 14s | 0.00 | no_gates |
| 1842000 | 2026-08-01 | hm | Elyse's Team | Dan's Team | 174s | 2.79 | warmup_match |
| 1842007 | 2026-08-01 | hm | Elyse's Team | Dan's Team | 76s | 2.83 | warmup_match |
| 1842017 | 2026-08-02 | hm | Elyse's Team | Dan's Team | 214s | 2.89 | warmup_match |
| 1842029 | 2026-08-02 | hm | Elyse's Team | Dan's Team | 205s | 2.98 | warmup_match |
| 1850833 | 2026-08-15 | tournament | Er | 9MU | 43s | 0.13 | no_gates over_score |
| 1867092 | 2026-08-30 | tournament | FRAUDS | beez nutz bee goonin | 52s | 0.95 | over_score |
| 1867096 | 2026-08-30 | tournament | Slim Jim | Pixel Prowlers | 51s | 0.96 | over_score |
| 1901753 | 2026-11-08 | tournament | [Tone: Alyssa] Thank Youuu | Phrog Parasite | 38s | 0.08 | no_gates |
| 1902123 | 2026-11-08 | tournament | CENT'M to Earth | Dice Age | 97s | 2.73 | over_score |
| 1903294 | 2026-11-08 | tournament | Kill Dill: Vol. 2 | Phrog Parasite | 206s | 2.92 | warmup_match |
| 1903298 | 2026-11-08 | tournament | Kill Dill: Vol. 2 | Phrog Parasite | 67s | 2.63 | warmup_match |
| 1903300 | 2026-11-08 | tournament | Kill Dill: Vol. 2 | Phrog Parasite | 348s | 2.97 | warmup_match |
| 1903306 | 2026-11-08 | tournament | Kill Dill: Vol. 2 | Phrog Parasite | 181s | 2.94 | warmup_match |
| 1903311 | 2026-11-08 | tournament | Kill Dill: Vol. 2 | Phrog Parasite | 132s | 2.62 | warmup_match |
| 1903444 | 2026-11-09 | tournament | Dice Age | Red Queen Hypothesis | 63s | 0.00 | no_gates over_score |
