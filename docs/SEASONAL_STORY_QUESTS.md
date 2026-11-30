# Seasonal S2C campaign audit

## Repository baseline

The published baseline was `f2392f9` on both main and origin/main. It includes
S2B and the approved Companion navigation and translucent-window fixes.
The audited local Story Quests catalog contains ten chapters and 128 manual
objective rows. These rows cover only part of the campaign and include optional
and mutually exclusive objectives. The 128 rows are not a campaign denominator.

PvP and PvE already shared this authored, release-1.0-reference checklist.
Stable objective IDs, the per-character INI/snapshot adapter, and the manually
recorded decisions already existed. The prior Seasonal UI also showed that
same checklist, even though Main Goals used the more conservative S2A Tour
coverage. S2C limits the visible Seasonal objectives to corroborated rules.

## Evidence matrix

"Catalogued" below means the chapter has a checklist in the permanent-mode
application. The local source review is the release 1.0 community review from
2026-11-27. It is partial and does not independently certify every PvP/PvE
variant. "Reported" means that a Season 1 campaign source reports the
storyline, with no objective-level Seasonal confirmation used in the app.
A report that a chapter exists is distinct from a confirmed prerequisite,
and an absent API record does not establish unavailability in game.

| Chapter | PvP | PvE | Kord Breach Seasonal and unresolved checks |
| --- | --- | --- | --- |
| Tour | Catalogued, 21 local rows | Catalogued, same 21 rows | Partial, 17 corroborated local milestones selected after the patch 1.1.5.0 review. Ground Zero introduction, trader hand-ins, map visits, and the Lab searches are covered. Exact current dialogue, currency costs, Shoreline radio equivalence, and alternate conditions remain outside the checklist. [Tour evidence](https://escapefromtarkov.party/en/guides/tour-quest-walkthrough/) |
| Falling Skies | Catalogued, 18 rows. Tour precedes it and the armored case has two recorded branches. | Catalogued, 18 rows. PvE play also documents the chapter and case decision. | Chapter and order after Tour reported. No Seasonal case branch, edition exception, turn-in or cross-chapter lock is applied. [Permanent guide](https://tarkov.aquapado.com/guide/en/story/falling-skies/) · [Season 1 report](https://kappaguide.com/seasonal) |
| The Ticket | Catalogued, 10 rows. Follows Falling Skies; outcome routes are alternatives. | Catalogued, 10 rows. PvE play documents the transition from Falling Skies. | Chapter and order after Falling Skies reported. Route gates, choice consequences, and endings remain unverified for Seasonal. [Permanent guide](https://tarkov.aquapado.com/guide/en/story/the-ticket/) · [Season 1 report](https://kappaguide.com/seasonal) |
| Batya | Catalogued, 9 rows, Bogatyr evidence lead. | Catalogued, 9 rows. | Reported at chapter level. Evidence and unlock conditions have no mode-specific objective audit. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/batya/) · [Season 1 report](https://tarkov-market.com/season-1/main) |
| Accidental Witness | Catalogued, 8 rows, Kozlov lead and a document step linked to the apartment. | Catalogued, 8 rows. | Reported at chapter level. Its trigger, item checks and consequences remain unverified for Seasonal. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/accidental-witness/) · [Season 1 report](https://tarkov-market.com/season-1/main) |
| Blue Fire | Catalogued, 9 rows, EMP lead and fragment decision. | Catalogued, 9 rows. | Reported at chapter level. The fragment decision and its consequences are not enforced in Seasonal. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/blue-fire/) · [Season 1 report](https://tarkov-market.com/season-1/main) |
| Boreas | Catalogued, 29 rows. Poster or distress-signal route; C-1 checkpoint and an armored-case-dependent requirement. | Catalogued, 29 rows, reuses the existing C-1 observation. | Reported at chapter level. The in-game conditions for the entry routes, C-1 and the case-dependent requirement are not independently established. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/boreas/) · [Season 1 report](https://tarkov-market.com/season-1/main) |
| The Labyrinth | Catalogued, 8 rows, underground-facility lead and tape dependency. | Catalogued, 8 rows. | Reported at chapter level. Map access and story dependencies remain unverified for Seasonal. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/the-labyrinth/) · [Season 1 report](https://tarkov-market.com/season-1/main) |
| The Unheard | Catalogued, 7 rows, TerraGroup evidence and a drive tied to a vehicle investigation. | Catalogued, 7 rows. | Reported at chapter level. Entry trigger and hand-in requirements remain unverified for Seasonal. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/the-unheard/) · [Season 1 report](https://tarkov-market.com/season-1/main) |
| They Are Already Here | Catalogued, 9 rows, cultist evidence and a flash-drive handoff. | Catalogued, 9 rows. | Reported at chapter level. Its ARRS and evidence conditions remain unverified for Seasonal. [Chapter guide](https://tarkov.aquapado.com/guide/en/story/they-are-already-here/) · [Season 1 report](https://tarkov-market.com/season-1/main) |

None of the ten campaign template IDs matched records in the 506 regular,
502 PvE, or 465 Seasonal tasks from the 2026-11-29 sample. The API manifest has
no chapter or endings route. The task datasets cannot establish whether another
chapter is unavailable in a mode. Future seasons need their own verified coverage.
[API manifest](https://json.tarkov.dev/endpoints) ·
[Seasonal tasks](https://json.tarkov.dev/pvp-season/tasks)

## Kord Breach questline

Battlestate's patch 1.1.0.0 confirms the dedicated Kord Breach task line.
The community list reviewed on 2026-11-27 reports 20 tasks, including
Uninvited Guests (Parts 1 and 2), Unanswered Calls, Cast the Net, Break the
Chain, Digital Puzzle and Historical Prospects. Comparing the localized
names with punctuation normalized found zero of the 20 in each public task
dataset. The Seasonal dataset also contained no IDs exclusive to it relative
to the union of the two permanent modes in this snapshot. This is a coverage
gap, not evidence that the reported questline is absent in the game.

Story Quests links to the season guide in a separate Seasonal questline row.
There is no campaign entry, quest status import, or assumed quest prerequisite
for these tasks. The row is keyed to the whole season profile ID.
[Battlestate patch notes](https://store.steampowered.com/news/posts/?enddate=1785796804&feed=steam_community_announcements) ·
[Community questline](https://tarkov101.com/kordbreach)

## Progress and provenance

Tour milestones use the existing `pmc/<profile>/story/checklist` payload.
The manual confirmation records chapter completion independently of the
partial checklist, and the old final Tour milestone remains readable.
Story Quests and Main Goals show the same tracked-step count. Neither marking
all tracked steps nor completing a trader task confirms the chapter or an
ending. Prior Seasonal checks and choices that have no S2C coverage stay in
the saved payload and backups.

The audit uses links, factual game identifiers and independently worded
milestone notes. Aquapado reports MIT for its upstream chapter structure and
CC0 for upstream locations, while attributing objective wording and assets
separately. Those licenses are not assumed to cover game text, screenshots,
translations or third-party pages. Tarkov101 asserts rights over its material.
S2C includes no imported database, guide text or media. The sandbox task cache
is local to the temporary validation profile.

## S2C.1 Overview recommendation

WHAT TO DO NEXT previously selected fixed guidance from the legacy Tour
milestone index. Kord Breach Overview and Story Quests now resolve the next
verified milestone from the same per-profile checklist. At 14/17, with the
first 14 milestones marked, both display ?Inspect the management offices?.
At 17/17, both ask for in-game confirmation because coverage is partial.
Recorded completion removes the Tour recommendation. Main Goals evaluates
the same saved checklist and completion marker.

The selector follows the authored ROWS order, with Tour, Falling Skies,
Boreas and The Ticket appearing first. The Seasonal evidence covers the
campaign sequence from Tour to Falling Skies to The Ticket, with no
verified placement for Boreas. The selector retains the authored order.
