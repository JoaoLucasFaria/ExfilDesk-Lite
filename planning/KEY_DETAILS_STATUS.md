# Key Details — initial complete catalogue (2026-11-21)

Based on the user's `cache/key_coverage_missing.csv` inventory (5,521 inspected API items), the catalogue identified **261 candidate keys**: **259 confirmed by API** and **2 name-only candidates**.

## What this package adds

- **10 curated guide entries** from Batch 03 (included unchanged, so users who didn't install that batch get them).
- **236 generated provisional guide entries** from API names, IDs, categories, quest links and source URLs when provided. Nothing about loot, fixed spawns or container contents was invented.
- **1 excluded candidate:** `Keycard holder case` is a storage container, not a door key. It therefore does not get Key Details.
- **The two `Folding car key` items** have identical names and distinct IDs; guides use `data/key_guides/<item_id>.json` for precise matching.
- **14 earlier curated guides** are left untouched; together there are **260 guide entries**, covering all **259 API-confirmed key candidates**, plus the name-only `Case key` draft.

## Quality definitions

| Field in guide | Meaning |
|---|---|
| `review_status: draft_auto` | Provisional guide, **not** independently researched or reviewed |
| No `review_status` or `curated` | Previously authored item-specific guide; accuracy still requires end-to-end review |
| `map: ... (name-based)` | Candidate inferred **only** from an explicit place name in item title; NOT a checked location |
| `map: Not verified` | No reliable map available from catalog metadata |
| `behind_lock: []` | Contents **not researched**, not proof room is empty |
| `loot_sources: []` | Container sources **not researched**, not proof none exist |
| `fixed_spawns: []` | Fixed spawns **not researched** |

The item page clearly marks `draft_auto` results **Provisional key guide — not yet reviewed**. The linked wiki is provided when the API supplied a reference. Nine entries did not have a wiki URL in the user's CSV; no source links were invented.

## Next steps to validate data

1. For each draft, verify map and lock/door, using item-specific sources.
2. Verify loot behind the lock, including whether access is quest-only, one-use, or requires power.
3. Verify containers, fixed spawns and trader/quest means of obtaining the key.
4. Revise wording, note provenance, and only then set `review_status: curated` and populate the missing structured fields.
5. When a new patch adds or renames a key, rerun `python -m tools.key_coverage --refresh`.

Run `python -m tools.key_coverage --offline` after installing to see **curated** and **provisional** counts. The existing `key_catalog_snapshot_en.json` is not modified.
