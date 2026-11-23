# My PMC progression audit

| Mode | Quests | Calculable counter conditions | Witnessed starts | No witnessed start | Missing start references | Missing failure references | Circular references | Proven contradictions | Disputed status rules |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| regular | 503 | 161/168 | 425 | 78 | 1 | 0 | 0 | 0 | 0 |
| pve | 499 | 161/168 | 423 | 76 | 2 | 0 | 0 | 0 | 2 |

A witnessed start means the production evaluator returned Available with no blockers, missing quests or uncertainties in at least one run. Verify is the evaluator's uncertain state within the My PMC Upcoming tab.

Generate a fresh report with `python -m tools.audit_pmc_full_progression --output PATH`.
This reads the local caches and keeps profiles in memory. Use `--plan PATH` to
replay a custom JSON checkpoint list. The historical before/after comparison
below used the pre-fix evaluator as the `reference` argument to `build_report`.
A standard CLI run uses the current evaluator and generates full per-quest and
event records for its input catalogs.

These SHA-256 digests identify the snapshots used for this summary.

| Input | SHA-256 |
| --- | --- |
| `cache/tasks_regular.json` | `da8c8cf8200942de73945a8764d6869aa7ddb8190bb3447b612fb12f2886949c` |
| `cache/tasks_pve.json` | `086ecef8bf835f3c6e7d17b1263e3c8c17a50b3da46e66630f116cd19d62dc48` |
| `cache/pmc_requirements.json` | `bd03b33ff0d13312bb0ed4c93cbc19a1ea03940574527c925c6a0bee5cf1983a` |
| `app/models/pmc_group_counters.json` | `2e8e09a1a4a431fa9e606eb3e9f8e4bd58fb091a9a865db0a8b9df6458f89647` |

`regular` identifies the PvP catalog and `pve` identifies the PvE catalog.

## Simulation inputs and confidence

Each faction and mode starts at level 1 with an empty quest history, Tour at Ground Zero and Therapist, Ragman and Fence at LL1. Other trader access and changes in level, LL, Tour and Boreas are recorded as explicit checkpoints or catalog trader-unlock rewards. LL checkpoints apply to already accessible core traders.

Available quests can be started. Turn-ins model successfully finishing accepted objectives when the evaluator reports no uncertainty. An opted-in failure requires a catalog raid failure condition. Quest objectives, XP, reputation, timed unlocks and all in-game routes are outside the simulation. A start witnessed in one simulation is conditional on those recorded inputs.

The machine-readable report includes exact checkpoints, events, quest status transitions, alternative prerequisites witnessed, and blocker and uncertainty messages at the start and end of each run.

## Simulation results

| Mode | Faction | Policy | Starts | Turn-ins | Raid failures | Active at end | Verify at end | Quests with witnessed OR options | Engine findings | Event limit |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| regular | USEC | skier_chemical | 406 | 401 | 0 | 5 | 27 | 5 | 0 | Within limit |
| regular | USEC | prapor_chemical | 405 | 401 | 0 | 4 | 28 | 4 | 0 | Within limit |
| regular | USEC | therapist_chemical | 399 | 394 | 1 | 4 | 28 | 4 | 0 | Within limit |
| regular | BEAR | skier_chemical | 404 | 399 | 0 | 5 | 27 | 5 | 0 | Within limit |
| regular | BEAR | prapor_chemical | 403 | 399 | 0 | 4 | 28 | 4 | 0 | Within limit |
| regular | BEAR | therapist_chemical | 397 | 392 | 1 | 4 | 28 | 4 | 0 | Within limit |
| pve | USEC | skier_chemical | 404 | 399 | 0 | 5 | 25 | 5 | 0 | Within limit |
| pve | USEC | prapor_chemical | 403 | 399 | 0 | 4 | 26 | 4 | 0 | Within limit |
| pve | USEC | therapist_chemical | 397 | 392 | 1 | 4 | 26 | 4 | 0 | Within limit |
| pve | BEAR | skier_chemical | 402 | 397 | 0 | 5 | 25 | 5 | 0 | Within limit |
| pve | BEAR | prapor_chemical | 401 | 397 | 0 | 4 | 26 | 4 | 0 | Within limit |
| pve | BEAR | therapist_chemical | 395 | 390 | 1 | 4 | 26 | 4 | 0 | Within limit |

### Dependencies and gates

Counts refer to quests in the catalog. A quest can count in several rows.

| Requirement | PvP | PvE |
| --- | ---: | ---: |
| Accepts Active | 22 | 20 |
| Accepts Completed | 195 | 195 |
| Accepts Failed | 5 | 5 |
| Alternative start paths | 7 | 7 |
| Triggers from another quest | 23 | 23 |
| Raid failure objectives | 13 | 13 |
| Tour or Boreas | 16 | 16 |
| Explicit trader LL requirement | 280 | 280 |
| Faction restriction | 36 | 36 |

27 quest IDs are PvP-only and 23 are PvE-only. 3 shared IDs have different recorded requirements. 1 shared IDs have a witnessed start in only one mode.

### Exclusive turn-in paths

| Mode | Faction | Policy | Chemical turn-in | Supply Plans turn-in |
| --- | --- | --- | --- | --- |
| regular | USEC | skier_chemical | Chemical - Part 4 | Kind of Sabotage |
| regular | USEC | prapor_chemical | Big Customer | Supply Plans |
| regular | USEC | therapist_chemical | Out of Curiosity | Supply Plans |
| regular | BEAR | skier_chemical | Chemical - Part 4 | Kind of Sabotage |
| regular | BEAR | prapor_chemical | Big Customer | Supply Plans |
| regular | BEAR | therapist_chemical | Out of Curiosity | Supply Plans |
| pve | USEC | skier_chemical | Chemical - Part 4 | Kind of Sabotage |
| pve | USEC | prapor_chemical | Big Customer | Supply Plans |
| pve | USEC | therapist_chemical | Out of Curiosity | Supply Plans |
| pve | BEAR | skier_chemical | Chemical - Part 4 | Kind of Sabotage |
| pve | BEAR | prapor_chemical | Big Customer | Supply Plans |
| pve | BEAR | therapist_chemical | Out of Curiosity | Supply Plans |

## Confirmed engine defects and before/after comparison

- The evaluator treated the supplemental status as confirmed when the two sources disagreed on that prerequisite. A disputed status now produces an uncertainty. Confidence is high for the contradictory classifications; actual Active acceptance remains unresolved. [Source 1](https://json.tarkov.dev/pve/tasks) [Source 2](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve)

**regular** compared on 134 identical profile snapshots.
- All classifications matched.
- The audit recorded 0 unexpected classification changes.

**pve** compared on 134 identical profile snapshots.
- Chemical - Part 3 (`597a0e5786f77426d66c0636`) changed from Available → Verify.
- Hell on Earth - Part 2 (`666314b2a9290f9e0806cca3`) changed from Available → Verify.
- The audit recorded 0 unexpected classification changes.

## Missing or conflicting input

The JSON includes a frequency table of end-of-run uncertainties. Counts are per quest. Special trader access, unlock delays and prestige requirements require profile data outside the simulated inputs.

- regular Information Source (`63966faeea19ac7ed845db2c`) references absent `625d7005a4eb80027c4f2e09` through a mandatory edge. Confidence is high for the catalog gap.
- pve Chemical - Part 3 (`597a0e5786f77426d66c0636`) has conflicting requirements for `597a0b2986f77426d66c0633`. Shared status: complete. Disputed status: active.
- pve Hell on Earth - Part 2 (`666314b2a9290f9e0806cca3`) has conflicting requirements for `666314b0acf8442f8b0531a1`. Shared status: complete. Disputed status: active.
- pve Information Source (`63966faeea19ac7ed845db2c`) references absent `625d7005a4eb80027c4f2e09` through a mandatory edge. Confidence is high for the catalog gap.
- pve Provide Viewership (`675c15fbf7da9792a4059871`) references absent `66058cb5ae4719735349b9e8` through a mandatory edge. Confidence is high for the catalog gap.

### External follow-up

- Information Source retains an absent predecessor in the supplemental snapshot. The current Lightkeeper chain and access need confirmation in this catalog. Confidence is high for missing local dependency. [Source 1](https://www.escapefromtarkov.com/news/id/408) [Source 2](https://tarkov.aquapado.com/guide/en/start/)
- Provide Viewership references a PvP Easy Money template in PvE. The PvE wiki link does not establish its accepted status in the game. Confidence is high for missing local dependency. [Source 1](https://json.tarkov.dev/pve/tasks) [Source 2](https://tarkov.aquapado.com/guide/en/quest/provide-viewership/)
- A Helping Hand has conflicting public requirements for player level and Mechanic LL. The exact in-game start rule remains unresolved. Confidence is high for conflicting sources. [Source 1](https://tarkov.aquapado.com/guide/en/quest/a-helping-hand/)
- Building Foundations has a recorded Swift Retribution branch. The Inevitable Response branch still needs evidence of accepted states, and BTR Driver access needs a profile input. Confidence is high for omitted alternate status. [Source 1](https://tarkov.aquapado.com/guide/en/quest/building-foundations/)
- Seven LL4 comparisons have no verified increment rule. Special trader access, unmodeled events, reputation and timed unlocks can also limit the simulation. Confidence is high for unsupported increment evidence. [Source 1](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) [Source 2](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve)

**regular unresolved counters**  Best Job in the World (`63a9ae24009ffc6a551631a5`) (>= 1), Escort (`60e71b62a0beca400d69efc4`) (>= 2), Goals and Means (`68db9c7557bc51a8c804c14b`) (>= 1), Intimidator (`60e71bb4e456d449cd47ca75`) (>= 1), Shooter Born in Heaven (`5c0bde0986f77479cf22c2f8`) (>= 1), Special Order (`68ee1c18b4e5bc9a68018cd7`) (>= 2), Unique Experience (`675c1ff1a757ddd00404f0aa`) (>= 1)

**pve unresolved counters**  Best Job in the World (`63a9ae24009ffc6a551631a5`) (>= 1), Escort (`60e71b62a0beca400d69efc4`) (>= 2), Goals and Means (`68db9c7557bc51a8c804c14b`) (>= 1), Intimidator (`60e71bb4e456d449cd47ca75`) (>= 1), Shooter Born in Heaven (`5c0bde0986f77479cf22c2f8`) (>= 1), Special Order (`68ee1c18b4e5bc9a68018cd7`) (>= 2), Unique Experience (`675c1ff1a757ddd00404f0aa`) (>= 1)

## Circles, contradictions and scenario limits

- regular has 0 circular groups and 0 quests with a proven contradiction in their catalog start conditions.
- pve has 0 circular groups and 0 quests with a proven contradiction in their catalog start conditions.

The per-quest table marks any quest without a witnessed start. Conditions involving story, LL, faction, unknown counters or exclusive histories can limit a run. The JSON also records which Completed or Failed upstream states cannot satisfy a specific start edge and keeps start dependencies separate from raid and exclusivity failure conditions.

## Complete catalog results

Initial states show USEC / BEAR. Final states show each faction's distinct results across all policies. See the JSON for the full known requirements and explanations per quest and policy.

### regular

| Quest | Trader | Initial USEC / BEAR | Final USEC | Final BEAR | Witnessed start |
| --- | --- | --- | --- | --- | --- |
| A Bitter Victory (`69c277f3ea6da9c23e07f8d2`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Ask for Directions (`674492b6909d2013670a347a`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Battery Change (`6744a728352b4da8e003eda9`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Battery Change (`6744a9dfef61d56e020b5c4a`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Building Foundations (`673f629c5b555b53460cf827`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Discombobulate (`6744aca8d3346c216702c583`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hangover (`69c2a2d004de49c8f0055a3d`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hot Wheels (`673f4e956f1b89c7bc0f56ef`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hot Wheels - Let's Try Again (`673f5a4976553f78350bdac1`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Inevitable Response (`673f6027352b4da8e00322d2`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Natural Exchange (`6740a02a69a58fceba0ff399`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Protect the Sky (`6744ab1def61d56e020b5c56`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Saving Private Roman (`69c27158e350f01390049e77`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Sensory Analysis - Part 2 (`67a096ed77dd677f600804ba`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Shipping Delay - Part 2 (`673f2cd5d3346c2167020484`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Stick to It (`69c26c07683c9831020018c7`) | BTR Driver | Verify / Verify | Verify | Verify | None in these runs |
| Swift Retribution (`6745fcded0fbbc74ca0f721d`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Price of Independence (`6744af0969a58fceba101fed`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Price of Independence (`6745cbee909d2013670a4a55`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Against the Conscience - Part 1 [PVP ZONE] (`66058ccbc7f3584787181478`) | Fence | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Between Two Fires [PVP ZONE] (`66058ccf06ef1d50a60c1f48`) | Fence | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Collector (`5c51aac186f77432ea65c552`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Compensation for Damage - Barkeep (`61e6e615eea2935bc018a2c5`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Collection (`61e6e621bfeab00251576265`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Trust (`61e6e5e0f5b9633f6719ed95`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Wager (`61e6e60223374d168a4576a6`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Wergild (`61e6e60c5ca3b3783662be27`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Establish Contact (`6672d9def1c88688a707d042`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Friend Among Strangers (`66631489acf8442f8b05319f`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Immunity (`6663148ca9290f9e0806cca1`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Is This a Reference? (`66d9cbb67b491f9d5304f6e6`) | Fence | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Small Business - Part 1 (`6663148ed7f171c4c20226c1`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Small Business - Part 2 (`6663149196a9349baa021baa`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Small Business - Part 3 (`66631493312343839d032d22`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Choice (`60effd818b669d08a35bfad5`) | Fence | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Wedge Between Us (`69ce1cfb298a6529b30d712b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Acquaintance (`5d24b81486f77439c92d6ba8`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| All This Filth... (`600302d73b897b11364cd161`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 3 (`63a511ea30d85e10e375b045`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 4 (`6391372c8ba6894d155e77d7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 5 (`64ee99639878a0569d6ec8c9`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Cease Fire! (`639136e84ed9512be67647db`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Claustrophobia (`669fa3979b0ce3feae01a130`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Courtesy Visit (`5d25e48186f77443e625e386`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dragnet (`669fa3a08b4a64b332041ff7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Every Hunter Knows This (`66b38e144f2ab7cc530c3fe7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| First Aid (`5d25e46e86f77409453bce7c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fishing Place (`5d25e4b786f77408251c4bfc`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Forester's Duty (`66ab9da7eb102b9bcd08591c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hunting Trip (`5d25e4ca86f77409dd5cdf2c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Nostalgia (`5d25e4ad86f77443e625e387`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pest Control (`608a768d82e40b3c727fd17d`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Reserve (`5d25e4d586f77443e625e388`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rite of Passage (`675c1ec7a46173572a0bf20a`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rough Tarkov (`66b38c7bf85b8bf7250f9cb6`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shady Business (`5d25e48d86f77408251c4bfb`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Slaughterhouse (`63a9b36cc31b00242d28a99f`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Stray Dogs (`626bdcc3a371ee3a7a3514c5`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Swift (`60e729cf5698ee7b05057439`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Delicious Sausage (`63a88045abf76d719f42d715`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Hermit (`61904daa7d0d857927447b9c`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Huntsman Path - Administrator (`639136df4b15ca31f76bc31f`) | Jaeger | Other faction / Upcoming | Other faction | Completed | BEAR |
| The Huntsman Path - Administrator (`6a45208043b8d7604d00b8d5`) | Jaeger | Upcoming / Other faction | Completed | Other faction | USEC |
| The Huntsman Path - Angry Watchman (`5d25e44386f77409453bce7b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Big Game (`64e7b971f9d6fa49d6769b44`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Control (`6a4532e48e82d8ffea0c3eae`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Controller (`5d25e2d886f77442734d335e`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Huntsman Path - Crooked Cop (`6578eb36e5020875d64645cd`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Eraser (`5d25e44f86f77443e625e385`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Factory Chief (`60c0c018f7afb4354815096a`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Forest Cleaning (`5d25e2cc86f77443e47ae019`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Justice (`5d25e43786f7740a212217fa`) | Jaeger | Other faction / Upcoming | Other faction | Completed | BEAR |
| The Huntsman Path - Liberation (`5d25e45e86f77408251c4bfa`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Outcasts (`6179ad0a6e9dd54ac275e3f2`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Relentless (`60e71e8ed54b755a3b53eb67`) | Jaeger | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Huntsman Path - Sadist (`5edab4b1218d181e29451435`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Secured Perimeter (`5d25e2b486f77409de05bba0`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Sellout (`5d25e2e286f77444001e2e48`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Trophy (`5d25e2c386f77443e7549029`) | Jaeger | Upcoming / Other faction | Completed | Other faction | USEC |
| The Huntsman Path - Woods Keeper (`5d25e2ee86f77443e35162ea`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Cold Blooded (`5d25d2c186f77443e35162e5`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Combat Medic (`5d25e2a986f77409dd5cdf2a`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Eagle-Owl (`5d25e29d86f7740a22516326`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Junkie (`5eaaaa7c93afa0558f3b5a1c`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Thrifty (`5d25b6be86f77444001e1b89`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Tough Guy (`5d25cf2686f77443e75488d4`) | Jaeger | Upcoming / Upcoming | Completed / Failed | Completed / Failed | USEC, BEAR |
| The Survivalist Path - Unprotected but Dangerous (`5d25aed386f77442734d25d2`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Wounded Beast (`5d25c81b86f77443e625dd71`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Zhivchik (`5d25bfd086f77442734d3007`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 1 (`5bc4776586f774512d07cf05`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 2 (`5bc479e586f7747f376c7da3`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 3 (`5bc47dbf86f7741ee74e93b9`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 4 (`5bc480a686f7741af0342e29`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 5 (`5bc4826c86f774106d22d88b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 5 (`5bc4836986f7740c0152911c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 6 (`5bc4856986f77454c317bea7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 7 (`5bc4893c86f774626f5ebf3e`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Hounds (`665eeacf5d86b6c8aa03c79b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Work Smarter (`675c1cf4a757ddd00404f0a3`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Following the Bread Crumbs (`639670029113f06a7c3b2377`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Information Source (`63966faeea19ac7ed845db2c`) | Lightkeeper | Verify / Verify | Verify | Verify | None in these runs |
| Keeper's Word (`67a09761e720611a6a01f288`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Make an Impression (`6396701b9113f06a7c3b2379`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Missing Informant (`63966fbeea19ac7ed845db2e`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Order From Outside (`673f61a066e6a521aa04b62b`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Payback (`63966fd9ea19ac7ed845db30`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Provocation (`63966ff54c3ef01b6f3ffad8`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Return the Favor (`63966fe7ea74a47c2d3fc0e6`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Simple Side Job (`6745fdddd3346c216702e0bf`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Snatch (`63966fccac6f8f3c677b9d89`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Spotter (`6396700fea19ac7ed845db32`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Surprise Gift [PVP ZONE] (`67e993b1ac26bf29380a320b`) | Lightkeeper | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Trouble in the Big City (`63967028c4a91c5cb76abd81`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| A Helping Hand (`6752f6d83038f7df520c83e8`) | Mechanic | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Airmail (`666314b8312343839d032d24`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Back Door (`6089736efa70fc097863b8f6`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Bad Habit (`5ac3475486f7741d6224abd3`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Black Swan (`669fa39b91b0a8c9680fc467`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 1 (`626bd75e47ea7f506e5493c5`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 2 (`63913715f8e5dd32bf4e3aaa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Calibration (`60e71d23c1bfa3050473b8e6`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Camera, Action! (`666314c10aa5c7436c00908c`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemistry Closet (`5f04886a3937dc337a6b8238`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Corporate Perks (`65733403eefc2c312a759ddb`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Corporate Secrets (`6179b3bdc7560e13d23eeb8d`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Energy Crisis (`6179b3a12153c15e937d52bc`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Farming (`5ac3462b86f7741d6118b983`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Farming - Part 2 (`5ac3460c86f7742880308185`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fertilizers (`5c1128e386f7746565181106`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Goals and Means (`68db9c7557bc51a8c804c14b`) | Mechanic | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Gunsmith - AK-105 (`5ae327c886f7745c7b3f2f3f`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - AKM (`5ae3270f86f77445ba41d4dd`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - AKS-74N (`5ae3277186f7745973054106`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - AKS-74U (`5ac2426c86f774138762edfe`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - AS VAL (`5ae3280386f7742a41359364`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - HK MP5 (`5ac2428686f77412450b42bf`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - M4A1 (`5ac244eb86f7741356335af1`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith - MP-133 (`5ac23c6186f7741247042bad`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - MPX (`5b47799d86f7746c5d6a5fd8`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith - Model 870 (`5ae3267986f7742a413592fe`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - OP-SKS (`639872f9decada40426d3447`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - P226R (`639872fa9b4fb827b200d8e5`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith - Vector 9x19 (`639872fc93ae507d5858c3a6`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith Master - Part 1 (`639872fe8871e1272b10ccf6`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 10 (`64f83bb69878a0569d6ecfbe`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 11 (`64f83bcdde58fc437700d8fa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 12 (`676529af9c90953d090882e7`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 13 (`64f83bd983cfca080a362c82`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 2 (`5ac244c486f77413e12cf945`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 3 (`5ac242ab86f77412464f68b4`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 4 (`5b47749f86f7746c5d6a5fd4`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 5 (`5b477b6f86f7747290681823`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 6 (`639873003693c63d86328f25`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 7 (`5b477f7686f7744d1b23c4d2`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 8 (`63987301e11ec11ff5504036`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 9 (`5b47825886f77468074618d3`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hidden Layer (`67a096577e86e067eb045733`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hobby Club (`684009026ceedc792c09b2a7`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hypotheses Testing (`67a0970f05d1611ed90be75d`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Ill-Wisher (`5ac3467986f7741d6224abc2`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Import (`5c139eb686f7747878361a6f`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Insider (`5ac3479086f7742880308199`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Introduction (`5d2495a886f77425cd51e403`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Needle in a Haystack (`67a0964e972c11a3f507731b`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Offensive Reconnaissance (`67a0970744893b9f3f0d9b68`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Passion for Ergonomics (`675c1570526ff496850895d9`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Playing the Market (`5ac345dc86f774288030817f`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Psycho Sniper (`5c0be13186f7746f016734aa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rat Hunting (`5ac346a886f7744e1b083d67`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Saving the Mole (`657315e4a6af4ab4b50f3459`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Scout (`5ac3477486f7741d651d6885`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Secrets of Polikhim (`66aa74571e5e199ecd094f18`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Semiconductor Crisis (`5ac3464c86f7741d651d6877`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Setting Priorities (`6942b44f891369fc790e385a`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shady Contractor (`67a09636b8725511260bc421`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shooter Born in Heaven (`5c0bde0986f77479cf22c2f8`) | Mechanic | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Signal - Part 3 (`5ac346cf86f7741d63233a02`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Signal - Part 4 (`5ac346e886f7741d6118b99b`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Steady Signal (`6578ec473dbd035d04531a8d`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Surplus Goods (`6089732b59b92115597ad789`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Surveillance (`639135e8c115f907b14700aa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Courier (`60e71d6d7fcf9c556f325055`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Door (`64ee9df4496db64f9b7a4432`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Secret to Productivity (`6573382e557ff128bf3da536`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Watching You (`639136fa9444fb141f4e6eee`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Cargo X (`5a27bb1e86f7741f27621b7e`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Cargo X - Part 3 (`5a27bb5986f7741dfb660900`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical Experiments (`5a27bafb86f7741c73584017`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Confidential Info (`67a09724972c11a3f5077324`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Counteraction (`6179b5eabca27a099552e052`) | Peacekeeper | Upcoming / Other faction | Completed | Other faction | USEC |
| Demonstration Model (`6a5cd2178fd7c2b201032f3f`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Eagle Eye (`5a27b80086f774429a5d7e20`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fishing Gear (`5a27b75b86f7742e97191958`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fuel Shortage (`5a0327ba86f77456b9154236`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gifts from Tarkov (`61958c366726521dd96828ec`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hiking (`6a5c1578f2689567c30eb0f3`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Humanitarian Supplies (`5a27b87686f77460de0252a8`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| I Need More Power (`5a03296886f774569778596a`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Insomnia (`5c0bd01e86f7747cdd799e56`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Master Key (`5a0449d586f77474e66227b7`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Mentor (`5d6fbc2886f77449d825f9d3`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Metal Birds (`5b4794cb86f774598100d5d4`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| New Paths (`66aa58245ab22944110db6e9`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| One Less Loose End (`669fa38fad7f1eac2607ed46`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| One-Way Ticket (`5a03153686f77442d90e2171`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Overpopulation (`6179aff8f57fb279792c60a1`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Peaceful Atom (`69ce1f84ebbdbf36a200627c`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Peacekeeping Mission (`5c0d4c12d09282029f539173`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Revision - Lighthouse (`6179b4d1bca27a099552e04e`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Revision - Reserve (`6086c852c945025d41566124`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Revision - Streets of Tarkov (`639135f286e646067c176a87`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Road Closed (`639282134ed9512be67647ed`) | Peacekeeper | Upcoming / Other faction | Completed | Other faction | USEC |
| Samples (`5edac020218d181e29451446`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Scrap Metal (`5a27b7d686f77460d847e6a6`) | Peacekeeper | Upcoming / Upcoming | Verify | Completed | BEAR |
| Secret Message (`6a5ccda873f06065630d61b0`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Seizing the Initiative (`675c1d6d59b0575973008fc7`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Spa Tour - Part 2 (`5a03173786f77451cb427172`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Spa Tour - Part 6 (`5a27ba9586f7741b543d8e85`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Equipment (`60e71ce009d7c801eb0c0ec6`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| TerraGroup Employee (`5edac63b930f5454f51e128b`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Cleaner (`60e71c9ad54b755a3b53eb66`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Cult (`5a27b9de86f77464e5044585`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Guide (`5c0d4e61d09282029f53920e`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Tigr Safari (`5a27b7a786f774579c3eb376`) | Peacekeeper | Upcoming / Upcoming | Completed | Verify | USEC |
| Tracker (`5a27bb3d86f77411ea361a21`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Trophies (`60e71ccb5688f6424c7bfec4`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Weapons Circulation (`5a27ba1c86f77461ea5a3c56`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 1 (`5a27bb8386f7741c770d2d0a`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 2 (`5a27bbf886f774333a418eeb`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 3 (`5a27bc1586f7741f6d40fa2f`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 4 (`5a27bc3686f7741c73584026`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 5 (`5a27bc6986f7741c7358402b`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 6 (`5a27bc8586f7741b543d8ea4`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wiring the Vessel (`69e5583240c3e6c8ba0edbd5`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Worst Job in the World (`63a9b229813bba58a50c9ee5`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Your Car Needs a Service (`639135534b15ca31f76bc317`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Anesthesia (`5eda19f0edce541157209cee`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Background Check (`5936da9e86f7742d65037edf`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Bad Rep Evidence (`5967530a86f77462ba22226b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Belka and Strelka (`675c3507a06634b5110e3c18`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Best Job in the World (`63a9ae24009ffc6a551631a5`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Big Customer (`597a171586f77405ba6887d3`) | Prapor | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Capturing Outposts (`60e71b9bbd90872cb85440f3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Debut (`5936d90786f7742b1420ba5b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Delivery From the Past (`59674eb386f774539f14813a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| District Patrol (`64e7b9bffd30422ed03dad38`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Documents (`60896b7bfa70fc097863b8f5`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy Job (`6179ac7511973d018217d0b9`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy Job - Part 2 (`6179acbdc760af5ad2053585`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy-Breezy (`669fa3a40c828825de06d6a1`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Escort (`60e71b62a0beca400d69efc4`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Forge a Friendship (`6740a15566e6a521aa051b15`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Gendarmerie - Mall Cop (`64e7b99017ab941a6f7bf9d7`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gendarmerie - Tickets, Please (`64e7b9a4aac4cd0a726562cb`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Getting Some Air (`6574e0dedc0d635f633a5805`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Glory to CPSU (`64f5aac4b63b74469b6c14c2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Glory to CPSU - Part 1 (`639135b04ed9512be67647d7`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Green Corridor (`639136d68ba6894d155e77cf`) | Prapor | Other faction / Upcoming | Other faction | Completed | BEAR |
| Grenadier (`5c0d190cd09282029f5390d8`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Half-Empty (`6740a2c17e3818d5bb0648b6`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hell on Earth - Part 1 (`666314b0acf8442f8b0531a1`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hell on Earth - Part 2 (`666314b2a9290f9e0806cca3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Ice Cream Cones (`59675d6c86f7740a842fc482`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Intimidator (`60e71bb4e456d449cd47ca75`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Ironclad Proof (`59ca1a6286f774509a270942`) | Prapor | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| Job for a Patriot (`64f5deac39e45b527a7c4232`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Kings of the Rooftops (`639136f086e646067c176a8b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Luxurious Life (`657315e1dccd301f1301416a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| No Place for Renegades (`60896bca6ee58f38c417d4f2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Oil Change (`69ce1de03e15cd80bd06f6c9`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Oil Run (`59c124d686f774189b3c843f`) | Prapor | Other faction / Upcoming | Other faction | Completed | BEAR |
| Our Own Land (`6179b5b06e9dd54ac275e409`) | Prapor | Other faction / Upcoming | Other faction | Completed | BEAR |
| Perfect Mediator (`5c12452c86f7744b83469073`) | Prapor | Upcoming / Upcoming | Completed | Upcoming | USEC |
| Possessor (`669fa399033a3ce9870338a8`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Postman Pat - Part 1 (`59675ea386f77414b32bded2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Power of Persuasion (`63a5cf262964a7488f5243ce`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Properties All Around (`6573397ef3f8344c4575cd87`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Reconnaissance (`626bd75c71bd851e971b82a5`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Regulated Materials (`5d4bec3486f7743cac246665`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Search Mission (`5fd9fad9c1ce6b1a3b486d00`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shaking Up the Teller (`5967725e86f774601a446662`) | Prapor | Upcoming / Other faction | Completed | Other faction | USEC |
| Shipping Delay - Part 1 (`673f348dd3346c21670217e7`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Shooting Cans (`657315df034d76585f032e01`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shootout Picnic (`59674cd986f7744ab26e32f2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Comms (`66ab970848ddbe9d4a0c49a8`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Order (`68ee1c18b4e5bc9a68018cd7`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Stick in the Wheel (`6740a3f4eca8acb2d2055159`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Art of Explosion (`67b45467814ab0ffa000c7e7`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Bunker (`5ede55112c95834b583f052a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Bunker - Part 2 (`5ede567cfa6dc072ce15d6e3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Good Times - Part 1 (`666314b4d7f171c4c20226c3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Good Times - Part 2 (`666314bafd5ca9577902e03a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 1 (`59c512ad86f7741f0d09de9b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 2 (`59c50a9e86f7745fef66f4ff`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 3 (`59c50c8886f7745fed3193bf`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 4 (`59ca264786f77445a80ed044`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 5 (`59ca29fb86f77445ab465c87`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 6 (`59ca2eb686f77445a80ed049`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Import (`5c0bd94186f7747a727f09b2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Unique Experience (`675c1ff1a757ddd00404f0aa`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Viewer (`666314bd920800278d0f6748`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| You've Got Mail (`6391359b9444fb141f4e6ee6`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Big Loss (`5ae4493d86f7744b8e15aa8f`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| A Fuel Matter (`608974d01a66564e74191fc0`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Akimbo (`6a7af2e48fddc3979d0510b8`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Another Shipping Delay (`6740b60c60a98cad1b0e0aa0`) | Ragman | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Antique Enthusiast (`5c1141f386f77430ff393792`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Audiophile (`639135bbc115f907b14700a6`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Audit (`638fcd23dc65553116701d33`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Ballet Lover (`639135a7e705511c8a4a1b78`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Big Sale (`5ae448e586f7744dcf0c2a67`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Booze (`60e71dc67fcf9c556f325056`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Break the Deal (`675c085d59b0575973005f52`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Can't Drink Away Skill (`6a959d33b9b22567ed0d0a4e`) | Ragman | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Charisma Brings Success (`5ae4499a86f77449783815db`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Circulate (`6663149f1d3ec95634095e75`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Combat Proven (`666314a31cd52e3d040a2e76`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dandies (`65734c186dc1e402c80dc19e`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dressed to Kill (`5ae4490786f7744ca822adcc`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Drip-Out - Part 1 (`6613f3007f6666d56807c929`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Drip-Out - Part 1 (`66151401efb0539ae10875ae`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| Drip-Out - Part 2 (`6613f307fca4f2f386029409`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Drip-Out - Part 2 (`6615141bfda04449120269a7`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| Fresh Stock (`69ce21e990144e437802b1e0`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fuel Crisis (`5ae448f286f77448d73c0131`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gratitude (`5ae449b386f77446d8741719`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hot Delivery (`5b478b1886f7744d1b23c57d`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Inventory Files (`5ae4493486f7744efa289417`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Key to the City (`666314c5a9290f9e0806cca5`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Know Your Place! (`66aa61663aa37705c5024277`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Living High is Not a Crime (`5b47891f86f7744d1b23c571`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Long Line (`60e71dc0a94be721b065bbfc`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Make ULTRA Great Again (`5ae448bf86f7744d733e55ee`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Minibus (`5b478d0f86f7744d190d91b5`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| New Beginning (`6761f28a022f60bb320f3e95`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| New Beginning (`6761ff17cdc36bd66102e9d0`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| New Beginning (`6848100b00afffa81f09e365`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| New Beginning (`68481881f43abfdda2058369`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| No Fuss Needed (`5ae449a586f7744bde357696`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Nothing Fishy About This (`65802b627b44fa5e14638899`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Old Patterns (`666314a50aa5c7436c00908a`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Only Business (`5ae448a386f7744d3730fff0`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pathfinder (`5ae449c386f7744bde357697`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Reserve Expert (`608974af4b05530f55550c21`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Scavenger (`5c112d7e86f7740d6f647486`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sensory Analysis - Part 1 (`67a0967c003a9986cb0f5ac1`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Sew it Good - Part 1 (`5ae4495086f77443c122bc40`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sew it Good - Part 2 (`5ae4497b86f7744cf402ed00`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sew it Good - Part 3 (`5ae4495c86f7744e87761355`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sew it Good - Part 4 (`5ae4496986f774459e77beb6`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sisyphus (`6a7b0df31ea00c9a980e2742`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Small Things, Big Help (`5c10f94386f774227172c572`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Offer (`666314a1920800278d0f6746`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Stabilize Business (`6744a4717e3818d5bb0680bb`) | Ragman | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Supervisor (`5ae449d986f774453a54a7e1`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Textile - Part 1 (`5e381b0286f77420e3417a74`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Textile - Part 1 (`5e383a6386f77465910ce1f3`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| Textile - Part 2 (`5e4d4ac186f774264f758336`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Textile - Part 2 (`5e4d515e86f77438b2195244`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| The Blood of War - Part 2 (`5b47876e86f7744d1c353205`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Invisible Hand (`6663149cfd5ca9577902e037`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Key to Success (`5ae4498786f7744bde357695`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Vacate the Premises (`67d03be712fb5f8fd2096332`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Against the Conscience - Part 2 [PVP ZONE] (`66058ccde8e4f17985230807`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Arena Business [PVP ZONE] (`697877e0c639962b2e0cf24f`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Balancing - Part 1 [PVP ZONE] (`66058cb7c7f3584787181476`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Balancing - Part 2 [PVP ZONE] (`66058cb9e8e4f17985230805`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Create a Distraction - Part 1 [PVP ZONE] (`66058cbd9f59e625462acc8e`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Create a Distraction - Part 2 [PVP ZONE] (`66058cbf2f19c31a5a1337ec`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Decisions, Decisions [PVP ZONE] (`66058cd19f59e625462acc90`) | Ref | Upcoming / Upcoming | Active | Active | USEC, BEAR |
| Easy Money - Part 2 [PVP ZONE] (`66058cb5ae4719735349b9e8`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hold the Lead [PVP ZONE] (`697895b6c639962b2e0cf268`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Postponed Reward [PVP ZONE] (`67e993f5ed537409f009da75`) | Ref | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Professional Fitness - Part 1 [PVP ZONE] (`69788c2bac719606e40b4e77`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Professional Fitness - Part 2 [PVP ZONE] (`69788db3878a4385d10c0718`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Provide Viewership (`675c15fbf7da9792a4059871`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Surprise [PVP ZONE] (`66058cbb06ef1d50a60c1f46`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 1 [PVP ZONE] (`66058cc1da30b620a34e6e86`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 2 [PVP ZONE] (`66058cc208308761cf390993`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 3 [PVP ZONE] (`66058cc5bb83da7ba474aba9`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 4 [PVP ZONE] (`66058cc72cee99303f1ba069`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 5 [PVP ZONE] (`66058cc9ae4719735349b9ea`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 6 [PVP ZONE] (`69789418b2187365e70bb947`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Life Lesson (`67af4c1cc0e59d55e2010b97`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Beyond the Red Meat (`64f5e20652fc01298e2c61e3`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Bullshit (`5c0bbaa886f7746941031d82`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Burning Rubber (`657315e270bb0b8dba00cc48`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 1 (`5979f9ba86f7740f6c3fe9f2`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 2 (`597a0b2986f77426d66c0633`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 3 (`597a0e5786f77426d66c0636`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 4 (`597a0f5686f774273b74f676`) | Skier | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Choose Your Friends Wisely (`67460662d0fbbc74ca0f7229`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Chumming (`5b4795fb86f7745876267770`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Classified Technologies (`60896888e4a85c72ef3fa300`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Connections Up North (`6764174c86addd02bc033d68`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Consolation Prize (`67af4c1d8c9482eca103e477`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dangerous Props (`671a59e43d73dac1360765cc`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Debtor (`639dbaf17c898a131e1cffff`) | Skier | Other faction / Upcoming | Other faction | Completed | BEAR |
| Easy Money - Part 1 [PVP ZONE] (`66058cb22cee99303f1ba067`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Exit Here (`669fa395c4c5c04798002497`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fair Price - Part 1 (`68400926706e0a55e90b0007`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fair Price - Part 2 (`68400953506db3b4db0700e7`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Flint (`5c0bdb5286f774166e38eed4`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Friend From the West (`5a27c99a86f7747d2c6bdd8e`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Friend From the West - Part 2 (`5a27d2af86f7744e1115b323`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| From Hand to Hand (`5c0d0f1886f77457b8210226`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Get a Foothold (`67af4c1991ee75c6d7060a16`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Golden Swag (`5979eee086f774311955e614`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hindsight 20/20 (`674602307e3818d5bb069489`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| House Arrest (`639135c3744e452011470807`) | Skier | Upcoming / Other faction | Completed | Other faction | USEC |
| House Arrest - Part 2 (`639135cd8ba6894d155e77cb`) | Skier | Upcoming / Upcoming | Completed | Upcoming | USEC |
| Indisputable Authority (`67a097379f2068e74603c6ac`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Informed Means Armed (`5b47926a86f7747ccc057c15`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Irresistible (`671a49f77d49aea42c029b5f`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Key Partner (`6746053b5b555b53460d9896`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Killer Argument (`674605df60a98cad1b0ec799`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Kind of Sabotage (`596a101f86f7741ddb481582`) | Skier | Upcoming / Upcoming | Completed / Verify | Completed / Verify | USEC, BEAR |
| Long Road (`6193850f60b34236ee0483de`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Loyalty Buyout (`59c93e8e86f7742a406989c4`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Minute of Fame (`666314bc1d3ec95634095e77`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Missing Cargo (`6179b4f16e9dd54ac275e407`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Never Too Late To Learn (`67af4c17f4f1fb58a907f8f6`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Night Sweep (`60e71c11d54b755a3b53eb65`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| No Swiping (`658027799634223183395339`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Polikhim Hobo (`5979f8bb86f7743ec214c7a6`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Private Club (`675c3582f6ddc329a90f9c6d`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Profit Retention (`67af4c1a6c3ebfd8e6034916`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Profitable Venture (`67af4c1405c58dc6f7056667`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Proper Comeback (`666314c3acf8442f8b0531a3`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pyramid Scheme (`6572e876dc0d635f633a5714`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rigged Game (`5edabd13218d181e29451442`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Route Deviation (`674600a366e6a521aa05eb66`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Safe Corridor (`6089743983426423753cd58a`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Safety Guarantee (`67af4c169d95ad16e004fd86`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Serious Allegations (`666314bf1cd52e3d040a2e78`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Setup (`5c1234c286f77406fa13baeb`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Silent Caliber (`5c0bc91486f7746ab41857a2`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Stimulating Demand (`6a7aef2360157cb5e3029a5f`) | Skier | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Stirrup (`596b455186f77457cb50eccb`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Supplements (`5b478ff486f7744d184ecbbf`) | Skier | Upcoming / Other faction | Completed | Other faction | USEC |
| Supplier (`596b36c586f77450d6045ad2`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Extortionist (`596b43fb86f77457ca186186`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Higher They Fly (`6745fae369a58fceba10343d`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Secret Recipe (`64f6aafd67e11a7c6206e0d0`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Walls Have Eyes (`669fa39c64ea11e84c0642a6`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Breadwinner (`665eec1f5e47a79f8605565a`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Delivery (`665eec4a4dfc83b0ed0a9dca`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Top Secret (`626bd75d5bef5d7d590bd415`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Vitamins (`5b478eca86f7744642012254`) | Skier | Other faction / Upcoming | Other faction | Completed | BEAR |
| What’s on the Flash Drive? (`5979ed3886f77431307dc512`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Difficult Choice (`5edac34d0bb72a50635c2bfa`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Healthy Alternative (`669fa3910c828825de06d69f`) | Therapist | Upcoming / Upcoming | Active | Active | USEC, BEAR |
| Abandoned Cargo (`675c03d1f7da9792a405549a`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Aid Stations (`59c9392986f7742f6923add2`) | Therapist | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| All Is Revealed (`669fa39ee749756c920d02c8`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| An Apple a Day Keeps the Doctor Away (`5d6fb2c086f77449da599c24`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Athlete (`5c0d0d5086f774363760aef2`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Beneath The Streets (`66aba85403e0ee3101042877`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Biochemistry (`69ce213a298a6529b30d7134`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Blood in the Water (`5968eb3186f7741dde183a4d`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Car Repair (`596a218586f77420d232807c`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Charity (`5969f90786f77420d2328015`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Closer to the People (`675c04f4db8807b75d0f38e8`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Colleagues (`5edab736cc183c769d778bc2`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Crisis (`60e71c48c1bfa3050473b8e5`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dangerous Road (`63ab180c87413d64ae0ac20a`) | Therapist | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| Decontamination Service (`5c0d1c4cd0928202a02a6f5c`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Disease History (`60896e28e4a85c72ef3fa301`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Drug Trafficking (`626bd75b05f287031503c7f6`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fall Ailment (`6a5424ae135497b9df0c68be`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| First in Line (`657315ddab5a49b71f098853`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| General Wares (`596a1e6c86f7741ddc2d3206`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 1 (`5a68661a86f774500f48afb0`) | Therapist | Available / Available | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 2 (`5a68663e86f774501078f78a`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 3 (`5a68665c86f774255929b4c7`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 4 (`5a68667486f7742607157d28`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 5 (`5a68669a86f774255929b4d4`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 6 (`669fa3a3ad7f1eac2607ed48`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Invasive Therapy (`6a7ae35b2dbf91eb050af95a`) | Therapist | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Lost Contact (`6179afd0bca27a099552e040`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Operation Aquarius (`59689fbd86f7740d137ebfc4`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Out of Curiosity (`597a160786f77477531d39d2`) | Therapist | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Paramedic (`64f3176921045e77405d63b5`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pets Won't Need It (`64f731ab83cfca080a361e42`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pets Won't Need It - Part 2 (`6573387d0b26ed4fde798de3`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pharmacist (`5969f9e986f7741dde183a50`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Population Census (`639135d89444fb141f4e6eea`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Postman Pat - Part 2 (`596760e186f7741e11214d58`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Private Clinic (`5c0be5fc86f774467a116593`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Quality Standard (`666314b696a9349baa021bac`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sanitary Standards (`59689ee586f7740d1570bbd5`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sanitary Standards - Part 2 (`596a204686f774576d4c95de`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Seaside Vacation (`6179ad56c760af5ad2053587`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shipment Tracking (`675c047fa46173572a0bd878`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shortage (`5967733e86f774602332fc84`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Supply Plans (`596a0e1686f7741ddf17dbee`) | Therapist | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Tarkov-Style Diplomacy (`5edaba7c0c502106f869bc02`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Butcher (`67a09673972c11a3f507731d`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Echo (`665eeca45d86b6c8aa03c79d`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Secrets (`665eeca92f7aedcc900b0437`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| This Tape Sucks (`67a0972e77dd677f600804bd`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Urban Medicine (`639135e0fa894f0a866afde6`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| War Never Changes (`69ce204c8702b378f9091e4b`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |

### pve

| Quest | Trader | Initial USEC / BEAR | Final USEC | Final BEAR | Witnessed start |
| --- | --- | --- | --- | --- | --- |
| A Bitter Victory (`69c277f3ea6da9c23e07f8d2`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Ask for Directions (`674492b6909d2013670a347a`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Battery Change (`6744a728352b4da8e003eda9`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Battery Change (`6744a9dfef61d56e020b5c4a`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Building Foundations (`673f629c5b555b53460cf827`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Discombobulate (`6744aca8d3346c216702c583`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hangover (`69c2a2d004de49c8f0055a3d`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hot Wheels (`673f4e956f1b89c7bc0f56ef`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hot Wheels - Let's Try Again (`673f5a4976553f78350bdac1`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Inevitable Response (`673f6027352b4da8e00322d2`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Natural Exchange (`6740a02a69a58fceba0ff399`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Protect the Sky (`6744ab1def61d56e020b5c56`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Saving Private Roman (`69c27158e350f01390049e77`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Sensory Analysis - Part 2 (`67a096ed77dd677f600804ba`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Shipping Delay - Part 2 (`673f2cd5d3346c2167020484`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Stick to It (`69c26c07683c9831020018c7`) | BTR Driver | Verify / Verify | Verify | Verify | None in these runs |
| Swift Retribution (`6745fcded0fbbc74ca0f721d`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Price of Independence (`6744af0969a58fceba101fed`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Price of Independence (`6745cbee909d2013670a4a55`) | BTR Driver | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Against the Conscience - Part 1 [PVE ZONE] (`6834233fecd5cf3a440d855b`) | Fence | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Between Two Fires [PVE ZONE] (`683425dd8f5b18d29a05d9d1`) | Fence | Upcoming / Upcoming | Active | Active | USEC, BEAR |
| Collector (`5c51aac186f77432ea65c552`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Compensation for Damage - Barkeep (`61e6e615eea2935bc018a2c5`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Collection (`61e6e621bfeab00251576265`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Trust (`61e6e5e0f5b9633f6719ed95`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Wager (`61e6e60223374d168a4576a6`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Compensation for Damage - Wergild (`61e6e60c5ca3b3783662be27`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Establish Contact (`6672d9def1c88688a707d042`) | Fence | Verify / Verify | Verify | Verify | None in these runs |
| Friend Among Strangers (`66631489acf8442f8b05319f`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Immunity (`6663148ca9290f9e0806cca1`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Is This a Reference? (`66d9cbb67b491f9d5304f6e6`) | Fence | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Small Business - Part 1 (`6663148ed7f171c4c20226c1`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Small Business - Part 2 (`6663149196a9349baa021baa`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Small Business - Part 3 (`66631493312343839d032d22`) | Fence | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Choice (`60effd818b669d08a35bfad5`) | Fence | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Wedge Between Us (`69ce1cfb298a6529b30d712b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Acquaintance (`5d24b81486f77439c92d6ba8`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| All This Filth... (`600302d73b897b11364cd161`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 3 (`63a511ea30d85e10e375b045`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 4 (`6391372c8ba6894d155e77d7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 5 (`64ee99639878a0569d6ec8c9`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Cease Fire! (`639136e84ed9512be67647db`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Claustrophobia (`669fa3979b0ce3feae01a130`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Courtesy Visit (`5d25e48186f77443e625e386`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dragnet (`669fa3a08b4a64b332041ff7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Every Hunter Knows This (`66b38e144f2ab7cc530c3fe7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| First Aid (`5d25e46e86f77409453bce7c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fishing Place (`5d25e4b786f77408251c4bfc`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Forester's Duty (`66ab9da7eb102b9bcd08591c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hunting Trip (`5d25e4ca86f77409dd5cdf2c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Nostalgia (`5d25e4ad86f77443e625e387`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pest Control (`608a768d82e40b3c727fd17d`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Reserve (`5d25e4d586f77443e625e388`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rite of Passage (`675c1ec7a46173572a0bf20a`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rough Tarkov (`66b38c7bf85b8bf7250f9cb6`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shady Business (`5d25e48d86f77408251c4bfb`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Slaughterhouse (`63a9b36cc31b00242d28a99f`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Stray Dogs (`626bdcc3a371ee3a7a3514c5`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Swift (`60e729cf5698ee7b05057439`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Delicious Sausage (`63a88045abf76d719f42d715`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Hermit (`61904daa7d0d857927447b9c`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Huntsman Path - Administrator (`639136df4b15ca31f76bc31f`) | Jaeger | Other faction / Upcoming | Other faction | Completed | BEAR |
| The Huntsman Path - Administrator (`6a45208043b8d7604d00b8d5`) | Jaeger | Upcoming / Other faction | Completed | Other faction | USEC |
| The Huntsman Path - Angry Watchman (`5d25e44386f77409453bce7b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Big Game (`64e7b971f9d6fa49d6769b44`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Control (`6a4532e48e82d8ffea0c3eae`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Controller (`5d25e2d886f77442734d335e`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Huntsman Path - Crooked Cop (`6578eb36e5020875d64645cd`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Eraser (`5d25e44f86f77443e625e385`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Factory Chief (`60c0c018f7afb4354815096a`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Forest Cleaning (`5d25e2cc86f77443e47ae019`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Justice (`5d25e43786f7740a212217fa`) | Jaeger | Other faction / Upcoming | Other faction | Completed | BEAR |
| The Huntsman Path - Liberation (`5d25e45e86f77408251c4bfa`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Outcasts (`6179ad0a6e9dd54ac275e3f2`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Relentless (`60e71e8ed54b755a3b53eb67`) | Jaeger | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Huntsman Path - Sadist (`5edab4b1218d181e29451435`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Secured Perimeter (`5d25e2b486f77409de05bba0`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Sellout (`5d25e2e286f77444001e2e48`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Huntsman Path - Trophy (`5d25e2c386f77443e7549029`) | Jaeger | Upcoming / Other faction | Completed | Other faction | USEC |
| The Huntsman Path - Woods Keeper (`5d25e2ee86f77443e35162ea`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Cold Blooded (`5d25d2c186f77443e35162e5`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Combat Medic (`5d25e2a986f77409dd5cdf2a`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Eagle-Owl (`5d25e29d86f7740a22516326`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Junkie (`5eaaaa7c93afa0558f3b5a1c`) | Jaeger | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| The Survivalist Path - Thrifty (`5d25b6be86f77444001e1b89`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Tough Guy (`5d25cf2686f77443e75488d4`) | Jaeger | Upcoming / Upcoming | Completed / Failed | Completed / Failed | USEC, BEAR |
| The Survivalist Path - Unprotected but Dangerous (`5d25aed386f77442734d25d2`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Wounded Beast (`5d25c81b86f77443e625dd71`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Survivalist Path - Zhivchik (`5d25bfd086f77442734d3007`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 1 (`5bc4776586f774512d07cf05`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 2 (`5bc479e586f7747f376c7da3`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 3 (`5bc47dbf86f7741ee74e93b9`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 4 (`5bc480a686f7741af0342e29`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 5 (`5bc4826c86f774106d22d88b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 5 (`5bc4836986f7740c0152911c`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 6 (`5bc4856986f77454c317bea7`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Shooter - Part 7 (`5bc4893c86f774626f5ebf3e`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Hounds (`665eeacf5d86b6c8aa03c79b`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Work Smarter (`675c1cf4a757ddd00404f0a3`) | Jaeger | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Following the Bread Crumbs (`639670029113f06a7c3b2377`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Information Source (`63966faeea19ac7ed845db2c`) | Lightkeeper | Verify / Verify | Verify | Verify | None in these runs |
| Keeper's Word (`67a09761e720611a6a01f288`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Make an Impression (`6396701b9113f06a7c3b2379`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Missing Informant (`63966fbeea19ac7ed845db2e`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Order From Outside (`673f61a066e6a521aa04b62b`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Payback (`63966fd9ea19ac7ed845db30`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Provocation (`63966ff54c3ef01b6f3ffad8`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Return the Favor (`63966fe7ea74a47c2d3fc0e6`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Simple Side Job (`6745fdddd3346c216702e0bf`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Snatch (`63966fccac6f8f3c677b9d89`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Spotter (`6396700fea19ac7ed845db32`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Surprise Gift [PVE ZONE] (`683427418f5b18d29a05d9e3`) | Lightkeeper | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Trouble in the Big City (`63967028c4a91c5cb76abd81`) | Lightkeeper | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| A Helping Hand (`6752f6d83038f7df520c83e8`) | Mechanic | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Airmail (`666314b8312343839d032d24`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Back Door (`6089736efa70fc097863b8f6`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Bad Habit (`5ac3475486f7741d6224abd3`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Black Swan (`669fa39b91b0a8c9680fc467`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 1 (`626bd75e47ea7f506e5493c5`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Broadcast - Part 2 (`63913715f8e5dd32bf4e3aaa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Calibration (`60e71d23c1bfa3050473b8e6`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Camera, Action! (`666314c10aa5c7436c00908c`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemistry Closet (`5f04886a3937dc337a6b8238`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Corporate Perks (`65733403eefc2c312a759ddb`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Corporate Secrets (`6179b3bdc7560e13d23eeb8d`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Energy Crisis (`6179b3a12153c15e937d52bc`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Farming (`5ac3462b86f7741d6118b983`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Farming - Part 2 (`5ac3460c86f7742880308185`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fertilizers (`5c1128e386f7746565181106`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Goals and Means (`68db9c7557bc51a8c804c14b`) | Mechanic | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Gunsmith - AK-105 (`5ae327c886f7745c7b3f2f3f`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - AKM (`5ae3270f86f77445ba41d4dd`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - AKS-74N (`5ae3277186f7745973054106`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - AKS-74U (`5ac2426c86f774138762edfe`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - AS VAL (`5ae3280386f7742a41359364`) | Mechanic | Other faction / Upcoming | Other faction | Completed | BEAR |
| Gunsmith - HK MP5 (`5ac2428686f77412450b42bf`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - M4A1 (`5ac244eb86f7741356335af1`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith - MP-133 (`5ac23c6186f7741247042bad`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - MPX (`5b47799d86f7746c5d6a5fd8`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith - Model 870 (`5ae3267986f7742a413592fe`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - OP-SKS (`639872f9decada40426d3447`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith - P226R (`639872fa9b4fb827b200d8e5`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith - Vector 9x19 (`639872fc93ae507d5858c3a6`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Gunsmith Master - Part 1 (`639872fe8871e1272b10ccf6`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 10 (`64f83bb69878a0569d6ecfbe`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 11 (`64f83bcdde58fc437700d8fa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 12 (`676529af9c90953d090882e7`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 13 (`64f83bd983cfca080a362c82`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 2 (`5ac244c486f77413e12cf945`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 3 (`5ac242ab86f77412464f68b4`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 4 (`5b47749f86f7746c5d6a5fd4`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 5 (`5b477b6f86f7747290681823`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 6 (`639873003693c63d86328f25`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 7 (`5b477f7686f7744d1b23c4d2`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 8 (`63987301e11ec11ff5504036`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gunsmith Master - Part 9 (`5b47825886f77468074618d3`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hidden Layer (`67a096577e86e067eb045733`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hobby Club (`684009026ceedc792c09b2a7`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hypotheses Testing (`67a0970f05d1611ed90be75d`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Ill-Wisher (`5ac3467986f7741d6224abc2`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Import (`5c139eb686f7747878361a6f`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Insider (`5ac3479086f7742880308199`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Introduction (`5d2495a886f77425cd51e403`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Needle in a Haystack (`67a0964e972c11a3f507731b`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Offensive Reconnaissance (`67a0970744893b9f3f0d9b68`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Passion for Ergonomics (`675c1570526ff496850895d9`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Playing the Market (`5ac345dc86f774288030817f`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Psycho Sniper (`5c0be13186f7746f016734aa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rat Hunting (`5ac346a886f7744e1b083d67`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Saving the Mole (`657315e4a6af4ab4b50f3459`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Scout (`5ac3477486f7741d651d6885`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Secrets of Polikhim (`66aa74571e5e199ecd094f18`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Semiconductor Crisis (`5ac3464c86f7741d651d6877`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Setting Priorities (`6942b44f891369fc790e385a`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shady Contractor (`67a09636b8725511260bc421`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shooter Born in Heaven (`5c0bde0986f77479cf22c2f8`) | Mechanic | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Signal - Part 3 (`5ac346cf86f7741d63233a02`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Signal - Part 4 (`5ac346e886f7741d6118b99b`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Steady Signal (`6578ec473dbd035d04531a8d`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Surplus Goods (`6089732b59b92115597ad789`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Surveillance (`639135e8c115f907b14700aa`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Courier (`60e71d6d7fcf9c556f325055`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Door (`64ee9df4496db64f9b7a4432`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Secret to Productivity (`6573382e557ff128bf3da536`) | Mechanic | Upcoming / Other faction | Completed | Other faction | USEC |
| Watching You (`639136fa9444fb141f4e6eee`) | Mechanic | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Cargo X (`5a27bb1e86f7741f27621b7e`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Cargo X - Part 3 (`5a27bb5986f7741dfb660900`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical Experiments (`5a27bafb86f7741c73584017`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Confidential Info (`67a09724972c11a3f5077324`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Counteraction (`6179b5eabca27a099552e052`) | Peacekeeper | Upcoming / Other faction | Completed | Other faction | USEC |
| Demonstration Model (`6a5cd2178fd7c2b201032f3f`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Eagle Eye (`5a27b80086f774429a5d7e20`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fishing Gear (`5a27b75b86f7742e97191958`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fuel Shortage (`5a0327ba86f77456b9154236`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gifts from Tarkov (`61958c366726521dd96828ec`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hiking (`6a5c1578f2689567c30eb0f3`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Humanitarian Supplies (`5a27b87686f77460de0252a8`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| I Need More Power (`5a03296886f774569778596a`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Insomnia (`5c0bd01e86f7747cdd799e56`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Master Key (`5a0449d586f77474e66227b7`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Mentor (`5d6fbc2886f77449d825f9d3`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Metal Birds (`5b4794cb86f774598100d5d4`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| New Paths (`66aa58245ab22944110db6e9`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| One Less Loose End (`669fa38fad7f1eac2607ed46`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| One-Way Ticket (`5a03153686f77442d90e2171`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Overpopulation (`6179aff8f57fb279792c60a1`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Peaceful Atom (`69ce1f84ebbdbf36a200627c`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Peacekeeping Mission (`5c0d4c12d09282029f539173`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Revision - Lighthouse (`6179b4d1bca27a099552e04e`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Revision - Reserve (`6086c852c945025d41566124`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Revision - Streets of Tarkov (`639135f286e646067c176a87`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Road Closed (`639282134ed9512be67647ed`) | Peacekeeper | Upcoming / Other faction | Completed | Other faction | USEC |
| Samples (`5edac020218d181e29451446`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Scrap Metal (`5a27b7d686f77460d847e6a6`) | Peacekeeper | Upcoming / Upcoming | Verify | Completed | BEAR |
| Secret Message (`6a5ccda873f06065630d61b0`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Seizing the Initiative (`675c1d6d59b0575973008fc7`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Spa Tour - Part 2 (`5a03173786f77451cb427172`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Spa Tour - Part 6 (`5a27ba9586f7741b543d8e85`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Equipment (`60e71ce009d7c801eb0c0ec6`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| TerraGroup Employee (`5edac63b930f5454f51e128b`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Cleaner (`60e71c9ad54b755a3b53eb66`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Cult (`5a27b9de86f77464e5044585`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Guide (`5c0d4e61d09282029f53920e`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Tigr Safari (`5a27b7a786f774579c3eb376`) | Peacekeeper | Upcoming / Upcoming | Completed | Verify | USEC |
| Tracker (`5a27bb3d86f77411ea361a21`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Trophies (`60e71ccb5688f6424c7bfec4`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Weapons Circulation (`5a27ba1c86f77461ea5a3c56`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 1 (`5a27bb8386f7741c770d2d0a`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 2 (`5a27bbf886f774333a418eeb`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 3 (`5a27bc1586f7741f6d40fa2f`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 4 (`5a27bc3686f7741c73584026`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 5 (`5a27bc6986f7741c7358402b`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wet Job - Part 6 (`5a27bc8586f7741b543d8ea4`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Wiring the Vessel (`69e5583240c3e6c8ba0edbd5`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Worst Job in the World (`63a9b229813bba58a50c9ee5`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Your Car Needs a Service (`639135534b15ca31f76bc317`) | Peacekeeper | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Anesthesia (`5eda19f0edce541157209cee`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Background Check (`5936da9e86f7742d65037edf`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Bad Rep Evidence (`5967530a86f77462ba22226b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Belka and Strelka (`675c3507a06634b5110e3c18`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Best Job in the World (`63a9ae24009ffc6a551631a5`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Big Customer (`597a171586f77405ba6887d3`) | Prapor | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Capturing Outposts (`60e71b9bbd90872cb85440f3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Debut (`5936d90786f7742b1420ba5b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Delivery From the Past (`59674eb386f774539f14813a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| District Patrol (`64e7b9bffd30422ed03dad38`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Documents (`60896b7bfa70fc097863b8f5`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy Job (`6179ac7511973d018217d0b9`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy Job - Part 2 (`6179acbdc760af5ad2053585`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy-Breezy (`669fa3a40c828825de06d6a1`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Escort (`60e71b62a0beca400d69efc4`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Forge a Friendship (`6740a15566e6a521aa051b15`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Gendarmerie - Mall Cop (`64e7b99017ab941a6f7bf9d7`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gendarmerie - Tickets, Please (`64e7b9a4aac4cd0a726562cb`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Getting Some Air (`6574e0dedc0d635f633a5805`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Glory to CPSU (`64f5aac4b63b74469b6c14c2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Glory to CPSU - Part 1 (`639135b04ed9512be67647d7`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Green Corridor (`639136d68ba6894d155e77cf`) | Prapor | Other faction / Upcoming | Other faction | Completed | BEAR |
| Grenadier (`5c0d190cd09282029f5390d8`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Half-Empty (`6740a2c17e3818d5bb0648b6`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Hell on Earth - Part 1 (`666314b0acf8442f8b0531a1`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hell on Earth - Part 2 (`666314b2a9290f9e0806cca3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Ice Cream Cones (`59675d6c86f7740a842fc482`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Intimidator (`60e71bb4e456d449cd47ca75`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Ironclad Proof (`59ca1a6286f774509a270942`) | Prapor | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| Job for a Patriot (`64f5deac39e45b527a7c4232`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Kings of the Rooftops (`639136f086e646067c176a8b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Luxurious Life (`657315e1dccd301f1301416a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| No Place for Renegades (`60896bca6ee58f38c417d4f2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Oil Change (`69ce1de03e15cd80bd06f6c9`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Oil Run (`59c124d686f774189b3c843f`) | Prapor | Other faction / Upcoming | Other faction | Completed | BEAR |
| Our Own Land (`6179b5b06e9dd54ac275e409`) | Prapor | Other faction / Upcoming | Other faction | Completed | BEAR |
| Perfect Mediator (`5c12452c86f7744b83469073`) | Prapor | Upcoming / Upcoming | Completed | Upcoming | USEC |
| Possessor (`669fa399033a3ce9870338a8`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Postman Pat - Part 1 (`59675ea386f77414b32bded2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Power of Persuasion (`63a5cf262964a7488f5243ce`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Properties All Around (`6573397ef3f8344c4575cd87`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Reconnaissance (`626bd75c71bd851e971b82a5`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Regulated Materials (`5d4bec3486f7743cac246665`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Search Mission (`5fd9fad9c1ce6b1a3b486d00`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shaking Up the Teller (`5967725e86f774601a446662`) | Prapor | Upcoming / Other faction | Completed | Other faction | USEC |
| Shipping Delay - Part 1 (`673f348dd3346c21670217e7`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Shooting Cans (`657315df034d76585f032e01`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shootout Picnic (`59674cd986f7744ab26e32f2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Comms (`66ab970848ddbe9d4a0c49a8`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Order (`68ee1c18b4e5bc9a68018cd7`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Stick in the Wheel (`6740a3f4eca8acb2d2055159`) | Prapor | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Art of Explosion (`67b45467814ab0ffa000c7e7`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Bunker (`5ede55112c95834b583f052a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Bunker - Part 2 (`5ede567cfa6dc072ce15d6e3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Good Times - Part 1 (`666314b4d7f171c4c20226c3`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Good Times - Part 2 (`666314bafd5ca9577902e03a`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 1 (`59c512ad86f7741f0d09de9b`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 2 (`59c50a9e86f7745fef66f4ff`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 3 (`59c50c8886f7745fed3193bf`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 4 (`59ca264786f77445a80ed044`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 5 (`59ca29fb86f77445ab465c87`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Punisher - Part 6 (`59ca2eb686f77445a80ed049`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Import (`5c0bd94186f7747a727f09b2`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Unique Experience (`675c1ff1a757ddd00404f0aa`) | Prapor | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Viewer (`666314bd920800278d0f6748`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| You've Got Mail (`6391359b9444fb141f4e6ee6`) | Prapor | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Big Loss (`5ae4493d86f7744b8e15aa8f`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| A Fuel Matter (`608974d01a66564e74191fc0`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Akimbo (`6a7af2e48fddc3979d0510b8`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Another Shipping Delay (`6740b60c60a98cad1b0e0aa0`) | Ragman | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Antique Enthusiast (`5c1141f386f77430ff393792`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Audiophile (`639135bbc115f907b14700a6`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Audit (`638fcd23dc65553116701d33`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Ballet Lover (`639135a7e705511c8a4a1b78`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Big Sale (`5ae448e586f7744dcf0c2a67`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Booze (`60e71dc67fcf9c556f325056`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Break the Deal (`675c085d59b0575973005f52`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Can't Drink Away Skill (`6a959d33b9b22567ed0d0a4e`) | Ragman | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Charisma Brings Success (`5ae4499a86f77449783815db`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Circulate (`6663149f1d3ec95634095e75`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Combat Proven (`666314a31cd52e3d040a2e76`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dandies (`65734c186dc1e402c80dc19e`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dressed to Kill (`5ae4490786f7744ca822adcc`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Drip-Out - Part 1 (`6613f3007f6666d56807c929`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Drip-Out - Part 1 (`66151401efb0539ae10875ae`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| Drip-Out - Part 2 (`6613f307fca4f2f386029409`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Drip-Out - Part 2 (`6615141bfda04449120269a7`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| Fresh Stock (`69ce21e990144e437802b1e0`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fuel Crisis (`5ae448f286f77448d73c0131`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Gratitude (`5ae449b386f77446d8741719`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hot Delivery (`5b478b1886f7744d1b23c57d`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Inventory Files (`5ae4493486f7744efa289417`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Key to the City (`666314c5a9290f9e0806cca5`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Know Your Place! (`66aa61663aa37705c5024277`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Living High is Not a Crime (`5b47891f86f7744d1b23c571`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Long Line (`60e71dc0a94be721b065bbfc`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Make ULTRA Great Again (`5ae448bf86f7744d733e55ee`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Minibus (`5b478d0f86f7744d190d91b5`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| No Fuss Needed (`5ae449a586f7744bde357696`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Nothing Fishy About This (`65802b627b44fa5e14638899`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Old Patterns (`666314a50aa5c7436c00908a`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Only Business (`5ae448a386f7744d3730fff0`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pathfinder (`5ae449c386f7744bde357697`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Reserve Expert (`608974af4b05530f55550c21`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Scavenger (`5c112d7e86f7740d6f647486`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sensory Analysis - Part 1 (`67a0967c003a9986cb0f5ac1`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Sew it Good - Part 1 (`5ae4495086f77443c122bc40`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sew it Good - Part 2 (`5ae4497b86f7744cf402ed00`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sew it Good - Part 3 (`5ae4495c86f7744e87761355`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sew it Good - Part 4 (`5ae4496986f774459e77beb6`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sisyphus (`6a7b0df31ea00c9a980e2742`) | Ragman | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Small Things, Big Help (`5c10f94386f774227172c572`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Special Offer (`666314a1920800278d0f6746`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Stabilize Business (`6744a4717e3818d5bb0680bb`) | Ragman | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Supervisor (`5ae449d986f774453a54a7e1`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Textile - Part 1 (`5e381b0286f77420e3417a74`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Textile - Part 1 (`5e383a6386f77465910ce1f3`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| Textile - Part 2 (`5e4d4ac186f774264f758336`) | Ragman | Other faction / Upcoming | Other faction | Completed | BEAR |
| Textile - Part 2 (`5e4d515e86f77438b2195244`) | Ragman | Upcoming / Other faction | Completed | Other faction | USEC |
| The Blood of War - Part 2 (`5b47876e86f7744d1c353205`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Invisible Hand (`6663149cfd5ca9577902e037`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Key to Success (`5ae4498786f7744bde357695`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Vacate the Premises (`67d03be712fb5f8fd2096332`) | Ragman | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Against the Conscience - Part 2 [PVE ZONE] (`68342446a8d674b5740b31fc`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Arena Business [PVE ZONE] (`697878057aa1273126030fb0`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Balancing - Part 1 [PVE ZONE] (`68341846186efa3c5b07f989`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Balancing - Part 2 [PVE ZONE] (`68341a0b2f0e2a7eb90b62d4`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Create a Distraction - Part 1 [PVE ZONE] (`68341c4babec72d95d0c1260`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Create a Distraction - Part 2 [PVE ZONE] (`68341d7d7559f4e6d50bc0db`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Decisions, Decisions [PVE ZONE] (`6834254f2f0e2a7eb90b62ef`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Easy Money - Part 2 [PVE ZONE] (`6834158f2f0e2a7eb90b62c8`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hold the Lead [PVE ZONE] (`69789660b2187365e70bb94a`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Postponed Reward [PVE ZONE] (`6834287b7559f4e6d50bc0fa`) | Ref | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Professional Fitness - Part 1 [PVE ZONE] (`69788d4e963f08d9140bce19`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Professional Fitness - Part 2 [PVE ZONE] (`6978907718bd6d7cbd0e8b8e`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Provide Viewership (`675c15fbf7da9792a4059871`) | Ref | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Surprise [PVE ZONE] (`68341b407559f4e6d50bc0ce`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 1 [PVE ZONE] (`68341eb25619c8e2a9031501`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 2 [PVE ZONE] (`68341f6fe2e7ef70a3060a0a`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 3 [PVE ZONE] (`6834202a186efa3c5b07f9a2`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 4 [PVE ZONE] (`683421515619c8e2a9031511`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 5 [PVE ZONE] (`68342265a8d674b5740b31f0`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| To Great Heights! - Part 6 [PVE ZONE] (`697895277d31587eab080266`) | Ref | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Life Lesson (`67af4c1cc0e59d55e2010b97`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Beyond the Red Meat (`64f5e20652fc01298e2c61e3`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Bullshit (`5c0bbaa886f7746941031d82`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Burning Rubber (`657315e270bb0b8dba00cc48`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 1 (`5979f9ba86f7740f6c3fe9f2`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 2 (`597a0b2986f77426d66c0633`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 3 (`597a0e5786f77426d66c0636`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Chemical - Part 4 (`597a0f5686f774273b74f676`) | Skier | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Choose Your Friends Wisely (`67460662d0fbbc74ca0f7229`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Chumming (`5b4795fb86f7745876267770`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Classified Technologies (`60896888e4a85c72ef3fa300`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Connections Up North (`6764174c86addd02bc033d68`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Consolation Prize (`67af4c1d8c9482eca103e477`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dangerous Props (`671a59e43d73dac1360765cc`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Debtor (`639dbaf17c898a131e1cffff`) | Skier | Other faction / Upcoming | Other faction | Completed | BEAR |
| Easy Money - Part 1 [PVE ZONE] (`6834145ebc1f443d7603c8a7`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Exit Here (`669fa395c4c5c04798002497`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fair Price - Part 1 (`68400926706e0a55e90b0007`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fair Price - Part 2 (`68400953506db3b4db0700e7`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Flint (`5c0bdb5286f774166e38eed4`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Friend From the West (`5a27c99a86f7747d2c6bdd8e`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Friend From the West - Part 2 (`5a27d2af86f7744e1115b323`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| From Hand to Hand (`5c0d0f1886f77457b8210226`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Get a Foothold (`67af4c1991ee75c6d7060a16`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Golden Swag (`5979eee086f774311955e614`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Hindsight 20/20 (`674602307e3818d5bb069489`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| House Arrest (`639135c3744e452011470807`) | Skier | Upcoming / Other faction | Completed | Other faction | USEC |
| House Arrest - Part 2 (`639135cd8ba6894d155e77cb`) | Skier | Upcoming / Upcoming | Completed | Upcoming | USEC |
| Indisputable Authority (`67a097379f2068e74603c6ac`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Informed Means Armed (`5b47926a86f7747ccc057c15`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Irresistible (`671a49f77d49aea42c029b5f`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Key Partner (`6746053b5b555b53460d9896`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Killer Argument (`674605df60a98cad1b0ec799`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Kind of Sabotage (`596a101f86f7741ddb481582`) | Skier | Upcoming / Upcoming | Completed / Verify | Completed / Verify | USEC, BEAR |
| Long Road (`6193850f60b34236ee0483de`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Loyalty Buyout (`59c93e8e86f7742a406989c4`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Minute of Fame (`666314bc1d3ec95634095e77`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Missing Cargo (`6179b4f16e9dd54ac275e407`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Never Too Late To Learn (`67af4c17f4f1fb58a907f8f6`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Night Sweep (`60e71c11d54b755a3b53eb65`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| No Swiping (`658027799634223183395339`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Polikhim Hobo (`5979f8bb86f7743ec214c7a6`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Private Club (`675c3582f6ddc329a90f9c6d`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Profit Retention (`67af4c1a6c3ebfd8e6034916`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Profitable Venture (`67af4c1405c58dc6f7056667`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Proper Comeback (`666314c3acf8442f8b0531a3`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pyramid Scheme (`6572e876dc0d635f633a5714`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Rigged Game (`5edabd13218d181e29451442`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Route Deviation (`674600a366e6a521aa05eb66`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| Safe Corridor (`6089743983426423753cd58a`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Safety Guarantee (`67af4c169d95ad16e004fd86`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Serious Allegations (`666314bf1cd52e3d040a2e78`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Setup (`5c1234c286f77406fa13baeb`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Silent Caliber (`5c0bc91486f7746ab41857a2`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Stimulating Demand (`6a7aef2360157cb5e3029a5f`) | Skier | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Stirrup (`596b455186f77457cb50eccb`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Supplements (`5b478ff486f7744d184ecbbf`) | Skier | Upcoming / Other faction | Completed | Other faction | USEC |
| Supplier (`596b36c586f77450d6045ad2`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Extortionist (`596b43fb86f77457ca186186`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Higher They Fly (`6745fae369a58fceba10343d`) | Skier | Upcoming / Upcoming | Upcoming | Upcoming | None in these runs |
| The Secret Recipe (`64f6aafd67e11a7c6206e0d0`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Walls Have Eyes (`669fa39c64ea11e84c0642a6`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Breadwinner (`665eec1f5e47a79f8605565a`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Delivery (`665eec4a4dfc83b0ed0a9dca`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Top Secret (`626bd75d5bef5d7d590bd415`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Vitamins (`5b478eca86f7744642012254`) | Skier | Other faction / Upcoming | Other faction | Completed | BEAR |
| What’s on the Flash Drive? (`5979ed3886f77431307dc512`) | Skier | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Difficult Choice (`5edac34d0bb72a50635c2bfa`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| A Healthy Alternative (`669fa3910c828825de06d69f`) | Therapist | Upcoming / Upcoming | Active | Active | USEC, BEAR |
| Abandoned Cargo (`675c03d1f7da9792a405549a`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Aid Stations (`59c9392986f7742f6923add2`) | Therapist | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| All Is Revealed (`669fa39ee749756c920d02c8`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| An Apple a Day Keeps the Doctor Away (`5d6fb2c086f77449da599c24`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Athlete (`5c0d0d5086f774363760aef2`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Beneath The Streets (`66aba85403e0ee3101042877`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Biochemistry (`69ce213a298a6529b30d7134`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Blood in the Water (`5968eb3186f7741dde183a4d`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Car Repair (`596a218586f77420d232807c`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Charity (`5969f90786f77420d2328015`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Closer to the People (`675c04f4db8807b75d0f38e8`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Colleagues (`5edab736cc183c769d778bc2`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Crisis (`60e71c48c1bfa3050473b8e5`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Dangerous Road (`63ab180c87413d64ae0ac20a`) | Therapist | Upcoming / Upcoming | Completed / Upcoming | Completed / Upcoming | USEC, BEAR |
| Decontamination Service (`5c0d1c4cd0928202a02a6f5c`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Disease History (`60896e28e4a85c72ef3fa301`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Drug Trafficking (`626bd75b05f287031503c7f6`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Fall Ailment (`6a5424ae135497b9df0c68be`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| First in Line (`657315ddab5a49b71f098853`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| General Wares (`596a1e6c86f7741ddc2d3206`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 1 (`5a68661a86f774500f48afb0`) | Therapist | Available / Available | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 2 (`5a68663e86f774501078f78a`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 3 (`5a68665c86f774255929b4c7`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 4 (`5a68667486f7742607157d28`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 5 (`5a68669a86f774255929b4d4`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Health Care Privacy - Part 6 (`669fa3a3ad7f1eac2607ed48`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Invasive Therapy (`6a7ae35b2dbf91eb050af95a`) | Therapist | Upcoming / Upcoming | Verify | Verify | None in these runs |
| Lost Contact (`6179afd0bca27a099552e040`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Operation Aquarius (`59689fbd86f7740d137ebfc4`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Out of Curiosity (`597a160786f77477531d39d2`) | Therapist | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Paramedic (`64f3176921045e77405d63b5`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pets Won't Need It (`64f731ab83cfca080a361e42`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pets Won't Need It - Part 2 (`6573387d0b26ed4fde798de3`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Pharmacist (`5969f9e986f7741dde183a50`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Population Census (`639135d89444fb141f4e6eea`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Postman Pat - Part 2 (`596760e186f7741e11214d58`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Private Clinic (`5c0be5fc86f774467a116593`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Quality Standard (`666314b696a9349baa021bac`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sanitary Standards (`59689ee586f7740d1570bbd5`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Sanitary Standards - Part 2 (`596a204686f774576d4c95de`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Seaside Vacation (`6179ad56c760af5ad2053587`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shipment Tracking (`675c047fa46173572a0bd878`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Shortage (`5967733e86f774602332fc84`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Supply Plans (`596a0e1686f7741ddf17dbee`) | Therapist | Upcoming / Upcoming | Active / Completed | Active / Completed | USEC, BEAR |
| Tarkov-Style Diplomacy (`5edaba7c0c502106f869bc02`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| The Tarkov Butcher (`67a09673972c11a3f507731d`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Echo (`665eeca45d86b6c8aa03c79d`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Thirsty - Secrets (`665eeca92f7aedcc900b0437`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| This Tape Sucks (`67a0972e77dd677f600804bd`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| Urban Medicine (`639135e0fa894f0a866afde6`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
| War Never Changes (`69ce204c8702b378f9091e4b`) | Therapist | Upcoming / Upcoming | Completed | Completed | USEC, BEAR |
