# Identity check: one account, several people?

From `scripts/identity_graph.py`. Every rated appearance is a context (1852 HiveMind teams, 852 old-spreadsheet teams, 498 logged-in nights at a cabinet); players sharing a context are linked. Accounts are ranked by how badly their contexts hang together:

- **clash**: on two teams at one tournament, or at home cabinets in two scenes one day.
- **stray**: a context tied by name (not a HiveMind account link) where none of the teammates has played with the account or its teammates elsewhere; **rivals** are similarly named accounts who have played with them.
- **split**: the account's contexts fall into two groups with little linking them (cut = share of link weight crossing), flagged only across scenes or under unlike names.
- **names**: roster names for the account that share no part.

Checked on planted errors: an entry moved to another account with the same first name is flagged (stray or rival) 73% of the time; two real accounts from different scenes merged into one split with cut <= 0.2 about half the time, against ~4% of real accounts (most of which the scene filter drops). Two people from one scene merged into one account are nearly invisible to the graph: only a clash or names would show them.

Tied *via*: `account` HiveMind roster entry linked to the account; `login` logged in; `name` unlinked roster name matched by name and scene; `alias` data/player_aliases.csv; `addition` data/roster_additions.csv; `legacy:*` old-spreadsheet name match.

## Accounts to check (56 scored 1+)

### Chris (#1007, DFW): 6.6
2 contexts; known as chris

- **rival** Assassination City Roller Derby Takeover / UKillLele (2024-08-23, DFW) as 'chris' via name: account knows 0% of 5 teammates (71% within 2 hops); better fits: Chris Delp (#213, DFW) knows 100%
- **rival** Tuesday Taps 91 / KT (2026-04-28, DFW) as 'chris' via name: account knows 0% of 3 teammates (100% within 2 hops); better fits: Chris Delp (#213, DFW) knows 100%

### BerryInn (#608, NYC): 6.1
100 contexts; known as berryinn, maid marian lol, marian, marian wu

- **clash**: two teams at Wonderville February BYOT: Edward 40hands as 'berryinn' (login); Weird Worm as 'marian' (name)
- **clash**: two teams at April 2026 BYOT: 🅱️ as 'marian' (name); 🤜🤛 as 'marian' (name)
- **names**: berryinn | maid marian lol, marian, marian wu

### Jenn (#1515, PDX): 4.0
22 contexts; known as jenn, jenn gilbert

- **rival** February '24 CC / 69 days until 4/20 (2024-02-11, PDX) as 'jenn' via name: account knows 0% of 4 teammates (100% within 2 hops); better fits: Jen B (#756, PDX) knows 75%
- **stray** KQ at GDC 2017 / Whiskey Stick (2017-03-05, SF) as 'jenn gilbert' via legacy:first or last name + scene + 2 teammates, entry scene MAD: account knows 0% of 2 teammates (100% within 2 hops); home PDX

### J (#158, MPLS): 3.9
21 contexts; known as j, j sisk

- **split** (cut 0.07, other scenes, same years)<br>A: 12 (hm8/old4) 2019–2026; CHI 4, MPLS 4, SFL 2; as j sisk ×10, j ×2; via account 8, legacy:full name + scene + 3 teammates 4<br>B: 7 (hm1/old6) 2017–2025; MPLS 2, CHI 2, PDX 2; as j sisk ×7; via legacy:full name + scene + 3 teammates 6, account 1
- **names**: j | j sisk

### Dani (#1844, SFL): 3.5
6 contexts; known as dani

- **stray** HCC Monday Draft / Ram [Dani, Jose, Joyce, Wyatt] (2026-02-23, SFL) as 'dani' via name: account knows 0% of 3 teammates (100% within 2 hops); home JAX; better fits: Von Ghoul (#7, BMOR) knows 67%

### Sam (#247, NYC): 3.4
28 contexts; known as sam, sam beckman, samo

- **rival** Wonderville June 2024 BYOT / All speed no obj (2024-06-01, NYC) as 'sam' via name: account knows 25% of 3 teammates (100% within 2 hops); better fits: sammi (#1245, NYC) knows 67%; Sam Tregillus (#141, BMOR) knows 33%
- **rival** KQNYC April 2025 BYOT / carpe diem (2025-04-05, NYC) as 'sam' via name: account knows 50% of 4 teammates (100% within 2 hops); better fits: sammi (#1245, NYC) knows 100%

### Andrew I (#1601, PDX): 3.1
60 contexts; known as andrew, andrew i, andrew seery, captainfunny

- **clash**: two teams at June '24 Mixer: Bueno's Team as 'andrew i' (name); Mel B's Team as 'andrew i' (login)
- **names**: captainfunny | andrew, andrew i, andrew seery

### Tiana (#248, NYC): 3.1
31 contexts; known as t, tiana, tiana tan

- **stray** February 2026 BYOT / Bad Bumpies (2026-02-07, NYC) as 't' via name: account knows 0% of 3 teammates (100% within 2 hops); home CHI
- **stray** Queens Gone Wild 2019 / A Stinch In Time (2019-02-09, SFL) as 'tiana tan' via legacy:first or last name + scene + 3 teammates, entry scene NYC: account knows 0% of 2 teammates (100% within 2 hops); home CHI
- **names**: t | tiana, tiana tan

### Eduardo (#318, DFW): 3.0
97 contexts; known as eduardo, eduardo m, eduardo martinez, edurd0 mrtine, first washed dfw player

- **clash**: two teams at FPKQL Nikita Cup (Season 8): Take It Beezy as 'eduardo' (login); The Wanna Bees as 'eduardo' (name)

### Dotson  (#69, SF): 3.0
25 contexts; known as andrew, andrew dotson, dotson, drew, drew sf

- **clash**: two teams at KQSF Retreat 2022: Jesus Chroist as 'drew' (name); Need a Friend as 'dotson' (login)

### tyler13 (#3, NYC): 3.0
63 contexts; known as captain tyler, sir tyler of house moloney, tyler, tyler moloney, tyler13

- **clash**: two teams at April 2026 BYOT: 🅱️ as 'tyler' (name); 🤜🤛 as 'tyler' (name)

### Jen B (#756, PDX): 3.0
10 contexts; known as jen, jen b

- **clash**: two teams at August '25 CC: Yo soy Gabba Gabba! as 'jen' (name); A Ragtag Volunteer Army in Need of a Shower as 'jen b' (name)

### Rob Neuhaus 🍑🐌😬 (#82, SF): 3.0
52 contexts; known as rob, rob neuhaus, robert neuhaus

- **stray** Wonderville February BYOT / Need a Noob! (2023-02-04, NYC) as 'rob' via alias: account knows 0% of 2 teammates (100% within 2 hops); home SF; better fits: Robin (#2635, NYC) knows 50%; Robe guy (#592, PDX) knows 50%

### Chacko (#390, PDX): 3.0
74 contexts; known as chacko, dexter chacko

- **stray** Midwest Circuit Minneapolis 2018 / Budget Cuts (2018-04-22, MPLS) as 'dexter chacko' via legacy:first or last name + 3 teammates, entry scene MPLS: account knows 0% of 3 teammates (100% within 2 hops); home PDX
- **stray** Queens Gone Wild 2019 / A Stinch In Time (2019-02-09, SFL) as 'dexter chacko' via legacy:first or last name + 3 teammates, entry scene MPLS: account knows 0% of 2 teammates (100% within 2 hops); home PDX

### Joelseph (#589, CHI): 3.0
28 contexts; known as joel, joel stockard, joelseph

- **stray** Bumblebash 4 / Bring Ingredient (2019-10-11, CHA) as 'joel stockard' via legacy:first or last name + scene + 2 teammates, entry scene KC: account knows 0% of 2 teammates (100% within 2 hops); home CHI
- **stray** Queens Gone Wild 2020 / Haha, JK, unless...? 👀 (2020-02-08, SFL) as 'joel stockard' via legacy:first or last name + scene + 2 teammates, entry scene KC: account knows 0% of 3 teammates (100% within 2 hops); home CHI

### Fritz (#1331, DFW): 2.6
40 contexts; known as fritz, sam, sam l

- **rival** Total BeeClipse / Damn, sun (2024-04-05, DFW) as 'sam' via name: account knows 0% of 4 teammates (100% within 2 hops); better fits: Sam (#19, SF, owns the name) knows 75%; Sam (#247, NYC, owns the name) knows 50%; Sam🦑 (#1358, PDX, owns the name) knows 25%
- **names**: fritz | sam

### Chrisk (#78, SEA): 2.5
6 contexts; known as chris k, chrisk

- **stray** Halloweve - 4Bs 2025 / Ghosted All Year (2025-10-30, SEA) as 'chrisk' via name: account knows 0% of 2 teammates (50% within 2 hops); better fits: Red Chris (#699, PDX) knows 50%

### David (#715, BMOR): 2.3
4 contexts; known as david, david tien

- **rival** Baltimore Brawl 4 / This Gate Was Made For Me (2019-09-06, BMOR) as 'david tien' via legacy:full name + scene + 2 teammates, entry scene BMOR: account knows 33% of 3 teammates (100% within 2 hops); better fits: David t (#126, BMOR) knows 100%

### Sam Tregillus (#141, DEN): 2.2
18 contexts; known as sam, sam t, sam tregillus, samuel tregillus

- **stray** CampKQ 2026 / Sam's Team (2026-08-01, PDX) as 'sam' via alias, entry scene DEN: account knows 0% of 4 teammates (100% within 2 hops); home BMOR; better fits: SAMARUS (#729, DFW) knows 25%

### 💖 Lizz 💖 (#234, CHI): 2.1
23 contexts; known as elizabeth queen of the realm, lizz

- **clash**: 2023-06-11 in BMOR/PDX: tmt1 2023-06-11, tmt4 2023-06-11
- **names**: lizz | elizabeth queen of the realm

### Sejo (#39, BMOR): 2.1
41 contexts; known as sebastian, sebastian joseph, sejo

- **clash**: 2023-06-11 in BMOR/PDX: tmt1 2023-06-11, tmt4 2023-06-11
- **names**: sebastian, sebastian joseph | sejo

### Meowlanie (#578, PDX): 2.0
47 contexts; known as mellie, meowlanie, my names dylan lee

- **rival** May '24 CC / Escarhoes (2024-05-12, PDX) as 'mellie' via name: account knows 50% of 4 teammates (100% within 2 hops); better fits: Mel B (#265, PDX) knows 100%
- **names**: mellie | meowlanie | my names dylan lee

### Matt Martinez (#388, SFL): 1.9
2 contexts; known as galaga gregg, matt, matt martinez

- **rival** Killer Heat 27 / Team Jason (2024-01-27, SFL) as 'matt' via name: account knows 0% of 2 teammates (50% within 2 hops); better fits: Matt A (#162, PDX) knows 50%
- **names**: matt | galaga gregg

### DeGlom Spplomberbat (#896, DFW): 1.9
81 contexts; known as deglom spplomberbat, duck, half of a diph1, hero of ages, intimidator, timothy, timothy lowe, ᛏᛁᚴᛚᚢᛉ ᛋᛒᛚᚢᛉᛒᛣᛒᛅᛏ

- **stray** CampKQ 2026 / Timothy's Team (2026-08-01, PDX) as 'timothy' via alias, entry scene DFW: account knows 0% of 3 teammates (100% within 2 hops); home DFW
- **names**: deglom spplomberbat | timothy, timothy lowe | half of a diph1 | ᛏᛁᚴᛚᚢᛉ ᛋᛒᛚᚢᛉᛒᛣᛒᛅᛏ | hero of ages

### Alex Panait (#1045, NYC): 1.8
16 contexts; known as alex, alex p, alex panait, alexp

- **rival** Wonderville June 2024 BYOT / JL Paradox (2024-06-01, NYC) as 'alex' via name: account knows 0% of 4 teammates (100% within 2 hops); better fits: alex (#306, SLC, owns the name) knows 50%; Alex Hogan (#201, CHI, owns the name) knows 50%; Cots (#1859, PHL) knows 25%

### Brian McFadden (#1026, NYC): 1.8
17 contexts; known as brian, brian mcfadden

- **rival** March 2026 BYOT / XY till we die (2026-03-07, NYC) as 'brian' via name: account knows 25% of 4 teammates (100% within 2 hops); better fits: Brian Aston (#192, SFL) knows 75%

### Michael Lyons (#974, NYC): 1.8
3 contexts; known as michael, michael l, michael lyons

- **rival** Wonderville October 2025 BYOT / the life of a speed warrior (2025-10-04, NYC) as 'michael' via name: account knows 0% of 2 teammates (100% within 2 hops); better fits: Michael Roman (#693, CHI) knows 50%; Michael Floyd (#647, SFL) knows 50%

### Coppola (#501, CHI): 1.7
30 contexts; known as coppola, king coopa, mayor mcnocheese, snowppola

- **stray** February 2026 BYOT / Bad Bumpies (2026-02-07, NYC) as 'coppola' via name: account knows 0% of 3 teammates (100% within 2 hops); home CHI
- **names**: king coopa | coppola, snowppola | mayor mcnocheese

### CrabRaygun (#905, DFW): 1.7
34 contexts; known as antonio, crabraygun, cracked raygun, crackedraygun, doom md

- **stray** CampKQ 2026 / Antonio's Team (2026-08-01, PDX) as 'antonio' via alias, entry scene HTX: account knows 0% of 5 teammates (80% within 2 hops); home DFW
- **names**: crabraygun | doom md | antonio

### &i (#1104, PDX): 1.7
58 contexts; known as andi, andi slobodien, i, queem andrea of need er lands

- **stray** Cactus Clash 1 / BYE FELIXIA (2018-02-03, PHX) as 'andi slobodien' via legacy:first or last name + scene + 3 teammates, entry scene SDF: account knows 0% of 4 teammates (100% within 2 hops); home PDX
- **names**: i | queem andrea of need er lands | andi, andi slobodien

### Bakonfat (#1198, PDX): 1.7
70 contexts; known as bakonfat, neal, neal smith, nee nee

- **stray** The Emerald City Classic 1 / Nutssss (2019-08-31, SEA) as 'neal smith' via legacy:first or last name + scene + 3 teammates, entry scene PDX: account knows 0% of 2 teammates (100% within 2 hops); home PDX
- **names**: bakonfat | nee nee | neal, neal smith

### Endork (#570, MPLS): 1.6
7 contexts; known as endork, john w, john woodruff

- **stray** Bumblebash 1 / Berry Home Companions (2016-11-04, PDX) as 'john woodruff' via legacy:first + initial + scene + 2 teammates, entry scene MPLS: account knows 0% of 2 teammates (100% within 2 hops); home MPLS
- **names**: endork | john w, john woodruff

### Micah (#259, CHA): 1.5
22 contexts; known as micah, micah wallace

- **stray** MN Gate Fair 2 / Trash (2019-08-26, MPLS) as 'micah wallace' via legacy:first or last name + scene + 3 teammates, entry scene CHA: account knows 0% of 2 teammates (100% within 2 hops); home CHA

### Nick Longer (#261, CLT): 1.5
42 contexts; known as nick longer, nick m, nick monger

- **stray** CampKQ 2026 / Jonathan's Team (2026-08-01, PDX) as 'nick m' via alias, entry scene CLT: account knows 0% of 3 teammates (100% within 2 hops); home BMOR

### ShipWash (#253, SFL): 1.5
45 contexts; known as kyle shipwash, shipwash

- **stray** The Brooklyn Coronation 2019 / (Be)gin Second Fa(mine) (2019-04-27, NYC) as 'kyle shipwash' via legacy:first or last name + 2 teammates, entry scene CLT: account knows 0% of 2 teammates (100% within 2 hops); home SFL

### Keoni (#70, SF): 1.5
9 contexts; known as keoni

- **stray** Camp KQ 2024 / Billy's Team (2024-07-27, PDX) as 'keoni' via name: account knows 0% of 4 teammates (100% within 2 hops); home SF

### Cece (#346, MPLS): 1.5
17 contexts; known as cece, cecelia

- **stray** CampKQ 2026 / Dan's Team (2026-08-01, PDX) as 'cecelia' via name, entry scene MPLS: account knows 0% of 4 teammates (100% within 2 hops); home MPLS

### alex (#306, SLC): 1.5
20 contexts; known as alex, alex simchuk

- **stray** KQ at GDC 2019 / Crossfaded and Scared in Troutdale (2019-03-23, SF) as 'alex simchuk' via legacy:first or last name + 3 teammates, entry scene PDX: account knows 0% of 2 teammates (100% within 2 hops); home SLC

### Sam (#19, SF): 1.5
45 contexts; known as chocobo sam, sam, sam weddle

- **stray** Queens Gone Wild 2020 / S,FL (2020-02-08, SFL) as 'sam weddle' via legacy:first or last name + scene + 3 teammates, entry scene SF: account knows 0% of 2 teammates (100% within 2 hops); home SF

### Aaron (#692, CLT): 1.5
23 contexts; known as aaron, aaron tran

- **stray** Bumblebash 4 / Keeper of the Shades™ (2019-10-11, CHA) as 'aaron tran' via legacy:first or last name + scene + 2 teammates, entry scene CLT: account knows 0% of 3 teammates (100% within 2 hops); home SF

### Javan (#137, PDX): 1.5
170 contexts; known as javan, javan ivey

- **stray** KQ25 / quave (2018-06-23, CHI) as 'javan ivey' via legacy:first or last name + scene + 3 teammates, entry scene PDX: account knows 0% of 4 teammates (100% within 2 hops); home PDX

### LingLing (#534, CHI): 1.5
36 contexts; known as helen lau, helenlingling, lingling, linglinghelen

- **stray** Cactus Clash 3 / Hollywood Reboot (2020-02-01, PHX) as 'helen lau' via legacy:first or last name + scene + 3 teammates, entry scene CHI: account knows 0% of 2 teammates (100% within 2 hops); home CHI

### Spencer (#1077, BOS): 1.5
7 contexts; known as spencer, spencer burton

- **stray** Bumblebash 4 / A Good Sussparilla (2019-10-11, CHA) as 'spencer burton' via legacy:first + initial + scene + 1 teammate, entry scene BOS: account knows 0% of 2 teammates (100% within 2 hops); home CHI

### belia (#243, CHI): 1.5
33 contexts; known as belia, belia portillo

- **stray** Red Bull Hive Hustle / Day All Night (2018-09-15, LAX) as 'belia portillo' via legacy:first or last name + scene + 3 teammates, entry scene CHI: account knows 0% of 3 teammates (100% within 2 hops); home CHI

### Sheep Man 🐏💿🌈 (#973, NYC): 1.5
44 contexts; known as ram, sheep man

- **stray** HCC Monday Draft / Ram [Dani, Jose, Joyce, Wyatt] (2026-02-23, SFL) as 'ram' via name: account knows 0% of 3 teammates (100% within 2 hops); home NYC

### Luke ☠️ (#1000, INDY): 1.5
5 contexts; known as luke

- **stray** March '24 Mixer / Andi's Team (2024-03-04, PDX) as 'luke' via name: account knows 0% of 3 teammates (0% within 2 hops); home INDY

### Alex Kogan (#1666, CHI): 1.5
12 contexts; known as alex k, alex kogan

- **stray** CampKQ 2026 / Keith's Team (2026-08-01, PDX) as 'alex k' via alias, entry scene CHI: account knows 0% of 4 teammates (75% within 2 hops); home CHI

### Asher Toback (#1622, SF): 1.5
16 contexts; known as asher, asher toback

- **stray** March '25 Mixer / Dylan's Team (2025-03-03, PDX) as 'asher' via name: account knows 0% of 3 teammates (100% within 2 hops); home SF

### Gene (#2152, JAX): 1.5
6 contexts; known as gene, sidsfavoritedyak

- **stray** Cactus Clash 3 / Stat Daddies (2020-02-01, PHX) as 'gene' via legacy:single name + 2 teammates, entry scene SLC: account knows 0% of 3 teammates (33% within 2 hops); home DFW

### Linalee (#1660, NYC): 1.5
27 contexts; known as lina, linalee

- **stray** HCC Monday Draft / KT [MasterJoe, Lina, Michelle, Ryan] (2026-02-23, SFL) as 'lina' via name: account knows 0% of 4 teammates (100% within 2 hops); home NYC

### Allie (#2738, SEA): 1.5
12 contexts; known as allie

- **stray** Tuesday Taps 43 / Huge Beenis (2025-05-13, DFW) as 'allie' via name: account knows 0% of 3 teammates (100% within 2 hops); home PDX

### Karl (#2685, MPLS): 1.5
8 contexts; known as karl, karl nann

- **stray** The Brooklyn Coronation Spring 2018 / Karl's in Charge (2018-05-19, NYC) as 'karl nann' via legacy:first or last name + scene + 3 teammates, entry scene MPLS: account knows 0% of 2 teammates (100% within 2 hops); home MPLS

### pierre (#75, ): 1.5
10 contexts; known as pierre, pierre lafortune

- **stray** Cactus Clash 3 / Cheetoh (2020-02-01, PHX) as 'pierre lafortune' via legacy:first or last name + 2 teammates, entry scene SF: account knows 0% of 3 teammates (100% within 2 hops); home SF

### Arthur (#1115, MPLS): 1.0
4 contexts; known as arthur, arthurjmanning

- **stray** Killer Heat 27 / Team Shipwash (2024-01-27, SFL) as 'arthur' via name: account knows 0% of 2 teammates (50% within 2 hops)

### Taylor (#543, SEA): 1.0
14 contexts; known as tay tay, taylor, taylor robbins

- **stray** Halloweve - 4Bs 2025 / Ghosted All Year (2025-10-30, SEA) as 'taylor' via name: account knows 0% of 2 teammates (50% within 2 hops)

### Victoria (#1063, CIN): 1.0
4 contexts; known as victoria

- **stray** Tuesday Taps Episode 23 / Worth (2024-12-10, DFW) as 'victoria' via name: account knows 0% of 4 teammates (50% within 2 hops)

## Look-alike accounts that never play together

Similar names, no shared context, overlapping teammates (Jaccard of neighbors). Either one person with two accounts (merge in data/account_merges.csv) or two people whose roster names are easy to swap.

| A | B | neighbor overlap | scenes |
|---|---|---|---|
| Sauce (#595, 6 ctx) | Sauce (#700, 2 ctx) | 0.58 |  /  |
| cascade (#524, 3 ctx) | Cascade (#525, 4 ctx) | 0.42 |  /  |
| Kelon (#1148, 8 ctx) | Kelon (#1469, 10 ctx) | 0.38 | DFW / DFW |
| Bee Excellent (#301, 9 ctx) | #BeeTiddies (#816, 4 ctx) | 0.34 | DFW / DFW |
| David t (#126, 4 ctx) | David (#715, 4 ctx) | 0.29 | BMOR / BMOR |
| Jess ⚽️🥰 (#105, 56 ctx) | Jessie 🏳️‍⚧️🐱 (#1043, 20 ctx) | 0.26 | PDX / BMOR |
| Mat K (#1123, 39 ctx) | Mat (#1399, 40 ctx) | 0.25 | SLC / PDX |
