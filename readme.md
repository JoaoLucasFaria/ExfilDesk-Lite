# Tarkov Wiki Lite

A lightweight, open-source desktop companion for Escape from Tarkov, built with Python and PySide6.

## Features

- Quest search with objectives, rewards and dependencies
- Manual quest and objective tracking
- Persistent progress using SQLite
- Separate PvP and PvE progress
- Pinned quests and Home dashboard
- Companion Mode for secondary monitors
- Visual quest guides with image zoom
- Local caching to reduce network usage

## Installation

Requires Python and Windows.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

## Persistent profile and migration

On Windows the application writes to `%LOCALAPPDATA%/TarkovWikiLite`.
The live database and INI are in `profile/data` and `profile/config`.
Existing portable progress backups stay in `backups`. Downloaded caches
are written to `cache`. Bundled models and guides remain in the installation.
The app can reuse selected public catalog snapshots from the earlier cache
without changing the source. Larger downloads and guide images can be
fetched again. The Sandbox writes its own cache and profile.

Close older copies before updating. On the first launch from the earlier
installation, the app reads `data/progress.db` and `config/preferences.ini`,
including a committed WAL when present. It captures stable source bytes
in a private staging area, verifies a SQLite backup and preserves it under
`backups/legacy-profile-*`. Only a migrated and verified copy is published
as the active profile. The old files remain available. Subsequent launches
reuse the active profile, including when launching from a different
extracted directory. If extracting to another folder before migrating,
specify the earlier folder on the first launch:

```powershell
python main.py --legacy-profile "C:/Path/To/Earlier/TarkovWikiLite"
```

If two different profiles are found, the app asks before continuing.
**Yes** keeps the persistent profile and saves an independent recovery copy
of the older one. **Cancel** leaves both in place. To inspect a recovery
copy without changing the live profile, run
`python main.py --pmc-sandbox --legacy-profile "<recovery-folder>"`.
Then export a portable package from Settings if you want to restore that
progress deliberately. A restore replaces both modes.

One running instance owns the user profile lock. Close that instance,
including its Companion, before another launch. The lock uses process
identity to recover after ordinary crashes. Close old versions as well
because those versions do not honor the new lock or write to the new path.

Portable packages preserve valid legacy preference values. If My PMC
already displays a fallback or a clamped value for a malformed legacy
setting, the backup saves that effective value and reports the affected
keys. The INI and original migration archives preserve the raw values.
Packages received from elsewhere still undergo strict validation.

## First-run setup

A new installation opens **Welcome, PMC.** Choose an optional profile name,
faction and game mode to start at level 1. Update actual progress later in
**My PMC**. **Import Existing Progress** accepts the same validated package
as Settings and keeps the imported profile values. Setup can be closed and
resumed. An initialized database or existing preferences protect an earlier
installation from automatic setup.

To preview the wizard without using your regular progress or preferences,
run `python main.py --pmc-sandbox --onboarding`. The standard
`--pmc-sandbox` launch still opens My PMC directly. Each CLI Sandbox session
uses a fresh temporary profile and discards it on exit.

## In-Game Companion

On Windows, run Tarkov in **Borderless**. Pin quests in Quests, select
**In-Game Overlay** in Settings, save, then choose **Open Companion** on
Home. The independent, always-on-top window opens as a small edge tab.
Click the tab to expand or collapse it. If hover is enabled, placing the
cursor on the tab opens it after the configured delay. Moving the cursor
out of an expanded overlay returns it to the tab, including from the
gallery and quick settings. This uses Qt cursor departure events. Clicks
in another application are not monitored, so an overlay opened with
the cursor already outside remains open until a later departure or a
manual collapse. Click a pinned quest to show or hide
its objectives, then choose **Reference images** when available. Use
Previous, Next and zoom, then **Objectives** at the top right to return.
Previously cached images work offline. Use **Exit Companion** at the bottom to close the
overlay and release its shortcut. The PMC tab only collapses the panel.

Placement is stored separately from Second Screen. The overlay defaults
to the left edge and vertical center of the app's monitor. Drag the
collapsed PMC tab to adjust its height or move it to another monitor.
It snaps to the nearer vertical edge and saves the new location on release.
The gear at the bottom opens **Panel Width**, **Background Opacity**,
**Gallery Background Opacity** and **Panel Height Limit**. The opacity
sliders preview their respective settings on the panel. **Apply** saves
them immediately. The gallery keeps images and controls at full opacity. The
quest list scrolls inside the height limit. Edits made in the main Settings
page apply the next time you choose **Open Companion**. An
empty shortcut disables the Windows hotkey. If desired, choose
Ctrl+Shift+F11 or another supported combination with Ctrl or Alt and a
letter, digit or F1-F11. The hotkey takes effect while the overlay is
open. If registration fails, the app reports it and the tab remains
usable. Closing the overlay unregisters the shortcut.

Test in Borderless by checking that clicks outside the collapsed tab and
expanded panel reach the game, that mouse interaction leaves game focus
unchanged, and that switching back to Second Screen restores its position.
Exclusive fullscreen is outside this release's scope. Overlay behavior
depends on the desktop window manager and game settings. Use Second
Screen if the game blocks it.

## Settings > Data Management

Use **Export Progress** and **Import Progress** to move a profile between
computers. **Create Backup** saves the same package in the operating system's
local application data directory, under `TarkovWikiLite/backups` (normally
`%LOCALAPPDATA%/TarkovWikiLite/backups` on Windows). Use **Restore Backup** to
select a package. In the PMC Sandbox, backups go to the temporary Sandbox
profile. Export to an explicit destination if you need to keep a Sandbox copy.

Import and restore replace both PvP and PvE. The app validates the package,
asks for confirmation, and saves a safety backup before changing the live
database. Quest status and pins, objective counts, Hideout, item counts,
Main Goals and My PMC settings such as level, faction, traders and story
milestones travel together. Keep packages private if they contain a PMC
nickname. Companion and visual preferences, global catalogs and resource
caches remain local.

The portable format is UTF-8 JSON with `format: tarkov-wiki-lite-progress`,
integer `version: 1`, a UTC creation timestamp and a SHA-256 checksum of the
payload encoded as compact UTF-8 JSON with sorted object keys. The payload
contains the six personal SQLite tables as ordered rows and the allowlisted
My PMC profile fields. New versions can dispatch on the format and version
before decoding the payload. This release accepts v1 packages up to 32 MiB
and reports incompatible versions or invalid data before confirmation.

A consistent SQLite read transaction includes committed WAL data. Restore
applies the approved records in one transaction, retaining the same database
file and any unrelated tables. Legacy PMC profile settings are read from
the INI until the first successful import or restore. At that point, My PMC
uses the matching SQLite snapshot so both parts of the profile can be replaced
atomically. Earlier app versions may still read the legacy PMC values in the
INI. Keep a portable backup before moving between versions.

## Settings > Maintenance and PMC Management

**Clear Cache** removes generated item thumbnails and previews from
`cache/item_thumbnails` and `cache/item_previews`. Items may display without
images offline until they are downloaded again. Quest and item catalogs, PMC
rules, guide images and local data stay available. Files that cannot be
removed are reported, and clearing can be retried after they are released.

**Reset PMC** requires an explicit PvP or PvE selection. It returns that mode
to the same starting state as a fresh profile (level 1, unknown trader levels,
no recorded Tour or story progress). It clears quests, pins, deliveries,
availability overrides, Hideout and inventory. Main Goals keep their tracked
choices and desired ending. Recorded pocket expansion, Fence reputation and
the achieved ending are cleared. The PMC name and faction stay, as do
Companion and app preferences and the other game mode's complete profile.

Before the reset, the app saves and reads back a portable backup of both
modes. It clears the selected records and saves the matching My PMC profile
in one SQLite transaction. From then on, My PMC reads that SQLite snapshot,
including after restart. Restore Backup can undo a reset by replacing both
modes with the selected backup.

## PMC Test Sandbox

Launch a fresh temporary profile from an activated virtual environment.

```powershell
python main.py --pmc-sandbox
```

The app opens on **My PMC**. The sidebar and window titles identify the Sandbox.
Use the normal controls to set faction, level, trader loyalty and Story Quests.
Select a quest and use **Mark Active**, **Mark Completed**, **Mark Failed** or
**Reset Status**. Recorded quests appear in their own tabs. Reset returns the
quest to its predicted availability, subject to any availability override.
PvP and PvE have separate histories.

Progress, pinned quests, objectives and all preferences use temporary SQLite and
INI files, including the Companion window. The app uses legacy installation
catalog snapshots as read-only seeds when available. Close all app windows to
discard the temporary profile and its own cache on normal exit.
Launching the command again starts a blank profile. Run `python main.py` to open
your regular profile.

The first launch upgrades an older quest progress database in place. Existing
completed quests, pins and objective progress are preserved. The migration
requires SQLite 3.35 or later. Older app releases that query the previous
database schema directly require a pre-upgrade backup.

Run automated tests with SQLite confined to a fresh temporary directory.

```powershell
python -m tools.run_isolated_tests discover -s tools -p "test_pmc_*.py" -q
python -m tools.run_isolated_tests discover -s tools -q
```

The PMC diagnostic commands use blank progress by default. Give either
`tools.diagnose_pmc` or `tools.diagnose_pmc_special` a standalone offline
database copy with `--snapshot` to include saved quest completions. Schema
initialization runs only on a temporary copy of that input.

## My PMC Hideout Planner

Open **My PMC > Hideout** and select a station by its icon or name. Drag the
divider to resize the station grid and details. The card's minus and plus
buttons correct the recorded level. The first plus records level 0 wherever
the catalog permits it. Use **Set Current Level** to jump to a published level
or choose **Not recorded** to clear the record.

For a blank profile, **Initialize Unbuilt Stations** records level 0 after
confirmation. Leave Stash and Defective Wall for manual review. Use
**Mark Upgrade Completed** in the details pane after finishing construction
in game. Known blockers disable this action, and unverifiable requirements
require confirmation.

The planner uses your recorded station levels and My PMC trader loyalty levels.
It lists materials by item ID, quantities and published Found in Raid flags.
Item names come from the existing English item caches when available. Positions
in the stash and item ownership are untracked. Skills without a recorded value,
unrecognized requirements, and missing fields appear under **Needs verification**.

The first visit to Hideout downloads a public catalog for the selected mode.
**Refresh Hideout Data** can update it manually. An existing snapshot remains
available offline. The header shows the download date and whether the cache
may be outdated. Its tooltip includes the source URL and snapshot digest.
Download each mode once to use both offline. PvP and PvE keep distinct snapshots
and station levels. The Sandbox shares the public snapshot cache and stores
station levels in its temporary database.

Construction data comes from [Tarkov.dev](https://tarkov.dev/api) and the
[documented per-mode JSON endpoints](https://json.tarkov.dev/endpoints).
Tarkov Stammtisch supplies a same-mode fallback. The provider publishes API
source code separately and lists multiple upstream data sources. The repository
ships code and synthetic test examples. It downloads the live datasets to the
local cache on demand. Station images are fetched from the catalog's published
asset links as needed and stored only as 64 px thumbnails under
`cache/hideout_icons/`. The app uses a Qt placeholder for unavailable images.
The thumbnail files are local and stay out of the distribution.

## My PMC Needed Items

Open **My PMC > Needed Items**. Search by item name or ID and filter by source,
FIR, known shortages, or needs that require verification. Each item has one card
in its highest verified priority. The card shows that priority's quantity and
the total known need. The resizable details pane splits quantities by priority
and shows **Missing Now** separately from **Missing Total**. Expand an origin
for its restrictions, alternatives, or pending gates. My PMC **Overview**
previews P1 and P2 and shares the same counters.

- **P1 — Keep Now** means a confirmed remaining delivery from an Active quest
  or a next Hideout upgrade whose known prerequisites are met.
- **P2 — Keep Soon** covers available quests, needs one verified milestone
  away, and verified future deliveries for tracked Main Goals.
- **P3 — Future Needs** means two or three verified prerequisite milestones.
- **P4 — Long-Term Needs** means four or more verified prerequisite milestones.

Quest distance counts distinct pending quest milestones along a verified
route. Mandatory branches are combined, and an OR gate uses the smallest
verified route discoverable for its alternatives. Recorded progress removes
already satisfied conditions. Forecasts count pending completions and leave
unrecorded Active-only or Failed-only gates for verification. Known PMC and
Tour thresholds can also contribute to the distance when recorded. Hideout distance
counts distinct published station upgrades, including dependencies on other stations. A single
measurable profile change can count as a gate when the existing planner
verifies that it satisfies the outstanding profile requirements. The two
distances express prerequisites and carry no estimate of play time.

Incomplete routes, unverified remaining quantities, item alternatives and
exclusive paths stay in the collapsed **Needs Verification** section or in
the conditional details of a ranked item. Use the verification reason filter
to focus on a specific blocker. Objective context and reusable equipment have
separate sections. Currency Requirements lists each currency separately,
with links to its quest and construction sources. The known totals include
verified consumable sources. FIR is a subset of that total.

Use the **− / +** buttons or type a count and press Enter. **Owned** includes
all units. **Found in Raid** records the subset with FIR status. Record zero
explicitly to confirm an empty count. **Clear counts** returns the item to
**Not recorded**. Lowering Owned adjusts a higher FIR count and shows a message.
Use the **Recorded Counts** filter to edit saved counts for items whose needs
have all been completed.

Counts are manual and independent in PvP and PvE. Use
`python main.py --pmc-sandbox` to try changes with a temporary profile. The
tab shares the Items thumbnail cache and shows placeholders offline for items
without cached images.

The [item priority audit](audit/pmc_item_priority_audit.md) documents the
synthetic profiles, coverage, and the replay of the Corrugated hose totals.

### Known limitations

- Some requirements remain conditional or lack sufficient evidence for a
  priority. Those sources stay visible in the item details.
- P4 measures progression distance only and gives no basis for deciding
  whether an item is safe to sell.
- Priorities and quantities still need broader validation through live raids
  and progression in the game.
- Owned and Found in Raid counts are recorded manually per game mode.
- SQLite schema upgrades can change the database file hash while preserving
  the recorded progress.

## My PMC Main Goals

Open **My PMC → Main Goals** and use **Track Goal** on any of the three cards.
Overview displays only the goals tracked in the active game mode. Select a
card or its Overview link to see progress, prerequisites, hand-ins and
source notes. A linked quest action opens the existing My PMC Tasks details
for the current mode.

- **Bigger Pockets** follows Ragman's five quests through Old Patterns. Select
  **Expanded pockets obtained** to confirm the upgrade, or **Not recorded**
  to clear that observation. Old Patterns Completed with unconfirmed pockets
  shows **Verify**.
- **Kappa Container** uses Collector Completed as the finish condition. The
  expandable FIR gallery distinguishes recorded deliveries from Owned and FIR
  counts. Click a card to open the image and item details. Enter Fence
  reputation as shown in the game, or use **Clear** to remove it.
- **Escape Tarkov** shows the ten documented chapters and four endings.
  **Desired ending** records your target. Use **Confirm ending** to record
  the outcome of the current campaign, and **Clear achieved ending** when
  starting a new campaign or after a profile reset.

Tracking and manual observations are saved in SQLite separately for PvP and
PvE. Local catalogs supply quest and hand-in details offline. With no catalog,
unavailable detail stays unknown and recorded outcomes still apply. Progress
uses verified counts, with disputed requirements shown for review. See the
[requirements audit](audit/pmc_main_goals_audit.md) and
[evaluator audit](audit/pmc_main_goals_evaluation.md) for coverage.

Tracking Kappa or Bigger Pockets can raise an identified Collector or Old
Patterns delivery to P2. An active delivery retains its P1 rules. Open the item
details to see the tracked goal, the future delivery, and any conditions that
still need verification. Escape Tarkov's branching story costs remain
conditional until a route's mandatory item requirements can be verified.

Collector uses the shared Items thumbnail cache. The lightbox requests one
larger image on demand and keeps a bounded local cache. Offline it can show
the cached image or a thumbnail at its available size. Images are fetched at
runtime and are subject to the game assets' rights. [Tarkov.dev API](https://tarkov.dev/api)

**My PMC → Tasks** shows recorded quest status and predicted availability in
the selected quest's details. Use **Mark Active**, **Mark Completed**,
**Mark Failed**, or **Reset Status** as applicable. Recording Active or
Completed against a known incompatible condition asks for confirmation.
**Task Tracking** contains the availability overrides. **Open in Quests**
opens the same quest and mode to edit individual objectives. Tasks previews
saved counts and cached quest text. Complete descriptions depend on the local
quest catalog and may be unavailable.

Kappa requirements still under review include competing level thresholds,
Postman Pat - Part 2, the PvE Chemical gate, and the Mechanic counter for
Shooter Born in Heaven. Most Escape Tarkov chapter and ending-route gates
need more evidence. Confirm expanded pockets, Fence reputation and achieved
endings from the game. A tracked goal's P2 flags a future delivery to plan
for. Immediate turn-ins follow the usual P1 rules. Verify uncertain unlocks,
reward application and ending routes during actual PvP and PvE runs.

## My PMC progression audit

The [audit summary](audit/pmc_full_progression_audit.md) preserves the findings
and the historical before/after comparison. Generate the current per-quest
results and event traces from a directory containing `tasks_regular.json`,
`tasks_pve.json` and `pmc_requirements.json`. Pass the directory explicitly.
For example, on Windows, **Download PMC Catalogs** in each mode can populate the
AppData cache. The audit commands read those snapshots and write reports to a
separate output directory. Use the same commands with a pinned snapshot
directory for repeatable comparisons.

```powershell
$catalogs = Join-Path $env:LOCALAPPDATA 'TarkovWikiLite/cache'
$report = Join-Path $env:TEMP 'TarkovWikiLite-pmc-audit'
python -m tools.audit_pmc_full_progression --cache-dir "$catalogs" --output "$report"
python -m tools.audit_pmc_catalog --mode regular --cache-dir "$catalogs" --output "$report"
```

The generated JSON is optional audit output. The desktop app uses the rules in
`app/models/pmc_group_counters.json` and does not load the audit report. Exact
replays require the input snapshots identified by the hashes in the audit
summary. The historical comparison also requires the historical evaluator.

## Project Status

**Version:** v0.3 — Work in Progress

Planned features include an item database, crafting information, Flea Market prices and expanded visual quest guides.

## Disclaimer

This application is an independent, unofficial companion for Escape from Tarkov.

It does not read game memory, inspect game processes, modify game files, automate gameplay or interact directly with the game client.

Quest progress is entered manually by the user.

Escape from Tarkov is a property of Battlestate Games. Third-party data and images remain subject to their respective licenses.

## My PMC catalogs

On an installation without catalog data, open **My PMC** and select **Download
PMC Catalogs**. Confirm the download for the selected mode, then repeat in the
other mode if needed. Downloaded data remains available offline. Without the
supplement, recorded progress stays available and My PMC marks automatic
availability estimates that need verification.

A release can include a validated offline catalog bundle under
`app/resources/pmc_catalogs/`. Release maintainers can run
`python -m tools.prepare_pmc_catalog_bundle --help` to prepare the bundle from
reviewed local snapshots. Include only snapshots cleared for redistribution.
See the [release audit](docs/V1_0_RELEASE_AUDIT.md) for the inputs, provenance
and remaining release checks.
