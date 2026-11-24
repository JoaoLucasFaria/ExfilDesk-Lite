# My PMC Main Goals requirements audit

Evidence checked on 2026-11-24. The findings refer to the cited snapshots and patch notes. Patch 1.3.5.0 was announced for the day of the audit. Current live profiles and modes need separate confirmation after that rollout. Story section contains spoilers. [Battlestate announcement](https://t.me/s/escapefromtarkovEN?q=%23EscapefromTarkov)

## Coverage

| Input or finding | PvP Zone (regular) | PvE Zone |
| --- | ---: | ---: |
| Local trader quest records | 503 | 499 |
| TarkovTracker tasks-core records, overlay 1.187 | 496 | 492 |
| Collector graph, including Collector, local effective prerequisites | 13 present, 0 missing | 13 present, 0 missing |
| Collector graph, including Collector, upstream overlay | 11 present, 0 missing | 12 present, 0 missing |
| Old Patterns graph, including the final quest, local and overlay | 5 present, 0 missing | 5 present, 0 missing |
| Campaign chapter IDs found in local trader quest catalogs | 0 of 10 | 0 of 10 |
| Campaign endings with a complete, verified automatic route in My PMC | 0 of 4 | 0 of 4 |

Graph counts describe references. They include an Active-only unlock and exclude the quests that may produce a trader counter point or unlock a trader. The two trader catalogs have 13 Kappa flags each, as does the current overlay, even though the overlay's actual Collector edges differ. The merged local supplemental file contains 540 records, dated 2026-08-26. Seasonal Characters have their own progression per the 1.1.0.0 announcement and are outside the two existing My PMC mode keys. [TarkovTracker PvP](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) · [TarkovTracker PvE](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve) · [Battlestate 1.1.0.0 notes](https://store.steampowered.com/news/posts/?enddate=1785796881&feed=steam_community_announcements)

**Confidence.** Verified data means an exact ID, value or relationship reproduced in an identified source. Corroborated means the sources agree, with shared upstream data noted. Observable means the UI or a recorded game run can confirm the result. Disputed means credible sources disagree. Unknown means there is too little evidence to evaluate it. An in-game task card or controlled unlock observation for the correct mode and patch can resolve disputed gates.

## Kappa Container

The achievement being tracked is obtaining **Secure container Kappa**, a 3×4 container, from Fence's **Collector** (`5c51aac186f77432ea65c552`). The local reward includes one Kappa (`5c093ca986f7740a1867ab12`) and one Armband (DEADSKUL) (`619bddc6c9546643a67df6ee`). Battlestate renamed the earnable Collector achievement to **Dawn of a New Era** in 1.1.0.0. A legacy Kappa Path achievement has different semantics from the current profile's quest status or ownership. A confirmed Collector turn-in is the completion milestone. The app has no reward claim, consumption or equipped-container tracking. [Collector reward and task data](https://raidsignal.com/tasks/collector) · [Battlestate 1.1.0.0 notes](https://store.steampowered.com/news/posts/?enddate=1785796881&feed=steam_community_announcements)

### Direct unlocks

All of the selected direct quest gates are AND requirements in their respective sources. Use the matrix to retain the disagreement instead of combining the rows into one strict rule.

| Condition | Local PvP and PvE | TarkovTracker 1.187 PvP | TarkovTracker 1.187 PvE | Assessment |
| --- | --- | --- | --- | --- |
| Shooter Born in Heaven `5c0bde0986f77479cf22c2f8` | Completed | Completed | Completed | Corroborated |
| Sew it Good - Part 2 `5ae4497b86f7744cf402ed00` | Completed | Completed | Completed | Corroborated |
| The Tarkov Shooter - Part 4 `5bc480a686f7741af0342e29` | Completed | Completed | Completed | Corroborated |
| Chemical - Part 3 `597a0e5786f77426d66c0636` | Completed | Completed | No direct edge; predecessor of Part 4 | Direct gate corroborated for PvP; placement disputed in PvE |
| Chemical - Part 4 `597a0f5686f774273b74f676` | No direct edge | No direct edge | Completed **OR** Failed | Precise overlay hypothesis for PvE, pending in-game confirmation |
| Postman Pat - Part 2 `596760e186f7741e11214d58` | Completed | No edge | No edge | Disputed in both modes; exclude from verified total |
| PMC level | 42 | 42 | 42 | Published catalogs agree; Tarkov Guide quotes wiki minimum 40 |
| Trader LL | LL4 Prapor, Therapist, Skier, Peacekeeper, Mechanic, Ragman and Jaeger | Same | Same | Corroborated; check the seven recorded LLs |
| Fence reputation | ≥ 3.0 | ≥ 3.0 | ≥ 3.0 | Corroborated. Fence LL is a different field |

The public Tarkov.dev-derived views agree with the local five direct tasks. Tarkov Guide documents the missing Postman Pat edge in the wiki and the difference in minimum level. The public views that mirror Tarkov.dev share upstream evidence. No direct skills, faction, Tour or Boreas gate was found on Collector. Reaching traders and their groups can involve additional requirements earlier in the route. [Tarkov Guide discrepancy and hand-ins](https://tarkov.aquapado.com/guide/en/quest/collector/) · [TarkovTracker PvP](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) · [TarkovTracker PvE](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve)

### Prerequisite chains and state

| Quest line | Catalog IDs in progression order | Additional constraints |
| --- | --- | --- |
| Chemical (Skier) | Part 1 `5979f9ba86f7740f6c3fe9f2` → Part 2 `597a0b2986f77426d66c0633` → Part 3 → Part 4 if applicable | Part 1 uses Skier counter `6a59f3ba06c8949abad30871` ≥ 3. Part 3 lists PMC level 9 and Jaeger LL2. Local PvP accepts Part 2 Active or Completed; local PvE sources disagree on Active and the real engine yields Verify for it. The newer overlay accepts Active or Completed on this edge in both modes. |
| Postman Pat (Prapor → Therapist) | Part 1 `59675ea386f77414b32bded2` → Part 2 | Part 1 uses Prapor counter `6a2688488bba18e0b0187a04` ≥ 3. Part 2 needs Part 1 **Active** in both modes. If pursuing the disputed route and Part 2 remains unrecorded, hand in the sealed letter to Therapist while Part 1 is active. A current Completed or Failed Part 1 does not satisfy the start condition. |
| Sew it Good (Ragman) | Part 1 `5ae4495086f77443c122bc40` → Part 2 | Part 1 uses Ragman counter `6a4b4e6a30dac4b01af220aa` ≥ 1. |
| The Tarkov Shooter (Jaeger) | Part 1 `5bc4776586f774512d07cf05` → Part 2 `5bc479e586f7747f376c7da3` → Part 3 `5bc47dbf86f7741ee74e93b9` → Part 4 | Part 1 uses Jaeger counter `6a43a01ccc83aceedd35f09c` ≥ 3. Part 2 lists level 9 and Jaeger LL2, Part 3 level 9, and Part 4 level 17 and Jaeger LL3. |
| Shooter Born in Heaven (Mechanic) | `5c0bde0986f77479cf22c2f8` | Mechanic LL4 group counter `6a3d1c0990e9ffe15463e961` ≥ 1 remains unresolved in both modes, including in overlay 1.187. Counting the overlay's partial pool would include the gated task itself. Keep Verify even with Mechanic LL4 until an eligible producer or bypass is verified. |

Counter membership and mode/faction filters come from existing My PMC rules. An individual producer quest is optional when another eligible completion can satisfy the same counter. The local source lists no direct faction restriction on the audited chain. Choose whichever Chemical turn-in the player actually made. **Big Customer** (`597a171586f77405ba6887d3`) and **Out of Curiosity** (`597a160786f77477531d39d2`) require Chemical - Part 4 Active to open, and the local data records failure triggers among the three turn-ins. A rival completion is a conflict signal from the engine. If the PvE overlay gate is verified in game, a *recorded* Failed Part 4 is sufficient on that edge. Big Customer completion alone supplies neither a Part 4 status nor proof of a Collector unlock. [Postman Pat - Part 2 and Active gate](https://raidsignal.com/tasks/postman-pat-part-2?mode=regular) · [Chemical - Part 4](https://escapefromtarkov.fandom.com/wiki/Chemical_-_Part_4) · [TarkovTracker PvE](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve)

### Hand-ins and progress

Both local mode caches describe **44 different giveItem objectives**, each asking for one item Found in Raid, with no optional hand-ins. The JSON evidence lists each item name, item ID, quantity and FIR requirement per mode. Use saved objective hand-ins as progress and manual FIR inventory as a separate preparation indicator. A staged FIR item could be used by another quest and supplies no evidence of an actual turn-in. [Collector hand-in list](https://tarkov.aquapado.com/guide/en/kappa/)

Report verified milestones separately from hand-ins. For example, a PvP profile with six LL4 gates and two of four corroborated quest gates could show **8/11 tracked unlock requirements met**, with a separate **Fence reputation needs verification** note. Keep the disputed level and Postman Pat outside that denominator, deduplicate repeated dependencies, and show **Items handed in x/44** independently. PvE uses corroborated mandatory gates for its own denominator and labels the Chemical branch separately. Publish a single overall percentage only once the applicable denominator is verified. Full checklist coverage with missing final evidence remains distinct from the goal's Completed state.

## Bigger Pockets

**Expanded PMC pockets** is the publisher's name for the upgrade. The tracked in-game route is Ragman's **Old Patterns**, which changes two 1×1 pockets to 1×2 for six cells in four slots. The cached ordinary item-reward list is empty: expanded pockets are a character benefit. In both caches and overlay 1.187 the chain is linear and identical. Each preceding quest must be Completed, each cache row lists level 42, and the first quest requires Ragman LL4. The audited rows have no extra skill, faction, campaign or quest-counter gate. Ragman access still follows the existing profile and progression rules. [Battlestate's description of expanded pockets](https://store.steampowered.com/app/4090980) · [Old Patterns overview](https://escapefromtarkov.fandom.com/wiki/Old_Patterns) · [Current task data](https://tarkov.aquapado.com/guide/en/quest/old-patterns/)

| Order | Ragman quest | Game data ID | Objective in both local snapshots |
| --- | --- | --- | --- |
| 1 | The Invisible Hand | `6663149cfd5ca9577902e037` | 15 targets subject to the published large-backpack condition. Confirm the exact objective wording in the game. |
| 2 | Circulate | `6663149f1d3ec95634095e75` | Sell a combined 250 backpacks or tactical rigs to Ragman. |
| 3 | Special Offer | `666314a1920800278d0f6746` | Five FIR gear hand-ins, one sample each, with matching find-item steps. Count the find and hand-in pair once for material planning. |
| 4 | Combat Proven | `666314a31cd52e3d040a2e76` | Five qualifying bosses while wearing an eligible Goons Edition rig. |
| 5 | Old Patterns | `666314a50aa5c7436c00908a` | Give Ragman 15 Physical Bitcoin (`59faff1d86f7746c51718c9c`). The objective has no FIR requirement. |

The Unheard Edition directly grants expanded pockets per Battlestate. The Wiki reports that Old Patterns is unavailable on that edition, and historical gameplay guides disagree on availability by edition and mode. Presence of a row in both current public catalogs proves that the route is represented. Confirm reward application and quest visibility in PvE and for players who already have the upgrade. A voluntary, per-mode confirmation of the actual pocket layout is sufficient to represent an already-earned upgrade. No mandatory edition field is needed. If the player records Old Patterns Completed and the reward cannot be observed from the profile, display the completed quest track and allow the player to confirm the expanded pockets. Missing evidence stays unknown. [The Unheard Steam Edition entitlement](https://store.steampowered.com/app/4090980) · [Wiki eligibility note](https://escapefromtarkov.fandom.com/wiki/Old_Patterns) · [Contrasting legacy guide](https://tarkov.help/en/quest/old-patterns)

## Escape Tarkov

**The Ticket** is the campaign's finishing chapter and Terminal is its finale. The audit uses **Escape Tarkov** as the goal label. The documented campaign order is Tour → Falling Skies → The Ticket, with other chapters contributing evidence, access or optional outcomes for particular routes. Below are chapter-level game IDs from the community story index, which derives its chapter structure from a separate TarkovTracker overlay snapshot. They are absent by ID and exact English title from both local side-task catalogs. The chapter index mixes generated guide step IDs, game objective IDs, section headers and alternatives. Only chapter template IDs are listed here. [Battlestate interview on campaign and Terminal](https://playstationinside.fr/article/interview-escape-from-tarkov-english/) · [Story dataset provenance](https://github.com/szepiz/tarkov-quest-data) · [Chapter guide](https://tarkov.aquapado.com/guide/en/story/)

| Chapter | Chapter ID | Tracked by this version of My PMC |
| --- | --- | --- |
| Tour | `68cbd33676fe74b1e80bfd91` | Manual condensed checklist, including a Tour completed stage |
| Falling Skies | `68cbcdc4c964ab83cc0c928e` | Chapter name; armored-case outcome unrecorded |
| The Ticket | `68da33fe00868edcb6025ac4` | Chapter name; decisions, Terminal runs and ending unrecorded |
| Batya | `68da36cf7cff54fc6109874a` | Chapter name; evidence unrecorded |
| The Unheard | `6900927ab7d28358f80b9421` | Chapter name; evidence unrecorded |
| Blue Fire | `68e784b7fa3f1fa3770094ba` | Chapter name; Item 1156 disposition unrecorded |
| They Are Already Here | `6903d779fdfc4078740a4bd0` | Chapter name; ARRS evidence/second chance unrecorded |
| Accidental Witness | `69052e18e680c2d3e3034d3a` | Chapter name; evidence unrecorded |
| The Labyrinth | `68e3a35002661eb2d30ce387` | Chapter name; evidence unrecorded |
| Boreas | `69d38381cea4b428690ea1d9` | Compartment C-1 hard-drive hand-in flag for four documented side quests |

The record for Boreas is a single hand-in. Treat it as a prerequisite only where a verified route uses that milestone. The Tour integer has coarse granularity and can represent access milestones specifically mapped to its steps. For Lightkeeper, the publisher's **To the Light** access chain starts with Lighthouse access through Tour, the seven ordinary traders at LL3, and asking Mechanic. The named chain is absent from both local English caches. Older pages describe Network Provider; preserve “Lightkeeper access confirmed in game” as a route milestone until the current chain and equivalents have stable mapping. Encountering or interacting with Lightkeeper during an applicable story branch remains separate evidence. [Battlestate 1.0.5.0 Boreas notes](https://store.steampowered.com/news/app/3932890/view/703268976281519054) · [Battlestate 1.1.5.0 Lightkeeper notes](https://store.steampowered.com/news/posts/?enddate=1788872855&feed=steam_community_announcements)

### Alternatives and irreversible decisions

| Ending | Documented route | Coverage and open checks |
| --- | --- | --- |
| **Survivor** | Refuse Kerman's initial cooperation and arrange Terminal through Prapor. Returning or keeping the armored case are alternatives. Guides document a Prapor payment of ₽300m or ₽500m respectively, with extra tasks possible on the retained-case route. | High confidence on the decision and Prapor route. Confirm exact mode/patch payments, deadlines and fallback costs in the game. |
| **Savior** | Accept Kerman, agree to collect evidence and complete the full-evidence route. Common published milestones include 8 of 9 major evidence pieces, 40 Physical Bitcoin, Intelligence Center 3, Fence reputation 4.0 and assignments, BTR standing 0.4, Solar Power 1 and the evidence extraction. The minor evidence set is optional for this ending in the cited guide. | Hideout levels are recordable. Reputation, chapter evidence, proof of submission, and final escape are missing. Guided PvP co-op extracts and PvE replacement kill objectives need separate game confirmation before publishing exact checklists. |
| **Debtor** | Accept Kerman and pursue cooperation through the evidence stage, then take the partial-evidence/Lightkeeper alternative to Terminal. Guides describe submitting two major evidence pieces and spending 40 Physical Bitcoin along this path. | The exact evidence cutoff, later assignments and repeat-entry costs are branch- and patch-dependent pending confirmation. |
| **Fallen** | Accept Kerman and decline the evidence work, or enter a documented fallback where applicable, then arrange Terminal with Prapor. Guides describe $1m USD and Solar Power. | Confirm exactly which failure events permit the fallback and whether a late Kappa hand-in applies to the current run. Fallen itself is a recognized campaign ending. |

Sources agree on the separation between refusing Kerman initially and refusing evidence after accepting. The guides treat commitment dialogues and delivering the full evidence set as route-defining points of no return. Preserve the *recorded* keep/give choice as mutually exclusive within a run. Both case choices have documented routes to Kerman, with different steps and costs. Do not close an ending based solely on that case choice. ARRS evidence can be lost by acting in the wrong order, but a second chance is documented. Treat it as an observed branch state with unknown validity until the player confirms the relevant in-game outcome. Failed Terminal attempts have documented retries, so keep attempt history distinct from choosing another ending.

One identifiable side-quest exclusion matters to Savior. **Choose Your Friends Wisely** (`67460662d0fbbc74ca0f7229`) and the two variants of **The Price of Independence** (`6744af0969a58fceba101fed` and `6745cbee909d2013670a4a55`) have mutual completion-triggered failure edges in both local catalogs. A recent gameplay report links the Skier turn-in to losing the Savior BTR assignment. Use the existing quest engine for the exclusion. Treat the effect on BTR standing and the campaign as a route warning until the exact in-game state is observed. [Case choices and ending flow](https://tarkov-stammtisch.de/en/quests/escaping-tarkov) · [The Ticket chapter objectives](https://tarkov.aquapado.com/guide/en/story/the-ticket/) · [Savior evidence and PvE substitution](https://tarkovforge.com/story-guide/endings/savior) · [BTR branch report](https://timesaver.gg/blog/tarkov-the-ticket-quest-guide) · [Debtor objectives](https://www.tarkovproject.app/en/storyline/debtor) · [Fallen objectives](https://www.tarkovproject.app/en/storyline/fallen)

The four endings provide distinct achievements and reward bundles, including ending-specific cosmetics. Community tables show PvE and PvP payout differences. Use the outcome the player confirms for the current run. A local quest marker, an old unlock from another character, Steam achievements without mode context, or a submitted entry item alone cannot establish that outcome. Avoid merging the full objective totals from all branches. [Ending rewards](https://escapefromtarkov.fandom.com/wiki/Endings) · [Battlestate Steam achievements](https://steamcommunity.com/stats/3932890/achievements)

## Proposed model

Use one small versioned goal catalog with app-owned stable IDs. Game quest IDs and documented chapter IDs are references. Goal definitions can be data-only. Do not use chapter English names as keys or store one copy of each quest definition.

| Key | English title and description | Completion evidence |
| --- | --- | --- |
| `kappa_container` | **Kappa Container** · Earn Fence's Kappa reward through Collector | Same-mode Collector Completed. Keep possession separate from completion when needed. |
| `bigger_pockets` | **Bigger Pockets** · Obtain expanded PMC pockets | Same-mode confirmation of the upgrade, with Old Patterns turn-in shown as the in-game route. Existing upgrade provides an alternate terminal path. |
| `escape_tarkov` | **Escape Tarkov** · Complete The Ticket and reach a campaign ending | One recorded current-run ending, keyed as `survivor`, `savior`, `debtor`, or `fallen`. A target ending can be selected independently of the achieved ending. |

- Definition fields include `id`, `name`, `description`, `completion`, `requirementsByMode`, `routes` and `evidence`. Each leaf carries its source, confidence, patch/date and applicable mode. Typed references can point to a quest/status set, objective hand-in, existing counter, Tour milestone, story decision, Hideout level, player confirmation, or an unknown gate with a verification prompt.
- An `allOf` group takes every applicable predicate. `anyOf` takes one qualifying branch or accepted state. `atLeast` handles a verified threshold such as the Savior evidence delivery. For campaign choices, store one observed enum value per decision and separate it from the player's **target**; an editing correction changes the record, while in-game irreversibility remains route metadata. Treat alternate branches as unresolved until enough evidence exists, and count a satisfied OR as one gate.
- Derive `not_started`, `in_progress`, `blocked`, `needs_verification` or `completed` from the mode snapshot. A single verified completion, blocked or unknown reason, and the next confirmed in-game actions explain the derived state. A missing catalog record contributes unknown coverage and must stay distinct from a blocked quest or a failed quest. Saved Active and Failed are actual states, compared by the existing matcher. A Completed quest resolves that quest's own past dependencies without forcing a historical Active state back into the current profile.
- For campaign MVP, track Tour completion (existing), optional confirmations of Falling Skies, key decisions already made and a single result observed in game. Use a short branch milestone list with “needs verification” where the data is incomplete. Leave percentage unavailable until a branch-specific denominator is verified. Capture only additional observations needed by the chosen goal. Fence reputation and BTR standing cannot be derived from configured LL. Currency payments, timers, item submission and access/standing changes also require independent evidence.
- Persist **goal selections** later by the existing `regular`/`pve` mode keys. Use the same mode for all referenced quest, inventory, Hideout, Tour and manual observations. Preserve mode isolation even if an entitlement originates at account level. If story evidence is ever retained across resets, add a run identifier so a prior ending or irreversible choice cannot apply to the new run.

## Future integration

The existing `evaluate_quests()` produces known blockers, uncertainties and alternatives by quest ID. Reuse its evaluation from `MyPmcPage.refresh()` for next actions. Read parsed relationships through `read_prerequisite_groups()` and use the existing status matcher for recorded progression and `ProgressManager` reads for objective, Hideout and inventory data. Use the existing per-mode Tour and Boreas values. The current depth helper gives an estimate and is suitable for ordering equally well-supported recommendations. The display-availability overrides cannot establish a requirement or objective as satisfied.

A future Overview row can show progress, pending checks, and one or two actions. Route to the existing My PMC quest row through `_focus_quest()` once the correct mode and quest list are active. The existing `Open in Quests` route is available from that row. Similar highlighting can annotate a quest already listed once a verified remaining dependency leads to the selected goal. Goals should link to Needed Items and label the relevant existing need source. Retain the same P1–P4 calculations, consumable deduplication and inventory semantics.

Keep the catalog small and load it on demand. Index IDs and cache evaluations by mode, active goal selection and profile snapshot. Reuse already-loaded task indices and recompute affected goals after status, LL or profile changes. Evidence sources and audit probes are development-time inputs. Offline, give priority to saved goal completion, cached requirements and an explicit coverage state when a catalog is unavailable.

## Reproducing the audit

Use the existing cache as input. The commands emit catalog and synthetic-evaluator evidence without opening a profile. The first command runs offline. The second reads the current public snapshots; the checked-in JSON preserves the relevant fields and SHA-256 values from the audited versions. Changing the upstream payload or swapping cache snapshots can legitimately change the result. Pass `--cache-dir` to compare an archived set of the three inputs.

```powershell
python -m tools.audit_pmc_main_goals
python -m tools.audit_pmc_main_goals --public --output audit/pmc_main_goals_audit.json
python -m tools.run_isolated_tests discover -s tools -p "test_pmc_*.py" -q
python -m tools.run_isolated_tests discover -s tools -q
```

The synthetic probes compare USEC and BEAR with a level 1 profile and an advanced profile, and test Active, Completed and Failed prerequisites independently for each mode. Collector remains `needs_review` with recorded direct quest completions and all LLs configured, because Fence reputation is untracked. Postman Pat - Part 2 opens when Part 1 is Active in the probe, and Big Customer shows an exclusivity warning after Chemical - Part 4 is Completed. The same graph can be re-audited with fresh snapshots, while the probes use the current My PMC evaluator and its current sources.

This run reproduced the local portion of the JSON offline and checked both mode graphs, all 44 unique FIR hand-ins, the 15 non-FIR Bitcoin hand-in, and the Collector edge differences in overlay 1.187. The protected runner passed 234 My PMC tests and 261 total tests. The SHA-256 hashes of the real database and preferences matched before and after validation.

The reported `QFont::setPointSize: Point size <= 0 (-1)` warning did not recur in the offscreen Sandbox exercise. A repository search found no direct call to `QFont.setPointSize` in application Python code. The trigger remains unconfirmed.

## Next implementation step

Build a small read-only goal evaluator with fixtures before adding Overview or any persistence. Start with the five-task pockets path and its optional manual ownership confirmation. Add a Collector view with the corroborated gates, the separate FIR checklist and explicit Verify for discrepancies. Confirm Collector eligibility on a controlled PvP and PvE account, the conditions for the Mechanic LL4 counter, and pockets reward delivery in both modes. Then add a campaign summary with manually observed decisions and one final outcome. Publish route percentages only when that route's requirements and mode-specific variants are verified.
