# Seasonal Main Goals evidence

API observations on 2026-11-29 used the active Kord Breach identity
`69e232a764dfe95549003f0f`. S2A is the implementation phase.

## Original behavior

My PMC exited before reading goal selection or evaluating any goal for a
Seasonal profile. The empty snapshot gave all three cards the generic Unknown
label. The evaluator itself also rejected season-qualified modes. The
catalog refresh message referred to the intentional omission of
`pmc_requirements.json` for Seasonal Tasks. A successful Seasonal download
already retrieved the base quests and English strings, so neither UI message
established a download failure.

Regular PvP and PvE Main Goals use the local or hash-verified imported
`pmc_main_goals_catalog.json`. Kappa combines audited Collector gates with
same-mode quest and hand-in data. Bigger Pockets uses the Ragman chain,
an audited Bitcoin requirement, and the player's pocket observation.
Escape Tarkov uses the curated chapters and four ending routes plus the
player's story and ending observations. The side-quest evaluator also uses
the [supplemental requirements snapshot](https://szepiz.github.io/tarkov-quest-data/api/quests/requirements.json)
when installed. The Seasonal download path uses its own endpoint and cache.
It excludes that supplemental snapshot and regular offline bundles.

## Kord Breach coverage

- **Kappa Container.** The Seasonal response explicitly lists Kappa as a
  Collector reward. It publishes PMC level 42, Fence reputation 3, loyalty
  level 4 with Prapor, Therapist, Skier, Peacekeeper, Mechanic, Ragman and
  Jaeger, and 44 found-in-raid hand-ins. The five direct Completed gates
  are Shooter Born in Heaven, Sew it Good - Part 2, Postman Pat - Part 2,
  Chemical - Part 3 and The Tarkov Shooter - Part 4. Following the published
  prerequisites gives 12 prerequisite quests plus Collector. The Kappa
  Protocol personal modifier can also grant Kappa immediately. The tracker
  derives Collector completion from the recorded quest status. It has no
  record of the player's modifier selection or container ownership.
  [Seasonal Tasks](https://json.tarkov.dev/pvp-season/tasks) ·
  [Season modifiers](https://json.tarkov.dev/pvp-season/season_en)
- **Bigger Pockets.** The Seasonal response confirms The Invisible Hand,
  Circulate, Special Offer, Combat Proven and Old Patterns at level 42.
  Old Patterns requires 15 Physical Bitcoin and accepts non-FIR items.
  The published Seasonal reward fields do not establish the actual expansion
  or rules for game editions and personal modifiers. The tracker therefore
  displays quest and hand-in progress, and uses the player's explicit
  confirmation for pocket expansion.
  [Seasonal Tasks](https://json.tarkov.dev/pvp-season/tasks) ·
  [Old Patterns guide](https://tarkov.help/en/quest/old-patterns)
- **Escape Tarkov.** Tour is documented for Kord Breach. Its stage shows the
  season-qualified Tour record from Story Quests, including progress from the
  checklist. Completing the checklist alone does not prove chapter completion.
  The ten existing chapter IDs were absent from the Seasonal Tasks response,
  and the published endpoint list has no campaign rules endpoint. Reports
  corroborate Seasonal story play, while specific ending requirements remain
  unverified. The card can be tracked and does not infer a completed campaign
  or offer unverified ending selections. Future seasons need evidence for
  their own story coverage.
  [Tour walkthrough](https://escapefromtarkov.party/en/guides/tour-quest-walkthrough/) ·
  [Kord Breach story overview](https://tarkov-market.com/season-1/main) ·
  [API endpoint list](https://json.tarkov.dev/endpoints)

The API returned 465 Seasonal tasks, 506 regular and 502 PvE. The compared
level, trader, prerequisite, faction, objective and reward fields for the
two Seasonal routes matched the regular response on this check. In the
PvE response, Chemical - Part 3 had a different prerequisite field.
The Seasonal evaluator reads its own response even where the fields match.
The regular app's supplementary or audited interpretations still apply to
regular modes. The official patch notes describe the broader seasonal
progression and independent character reset.
[Battlestate Games patch notes](https://store.steampowered.com/news/posts/?enddate=1785796804&feed=steam_community_announcements)

## Cache and progress

The existing download flow checks active season identity and saves quests
through the atomic `tasks_<profile-key>.json` cache. Refresh failure can retain
an existing cache. The Main Goals panel distinguishes a pending request, a
failed request, an absent catalog and insufficient rules in a loaded catalog.
Absent or unverified records never imply that the game disabled a goal.

Tracking and observations use the existing `pmc_tracked_goals` and
`pmc_goal_observations` tables, with the full season ID in the mode key.
Quest status, exact objective counts and story settings use that same key.
Evaluation is read-only. The existing backup schema and import behavior
continue to preserve prior seasons.
