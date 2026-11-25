# Guide editorial workflow

Quest guides live in `guides/<quest_id>.json`. Key guides live in
`data/key_guides/<item_id>.json` or use a legacy full-name slug. Keep item and
quest identities stable while editing.

## Quest images

The existing `url` (HTTPS) and `source` (HTTP or HTTPS) are required. Each image can also have:

| Field | Editorial use |
| --- | --- |
| `order` | Unique positive integer within the guide. Use gaps such as 10, 20, 30 to allow insertions. |
| `title` | Short label describing what the image shows. |
| `description` | Specific caption describing where to look or what to do. |
| `objective_id` | Stable objective identifier if available. Existing free-text objective labels still work. |
| `stage` | Optional player-facing step label for the gallery. |
| `visual_review` | Use `verified` after inspecting the actual referenced image and checking its caption, or `pending` when inspection is outstanding. Older files may omit it. |
| `image_type` | Optional category such as `location`, `map`, `overview`, `extract`, `route` or `item_spot`. |

The viewer uses editorial order when every image has a valid, unique position.
Otherwise it uses JSON array order. When a title is absent, the viewer uses the
image type or a short reference label. Recognized generic captions are omitted;
the stage or existing human-readable objective label can still provide context.

## Key Details

| Field | Editorial use |
| --- | --- |
| `map` | Map name when supported by evidence. |
| `where_to_use` | Building, wing or area where the key is used. |
| `unlocks` | Door, room, container or access that the key opens. |
| `lock_location` | Directions and landmarks for locating the lock. Used for legacy Where to use text. |
| `behind_lock` | List of documented contents or destinations. Treat loot as possible. |
| `relevance` | List of purposes such as `loot`, `task`, `utility` or `extraction`. |
| `related_quests` | List of quest names with a documented connection. |
| `notes`, `editorial_notes` | Lists of player-facing notes and verification caveats. |
| `visual_references` | List of objects with a short `title` and an HTTPS `url` to the image or source page. |
| `review_status` | Use `provisional` or `unverified` for new incomplete records. Existing `draft_auto` and `curated` records are supported. |
| `source` | EFT Wiki link for reviewed records. Provisional records may omit it. |

Legacy loot sources and fixed spawns remain visible. Empty fields indicate missing
documentation. A related quest, image or use should have evidence before it is
recorded as fact.

## Review in batches

From the repository root, export reports to an existing output directory.

```text
python -m tools.audit_guide_editorial quests --output test-output/quest-editorial.json
python -m tools.audit_guide_editorial keys --output test-output/key-editorial.json
```

Use `--directory` to audit a separate batch folder. With no `--output`, the tool
prints JSON to stdout. Reports include issue counts and a queue keyed by filename,
with the original one-based image index for quest rows. The audit flags known
caption templates and order problems, missing key fields and provisional hints.
The quest report includes `visual_review_by_guide` with separate counts for
verified, pending and unrecorded images. Pending or invalid values get per-image
findings even when a caption is present. These counts report editorial markers;
the audit itself does not inspect images or verify claims.

Start with a small batch of frequently used quest routes and the keys they
require. Confirm the image order and the lock or location references together.
Rerun the reports after each batch and review the affected cards in the app.
