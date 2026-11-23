# My PMC Prapor counter audit

## Evidence and scope

TarkovTracker overlay 1.185, generated 2026-11-22, publishes identical Prapor counter
derivations in its separate PvP and PvE catalogs. Both API responses list the same 26
Prapor consumer conditions as the local catalogs. LL1, LL2 and LL3 each expose a
verified, complete task pool and a distinctTaskCompletions derivation. Each completed
ID in that derivation adds one. The 11, 13 and 9 IDs are listed in the coverage report.
Oil Run contributes for BEAR and Shaking Up the Teller contributes for USEC.

[TarkovTracker PvP snapshot](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) / [TarkovTracker PvE snapshot](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve) / [Derivation implementation](https://github.com/tarkovtracker-org/TarkovTracker/blob/main/app/utils/taskCounters.ts) / [Coverage and producer IDs](pmc_counter_coverage.md)

Payload SHA-256 values observed for this comparison

- PvP `18b486e2d4e71727757d383b3a8a8d0acea84265a4ceae4be38ce6e22adbb7f3`
- PvE `abe20499132f41102d94e2d5603602c0d9f69adbb2fabece979f8555c06b487b`

The LL1 derivation excludes Oil Change and The Punisher - Part 1. Oil Change retains its
independent Boreas C-1 hard-drive milestone, which the overlay also publishes separately.
The app checks the verified quest pool LL in addition to the explicit counter threshold
and existing quest gates. Our Own Land has no local standalone LL gate. Both the overlay
pool and its public quest guide identify it as a Prapor LL3 task.
The patch announcement describes unlocking batches by reaching the next LL in general.
The sources reviewed here leave the exact behavior of that route for these variable IDs unresolved.

[Our Own Land requirements](https://tarkov.aquapado.com/guide/en/quest/our-own-land-bear/) / [Patch 1.1.0.0 announcement](https://store.steampowered.com/news/posts/?enddate=1785796804&feed=steam_community_announcements)

The LL4 pool is marked unresolved and partial in both modes. Its published candidate IDs
include Getting Some Air, Regulated Materials, The Art of Explosion and all five consumers.
That metadata does not establish each candidate as a +1 contributor. Both comparisons
remain unknown, including any LL-based or story-based changes to the variable.

## Full local catalog comparison

Baseline is the 107-test implementation immediately before the Prapor update.
The matrix crosses USEC/BEAR, PMC level 1/50, all tracked trader LLs set to the same value
(0 through 4), Boreas checkpoint off/on and 17 synthetic completion sets. The sets cover
zero progress, Oil Change alone, Punisher alone, all producers, and consecutive counts
around the LL1, LL2 and LL3 thresholds. No manual overrides or user progress were loaded.

| Mode | Profiles | Quest evaluations | State changes | Lane changes | Unique affected quests |
|---|---:|---:|---:|---:|---:|
| regular | 680 | 342040 | 6248 | 844 | 20 |
| pve | 680 | 339320 | 6248 | 844 | 20 |

## Prapor consumers and observed state transitions

A transition can occur in different simulated profiles for the same quest.
Ironclad Proof now has a calculable counter. It retains its separate alternative-quest
prerequisite, which the completion sets in this matrix leave pending.

| Group | Threshold | Quest | PvP changes | PvE changes |
|---|---:|---|---|---|
| Prapor LL1 task group | 1 | Bad Rep Evidence | potentially_available → upcoming | potentially_available → upcoming |
| Prapor LL1 task group | 1 | Shootout Picnic | potentially_available → upcoming | potentially_available → upcoming |
| Prapor LL1 task group | 3 | Background Check | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL1 task group | 3 | Belka and Strelka | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL1 task group | 3 | Luxurious Life | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL1 task group | 5 | Oil Run | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL1 task group | 5 | Power of Persuasion | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL1 task group | 5 | Shaking Up the Teller | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL2 task group | 3 | Anesthesia | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL2 task group | 3 | Postman Pat - Part 1 | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL2 task group | 3 | Properties All Around | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL2 task group | 5 | Delivery From the Past | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL2 task group | 5 | Job for a Patriot | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL2 task group | 5 | Kings of the Rooftops | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL3 task group | 1 | Documents | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL3 task group | 1 | Easy-Breezy | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL3 task group | 1 | Special Comms | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL3 task group | 3 | Ironclad Proof | None | None |
| Prapor LL3 task group | 3 | Our Own Land | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL3 task group | 3 | Reconnaissance | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL3 task group | 3 | The Tarkov Import | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| Prapor LL4 task group | 1 | Best Job in the World | None | None |
| Prapor LL4 task group | 1 | Intimidator | None | None |
| Prapor LL4 task group | 1 | Unique Experience | None | None |
| Prapor LL4 task group | 2 | Escort | None | None |
| Prapor LL4 task group | 2 | Special Order | None | None |

## Incomplete cache regression

The active catalog omits Debut and the same-mode profile contains its completion.
The current rule catalog confirms Debut as a valid contributor in both modes.
Removing its saved completion returns the two threshold-1 quests to Upcoming.

| Mode | Quest | Before | After | After completion reversal |
|---|---|---|---|---|
| regular | Bad Rep Evidence | Upcoming | Available | Upcoming |
| regular | Shootout Picnic | Upcoming | Available | Upcoming |
| pve | Bad Rep Evidence | Upcoming | Available | Upcoming |
| pve | Shootout Picnic | Upcoming | Available | Upcoming |
