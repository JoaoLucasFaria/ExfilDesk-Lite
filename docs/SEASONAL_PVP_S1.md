# Seasonal PvP S1

In Quests or Flea Market, use **Identify Season** to verify the active season on Tarkov.dev. Once the season is identified, the selector offers **Seasonal PvP**. The Flea selector updates the active mode used by Quests and My PMC. A previously identified season can be opened offline within its published date window. Expired or invalid metadata leaves the season unidentified and progress inaccessible until identification succeeds.

## Identity and storage

- The API uses `regular`, `pve`, and `pvp-season`. Seasonal SQLite and My PMC settings use `pvp-season-<season ID>`. PvP and PvE retain their original keys.
- SQLite expands the allowed profile keys for inventory and Main Goals tables in a single transaction. Existing rows are copied with their original keys and values. Seasonal quest status, objectives, pins and Hideout levels use the same profile key. No automatic wipe or rollover merges data.
- Seasonal Tasks, Hideout and market caches use the season-specific key. Older offline bundles remain usable in PvP and PvE. Seasonal data refresh uses the Seasonal API routes and checks the active metadata against the profile key. A failed refresh keeps the same season's existing cache.
- An expired season's progress remains stored and can be backed up. S1 has no archive browser or manual season chooser. Companion display preferences and personal map pins retain their existing shared semantics.

## Transfer policy

Format v3 names the Seasonal profiles covered by a backup. Import and Restore replace PvP and PvE and each listed Seasonal profile. Other recorded seasons are preserved. Formats v1 and v2 only replace PvP and PvE. File structure, the checksum and SQLite integrity are checked, and a verified safety backup is created before replacement. Companion item pins and other Companion preferences remain local INI settings, consistent with the existing transfer contract.

## Audit and coverage

| Surface | S1 disposition |
| --- | --- |
| Onboarding | Legacy PvP and PvE setup and active-mode record stay unchanged. Seasonal identification occurs in Quests. |
| Home, global mode, My PMC | Seasonal label and season ID, isolated identity, trader levels and manual quest progress. |
| Tasks, Quests and Story | Seasonal task catalog and independent manual progress. Curated Story checklist data is shared reference material. Seasonal-specific Story rule verification is pending. |
| Hideout and Needed Items | Seasonal stations and independent construction, Owned and FIR. Seasonal supplemental quest gates are unavailable. |
| Main Goals | Storage supports Seasonal facts and selections. The UI flags unverified Seasonal rules, with evaluation deferred. |
| Items | Shared item encyclopedia with Seasonal quest and Hideout requirements and trader resale. Seasonal purchase offers, crafts and barters are explicitly unavailable in the UI. |
| Flea Market and Companion | Seasonal item quotes and per-season cache. Companion follows the profile and isolates quest and item pins. Flea sorting and pagination reuse the current implementation. |
| SQLite, INI and backups | Season-qualified progress and caches, v3 export and restore, v1/v2 compatibility and safety backups. Reset PMC remains available for PvP and PvE. |

[The Tarkov.dev manifest](https://json.tarkov.dev/endpoints) declares Seasonal Tasks, Items, Hideout, Traders, Barters, Crafts, price history and current-season metadata. [Season metadata](https://json.tarkov.dev/pvp-season/season) provides an ID, start and end timestamps in milliseconds, and common and personal perks. Flea uses the existing item quote fields. The price-history route is outside S1.

The live probe on 2026-11-27 observed 462 tasks, 5,498 raw items, 26 Hideout stations, 16 traders, 905 barters and 214 crafts. The client retained 5,497 valid item records, including 3,308 with a positive last-low quote, and parsed trader resale for 4,918 items. The season ID was `69e232a764dfe95549003f0f`, with a published UTC window from 2026-04-17 13:15:39 to 2026-12-07 09:00:39. The metadata supplied a localization placeholder as its name, so the app displays the ID.

Permanent rewards and Battle Pass progress are candidates for a separate account-level or season-level record. They are excluded from per-PMC progress until their sharing and lifetime rules are verified. Common and personal perk arrays from the metadata stay outside progress storage.


## Pending after S1.1

- **S2 ? Seasonal catalog and rules coverage:** connect and validate crafts, barters and trader purchase offers. Verify Seasonal-specific Story, supplemental quest gates and Main Goals rules.
- **S3 ? Season lifecycle and shared data:** provide archive browsing and season selection. Verify account-wide and season-wide reward rules before adding Battle Pass or permanent reward storage and synchronization.
