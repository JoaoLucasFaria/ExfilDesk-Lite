# My PMC Needed Items coverage

Coverage measured on November 24, 2026, with the 503-quest PvP and 499-quest PvE local snapshots. The audit joins the results for blank USEC and BEAR profiles at level 1 to cover faction-specific objectives. It records each Hideout station at its published starting floor for the audit only, with no quest completions, trader levels, skills, or story milestones. The engine uses the recorded profile supplied by the caller.

| Metric | PvP | PvE |
|---|---:|---:|
| Quests examined | 503 | 499 |
| Quests with at least one extracted item requirement | 382 | 378 |
| Quest item source rows | 2,960 | 2,886 |
| Of those, candidates in alternative item pools | 1,965 | 1,891 |
| Quest item rows marked FIR | 1,151 | 1,064 |
| Unique quest item IDs | 1,267 | 1,246 |
| Hideout stations / published levels | 26 / 68 | 26 / 68 |
| Published upgrades with materials | 64 | 64 |
| Hideout material rows | 317 | 317 |
| Hideout material rows marked FIR | 76 | 76 |
| Unique Hideout material IDs | 119 | 119 |
| Unique item IDs across both sources | 1,314 | 1,293 |

Rows identify an item or candidate for a source. Each choice group may contain several rows for a single quantity. Counts include contextual items, such as equipment, keys and items specific to quests.

## Sources and reproducibility

- Quests and item labels come from the app's Tarkov.dev task and item caches. The existing My PMC evaluator uses `pmc_requirements.json` and the existing trader, story, and group rules. The Hideout Planner consumes the existing normalized station data, with FIR fields from the Tarkov.dev per-mode Hideout endpoint. PvP used the local compact cache. PvE used a separate read of `/pve/hideout` and `/pve/hideout_en`. [Tarkov.dev API documentation](https://tarkov.dev/api) · [Endpoint catalog](https://json.tarkov.dev/endpoints)
- Tarkov Data Manager publishes inventory handovers as `giveItem`, regular item stashes as `plantItem`, beacon placements as `mark` and loadout conditions as separate fields. `findItem` contributes context, including FIR, while its paired handover supplies the consumed quantity. `useItem.count` records actions, with no general conversion to units. [Quest data exporter](https://github.com/the-hideout/tarkov-data-manager/blob/main/src/tarkov-data-manager/jobs/update-quests.mjs)

```powershell
python -m tools.audit_pmc_needed_items
# If the compact PvE cache is missing, pass a PvE response saved separately.
python -m tools.audit_pmc_needed_items --hideout-pve pve-hideout.json --hideout-pve-en pve-hideout-en.json
# Append --item ITEM_ID to inspect an item and its sources.
```

The audit reads snapshots and uses in-memory progress. On this Windows workspace, seven untraced calls per mode gave median times of 78 ms (PvP) and 76 ms (PvE) to evaluate the loaded catalogs and build the item index. A separate `tracemalloc` run peaked at approximately 2.4 MiB in each mode. Measurements exclude catalog loading, network, SQLite, Qt, icons and per-item total queries.

## Reading the results

- Call `calculate_needed_items` after loading the selected mode's catalogs. `NeededItemsProfile.from_progress` reads one mode through the supplied production or Sandbox manager. Rebuild the report on demand after the mode, loaded catalogs, quest or objective progress, station levels, or relevant profile settings change.
- `for_item` gives additive current and future totals, their FIR subsets, and the individual sources. Current covers recorded Active quests and immediate Hideout upgrades whose known requirements are met. Future covers known projected costs for Available and Upcoming quests and later or blocked upgrades. Items with optional objectives, item alternatives, competing completion paths, or unverified unlocks remain in conditional sources. Review that list alongside the totals, including when the additive subtotal is zero. A published amount describes demand before inventory; an exact remaining value describes outstanding objective progress for the additive sources.
- An Active handover with a uniquely matched objective and a recorded count uses the stored number. A missing, ambiguous or invalid count leaves `remaining` unknown. An otherwise additive requirement of five then has a remaining range of 0–5. A recorded zero is an explicit value. Completed quests and fully delivered handovers leave the pending result. Failed quests are omitted pending verification of retry and carry-over rules. Reopening or correcting an Active quest uses the currently saved objective records, which have no attempt identifier.
- Unrecorded Hideout levels and unpublished intermediate levels make affected materials conditional. Built tiers are omitted. A later tier carries its distance and preceding-level blocker. A tier with unverified gates and subsequent tiers retain their dependency on verification, even when material quantities are published.

## Examples from the snapshots

- **Disposable syringe** (`5d1b3f2d86f774253763b735`). In a simulated PvP profile with Fall Ailment (`6a5424ae135497b9df0c68be`) recorded Active and two of the five FIR syringes marked delivered, three FIR syringes remain. Medstation level 1 (`5d484fcd654e7668ec2ec322`) adds one syringe with no FIR flag required, so the additive current total is **four remaining, three FIR**. The matching acquisition objective is visible separately.
- **Fresh Stock** (`69ce21e990144e437802b1e0`). The four Black Division carrier IDs, including `68947a4be4bf255d1b0ca746`, share a single five-unit FIR pool. With two recorded handovers, the pool has three remaining. It supplies zero unconditional units for any specific carrier ID.
- **MS2000 Marker** (`5991b51486f77447b112d44f`). Chemical - Part 4 (`597a0f5686f774273b74f676`), Big Customer (`597a171586f77405ba6887d3`) and Out of Curiosity (`597a160786f77477531d39d2`) publish one marker each. Their three conditional rows carry rival completion IDs. The engine avoids adding them as three units of one route and leaves FIR unspecified for the marker objectives.

## Uncertainties to carry into the UI

| Catalog diagnostic | PvP | PvE |
|---|---:|---:|
| Local objective IDs shared by distinct objectives with items | 28 | 28 |
| Exact duplicate objective record | 1 | 1 |
| Objectives with unclassified item options | 2 | 2 |
| Weapon assemblies with a category lacking an exact component | 15 | 15 |
| Marker objectives without a published FIR field | 73 | 71 |
| Item-use objectives without inventory unit counts | 9 | 9 |
| Sale objectives without a specific item quantity | 5 | 5 |
| Material-bearing upgrades with at least one Verify condition in the audit profile | 14 | 14 |

- Local recursive localization replaces some raw objective IDs with the English description also used as a key by the existing tracker. In First Aid, two distinct raw IDs (`5d27446f86f77475a86565a3` and `5d7782c686f7742fa732bf07`) share the localized key `Hand over the items`. The raw API can preserve future identities. Historical saved counts under a colliding key cannot reliably be assigned to a raw objective. This stage preserves the existing keys and withholds deductions in these cases. [Raw PvP task endpoint](https://json.tarkov.dev/regular/tasks)
- Hunting Trip and Unique Experience each have an empty equipment option set in the snapshots. The report flags the missing item options. The public exporter filters disabled/unavailable candidates, omits objective parent IDs from its output, and excludes the detailed story structure from the production export. Verify the game-specific route, kit, and chapter requirements where the input lacks that information. [Quest data exporter](https://github.com/the-hideout/tarkov-data-manager/blob/main/src/tarkov-data-manager/jobs/update-quests.mjs)
- Gunsmith base weapons and explicitly named parts are available as assembly sources. Category options, full build recipes, direct crafting needs, reusable charges, quest start rewards already spent, and material possession have no reliable inventory-unit quantities in this calculation. Quest items, acquisitions, equipment and keys stay separate from consumable totals. Remaining units for raid actions stay uncertain even if an action counter exists.
