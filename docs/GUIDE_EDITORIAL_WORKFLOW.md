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

## Editorial Review on Windows

From the repository root with the project virtual environment installed:

```powershell
.\.venv\Scripts\python.exe -m tools.editorial_review
```

Choose **Customs pilot** for the eight previously curated quests. The remaining
guides are grouped in batches of up to ten, with missing guides listed separately.
Select a quest, drag the thumbnails into reading order and edit the selected
image in the right pane. The gallery previews the current draft. To mark an
image as verified, inspect the actual image against the caption first.

**Save Draft** writes the guide to the checkout. **Approve Quest** asks for
confirmation and requires a complete order, specific captions, titles and
visual verification. A subsequent change to approved content flags it for
review. Session state, backups and downloaded images are stored under
`test-output/editorial-review`.

Use Alt+Left and Alt+Right to move between images, Ctrl+J to advance to the next
quest, Ctrl+S to save a draft and Ctrl+R to mark an image reviewed. The editor restores the
last batch and selection when reopened.

The source comparison uses the app's catalog resolver for the default profile
or the profile directory supplied with `--profile`. An environment override,
a configured external folder, an imported catalog or a versioned catalog can
take precedence over the checkout. Open the effective gallery to see the
stored sequence from the selected source. Editing the checkout leaves the
profile and any imported catalog untouched.

## Compare original Wiki captions

Use the current-pages XML dump from [Fandom's database download](https://community.fandom.com/wiki/Help:Database_download).
Extract the Escape from Tarkov export to the ignored `test-output/wiki-captions`
directory. Run the pilot first and then the full audit:

```powershell
.\.venv\Scripts\python.exe -m tools.wiki_caption_audit test-output/wiki-captions/escapefromtarkov_gamepedia_pages_current.xml --pilot --output test-output/wiki-captions/customs.json
.\.venv\Scripts\python.exe -m tools.wiki_caption_audit test-output/wiki-captions/escapefromtarkov_gamepedia_pages_current.xml --output test-output/wiki-captions/all.json
.\.venv\Scripts\python.exe -m tools.editorial_review
```

**Compare Wiki caption** shows the current caption, the source candidates and
their positions in the Wiki gallery. Use `--wiki-report` to open another
report. Accept and reject decisions are stored in
`test-output/editorial-review/wiki-decisions.json`. Accepted suggestions are
local review material. They stay separate from the player gallery, guide JSON
and visual verification. The audit uses file identity, checks for conflicts and
treats Wiki order as a suggestion. A file description page can verify identity
even when the quest gallery supplies no caption.

**Next manual caption gap** jumps between unresolved descriptions in the
selected quest. The report includes the original markup, cleaned caption, file
identity, page revision and history, and gallery order where available.

### Audit on 26 November 2026

The Fandom current-pages XML was the most useful source. The export contains
quest wikitext, revision metadata and file pages. The tool joins the existing
guide's Fandom file link and CDN filename to the quest and file pages, using
cached task Wiki links for page titles. It reads explicit gallery captions and
inline image captions, ignores display options and treats conflicting captions
as ambiguous. A file page supplies identity evidence. The local Imageinfo sample
contained a filename, URL, SHA-1 and date, with no usable quest caption or
file license. The live API was inaccessible through the available browser and
the audit ran offline. [Fandom database downloads](https://community.fandom.com/wiki/Help:Database_download) · [MediaWiki image syntax](https://www.mediawiki.org/wiki/Help:Images) · [Imageinfo API](https://www.mediawiki.org/wiki/API:Imageinfo)

The local XML SHA-256 is
`1370896d994656d0377f57078f189f8b5698600375e4db4d5875bc6dd79f8b92`.
Its latest observed revision is 22 November 2026 UTC. The report flags
current-game accuracy as unverified. Template-rendered captions and unsupported
markup can reduce measured coverage. Use the site's CC BY-NC-SA 3.0 notice as
a starting point and check exceptions and file rights individually. Preserve
the contributor credit, page history, license link and modification notices
before any permitted reuse. [Wiki copyright notice](https://escapefromtarkov.fandom.com/cs/wiki/Escape_from_Tarkov_Wiki:Copyrights) · [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/)

| Measure | Customs pilot | Full catalog |
| --- | ---: | ---: |
| Quests | 8 | 391 |
| Image references | 56 | 2,390 |
| Exact / strong / ambiguous / no match | 55 / 0 / 1 / 0 | 2,381 / 4 / 5 / 0 |
| Specific captions | 30 | 1,082 |
| Specific captions with at least five words | 18 | 700 |
| Captions classified as generic | 0 | 0 |
| Images in quest markup with no direct caption | 25 | 1,100 |
| No image occurrence found in the quest markup | 0 | 194 |
| Captions requiring markup review | 0 | 9 |
| Protected approved descriptions | 56 | 62 |
| Eligible description suggestions | 0 | 471 |
| Remaining manual description gaps | 0 | 483 |

The pilot measured 15 order inversions among 103 comparable image pairs.
Chemical - Part 1 accounted for 14 and Chemical - Part 2 for one. The
Background Check map has competing caption contexts. The 471 suggestions
could save drafting for 49.4% of the 954 open description gaps. The
five-word threshold estimates whether a caption can stand on its own and
requires editorial judgment. Reports remain under ignored `test-output`.

For a future batch, select up to ten guides. Recheck source rights, the exact
revision and visible content before preparing a proposed diff. Show field-level
changes, retain page and history links with license and credits, and preserve
URLs, existing fields, visual review state and order. Apply only after approval
of the batch. Use the editor's checked atomic writes and per-guide backups,
with original and resulting hashes in the batch log so each write can be
rolled back independently. The Wiki's site-wide text notice is CC BY-NC-SA.
Confirm compatibility with the intended distribution and check asset-specific
rights separately.
