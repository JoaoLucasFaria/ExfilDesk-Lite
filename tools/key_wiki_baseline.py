"""Build the local Items key baseline from the Wiki current-pages XML export."""

import argparse
from collections import Counter
from hashlib import md5
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote

from app.models.wiki_baseline import atomic_json
from app.services.item_key_guides import GUIDES_DIRECTORY, KEY_BASELINE, KEY_FIELDS, _validate, slug_for_name
from tools.wiki_caption_audit import (
    COMMENT, GALLERY, INLINE_FILE, RIGHTS, WIKI, clean_caption, gallery_entries,
    inline_entries, page_url, read_pages, title_key,
)


SECTIONS = {
    "location": "loot_sources", "key location": "loot_sources",
    "key spawn location": "loot_sources", "spawn locations": "loot_sources",
    "where to find": "loot_sources", "lock location": "wiki_lock_location",
    "usage": "wiki_lock_location", "behind the lock": "behind_lock",
    "quests": "related_quests", "related quests": "related_quests", "notes": "notes",
}
HEADING = re.compile(r"^(={2,6})\s*(.*?)\s*\1[ \t]*$", re.M)
IMAGE = re.compile(r"\.(?:png|jpe?g|webp|gif)$", re.I)


def extract(page):
    title, revision, timestamp, wikitext, _, _ = page
    result = {field: [] for field in KEY_FIELDS}
    result["images"] = []
    seen = set()
    wikitext = COMMENT.sub("", wikitext)
    sections = HEADING.split(wikitext)
    usage = re.search(r"^\|usage\s*=\s*(.+)$", sections[0], re.M | re.I)
    field = None
    section_label = ""
    subheading = ""
    for level, heading, body in zip(sections[1::3], sections[2::3], sections[3::3]):
        label = clean_caption(heading)
        if len(level) == 2:
            field = SECTIONS.get((label or "").lower())
            section_label = KEY_FIELDS.get(field, "")
            subheading = ""
        else:
            subheading = label or ""
        if not field:
            continue
        for match in re.finditer(f"{GALLERY.pattern}|{INLINE_FILE.pattern}", body, re.I | re.S):
            markup = match[0]
            entries = gallery_entries(markup) if markup.startswith("<") else inline_entries(markup)
            for name, rows in entries.items():
                if name in seen or not IMAGE.search(name):
                    continue
                seen.add(name)
                key = name.replace(" ", "_")
                digest = md5(key.encode("utf-8"), usedforsecurity=False).hexdigest()
                image_url = f"https://static.wikia.nocookie.net/escapefromtarkov_gamepedia/images/{digest[0]}/{digest[:2]}/{quote(key)}/revision/latest"
                result["images"].append({
                    "url": image_url, "source": page_url(f"File:{name}"),
                    "title": name, "description": rows[0][2] or "",
                    "stage": f"{section_label} — {subheading}" if subheading else section_label,
                })
        plain = INLINE_FILE.sub("", GALLERY.sub("", body))
        plain = re.split(r"^\s*(?:\{\{Navbox|\[\[Category:)", plain, maxsplit=1, flags=re.M | re.I)[0]
        for line in plain.splitlines():
            entry = clean_caption(line.strip().lstrip("*#:;").strip())
            if entry and subheading:
                entry = f"{subheading} — {entry}"
            if entry and len(entry) <= 350 and entry not in result[field]:
                result[field].append(entry)
    if not result["wiki_lock_location"] and usage:
        entry = clean_caption(usage[1])
        if entry and len(entry) <= 350:
            result["wiki_lock_location"].append(entry)
    if not any(result.values()):
        return None
    result = {field: rows[:30] for field, rows in result.items() if rows}
    return dict(result, source=page_url(title), wiki_revision=revision, wiki_timestamp=timestamp,
                wiki_rights=RIGHTS, review_status="wiki_baseline")


def build(dump, guides_directory):
    guides = {}
    for path in sorted(guides_directory.glob("*.json")):
        guide = json.loads(path.read_bytes())
        guides[guide.get("item_id") or slug_for_name(guide["item_name"])] = guide
    titles = {key: title_key(unquote(guide["source"][len(WIKI):]).split("#")[0])
              for key, guide in guides.items() if guide.get("source", "").startswith(WIKI)}
    pages = read_pages(dump, set(titles.values()))
    targets = {title_key(page[4]) for key, page in pages.items() if key in titles.values() and page[4]}
    for _ in range(5):
        missing = targets - pages.keys()
        if not missing:
            break
        pages.update(read_pages(dump, missing))
        targets = {title_key(page[4]) for key, page in pages.items() if key in targets and page[4]}
    output = {}
    counts = Counter()
    unresolved = []
    for identity, guide in guides.items():
        key = titles.get(identity)
        visited = set()
        while key in pages and pages[key][4] and key not in visited:
            visited.add(key)
            key = title_key(pages[key][4])
        page = pages.get(key)
        data = extract(page) if page and page[1] and not page[4] else None
        if data and _validate({**guide, **data}, guide["item_name"]):
            output[identity] = data
            counts.update(field for field in (*KEY_FIELDS, "images") if data.get(field))
        else:
            unresolved.append(guide["item_name"])
    return output, {"input": len(guides), "enriched": len(output), "fields": dict(counts),
                    "images_total": sum(len(row.get("images", [])) for row in output.values()),
                    "unresolved": unresolved}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("--guides", type=Path, default=GUIDES_DIRECTORY)
    parser.add_argument("--output", type=Path, default=KEY_BASELINE)
    args = parser.parse_args()
    guides, report = build(args.dump, args.guides)
    atomic_json(args.output, guides)
    atomic_json(args.output.with_suffix(".report.json"), report)
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
