# Suspicious possible aliases

Pairs of ids that never played in one game but have similar names and share teammates (`scripts/alias_suspects.py`). Name: 1 = same name, 0.9 = one name extends the other, else spelling similarity. Teammates and cabinets: cosine similarity of who each played with and where. A confirmed pair of HiveMind accounts goes in `data/account_merges.csv`; an old-sheet name goes in `data/legacy_link_overrides.csv`; two different people go in `data/alias_not_same.csv` (id_a,id_b,note).

## Old-sheet names (2016-2020) that may be a HiveMind player (25)

The old sheet's id is the unlinked name; its teammates are the old teammates who were linked.

| Id | Games | Dates | Id | Games | Dates | Names matched | Name | Teammates | Cabinets | Shared teammates |
|---|---|---|---|---|---|---|---|---|---|---|
| Jen Wallace (old sheets, CHA) | 56 | 2018-11-17..2019-07-01 | Jen C #1149 | 145 | 2018-10-21..2026-04-04 | jen wallace / jen | 0.90 | 0.39 | – | Micah, Christop Corley, Amanda Norris |
| Showtime (Michael F) (old sheets, SFL) | 26 | 2020-02-08..2020-02-09 | Michael Floyd #647 | 149 | 2019-02-09..2025-09-29 | showtime / showtime | 1.00 | 0.30 | – | MasterJoe, Richard Van |
| Scott Wilkewitz (old sheets, SF) | 262 | 2017-06-24..2020-02-02 | notthisone #427 | 107 | 2022-07-12..2023-06-12 | scott wilkewitz / scott | 0.90 | 0.32 | – | Sam, Brian Lee, steve h |
| Anthony Paredes (old sheets, NYC) | 342 | 2016-08-13..2019-07-01 | Anthony #583 | 13 | 2018-08-26..2018-08-26 | anthony paredes / anthony | 0.90 | 0.29 | – | BerryInn, Drew Sandquist |
| Scott Wilkewitz (old sheets, SF) | 262 | 2017-06-24..2020-02-02 | Scott #1072 | 285 | 2023-09-23..2025-08-10 | scott wilkewitz / scott | 0.90 | 0.25 | – | Felix Yuan, Sam, steve h |
| Spencer Kern (old sheets, CIN) | 151 | 2016-08-13..2019-10-12 | Spencer #1077 | 243 | 2016-11-05..2026-11-08 | spencer kern / spencer | 0.90 | 0.25 | – | LingLing, Megan Stetz, Andrew Quang |
| Anthony Sancer (old sheets, NYC) | 15 | 2017-05-13..2017-05-13 | Anthony #583 | 13 | 2018-08-26..2018-08-26 | anthony sancer / anthony | 0.90 | 0.25 | – | BerryInn |
| Anthony Paredes (old sheets, NYC) | 342 | 2016-08-13..2019-07-01 | Anthony #588 | 40 | 2022-08-24..2026-01-03 | anthony paredes / anthony | 0.90 | 0.25 | – | BerryInn, Drew Sandquist, DAPH |
| Alex Meester (old sheets, MPLS) | 235 | 2017-10-06..2019-04-21 | Alexander Lee #1333 | 34 | 2023-08-26..2023-08-27 | alex meester / alex | 0.90 | 0.24 | – | EgoDeath, Bombshell |
| Imandra McKenzie (old sheets, PDX) | 388 | 2016-03-20..2019-10-12 | Imandra 💋🖕 #163 | 8525 | 2022-04-30..2026-11-16 | imandra mckenzie / imandra | 0.90 | 0.23 | – | Dylan Lee ⭐️, Javan, ռǟȶɦǟռ |
| Michael Ohr (old sheets, DC) | 25 | 2019-02-23..2019-09-07 | Michael #119 | 145 | 2019-04-27..2024-12-14 | michael ohr / michael | 0.90 | 0.22 | – | David, Brad Senft, Dominic Pham |
| Matt Anderson (old sheets, CHA) | 59 | 2018-11-17..2019-10-12 | Matthew Anderson #912 | 71 | 2018-04-14..2023-05-28 | matt anderson / matthew anderson | 0.89 | 0.22 | – | Chase, Camille Cass, Micah |
| Mike Stack (old sheets, KC) | 24 | 2016-11-05..2016-11-06 | Mike #555 | 50 | 2022-08-14..2026-08-03 | mike stack / mike | 0.90 | 0.21 | – | Billy |
| Anthony Sancer (old sheets, NYC) | 15 | 2017-05-13..2017-05-13 | Anthony #588 | 40 | 2022-08-24..2026-01-03 | anthony sancer / anthony | 0.90 | 0.20 | – | BerryInn |
| Kendra Kop (old sheets, SF) | 63 | 2019-10-11..2020-02-02 | Kendra (DamFoxy) #696 | 15 | 2022-09-24..2022-09-25 | kendra kop / kendra | 0.90 | 0.20 | – | Dotson  |
| Mat Herring (old sheets, PDX) | 327 | 2016-03-20..2019-09-02 | Mat #1399 | 695 | 2023-09-18..2026-10-19 | mat herring / mat | 0.90 | 0.19 | – | Bakonfat, Johnmark, Javan |
| Shawn Matthew (old sheets, MPLS) | 39 | 2018-08-26..2019-08-27 | Shawn Masog #576 | 291 | 2017-10-06..2026-10-25 | shawn matthew / shawn m | 0.90 | 0.18 | – | EgoDeath, Bombshell, BerryInn |
| Bert Wierenga (old sheets, CHI) | 215 | 2017-06-24..2019-10-12 | Bert #1040 | 16 | 2023-06-10..2023-06-11 | bert wierenga / bert | 0.90 | 0.18 | – | Christina Norton |
| Imandra McKenzie (old sheets, PDX) | 388 | 2016-03-20..2019-10-12 | Mel B #265 | 5231 | 2022-06-20..2026-12-01 | imandra mckenzie / imandra | 0.90 | 0.17 | – | Johnmark, Javan, Dylan Lee ⭐️ |
| Gabby - SFL (old sheets, SFL) | 11 | 2020-02-08..2020-02-08 | Gabby #340 | 9 | 2022-06-24..2023-08-20 | gabby sfl / gabby | 0.90 | 0.17 | – | Joe P |
| Jason Galginaitis (old sheets, PDX) | 237 | 2018-03-24..2020-02-02 | Jason G #166 | 7516 | 2022-06-15..2026-12-01 | jason galginaitis / jason g | 0.90 | 0.17 | – | Nick, Matt A, Ara |
| Chris Cads (old sheets, CHI) | 28 | 2017-10-06..2017-10-07 | Xtos #281 | 75 | 2023-05-27..2026-11-08 | chris cads / chris | 0.90 | 0.16 | – | josheklow |
| Nick Valentine (old sheets, MPLS) | 133 | 2017-10-06..2019-10-12 | Nick #602 | 49 | 2022-08-27..2022-08-28 | nick valentine / nick | 0.90 | 0.15 | – | Arde, Ryan R |
| Ben Oztaly (old sheets, SF) | 62 | 2019-10-11..2020-02-02 | Ben #71 | 98 | 2020-02-18..2022-09-27 | ben oztaly / ben | 0.90 | 0.15 | – | Dotson , Matthew 🐶 |
| Katie Rhodes (old sheets, CHI) | 240 | 2016-08-13..2019-10-12 | kissin k80 #255 | 569 | 2022-08-25..2026-11-08 | katie rhodes / katie | 0.90 | 0.15 | – | 🦨 nickyD 🦨, Toshi, Rachel |

## HiveMind accounts that may be one person (71)

| Id | Games | Dates | Id | Games | Dates | Names matched | Name | Teammates | Cabinets | Shared teammates |
|---|---|---|---|---|---|---|---|---|---|---|
| Sauce #595 | 131 | 2022-09-07..2023-03-01 | Sauce #700 | 15 | 2022-09-28..2023-01-25 | sauce / sauce | 1.00 | 0.68 | 1.00 | -3000000000062, Scatter, Clos2u |
| Beez Nuts #982 | 864 | 2023-04-23..2026-06-28 | BecominSomthin #1635 | 281 | 2024-03-04..2026-08-30 | beez nuts / beez nuts | 1.00 | 0.65 | 0.62 | DeGlom Spplomberbat, -3000000000039, Nathan Kasten |
| Kelon #1148 | 201 | 2023-05-28..2025-03-12 | Kelon #1469 | 493 | 2023-11-13..2024-08-26 | kelon / kelon | 1.00 | 0.64 | 0.81 | -3000000000039, -3000000000040, -3000000000048 |
| Scott Trottier #625 | 47 | 2022-08-31..2023-02-14 | Scott #669 | 49 | 2022-09-14..2023-01-25 | scott trottier / scott | 0.90 | 0.66 | 1.00 | -3000000000062, Michael Biondi, SuperSic |
| Hope #573 | 240 | 2022-08-21..2025-05-25 | Hope #747 | 164 | 2024-08-24..2026-11-08 | hope / hope | 1.00 | 0.58 | 0.04 | Chloe, Cece, Maya-chan |
| Orlando #1904 | 10 | 2024-01-27..2025-02-22 | Landooo #2297 | 19 | 2025-02-22..2025-02-23 | orlando / orlando | 1.00 | 0.58 | 1.00 | Wallace, Heather, Alec |
| Seth 🐝🐻 #1009 | 398 | 2023-08-14..2023-10-24 | seth :) #3300 | 134 | 2026-09-08..2026-12-01 | seth / seth | 1.00 | 0.57 | 0.95 | -3000000000026, Kevin J 🩺, Imandra 💋🖕 |
| Richard [SEA] #316 | 586 | 2019-08-31..2026-08-02 | 🦁 Richard 🦁 #526 | 401 | 2022-08-10..2025-10-31 | richard / richard | 1.00 | 0.54 | 0.18 | Cat, Bennett, -3000000000058 |
| Liam #378 | 132 | 2022-06-27..2025-09-15 | Dino nuggies #858 | 794 | 2023-04-08..2025-02-17 | liam / liam | 1.00 | 0.53 | 0.84 | -3000000000039, Virginia, OppoT@co |
| Voltron #2129 | 168 | 2024-11-09..2025-06-12 | Voltron 2 #2575 | 11 | 2025-08-30..2026-08-15 | voltron / voltron 2 | 0.90 | 0.56 | 1.00 | -3000000000028, sparrow, Uwuuuilovekittiesss |
| Jason #819 | 52 | 2023-12-08..2024-02-25 | Jason #887 | 372 | 2023-02-25..2026-04-20 | jason / jason | 1.00 | 0.46 | 0.84 | -3000000000013, Amanda Lee, Q™️ |
| Connor #258 | 1091 | 2019-04-20..2025-08-10 | Connor #2292 | 529 | 2025-01-16..2026-11-08 | connor / connor | 1.00 | 0.43 | 0.52 | BerryInn, -3000000000028, Arde |
| notthisone #427 | 107 | 2022-07-12..2023-06-12 | Scott #1072 | 285 | 2023-09-23..2025-08-10 | scott / scott | 1.00 | 0.42 | 0.65 | BrianM, steve h, Sam |
| Sam🦑 #1358 | 104 | 2023-08-22..2023-11-21 | Sam #1986 | 3 | 2024-09-23..2024-09-23 | sam / sam | 1.00 | 0.42 | 0.93 | -3000000000026, Mikio 🫧, Imandra 💋🖕 |
| Precious #365 | 62 | 2022-06-26..2022-10-21 | Precious #1079 | 144 | 2023-06-10..2026-02-22 | precious / precious | 1.00 | 0.40 | 0.99 | -3000000000013, MasterJoe, dammitmalloy |
| XanaBanana #1317 | 561 | 2024-11-18..2026-07-12 | XanaBanana #2127 | 13 | 2025-10-18..2025-10-18 | xanabanana / xanabanana | 1.00 | 0.39 | 0.85 | Rennbuck, Fritz, Randmman13 |
| Anthony #583 | 13 | 2018-08-26..2018-08-26 | Anthony #588 | 40 | 2022-08-24..2026-01-03 | anthony / anthony | 1.00 | 0.37 | 0.00 | BerryInn, Drew Sandquist |
| cascade #524 | 49 | 2022-09-07..2022-09-22 | Cascade #525 | 103 | 2023-01-04..2023-03-01 | cascade / cascade | 1.00 | 0.37 | 1.00 | -3000000000062, ChrisMiller!!!, Beer Bee |
| Maria #1157 | 50 | 2023-11-04..2024-12-09 | KQMaria #2153 | 8 | 2024-12-07..2024-12-07 | kq maria / kqmaria | 1.00 | 0.37 | 1.00 | St. Nic, CJ CJ, Jerm |
| CayP #600 | 297 | 2022-08-29..2026-10-25 | CayP #1085 | 4 | 2023-06-10..2023-06-10 | cayp / cayp | 1.00 | 0.36 | 0.04 | Chloe, Claire, Maya-chan |
| Robyn #479 | 47 | 2022-07-28..2023-08-06 | Alexander 🏳️‍⚧️🦝🏳️‍🌈🐼 #781 | 390 | 2022-11-26..2026-08-02 | robyn / robyn | 1.00 | 0.35 | 0.30 | -3000000000070, ✨Abby 🌈🦄🧜‍♀️, Alex Hogan |
| Huge Beenis #1570 | 1379 | 2024-01-26..2026-10-25 | FrankTheTank #2465 | 36 | 2025-04-04..2025-07-07 | frank / frankthetank | 0.90 | 0.38 | 0.70 | -3000000000042, Chris Delp, CaptTightpants |
| Justin J. #876 | 26 | 2023-02-14..2023-02-14 | Justin #1321 | 23 | 2023-08-08..2023-09-05 | justin j / justin | 0.90 | 0.38 | 1.00 | -3000000000026, Imandra 💋🖕 |
| Phia #1887 | 46 | 2025-02-22..2026-11-08 | Phia #1890 | 136 | 2024-08-24..2026-05-03 | phia / phia | 1.00 | 0.33 | 0.06 | Alex Hogan, JJ, NoBubblegum |
| Chris Preisinger #14 | 302 | 2019-02-23..2026-05-03 | ChrisJ #1628 | 3 | 2024-09-26..2024-09-26 | chris / chrisj | 0.90 | 0.36 | 0.19 | ✨Abby 🌈🦄🧜‍♀️, Dom Pham, Sejo |
| Josh2Fingerz #230 | 152 | 2023-03-25..2026-02-22 | Josh #1804 | 338 | 2019-10-11..2026-04-04 | joshy2fingerz / josh | 0.90 | 0.35 | 0.80 | Jay, -3000000000036, Jacobee 🐝⚔️ |
| Jason H #1885 | 131 | 2019-07-28..2025-12-02 | Yayson #2323 | 31 | 2025-08-05..2025-10-07 | yayson / yayson | 1.00 | 0.31 | 0.96 | Jason G, Kevin J 🩺, Bueno |
| Sean C #45 | 27 | 2020-01-23..2020-01-30 | Sean Creel #121 | 202 | 2019-02-23..2024-12-14 | sean c / sean c | 1.00 | 0.30 | 0.00 | Sejo, ✨Abby 🌈🦄🧜‍♀️, Todd |
| steve h #73 | 798 | 2016-11-05..2026-09-28 | Steven Bee #109 | 9 | 2020-03-05..2020-03-05 | steve / steven bee | 0.90 | 0.33 | 0.00 | Felix Yuan, Sam, Jess ⚽️🥰 |
| David t #126 | 216 | 2021-10-23..2022-04-28 | David #715 | 56 | 2019-02-23..2024-02-22 | david / david | 1.00 | 0.27 | 0.00 | ✨Abby 🌈🦄🧜‍♀️, Michael, Chris Preisinger |
| Bobby Hutter [CLT] #1155 | 55 | 2025-02-22..2025-04-13 | Bobby Hutter #1709 | 291 | 2017-05-13..2025-07-27 | bobby hutter / bobby hutter | 1.00 | 0.27 | 0.00 | Krispy, TJ, Griner |
| Eric #1080 | 108 | 2023-05-27..2024-12-16 | Eric (KBS) #2510 | 66 | 2025-05-26..2026-05-25 | eric / eric | 1.00 | 0.26 | 0.55 | -3000000000059, Omaha Paulie E, Harambearto |
| Chacko #390 | 1684 | 2016-11-05..2026-11-16 | Chacko #825 | 73 | 2023-06-10..2024-05-19 | chacko / chacko | 1.00 | 0.24 | 0.36 | Mel B, Lev, Gab |
| Dan Steele #193 | 60 | 2022-03-03..2025-01-02 | Dan #1434 | 4 | 2024-02-22..2024-02-22 | dan / dan | 1.00 | 0.24 | 0.67 | -3000000000070 |
| Jon #1314 | 91 | 2023-08-05..2026-10-25 | John #2732 | 63 | 2025-09-05..2025-09-12 | jon / john | 0.86 | 0.27 | 0.19 | Spoom, Hondrakar the Emberhand LMT, CaptTightpants |
| David Boring #2968 | 12 | 2026-10-06..2026-10-06 | David #3029 | 20 | 2026-03-21..2026-03-22 | david is boring / david | 0.90 | 0.25 | 0.00 | Mel B |
| Shake n’ Blake #652 | 229 | 2022-09-11..2024-05-19 | Allie #2738 | 177 | 2025-04-19..2026-11-08 | alli / allie | 0.90 | 0.25 | 0.32 | Imandra 💋🖕, ㊙️ DRay 😪, ᒋohnny |
| Austin #691 | 1082 | 2017-05-13..2026-11-08 | Justin J. #876 | 26 | 2023-02-14..2023-02-14 | justin / justin j | 0.90 | 0.25 | 0.28 | Tressa✌️🙃🖤, -3000000000026, Mel B |
| Sean #504 | 1402 | 2018-10-20..2025-09-14 | ~SEA Tim #836 | 49 | 2018-10-20..2023-01-27 | sea / sea tim | 0.90 | 0.25 | 0.10 | Toshi, Laboop, -3000000000057 |
| Jason #887 | 372 | 2023-02-25..2026-04-20 | Jason #1452 | 27 | 2023-11-04..2023-11-05 | jason / jason | 1.00 | 0.21 | 0.50 | -3000000000036, ShipWash, BerryInn |
| Monopoli #506 | 1155 | 2018-06-23..2026-05-24 | Kevin O #2408 | 444 | 2025-02-04..2026-11-24 | kevin / kevin o | 0.90 | 0.22 | 0.30 | -3000000000026, Lex 🤘💀, Tressa✌️🙃🖤 |
| Xtos #281 | 75 | 2023-05-27..2026-11-08 | ChrisJ #1628 | 3 | 2024-09-26..2024-09-26 | chris / chrisj | 0.90 | 0.22 | 0.00 | Sejo, ✨Abby 🌈🦄🧜‍♀️ |
| Peter #89 | 149 | 2017-05-13..2025-10-04 | Pete The Heat #520 | 233 | 2022-08-07..2026-01-03 | peter williams / pete | 0.90 | 0.22 | 0.64 | -3000000000029, tyler13, Gino |
| Naplebuzz #739 | 38 | 2022-10-23..2023-08-27 | Nate #850 | 166 | 2019-04-20..2025-04-06 | nate / nate | 1.00 | 0.19 | 0.00 | Snek, Ryan Vile, ✨Abby 🌈🦄🧜‍♀️ |
| Alex #389 | 97 | 2019-10-11..2024-12-14 | Wander #2897 | 39 | 2026-02-17..2026-11-21 | alex / alex ander | 0.90 | 0.21 | 0.48 | MasterJoe, -3000000000013, Jabin |
| David Boring #755 | 196 | 2024-08-06..2026-07-20 | David #1112 | 1088 | 2016-11-04..2026-11-09 | david boring / david | 0.90 | 0.21 | 0.15 | -3000000000026, Ronnie, Bueno |
| Todd #12 | 1526 | 2019-04-27..2026-11-08 | Todd #236 | 11 | 2024-08-24..2024-08-25 | todd / todd | 1.00 | 0.19 | 0.04 | Dom Pham, 👁️👄👁️Heather T, Taylor Christ |
| Caroline #968 | 443 | 2023-03-25..2026-10-18 | CAD90 #1941 | 170 | 2024-08-24..2026-10-31 | caroline / caroline | 1.00 | 0.19 | 0.43 | -3000000000102, Lev, Omaha Paulie E |
| Nick Bee #149 | 13 | 2021-12-02..2023-08-27 | Nick #602 | 49 | 2022-08-27..2022-08-28 | nick bee / nick | 0.90 | 0.21 | 0.37 | Arde, -3000000000028 |
| Austin #691 | 1082 | 2017-05-13..2026-11-08 | Justin #1321 | 23 | 2023-08-08..2023-09-05 | justin / justin | 1.00 | 0.18 | 0.28 | -3000000000026, ռǟȶɦǟռ, Imandra 💋🖕 |
| Jo§h #559 | 497 | 2023-01-16..2026-03-22 | Josh B. #3244 | 34 | 2017-03-04..2026-07-14 | josh / josh boykin | 0.90 | 0.19 | 0.40 | -3000000000026, Imandra 💋🖕, Tom |
| Austin #691 | 1082 | 2017-05-13..2026-11-08 | Austin #821 | 43 | 2023-01-16..2023-02-07 | austin / austin | 1.00 | 0.17 | 0.28 | -3000000000026, Tressa✌️🙃🖤, Johnmark |
| Andy KC #689 | 255 | 2022-09-24..2026-11-08 | Shino 🐝 #1433 | 236 | 2023-10-20..2026-06-22 | andy / andy | 1.00 | 0.17 | 0.44 | -3000000000026, Blue Chris, Imandra 💋🖕 |
| Kendra K #79 | 38 | 2020-02-20..2022-07-16 | Kendra (DamFoxy) #696 | 15 | 2022-09-24..2022-09-25 | kendra k / kendra | 0.90 | 0.18 | 0.35 | Dotson  |
| KEET #544 | 3 | 2024-02-25..2024-02-25 | Keith #1580 | 2085 | 2022-08-13..2026-11-21 | keet / keet | 1.00 | 0.16 | 0.19 | -3000000000013, Von Ghoul, Rosalinda |
| Parker #575 | 596 | 2022-08-21..2026-11-08 | Parker #1048 | 16 | 2026-09-20..2026-10-25 | parker / parker | 1.00 | 0.16 | 0.82 | CayP, LK-Dope, Jay |
| Chris Delp #213 | 5795 | 2022-05-26..2026-11-20 | Chris #1007 | 6 | 2024-08-24..2026-04-29 | chris / chris | 1.00 | 0.16 | 0.16 | Xanther, DairBair, Randmman13 |
| David Henry #315 | 3553 | 2016-11-05..2026-12-01 | David #3029 | 20 | 2026-03-21..2026-03-22 | david / david | 1.00 | 0.16 | 0.00 | Johnmark, Mel B, Asher Toback |
| Kelly V #1067 | 505 | 2022-05-01..2026-11-08 | Kelly #2539 | 32 | 2025-06-03..2025-07-08 | kelly / kelly | 1.00 | 0.16 | 0.57 | -3000000000026, Javan, Kevin J 🩺 |
| Chayan #383 | 5 | 2022-06-27..2022-06-27 | Chayan #2082 | 82 | 2024-10-26..2026-04-19 | chayan / chayan | 1.00 | 0.16 | 0.00 | Stabby McBee |
| SnackMike #532 | 122 | 2018-10-21..2023-10-22 | Mike #1687 | 158 | 2024-07-27..2025-09-14 | mike flanagin / mike | 0.90 | 0.17 | 0.63 | ᒋohnny, -3000000000057, Rachel |
| David Boring #755 | 196 | 2024-08-06..2026-07-20 | David Boring #2968 | 12 | 2026-10-06..2026-10-06 | david boring / david boring | 1.00 | 0.15 | 1.00 | Mel B, Luna, Belle 🦄 |
| Jason Maxwell #906 | 596 | 2018-06-23..2026-04-05 | Jason #1452 | 27 | 2023-11-04..2023-11-05 | jason / jason | 1.00 | 0.15 | 0.46 | Nick Longer, ShipWash, Truett |
| Sam #19 | 1398 | 2017-03-04..2026-11-08 | Sam🦑 #1358 | 104 | 2023-08-22..2023-11-21 | sam / sam | 1.00 | 0.15 | 0.00 | Blue Chris, Jess ⚽️🥰, ㊙️ DRay 😪 |
| Jacobee 🐝⚔️ #206 | 553 | 2020-02-08..2026-04-06 | Jacob #2435 | 37 | 2025-04-12..2025-04-13 | jacobie / jacob | 0.90 | 0.17 | 0.20 | -3000000000102, Jay, Alex Hogan |
| John Dash Morgan #1842 | 3 | 2025-06-25..2025-06-25 | John #2732 | 63 | 2025-09-05..2025-09-12 | john dash morgan / john | 0.90 | 0.17 | 0.00 | Hondrakar the Emberhand LMT |
| callison #1078 | 1495 | 2023-05-08..2026-10-29 | Allie #2738 | 177 | 2025-04-19..2026-11-08 | callie / allie | 0.91 | 0.16 | 0.03 | Kunal, Imandra 💋🖕, Jeff H |
| David Boring #755 | 196 | 2024-08-06..2026-07-20 | David #3029 | 20 | 2026-03-21..2026-03-22 | david boring / david | 0.90 | 0.16 | 0.00 | Johnmark, Mel B |
| Johnmark #275 | 5265 | 2017-08-13..2026-12-01 | John Cook #660 | 104 | 2023-09-23..2025-05-25 | john / john cook | 0.90 | 0.16 | 0.37 | Bakonfat, Tressa✌️🙃🖤, Kevin J 🩺 |
| Ryan H #289 | 1006 | 2020-02-01..2026-11-09 | Ryan Ford #2626 | 7 | 2025-07-25..2025-07-25 | ryan / ryan ford | 0.90 | 0.15 | 0.30 | Bearon Von Buzzhousen, Stehlular, Hondrakar the Emberhand LMT |
| Taylor Christ #153 | 736 | 2018-04-22..2026-11-08 | Taylor Kope #1359 | 89 | 2017-10-06..2026-08-30 | taylor / taylor kope | 0.90 | 0.15 | 0.16 | sarahsmyle, Cobra, Connor |
