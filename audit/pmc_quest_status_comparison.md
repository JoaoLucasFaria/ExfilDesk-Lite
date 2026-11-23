# Quest status tracking comparison

Each run uses the full local PvP or PvE catalog, the same supplemental data and in-memory histories.
The old evaluator receives only the Completed IDs from each history. The new evaluator is checked
once using that same completion-only interface and once using the full recorded status snapshot.
The matrix covers both factions, levels 1 and 50, LL1/LL4, Tour and Boreas, and empty history
or a single Active, Completed, or Failed record for a published active/failed prerequisite or
the Acquaintance counter producer. No player database or preferences were opened.

| Mode | Profiles | Quest evaluations | Legacy differences | Active/Failed records displayed | Dependent state changes | Dependent lane changes | Distinct dependent quests |
|---|---:|---:|---:|---:|---:|---:|---:|
| regular | 420 | 211260 | 0 | 276 | 8266 | 80 | 27 |
| pve | 402 | 200598 | 0 | 264 | 7642 | 76 | 26 |

## Dependent quests with state differences

Recorded Active and Failed quests have their own lanes. The list below shows calculated
differences on other quests, such as a known unmet status moving from Verify to Upcoming.

| Quest | ID | PvP | PvE |
|---|---|---|---|
| A Difficult Choice | `5edac34d0bb72a50635c2bfa` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| A Healthy Alternative | `669fa3910c828825de06d69f` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| An Apple a Day Keeps the Doctor Away | `5d6fb2c086f77449da599c24` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Big Customer | `597a171586f77405ba6887d3` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Building Foundations | `673f629c5b555b53460cf827` | needs_review → upcoming | needs_review → upcoming |
| Chemical - Part 3 | `597a0e5786f77426d66c0636` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Dangerous Road | `63ab180c87413d64ae0ac20a` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Decisions, Decisions [PVE ZONE] | `6834254f2f0e2a7eb90b62ef` | - | needs_review → potentially_available, needs_review → upcoming |
| Decisions, Decisions [PVP ZONE] | `66058cd19f59e625462acc90` | needs_review → potentially_available, needs_review → upcoming | - |
| Fair Price - Part 1 | `68400926706e0a55e90b0007` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Hell on Earth - Part 1 | `666314b0acf8442f8b0531a1` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Hell on Earth - Part 2 | `666314b2a9290f9e0806cca3` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Hot Wheels - Let's Try Again | `673f5a4976553f78350bdac1` | needs_review → upcoming | needs_review → upcoming |
| Kind of Sabotage | `596a101f86f7741ddb481582` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Loyalty Buyout | `59c93e8e86f7742a406989c4` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mentor | `5d6fbc2886f77449d825f9d3` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Order From Outside | `673f61a066e6a521aa04b62b` | needs_review → upcoming | needs_review → upcoming |
| Out of Curiosity | `597a160786f77477531d39d2` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Postman Pat - Part 2 | `596760e186f7741e11214d58` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Professional Fitness - Part 1 [PVE ZONE] | `69788d4e963f08d9140bce19` | - | needs_review → potentially_available, needs_review → upcoming |
| Professional Fitness - Part 1 [PVP ZONE] | `69788c2bac719606e40b4e77` | needs_review → potentially_available, needs_review → upcoming | - |
| Protect the Sky | `6744ab1def61d56e020b5c56` | needs_review → upcoming | needs_review → upcoming |
| Provide Viewership | `675c15fbf7da9792a4059871` | needs_review → potentially_available, needs_review → upcoming | - |
| Sensory Analysis - Part 2 | `67a096ed77dd677f600804ba` | needs_review → upcoming | needs_review → upcoming |
| Shipping Delay - Part 1 | `673f348dd3346c21670217e7` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Shipping Delay - Part 2 | `673f2cd5d3346c2167020484` | needs_review → upcoming | needs_review → upcoming |
| Surprise Gift [PVE ZONE] | `683427418f5b18d29a05d9e3` | - | needs_review → upcoming |
| Surprise Gift [PVP ZONE] | `67e993b1ac26bf29380a320b` | needs_review → upcoming | - |
| The Higher They Fly | `6745fae369a58fceba10343d` | needs_review → upcoming | needs_review → upcoming |
| The Tarkov Shooter - Part 6 | `5bc4856986f77454c317bea7` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |

## Chemical sequence on the full local catalogs

The example sets PMC level 50, all tracked traders LL4, Tour complete and Boreas confirmed.
A separate check at LL0 verifies that recording Active does not bypass trader access.

| Mode | Chemical - Part 4 | Big Customer | Explanation |
|---|---|---|---|
| regular | Not Started | upcoming | Prerequisite Chemical - Part 4 requires Active. Recorded: Not Started |
| regular | Active | potentially_available | Known gates met |
| regular | Completed | needs_review | Prerequisite Chemical - Part 4 requires Active. Recorded: Completed / Completed Chemical - Part 4 may fail this quest (exclusive branch) |
| regular | Not Started | upcoming | Prerequisite Chemical - Part 4 requires Active. Recorded: Not Started |
| pve | Not Started | upcoming | Prerequisite Chemical - Part 4 requires Active. Recorded: Not Started |
| pve | Active | potentially_available | Known gates met |
| pve | Completed | needs_review | Prerequisite Chemical - Part 4 requires Active. Recorded: Completed / Completed Chemical - Part 4 may fail this quest (exclusive branch) |
| pve | Not Started | upcoming | Prerequisite Chemical - Part 4 requires Active. Recorded: Not Started |
