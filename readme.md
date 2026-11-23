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