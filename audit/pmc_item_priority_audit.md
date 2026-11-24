# My PMC item priority audit

The audit evaluates 503 PvP quests, 499 PvE quests, and 68 published Hideout
levels in each mode. It uses the local quest, Items, supplemental requirement,
and mode-specific Hideout snapshots. All profiles are synthetic. The audit
uses the My PMC quest evaluator and the Hideout Planner, and its UI benchmark
opens a temporary SQLite database.

```powershell
python -m tools.audit_pmc_item_priorities --benchmark-ui --details cache/pmc_item_priority_audit_sources.jsonl
# With a separately saved PvE Hideout snapshot
python -m tools.audit_pmc_item_priorities --benchmark-ui --hideout-pve cache/needed_items_audit_pve_hideout.json --hideout-pve-en cache/needed_items_audit_pve_hideout_en.json --details cache/pmc_item_priority_audit_sources.jsonl
```

Standard output contains the summary, reclassified IDs and reasons, and the
individual Corrugated hose sources. The optional JSON Lines output contains
every unranked source, including sources attached to ranked items, plus
catalog issues that could not be assigned to an item. Use the supplemental
cache and the same catalog snapshots for an exact replay.

## Screenshot comparison

An unconfigured USEC level-1 profile with the 24 automatically initialized
stations and Defective Wall recorded at level 0 reproduces **1,235 unranked
items out of 1,300 in PvP**. The identical configuration has 1,214 unranked out
of 1,279 in PvE. The replay yields **17 / 10 / 11 / 27** in P1 / P2 / P3 / P4.
The user screenshot yielded **20 / 10 / 15 / 20**, so the exact screenshot
profile remains unidentified. Both share the total number of classified items.

Each unranked item has one primary cause. Diagnostic precedence favors
potential consumable requirements over an item's contextual sources.
Secondary causes and the original source blockers are available in the JSON
Lines. Source rows and item counts are separate measures.

| Primary cause in the screenshot replay | PvP | PvE |
|---|---:|---:|
| Item alternative or optional objective | 605 | 575 |
| Exclusive quest path | 67 | 67 |
| Reusable equipment | 342 | 342 |
| Acquisition, raid use, or quest context | 107 | 107 |
| Trader access or loyalty level | 55 | 55 |
| Incomplete published data | 42 | 51 |
| PMC profile or skill unrecorded | 14 | 14 |
| Story or Tour prerequisite | 3 | 3 |
| Other categories as a primary cause | 0 | 0 |
| **Total unranked** | **1,235** | **1,214** |

This is **449 purely contextual items per mode**, **672 PvP / 642 PvE
items primarily conditional on choices**, and **114 PvP / 123 PvE other
unverified consumable candidates**. In PvP, secondary diagnostics include
716 trader gates, 356 missing profile values, 63 Story/Tour gates, 24 station
gaps and 21 unverified quest routes. Twenty-five objective ID collisions were
reported in the evaluated catalog records for each mode. Those collisions
are source issues. Their presence does not imply that each associated item has
an ambiguous recorded delivery. Two of the PvP unranked candidates are
currencies and have their own UI. The new physical **Needs Verification**
section therefore contains **784** in the PvP replay.

## Progression and reclassification

Counts include currencies so they can be compared with the old card counts.
The comparison disables the new projection of recorded PMC levels and
verified Tour stages for its baseline. Items whose priorities were already
known did not change rank in these cases.

| Profile | P1 / P2 / P3 / P4 after, both modes | PvP unranked | PvE unranked | Newly ranked per mode |
|---|---:|---:|---:|---:|
| Unconfigured, no station levels | 0 / 0 / 0 / 0 | 1,300 | 1,279 | 0 |
| Level 15 USEC, LL1, Tour stage 0 | 0 / 1 / 0 / 2 | 1,297 | 1,276 | 2 |
| Same profile with 24 initialized stations | 17 / 10 / 11 / 16 | 1,246 | 1,225 | 2 |
| Level 20, LL2, Tour stage 6, 30 simulated quest completions | 13 / 28 / 10 / 19 | 1,207 | 1,186 | 1 |
| Level 40, LL4, Tour complete, Boreas hand-in and 85 simulated completions | 15 / 44 / 22 / 34 | 1,123 | 1,102 | 37 |

The intermediate and advanced simulations only complete available quests
outside known exclusive pairs and record upgrades with known non-material
requirements met. The advanced case additionally supplies documented audit
skill values. This supplies examples for progression, rather than inferring
any completion or skill for the real profile.

The forecast carries the highest published PMC and Tour thresholds along
verified completion paths. Its score is the maximum of outstanding quest
completions, levels, and Tour steps, with a floor of one per outstanding
kind. This avoids assuming XP gains occur in a particular order, and two
distinct kinds of gate keep a source outside P2. A recorded Tour milestone
uses the existing verified stage mapping. Unknown LL, other story gates,
opaque group-route costs, contradictory, missing or circular prerequisites,
and unrecorded Active-only/Failed-only gates retain their current verification
behavior. Catalog amounts and existing availability states are unchanged.

## Corrugated hose

The same record `59e35cbb86f7741778269d83` yields 14 after automatic
initialization with the special stations unrecorded, 16 after also recording
Defective Wall at level 0, and 33 in the historical audit profile
(level 60, all base station levels recorded, LL1, Tour and Boreas milestones,
and reported skill levels including Attention 10).

| Source | Published quantity | 16 replay | 33 historical |
|---|---:|---|---|
| Water Collector 1 | 4 | P1 | P1 |
| Chemical Experiments | 1 | Trader access unrecorded | P2 |
| Lavatory 2 | 6 | P3 | P3 |
| Water Collector 2 | 6 | Attention unrecorded | P3 |
| Nutrition Unit 2 | 4 | P4 | P4 |
| Defective Wall 6 | 2 | P4 | P4 |
| Lavatory 3 | 10 | Depends on Water Collector 2 | P4 |
| Booze Generator 1 | 10 | Verify | Verify |
| **Known total** | | **16** | **33** |

The difference is **1 + 6 + 10 = 17**. Booze Generator 1 depends on
Water Collector 3 and Nutrition Unit 3. The latter requires Metabolism 3,
which neither replay supplies. The 10 units remain visible as a candidate and
stay outside both totals. The three totals have a snapshot-specific regression
test.

## Currency and measurements

The Items index labels RUB, USD, EUR, GP coin and TarCoin as Money. The UI
identifies these by template ID. Only RUB, USD and EUR have requirements in
these cases. Each retains its own total and original sources.

| Measurement | PvP | PvE |
|---|---:|---:|
| Classification median | 21.5 ms | 21.6 ms |
| Full UI refresh median | 167.6 ms | 156.7 ms |
| Filter and UI update median | 22.5 ms | 14.2 ms |
| Classification peak Python allocations | 0.68 MiB | 0.67 MiB |
| Full refresh peak Python allocations | 2.68 MiB | 2.63 MiB |
| Cards rendered in the benchmark | 22 | 22 |

The benchmark runs with catalogs loaded, the offscreen Qt platform, and no
thumbnail downloads. It reports the median of seven classification and UI
refresh runs plus peak Python allocations. The UI refresh includes the item
requirements engine, classification, and card updates. The Python allocation
measure excludes native Qt memory and the already loaded source catalogs.
