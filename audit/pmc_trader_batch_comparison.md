# My PMC counter batch audit

## Evidence

The independent PvP and PvE TarkovTracker endpoints returned overlay 1.185, generated 2026-11-22.
All 76 local consumer conditions for these three traders match both endpoints by quest ID,
variable ID, comparison and threshold. The two endpoints agree on the producer IDs,
verification status, loyalty level and counting units. Local and published producer faction labels
agree after normalizing Any location to Any. The supplemental cache supplies independent quest
requirements. The evaluator still checks those, including other trader levels, quest prerequisites,
PMC level, story milestones and faction.

[TarkovTracker PvP](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) / [TarkovTracker PvE](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve) / [Derivation implementation](https://github.com/tarkovtracker-org/TarkovTracker/blob/main/app/utils/taskCounters.ts) / [Coverage and contributor IDs](pmc_counter_coverage.md)

- regular response SHA-256 `18b486e2d4e71727757d383b3a8a8d0acea84265a4ceae4be38ce6e22adbb7f3`
- pve response SHA-256 `abe20499132f41102d94e2d5603602c0d9f69adbb2fabece979f8555c06b487b`

| Trader | LL | Variable | Thresholds | Conditions per mode | Counting units | Evidence |
|---|---:|---|---|---:|---|---|
| Mechanic | 1 | `6a3171c927ca9591bf4db1c4` | 1, 3 | 6 | 9 distinct quests | overlay_verified |
| Mechanic | 2 | `6a3c0fefbea2d2ad581c090b` | 1, 3, 5 | 11 | 12 distinct quests | overlay_verified |
| Mechanic | 3 | `6a3cf95c6b35530c4a4f532e` | 1, 3, 5 | 12 | 12 units from 16 quests | overlay_verified |
| Mechanic | 4 | `6a3d1c0990e9ffe15463e961` | 1 | 2 | 5 candidates | overlay_partial |
| Skier | 1 | `6a59f3ba06c8949abad30871` | 1, 2, 3 | 8 | 9 distinct quests | overlay_verified |
| Skier | 2 | `6a5a111de1f417ac80a163e5` | 1, 3, 4 | 9 | 12 distinct quests | overlay_verified |
| Skier | 3 | `6a5a115181116e807b55f258` | 1, 3 | 7 | 8 distinct quests | overlay_verified |
| Skier | 4 | `6a5a1192efde11cc7105b18f` | 1 | 2 | 4 distinct quests | overlay_verified |
| Therapist | 1 | `6a4e4ab3ecd1145894d00990` | 1, 2, 4 | 6 | 9 distinct quests | overlay_verified |
| Therapist | 2 | `6a4e4aed3ded7a18126603f6` | 1, 2, 4 | 6 | 9 distinct quests | overlay_verified |
| Therapist | 3 | `6a4e4b28629dc64c4001967c` | 1, 3 | 6 | 8 distinct quests | overlay_verified |
| Therapist | 4 | `6a56925b1c30ba5a77c7c518` | 1 | 1 | 3 distinct quests | overlay_verified |

## Rule details

- Every eligible quest in a distinct pool adds one point once. Mechanic LL3 has eight standalone
  units and four paired Gunsmith units. Either applicable variant contributes one point to its
  pair. Recording both IDs still contributes at most one point.
- Therapist has no faction-restricted contributors in its four pools. Skier LL2 restricts
  Vitamins and Debtor to BEAR, Supplements and House Arrest to USEC. Mechanic LL2 restricts
  The Secret to Productivity to USEC. Mechanic LL3 applies faction to the four pairs.
- Higher configured LL satisfies the verified minimum for the pool. The patch announcement
  describes unlocking further batches by leveling the trader. The public data reviewed do
  not map that route to bypassing or setting these particular variables, so the engine still
  requires the observed threshold. This route needs in-game verification.
- Mechanic LL4 remains partial and unresolved in both modes. Goals and Means and Shooter Born
  in Heaven keep their unknown threshold-1 requirement. No partial candidates count.
- Earlier predictions excluded by the verified LL1 lists include Health Care Privacy - Part 1
  and War Never Changes (Therapist), Consolation Prize (Skier) and Introduction (Mechanic).
  Their independent unlock and reward rules are outside the counter change.

[Battlestate patch 1.1.0.0](https://store.steampowered.com/news/posts/?enddate=1785796804&feed=steam_community_announcements)

## Full local catalog comparison

Baseline is the implementation after the Prapor update. The matrix uses both factions, PMC
levels 1 and 50, trader LLs 0 through 4, Boreas off/on, empty history, old opening completions,
Prapor contributor history and completion sets at and one point below each verified threshold.
The simulations use the full mode catalog, the same supplemental snapshot and no manual overrides.
No player data was loaded. Each comparison checks full Prapor evaluations, including reasons.

| Mode | Profiles | Quest evaluations | State changes | Lane changes | Unique quests with state changes |
|---|---:|---:|---:|---:|---:|
| regular | 1920 | 965760 | 65776 | 2432 | 73 |
| pve | 1920 | 958080 | 65776 | 2432 | 73 |

## Consumer quests and observed transitions

A quest may have several transitions across the simulated profiles. A dash means that the lane
and evaluator state stayed the same in this matrix, even if a counter explanation changed.

| Trader | LL | Threshold | Quest | PvP transitions | PvE transitions |
|---|---:|---:|---|---|---|
| Mechanic | 1 | 1 | Bad Habit | potentially_available → upcoming | potentially_available → upcoming |
| Mechanic | 1 | 1 | Gunsmith - AKS-74U | potentially_available → upcoming | potentially_available → upcoming |
| Mechanic | 1 | 1 | Steady Signal | potentially_available → upcoming | potentially_available → upcoming |
| Mechanic | 1 | 3 | Farming | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 1 | 3 | Gunsmith - HK MP5 | needs_review → upcoming | needs_review → upcoming |
| Mechanic | 1 | 3 | The Courier | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 1 | Chemistry Closet | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 1 | Corporate Perks | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 1 | Ill-Wisher | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 1 | Shady Contractor | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 1 | The Secret to Productivity | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 3 | Gunsmith - OP-SKS | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 3 | Scout | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 3 | Surveillance | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 2 | 5 | Gunsmith - Model 870 | needs_review → upcoming | needs_review → upcoming |
| Mechanic | 2 | 5 | Playing the Market | needs_review → upcoming | needs_review → upcoming |
| Mechanic | 2 | 5 | Secrets of Polikhim | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 1 | Corporate Secrets | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 1 | Gunsmith - AKS-74N | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 1 | Gunsmith - P226R | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 1 | The Door | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 3 | Energy Crisis | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 3 | Fertilizers | needs_review → upcoming | needs_review → upcoming |
| Mechanic | 3 | 3 | Gunsmith - AK-105 | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 3 | Gunsmith - Vector 9x19 | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 5 | Gunsmith - AS VAL | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 5 | Gunsmith - MPX | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Mechanic | 3 | 5 | Import | needs_review → upcoming | needs_review → upcoming |
| Mechanic | 3 | 5 | Semiconductor Crisis | needs_review → upcoming | needs_review → upcoming |
| Mechanic | 4 | 1 | Goals and Means | - | - |
| Mechanic | 4 | 1 | Shooter Born in Heaven | - | - |
| Skier | 1 | 1 | Informed Means Armed | potentially_available → upcoming | potentially_available → upcoming |
| Skier | 1 | 1 | Private Club | potentially_available → upcoming | potentially_available → upcoming |
| Skier | 1 | 2 | Polikhim Hobo | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 1 | 2 | The Extortionist | needs_review → upcoming | needs_review → upcoming |
| Skier | 1 | 3 | Chemical - Part 1 | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 1 | 3 | Golden Swag | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 1 | 3 | No Swiping | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 1 | 3 | What’s on the Flash Drive? | needs_review → upcoming | needs_review → upcoming |
| Skier | 2 | 1 | Debtor | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 2 | 1 | House Arrest | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 2 | 1 | Stirrup | needs_review → upcoming | needs_review → upcoming |
| Skier | 2 | 1 | The Secret Recipe | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 2 | 3 | Friend From the West | needs_review → upcoming | needs_review → upcoming |
| Skier | 2 | 3 | Supplements | needs_review → upcoming | needs_review → upcoming |
| Skier | 2 | 3 | Vitamins | needs_review → upcoming | needs_review → upcoming |
| Skier | 2 | 4 | Setup | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 2 | 4 | The Walls Have Eyes | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 3 | 1 | Long Road | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 3 | 1 | Rigged Game | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 3 | 1 | Safe Corridor | - | - |
| Skier | 3 | 3 | From Hand to Hand | needs_review → upcoming | needs_review → upcoming |
| Skier | 3 | 3 | Pyramid Scheme | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 3 | 3 | Stimulating Demand | needs_review → upcoming | needs_review → upcoming |
| Skier | 3 | 3 | Top Secret | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 4 | 1 | Connections Up North | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Skier | 4 | 1 | Night Sweep | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 1 | 1 | Blood in the Water | potentially_available → upcoming, upcoming → potentially_available | potentially_available → upcoming, upcoming → potentially_available |
| Therapist | 1 | 1 | Shortage | potentially_available → upcoming | potentially_available → upcoming |
| Therapist | 1 | 2 | Abandoned Cargo | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 1 | 2 | Pharmacist | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 1 | 4 | Fall Ailment | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 1 | 4 | Shipment Tracking | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 2 | 1 | General Wares | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 2 | 1 | Urban Medicine | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 2 | 2 | Paramedic | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 2 | 2 | Sanitary Standards | needs_review → upcoming | needs_review → upcoming |
| Therapist | 2 | 4 | Pets Won't Need It | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 2 | 4 | The Tarkov Butcher | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 3 | 1 | Car Repair | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 3 | 1 | Seaside Vacation | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 3 | 1 | Tarkov-Style Diplomacy | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 3 | 3 | Disease History | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 3 | 3 | Drug Trafficking | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Therapist | 3 | 3 | Invasive Therapy | needs_review → upcoming | needs_review → upcoming |
| Therapist | 4 | 1 | Crisis | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |

## Manual My PMC checks

Use a profile with the listed trader access and no availability override for the target.
Start with zero qualifying completions in that pool for a clean count.

- **Therapist LL1, USEC, PMC level 50.** With First in Line, Operation Aquarius, Shortage marked complete, Shipment Tracking is Upcoming at 3/4. Mark Blood in the Water complete to move it to Available. Undo that completion to return it to Upcoming.
- **Skier LL1, USEC, PMC level 50.** With Supplier, Burning Rubber marked complete, Golden Swag is Upcoming at 2/3. Mark Informed Means Armed complete to move it to Available. Undo that completion to return it to Upcoming.
- **Mechanic LL3, BEAR, PMC level 29.** With Gunsmith - AKM, Back Door, Corporate Secrets, Gunsmith - AKS-74N marked complete, Gunsmith - AS VAL is Upcoming at 4/5. Mark The Door complete to move it to Available. Undo that completion to return it to Upcoming.
  For Mechanic, the USEC M4A1 variant contributes zero on this BEAR profile. At PMC level 28, Gunsmith - AS VAL remains Upcoming even with all five units.
