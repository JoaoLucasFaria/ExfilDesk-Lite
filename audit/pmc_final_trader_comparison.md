# Jaeger, Ragman and Peacekeeper counter audit

The TarkovTracker PvP and PvE endpoints both returned overlay 1.185, generated 2026-11-22.
All 66 conditions in scope match by quest ID, variable, operator and threshold. Both modes
publish identical verified, complete derivations. The supplemental cache continues to supply
independent requirements in the classification matrix. The full count is 161 verified conditions
out of 168 in each mode, up from 104 calculable conditions before this batch.

[TarkovTracker PvP](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) / [TarkovTracker PvE](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve) / [Producer lists and factions](pmc_counter_coverage.md)

- regular response SHA-256 `18b486e2d4e71727757d383b3a8a8d0acea84265a4ceae4be38ce6e22adbb7f3`
- pve response SHA-256 `abe20499132f41102d94e2d5603602c0d9f69adbb2fabece979f8555c06b487b`

| Trader | LL | Variable | Thresholds | Units | Conditions per mode |
|---|---:|---|---|---:|---:|
| Jaeger | 1 | `6a43a01ccc83aceedd35f09c` | 1, 3 | 10 | 8 |
| Jaeger | 2 | `6a43a095bfef0cd74c298963` | 2, 5 | 11 | 4 |
| Jaeger | 3 | `6a43a13633c97d216dfc85de` | 2, 4 | 12 | 7 |
| Jaeger | 4 | `6a43a16dde81644a7951f31b` | 1 | 6 | 3 |
| Peacekeeper | 1 | `6a5ba40fe5c4eaef5610f232` | 1, 3 | 9 | 6 |
| Peacekeeper | 2 | `6a5ba450a7851e16ce0bde44` | 1, 3, 5 | 12 | 9 |
| Peacekeeper | 3 | `6a5ba48b8cfd0bddb3d4d2e1` | 2, 4 | 8 | 4 |
| Peacekeeper | 4 | `6a5ba4c57cbb93b629051591` | 1, 3 | 9 | 7 |
| Ragman | 1 | `6a4b339f18db62e03b4f7ded` | 1, 2 | 8 | 6 |
| Ragman | 2 | `6a4b4e6a30dac4b01af220aa` | 1, 2, 4 | 10 | 7 |
| Ragman | 3 | `6a4b9c9a60b56d421cceea18` | 1, 2, 4 | 7 | 5 |

## Evidence boundaries

Distinct pools count each eligible quest once. Ragman LL1 counts Inventory Files (BEAR) or
A Big Loss (USEC) as one unit. Jaeger LL1 restricts Trophy to USEC and Justice to BEAR.
Jaeger LL3 has two faction-specific Administrator IDs. Peacekeeper LL1 restricts Tigr Safari
to USEC, LL2 restricts Road Closed to USEC and Scrap Metal to BEAR, and LL4 restricts
Counteraction to USEC. Tigr Safari and Scrap Metal have broad faction labels in the local
snapshots. The counters use the overlay restrictions for these two contributors.

Ragman LL4 has no local globalVariable condition. Prapor LL4 and Mechanic LL4 account for the
seven unresolved conditions. The level requirement and completion threshold are checked together.
The patch notes describe a general higher-LL route, while its mapping to exact variable IDs remains
unverified, so higher LL alone leaves the observed comparisons in place.

[Battlestate patch 1.1.0.0](https://store.steampowered.com/news/posts/?enddate=1785796804&feed=steam_community_announcements)

## Comparison against the previous evaluator

Each full local catalog was evaluated with both factions, PMC levels 1 and 50, trader LLs 0?4,
Boreas off/on, no completion history, prior LL1 producers, and completion samples at and just
below thresholds. Player progress and manual overrides were excluded.

| Mode | Profiles | Quest evaluations | State changes | Lane changes | Distinct quests with state changes |
|---|---:|---:|---:|---:|---:|
| regular | 1880 | 945640 | 57064 | 1520 | 62 |
| pve | 1880 | 938120 | 57064 | 1520 | 62 |

## State changes by quest

All evaluator results outside these three traders, including explanations, matched the baseline.

| Trader | LL | Threshold | Quest | PvP | PvE |
|---|---:|---:|---|---|---|
| Jaeger | 1 | 1 | First Aid | potentially_available → upcoming | potentially_available → upcoming |
| Jaeger | 1 | 1 | Swift | potentially_available → upcoming | potentially_available → upcoming |
| Jaeger | 1 | 1 | The Huntsman Path - Woods Keeper | potentially_available → upcoming | potentially_available → upcoming |
| Jaeger | 1 | 3 | The Huntsman Path - Angry Watchman | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 1 | 3 | The Huntsman Path - Justice | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 1 | 3 | The Huntsman Path - Trophy | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 1 | 3 | The Tarkov Shooter - Part 1 | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 1 | 3 | Work Smarter | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 2 | 2 | Courtesy Visit | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 2 | 2 | The Delicious Sausage | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 2 | 5 | Claustrophobia | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 2 | 5 | Nostalgia | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 3 | 2 | Pest Control | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 3 | 2 | The Huntsman Path - Eraser | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 3 | 2 | The Huntsman Path - Secured Perimeter | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 3 | 4 | Forester's Duty | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 3 | 4 | The Huntsman Path - Forest Cleaning | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 3 | 4 | The Huntsman Path - Liberation | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 3 | 4 | The Huntsman Path - Outcasts | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Jaeger | 4 | 1 | Hunting Trip | needs_review → upcoming | needs_review → upcoming |
| Jaeger | 4 | 1 | The Huntsman Path - Relentless | - | - |
| Jaeger | 4 | 1 | The Huntsman Path - Sadist | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 1 | 1 | Metal Birds | - | - |
| Peacekeeper | 1 | 1 | New Paths | - | - |
| Peacekeeper | 1 | 1 | Tigr Safari | - | - |
| Peacekeeper | 1 | 3 | Hiking | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 1 | 3 | Master Key | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 1 | 3 | One Less Loose End | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 2 | 1 | Eagle Eye | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 1 | Road Closed | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 1 | Secret Message | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 3 | Humanitarian Supplies | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 3 | Revision - Streets of Tarkov | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 3 | Scrap Metal | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 5 | I Need More Power | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 2 | 5 | Weapons Circulation | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 2 | 5 | Your Car Needs a Service | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 3 | 2 | Cargo X | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 3 | 2 | Overpopulation | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 3 | 4 | Gifts from Tarkov | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 3 | 4 | The Cleaner | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 4 | 1 | Peacekeeping Mission | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 4 | 1 | TerraGroup Employee | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 4 | 1 | Trophies | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 4 | 3 | Counteraction | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 4 | 3 | Insomnia | needs_review → upcoming | needs_review → upcoming |
| Peacekeeper | 4 | 3 | Special Equipment | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Peacekeeper | 4 | 3 | The Guide | needs_review → upcoming | needs_review → upcoming |
| Ragman | 1 | 1 | A Big Loss | potentially_available → upcoming | potentially_available → upcoming |
| Ragman | 1 | 1 | Dressed to Kill | potentially_available → upcoming | potentially_available → upcoming |
| Ragman | 1 | 1 | Inventory Files | potentially_available → upcoming | potentially_available → upcoming |
| Ragman | 1 | 2 | Gratitude | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 1 | 2 | Long Line | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 1 | 2 | Small Things, Big Help | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 2 | 1 | Sew it Good - Part 1 | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 2 | 2 | Ballet Lover | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 2 | 2 | Big Sale | needs_review → upcoming | needs_review → upcoming |
| Ragman | 2 | 2 | Hot Delivery | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 2 | 4 | Minibus | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 2 | 4 | Supervisor | needs_review → upcoming | needs_review → upcoming |
| Ragman | 2 | 4 | The Key to Success | needs_review → upcoming | needs_review → upcoming |
| Ragman | 3 | 1 | Living High is Not a Crime | needs_review → upcoming | needs_review → upcoming |
| Ragman | 3 | 2 | Reserve Expert | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Ragman | 3 | 2 | Scavenger | needs_review → upcoming | needs_review → upcoming |
| Ragman | 3 | 4 | Akimbo | needs_review → upcoming | needs_review → upcoming |
| Ragman | 3 | 4 | Sisyphus | needs_review → upcoming | needs_review → upcoming |

## Manual Sandbox checks

Open the Sandbox, set the PMC to USEC at level 50, and set the named trader to LL1.
Start with an empty history for that group, with no availability override on the target.

- **Jaeger**. With Acquaintance, All This Filth... completed, Work Smarter is Upcoming at 2/3. Mark Rough Tarkov complete to make the target Available. Undo the latest completion to return it to Upcoming.
- **Ragman**. With Fuel Crisis completed, Gratitude is Upcoming at 1/2. Mark Make ULTRA Great Again complete to make the target Available. Undo the latest completion to return it to Upcoming.
- **Peacekeeper**. With Fuel Shortage, Chemical Experiments completed, Master Key is Upcoming at 2/3. Mark Seizing the Initiative complete to make the target Available. Undo the latest completion to return it to Upcoming.
