# My PMC Main Goals evaluator audit

The evaluator consumes a mode's existing PMC snapshot and optional observations. It returns goal states, stage states, stable quest and chapter IDs, source confidence, and ordered actions. Quest availability comes from the existing My PMC evaluator and excludes manual visibility overrides. Each result retains the recorded state separately from its inferred state.

## Completion and coverage

| Goal | Completion evidence | Available checks | Remaining verification |
| --- | --- | --- | --- |
| Bigger Pockets | Same-mode observation of expanded pockets | Five recorded Ragman quest states, their unlock conditions, and 15 Physical Bitcoin without FIR for Old Patterns | Old Patterns Completed records the turn-in. Confirm the reward on the character. An existing upgrade also satisfies the goal. |
| Kappa Container | Collector recorded as Completed in the same mode | Corroborated quest gates, seven LL4 requirements, optional observed Fence reputation and the local 44-item FIR checklist with recorded deliveries and inventory shown separately | Level 40 versus 42, Postman Pat - Part 2, the PvE Chemical gate, and the unresolved Mechanic counter for Shooter Born in Heaven. |
| Escape Tarkov | One confirmed ending for the current run | Ten chapters, recorded Tour stage, Boreas C-1 hand-in, optional chapter confirmations, and four alternative endings | Most chapter and route requirements, unlock effects of story decisions, and the final outcome remain unverified until observed. |

The check for PvE Chemical - Part 4 reports whether the observed status meets the overlay's Completed-or-Failed condition. Its confidence remains disputed even when the condition matches. Kappa's subtotals exclude disputed requirements. A counter or trader gate can explain why a reported quest is blocked, and an unresolved gate remains visible alongside any known blockers.

All three goals return subtotals rather than an overall percentage. The evaluator uses In Progress for recorded activity or a known actionable step, Blocked for a demonstrated impediment, Verify for a check that needs confirmation, and Unknown when required data is absent. Available is a stage and action state.

## Reproduce with synthetic profiles

Run the audit from the project root. It reads the local quest and supplemental caches and uses synthetic in-memory profiles for both modes. The optional no-cache run exercises cold offline behavior.

~~~powershell
python -m tools.audit_pmc_main_goals_evaluation
python -m tools.audit_pmc_main_goals_evaluation --without-cache
python -m tools.run_isolated_tests discover -s tools -p "test_pmc_*.py" -q
python -m tools.run_isolated_tests discover -s tools -q
~~~

Run against archived catalog inputs with `--cache-dir`. Save diagnostic JSON to an explicit report path with `--output`. The report labels each catalog with its SHA-256. No SQLite connection or download is needed.

| Simulated profile | Expected evaluation on the audited caches |
| --- | --- |
| Level 1 with locked traders | Bigger Pockets and Kappa are Blocked. The recorded first Tour step supplies the campaign's next action. |
| Level 42 with Ragman LL4 | The Invisible Hand is the first available Bigger Pockets action. |
| Combat Proven Completed with missing earlier records | Old Patterns is the first available action. The quest subtotal remains 1/5. |
| Old Patterns Completed and pocket layout unrecorded | Bigger Pockets returns Verify and asks for confirmation. |
| Expanded pockets observed on a fresh character | Bigger Pockets is Completed with 0/5 quests recorded. |
| Collector at level 41, direct corroborated gates met, Fence reputation 3.0 | Collector remains Verify. PvP reports 4/4 corroborated quests and PvE reports 3/3. The PvE Failed Chemical - Part 4 observation matches the published alternative and remains disputed. |
| Collector Active with one delivery recorded and a different FIR item owned | Kappa is In Progress with 1/44 recorded deliveries. The owned item supplies inventory evidence only. |
| Collector Completed with incomplete local hand-in history | Kappa is Completed while reporting only the deliveries actually recorded. |
| Tour completed, Boreas handoff recorded, Savior selected | Escape Tarkov is In Progress. Boreas and Savior remain unconfirmed as completed. |
| Survivor confirmed with Savior selected | Escape Tarkov is Completed for Survivor. The other endings remain alternatives for a different run. |

Without local catalogs, availability and exact hand-in progress lose coverage. Recorded Collector completion and a confirmed pocket upgrade or ending still resolve the corresponding goal. The integration test exercises this distinction with the real Sandbox profile and verifies that evaluating the goals leaves its SQLite contents and settings unchanged.

## Runtime model

Instantiate `MainGoalsEvaluator` once per mode and catalog snapshot. Pass a same-mode `NeededItemsProfile` with optional `MainGoalsObservations` and inventory to `evaluate()`. An optional `goals` selector returns a subset. Callers can reuse the returned snapshot across presentation surfaces. The small bundled goal catalog is cached on demand. One quest-evaluation pass is shared across both quest goals in a call. A campaign-only call skips it.

## Interface integration

Main Goals and Overview share the evaluation of the current profile snapshot. The detailed tab refreshes when quest or profile data, relevant hand-ins, inventory, or manual observations change. Overview with zero tracked goals skips evaluation.

SQLite stores tracked IDs in `pmc_tracked_goals` and nullable observations in `pmc_goal_observations`. Editing one observation preserves the others. Clearing an achieved ending prepares the current mode for a new recorded outcome and preserves the desired ending. The migration adds the two tables to existing profiles.

The isolated UI tests cover navigation by quest ID, missing catalogs, persisted selection and observations, and reuse of the evaluation on tab changes. The Sandbox test also changes tracking and pocket confirmation through the actual UI and verifies the separation from the simulated production profile. Exact rule gaps are documented in [the requirements audit](pmc_main_goals_audit.md).

## Tracked goals and item priorities

The same audit command reports `starter_priorities`. With the 503-quest PvP and 499-quest PvE catalogs, a level 1 synthetic profile with locked traders and no deliveries moves 44 Collector item priorities from Verify to P2 in each mode when Kappa is tracked. Quest-access restrictions remain visible. A cold run without local catalogs produces zero verified promotions.

The priority layer matches the quest, objective and item IDs against an existing simple delivery. It preserves published quantities and FIR while subtracting recorded deliveries. P1 and base timing remain independent of the effective priority. Old Patterns uses the same match for the 15 non-FIR Bitcoin. Escape Tarkov route costs remain conditional with the current route evidence.

On the local catalogs the priority pass took about 11 ms without tracking and 13 ms with Kappa tracked, measured as the median of 35 isolated runs per mode. An offscreen first gallery expansion took about 27 ms, with six visible cards eligible for thumbnail requests. The image lightbox uses a single asynchronous request for the published larger variant and a bounded local cache.

The Tasks preview uses cached objective text, maps, counts and FIR. The audited snapshots offer no dedicated quest descriptions. Sandbox integration covers Main Goals → Tasks → Quests navigation by ID with the database unchanged during the preview.
