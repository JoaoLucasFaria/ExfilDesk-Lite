# My PMC requirements and LL4 audit

## LL4 findings

Both mode catalogs contain 168 counter conditions. 161 still have verified counting rules.
TarkovTracker overlay 1.185 and Tarkov.dev agree on the seven remaining consumer thresholds
and their unrestricted factions. Tarkov Guide places them in LL4. TarkovTracker publishes
partial candidate pools without a verified counter derivation. A candidate appearing in
the pool does not verify an increment, even if its name is listed among the LL4 starters.
No controlled before/after counter measurement was found. The general next-LL rule in the
patch notes does not establish a bypass for these variables at the maximum trader LL.
The app now evaluates the separately documented LL4 floor for each of these conditions.

[TarkovTracker PvP](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) / [TarkovTracker PvE](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve) / [Tarkov.dev PvP](https://json.tarkov.dev/regular/tasks) / [Tarkov.dev PvE](https://json.tarkov.dev/pve/tasks) / [Prapor groups](https://tarkov.aquapado.com/guide/en/quests/prapor/) / [Mechanic groups](https://tarkov.aquapado.com/guide/en/quests/mechanic/) / [Patch notes](https://store.steampowered.com/news/posts/?enddate=1785796804&feed=steam_community_announcements)

A player report after the 1.1.0 update describes reaching Mechanic LL4 without receiving
Shooter Born in Heaven. It neither identifies a contributor nor generalizes to both modes.

[Player observation](https://www.reddit.com/r/EscapefromTarkov/comments/1vfkl0r/shooter_born_changes_discussion/)

| Trader | Variable | Quest | Threshold | Result in both modes |
|---|---|---|---:|---|
| Prapor | `6a326525789ae12ecb0b2807` | Best Job in the World | 1 | Unknown counter |
| Prapor | `6a326525789ae12ecb0b2807` | Intimidator | 1 | Unknown counter |
| Prapor | `6a326525789ae12ecb0b2807` | Unique Experience | 1 | Unknown counter |
| Prapor | `6a326525789ae12ecb0b2807` | Escort | 2 | Unknown counter |
| Prapor | `6a326525789ae12ecb0b2807` | Special Order | 2 | Unknown counter |
| Mechanic | `6a3d1c0990e9ffe15463e961` | Goals and Means | 1 | Unknown counter |
| Mechanic | `6a3d1c0990e9ffe15463e961` | Shooter Born in Heaven | 1 | Unknown counter |

TarkovTracker lists the following partial candidate pools.

- **Prapor LL4**. Regulated Materials, Escort, Intimidator, Best Job in the World, Getting Some Air, Unique Experience, The Art of Explosion, Special Order.
- **Mechanic LL4**. Shooter Born in Heaven, Psycho Sniper, Calibration, Goals and Means, Setting Priorities.

## Catalog audit

Rows count distinct quests. Categories overlap. The uncertainty count uses zero completions,
PMC level 50, all tracked traders LL4, Tour complete and Boreas C-1 confirmed. It counts a quest
when either faction can encounter a recorded uncertainty, including entries with another known blocker.

| Category | PvP | PvE |
|---|---:|---:|
| Tour story milestones | 12 | 12 |
| Boreas story milestone | 4 | 4 |
| Any tracked story requirement | 16 | 16 |
| Prerequisite quest status (any) | 209 | 209 |
| Accepts complete | 195 | 195 |
| Accepts active | 22 | 22 |
| Accepts failed | 5 | 5 |
| Has an active/failed option or requirement | 27 | 27 |
| Failure-only supplemental flag | 2 | 2 |
| Has an exclusive failure branch | 23 | 23 |
| In-raid failure objective | 13 | 13 |
| Unknown group counter | 7 | 7 |
| Unresolved non-counter dialogue | 0 | 0 |
| Missing supplemental quest record | 5 | 5 |
| Explicit loyalty constraints disagree | 0 | 0 |
| Explicit positive level values disagree | 0 | 0 |
| Local faction differs from overlay | 2 | 2 |
| Disputed requirements in external guides | 1 | 1 |
| Available on issuer access alone in reference profile | 2 | 2 |
| Has uncertainty in the reference profile | 80 | 77 |

### Corrections and limits

- The 12 opening quests use the four published Tour conversations. The checklist confirms
  Therapist and Ragman after First trader contacts, Skier after Skier / Customs, and Mechanic
  after Mechanic / Factory. A player can have the actual in-game conversation before finishing
  the corresponding checklist section. There are four existing separate Boreas requirements.
- Raid failure objectives do not erase positive start evidence. Completed rival branches remain
  a Verify warning. The two Battery Change templates keep their separate start edges. The
  failure direction comes from the data, so no opposite failure edge is manufactured.
- Recorded completion satisfies an OR branch only if that branch accepts completion. Active and
  failed remain untracked, as do restart history, some special trader access, reputation,
  prestige and timed gates. Pending checks can still accompany known blockers in Upcoming.
- Tigr Safari and Scrap Metal stay in Verify for the opposite overlay faction once their other
  gates pass. A Helping Hand has competing published level and loyalty requirements and stays
  in Verify. Health Care Privacy - Part 1 and The Punisher - Part 1 still have LL1 opening
  evidence in Tarkov Guide and qualify by configured issuer access.

[Overlay story requirements](https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular) / [Tour objective labels](https://tarkovtracker.org/api/tarkov/strings?lang=en) / [Tarkov.dev start and fail parsing](https://github.com/the-hideout/tarkov-data-manager/blob/main/src/tarkov-data-manager/jobs/update-quests.mjs) / [Battery Change template](https://tarkov.aquapado.com/guide/en/quest/battery-change/) / [A Helping Hand source disagreement](https://tarkov.aquapado.com/guide/en/quest/a-helping-hand/) / [Therapist LL1 evidence](https://tarkov.aquapado.com/guide/en/quest/health-care-privacy-part-1/) / [Prapor LL1 evidence](https://tarkov.aquapado.com/guide/en/quest/the-punisher-part-1/)

## Full-catalog comparison

Synthetic profiles cross both factions, levels 1 and 50, trader LL 0/1/3/4, Tour 0/2/5/6/8,
Boreas off/on, and separate histories representing no completion, branches, counters and
raid-failure quest prerequisites. Each mode uses its own catalog and completion IDs.
These comparisons exclude manual overrides and player data.

| Mode | Profiles | Quest evaluations | State changes | Lane changes | Distinct quests with changes |
|---|---:|---:|---:|---:|---:|
| regular | 1920 | 965760 | 12732 | 9268 | 35 |
| pve | 1920 | 958080 | 12732 | 9268 | 35 |

## Quests with state changes

| Quest | ID | PvP | PvE |
|---|---|---|---|
| Create a Distraction - Part 2 [PVE ZONE] | `68341d7d7559f4e6d50bc0db` | - | needs_review → potentially_available |
| To Great Heights! - Part 4 [PVE ZONE] | `683421515619c8e2a9031511` | - | needs_review → potentially_available |
| Between Two Fires [PVE ZONE] | `683425dd8f5b18d29a05d9d1` | - | needs_review → potentially_available |
| A Helping Hand | `6752f6d83038f7df520c83e8` | potentially_available → needs_review | potentially_available → needs_review |
| Battery Change | `6744a728352b4da8e003eda9` | needs_review → upcoming | needs_review → upcoming |
| Battery Change | `6744a9dfef61d56e020b5c4a` | needs_review → upcoming | needs_review → upcoming |
| Between Two Fires [PVP ZONE] | `66058ccf06ef1d50a60c1f48` | needs_review → potentially_available | - |
| Bullshit | `5c0bbaa886f7746941031d82` | needs_review → potentially_available | needs_review → potentially_available |
| Burning Rubber | `657315e270bb0b8dba00cc48` | potentially_available → upcoming | potentially_available → upcoming |
| Chemical - Part 4 | `597a0f5686f774273b74f676` | needs_review → potentially_available | needs_review → potentially_available |
| Choose Your Friends Wisely | `67460662d0fbbc74ca0f7229` | needs_review → potentially_available | needs_review → potentially_available |
| Create a Distraction - Part 2 [PVP ZONE] | `66058cbf2f19c31a5a1337ec` | needs_review → potentially_available | - |
| Escort | `60e71b62a0beca400d69efc4` | needs_review → upcoming | needs_review → upcoming |
| First in Line | `657315ddab5a49b71f098853` | potentially_available → upcoming | potentially_available → upcoming |
| Friend Among Strangers | `66631489acf8442f8b05319f` | needs_review → potentially_available | needs_review → potentially_available |
| Fuel Crisis | `5ae448f286f77448d73c0131` | potentially_available → upcoming | potentially_available → upcoming |
| Goals and Means | `68db9c7557bc51a8c804c14b` | needs_review → upcoming | needs_review → upcoming |
| Gunsmith - MP-133 | `5ac23c6186f7741247042bad` | potentially_available → upcoming | potentially_available → upcoming |
| Intimidator | `60e71bb4e456d449cd47ca75` | needs_review → upcoming | needs_review → upcoming |
| Introduction | `5d2495a886f77425cd51e403` | potentially_available → upcoming | potentially_available → upcoming |
| Make ULTRA Great Again | `5ae448bf86f7744d733e55ee` | potentially_available → upcoming | potentially_available → upcoming |
| One Less Loose End | `669fa38fad7f1eac2607ed46` | needs_review → potentially_available | needs_review → potentially_available |
| Operation Aquarius | `59689fbd86f7740d137ebfc4` | potentially_available → upcoming | potentially_available → upcoming |
| Passion for Ergonomics | `675c1570526ff496850895d9` | potentially_available → upcoming | potentially_available → upcoming |
| Pathfinder | `5ae449c386f7744bde357697` | potentially_available → upcoming | potentially_available → upcoming |
| Psycho Sniper | `5c0be13186f7746f016734aa` | needs_review → potentially_available | needs_review → potentially_available |
| Saving the Mole | `657315e4a6af4ab4b50f3459` | potentially_available → upcoming | potentially_available → upcoming |
| Scrap Metal | `5a27b7d686f77460d847e6a6` | potentially_available → needs_review | potentially_available → needs_review |
| Small Business - Part 2 | `6663149196a9349baa021baa` | needs_review → potentially_available | needs_review → potentially_available |
| Supplier | `596b36c586f77450d6045ad2` | potentially_available → upcoming | potentially_available → upcoming |
| Supply Plans | `596a0e1686f7741ddf17dbee` | needs_review → potentially_available, needs_review → upcoming | needs_review → potentially_available, needs_review → upcoming |
| The Guide | `5c0d4e61d09282029f53920e` | needs_review → potentially_available | needs_review → potentially_available |
| The Huntsman Path - Sadist | `5edab4b1218d181e29451435` | needs_review → potentially_available | needs_review → potentially_available |
| The Survivalist Path - Tough Guy | `5d25cf2686f77443e75488d4` | needs_review → potentially_available | needs_review → potentially_available |
| The Tarkov Shooter - Part 7 | `5bc4893c86f774626f5ebf3e` | needs_review → potentially_available | needs_review → potentially_available |
| Tigr Safari | `5a27b7a786f774579c3eb376` | potentially_available → needs_review | potentially_available → needs_review |
| To Great Heights! - Part 4 [PVP ZONE] | `66058cc72cee99303f1ba069` | needs_review → potentially_available | - |
| Unique Experience | `675c1ff1a757ddd00404f0aa` | needs_review → upcoming | needs_review → upcoming |

## Sandbox checks

- **Tour.** In a fresh PvP Sandbox profile, set Therapist LL1. First in Line remains Upcoming
  before the first contact milestone. In Story Quests, complete First trader contacts and check
  Available. Switch to the blank PvE profile to check its independent history.
- **LL4.** At PMC level 50, set Mechanic LL3. Goals and Means lists LL4 and its unknown counter.
  Raise Mechanic to LL4 and check the counter remains in Verify. Marking Calibration complete
  cannot resolve the counter.
- **Raid failure.** At level 50 and Jaeger LL4, complete The Survivalist Path - Wounded Beast for
  The Survivalist Path - Tough Guy. Verify its raid failure objective does not by itself prevent Available.
- **Exclusivity and active-only status.** After completing Chemical - Part 4, inspect Big Customer.
  Its rival-completion and active-only checks remain visible. Undo the completion and check
  that the rival-completion warning clears while the active-only check remains.
- **Disputed evidence.** With Mechanic LL4 and PMC level 50, A Helping Hand remains Verify
  with the source-disagreement explanation.
