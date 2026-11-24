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
INI files, including the Companion window. The app reuses its normal catalog
caches. Close all app windows to discard the temporary profile on normal exit.
Launching the command again starts a blank profile. Run `python main.py` to open
your regular profile.

The first launch upgrades an older quest progress database in place. Existing
completed quests, pins and objective progress are preserved. The migration
requires SQLite 3.35 or later. Older app releases that query the previous
database schema directly require a pre-upgrade backup.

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

## My PMC progression audit

The [audit summary](audit/pmc_full_progression_audit.md) preserves the findings
and the historical before/after comparison. Generate the current per-quest
results and event traces from the local quest catalogs and supplemental
requirements in `cache/`. Open Quests in each mode to cache its catalog and run
`python -m app.services.pmc_enriched` if the supplemental snapshot is missing.

```powershell
python -m tools.audit_pmc_full_progression --output "$env:TEMP/TarkovWikiLite-pmc-audit"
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