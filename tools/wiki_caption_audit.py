"""Audit Wiki captions from a local official MediaWiki current-pages XML export."""
import argparse
from collections import Counter, defaultdict
from html import unescape
from hashlib import file_digest
import json
from pathlib import Path
import re
from unicodedata import normalize
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

from app.models.guide_catalog import image_order, is_generic_image_description

WIKI = "https://escapefromtarkov.fandom.com/wiki/"
DUMP = "https://s3.amazonaws.com/wikia_xml_dumps/e/es/escapefromtarkov_gamepedia_pages_current.xml.7z"
RIGHTS = "https://creativecommons.org/licenses/by-nc-sa/3.0/"
RIGHTS_NOTICE = "https://escapefromtarkov.fandom.com/cs/wiki/Escape_from_Tarkov_Wiki:Copyrights"
CUSTOMS = {
    "5936da9e86f7742d65037edf", "596b43fb86f77457ca186186", "59689fbd86f7740d137ebfc4",
    "675c047fa46173572a0bd878", "5979f9ba86f7740f6c3fe9f2", "5ac3462b86f7741d6118b983",
    "597a0b2986f77426d66c0633", "5979eee086f774311955e614",
}
GALLERY = re.compile(r"<gallery\b[^>]*>(.*?)</gallery\s*>", re.I | re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)
FILE = re.compile(r"(?:File|Image):\s*(.+)", re.I)
LINK = re.compile(r"\[\[([^][|]+)(?:\|([^][]+))?\]\]")
INLINE_FILE = re.compile(r"\[\[(?:File|Image):([^|\[\]\n]+)((?:\[\[[^\[\]\n]*\]\]|[^\[\]\n])*)\]\]", re.I)
IMAGE_OPTION = re.compile(
    r"(?:thumb(?:nail)?|frame(?:less|d)?|border|left|right|center|none|baseline|sub|super|"
    r"top|text-top|middle|bottom|text-bottom|upright(?:=.*)?|(?:\d+)?(?:x\d+)?px|"
    r"(?:alt|link|page|class|lang|start|end|thumbtime|thumb|thumbnail)=.*)", re.I,
)
GENERIC = re.compile(r"(?:map|screenshot|key|location|overview|image|entrance|exit|room|quest item|loot|"
                     r"(?:image|picture|screenshot|location|map|spot|view|spawn)\s*#?\d+)", re.I)


def filename(value):
    value = normalize("NFC", unquote(value)).replace("_", " ").strip()
    return value[:1].upper() + value[1:]


def title_key(value):
    return filename(value).casefold()


def page_url(title):
    return WIKI + quote(title.replace(" ", "_"), safe=":()'/")


def clean_caption(raw):
    text = LINK.sub(lambda m: m[2] or m[1].split("#")[0], raw)
    text = unescape(re.sub(r"'{2,5}|</?(?:br|small|b|i)\s*/?>", " ", text, flags=re.I))
    if any(token in text for token in ("{{", "}}", "[", "]", "<", ">", "|")):
        return None
    return " ".join(text.split())


def gallery_entries(wikitext):
    entries = defaultdict(list)
    order = 0
    for gallery in GALLERY.finditer(COMMENT.sub("", wikitext)):
        for line in gallery[1].splitlines():
            name, *parts = re.split(r"\|(?![^\[]*\]\])", line.strip())
            match = FILE.fullmatch(name)
            if not match and not re.search(r"\.(?:png|jpe?g|webp|gif|svg)$", name, re.I):
                continue
            options = ("link=", "alt=", "page=", "class=")
            parts = [part for part in parts if not part.lstrip().lower().startswith(options)]
            raw = "|".join(parts).strip()
            order += 1
            entries[filename(match[1] if match else name)].append((order, raw, clean_caption(raw)))
    return entries


def inline_entries(wikitext):
    entries = defaultdict(list)
    for match in INLINE_FILE.finditer(GALLERY.sub("", COMMENT.sub("", wikitext))):
        parts = re.split(r"\|(?![^\[]*\]\])", match[2].removeprefix("|"))
        captions = [part.strip() for part in parts if part.strip() and not IMAGE_OPTION.fullmatch(part.strip())]
        raw = captions[-1] if captions else ""
        entries[filename(match[1])].append((None, raw, clean_caption(raw) if len(captions) <= 1 else None))
    return entries


def read_pages(path, wanted):
    pages = {}
    events = iter(ElementTree.iterparse(path, events=("start", "end")))
    _, root = next(events)
    for event, page in events:
        if event != "end" or page.tag.rsplit("}", 1)[-1] != "page":
            continue
        title = page.findtext("{*}title", "")
        key = title_key(title)
        namespace = page.findtext("{*}ns")
        if key in wanted and namespace in ("0", "6"):
            revision = page.find("{*}revision")
            redirect = page.find("{*}redirect")
            pages[key] = (
                title, revision.findtext("{*}id"), revision.findtext("{*}timestamp"),
                revision.findtext("{*}text", ""), redirect.get("title") if redirect is not None else None,
                revision.findtext("{*}contributor/{*}username"),
            )
        if namespace == "0" and page.find("{*}redirect") is not None and key not in pages:
            pages[key] = (title, None, None, "", page.find("{*}redirect").get("title"), None)
        root.remove(page)
    return pages


def identity(image):
    url = urlsplit(image.get("url", ""))
    source = urlsplit(image.get("source", ""))
    cdn = re.match(r"/escapefromtarkov(?:_gamepedia)?/images/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/]+)", url.path)
    cdn_name = filename(cdn[1]) if cdn and url.hostname == "static.wikia.nocookie.net" else ""
    file_ref = source.path.removeprefix("/wiki/")
    source_file = FILE.fullmatch(unquote(file_ref))
    source_name = filename(source_file[1]) if source.hostname == "escapefromtarkov.fandom.com" and source_file else ""
    return cdn_name, source_name


def audit(dump, guides, task_pages=None, pilot=False):
    records = [json.loads(path.read_text(encoding="utf-8-sig")) for path in sorted(guides.glob("*.json"))
               if not pilot or path.stem in CUSTOMS]
    task_pages = task_pages or {}
    names = {guide["quest_id"]: task_pages.get(guide["quest_id"], guide["name"]) for guide in records}
    wanted = {title_key(name) for name in names.values()}
    wanted.update(title_key("File:" + name) for guide in records for image in guide["images"]
                  for name in identity(image) if name)
    pages = read_pages(dump, wanted)
    redirects = {title_key(pages[key][4]) for key in wanted & pages.keys() if pages[key][4]} - pages.keys()
    if redirects:
        pages.update(read_pages(dump, redirects))
    results = {}
    totals = Counter()
    for guide in records:
        quest_id = guide["quest_id"]
        page = pages.get(title_key(names[quest_id]))
        if page and page[4]:
            page = pages.get(title_key(page[4]))
        entries = gallery_entries(page[3]) if page else {}
        inline = inline_entries(page[3]) if page else {}
        approved = quest_id in CUSTOMS or bool(guide.get("editorial_review", {}).get("approved_sha256"))
        rows = []
        orders = [image_order(image) for image in guide["images"]]
        images = guide["images"]
        if None not in orders and len(set(orders)) == len(orders):
            images = sorted(images, key=image_order)
        for image in images:
            cdn, source = identity(image)
            name = source or cdn
            file_page = pages.get(title_key("File:" + name))
            gallery = entries.get(name, [])
            embedded = inline.get(name, [])
            candidates = gallery if any(candidate[1] for candidate in gallery) else (
                [candidate for candidate in embedded if candidate[1]] or gallery or embedded
            )
            conflict = bool(cdn and source and cdn != source)
            different = len({candidate[1] for candidate in candidates}) > 1
            if conflict or different:
                match = "Ambiguous Match"
            elif candidates:
                match = "Exact Match" if cdn and cdn == source else "Strong Match"
            elif file_page and name:
                match = "Exact Match" if cdn and cdn == source else "Strong Match"
            else:
                match = "No Match"
            caption = candidates[0][2] if candidates and not (conflict or different) else None
            if different or conflict:
                quality = "ambiguous"
            elif candidates and caption is None:
                quality = "unparsed"
            elif not caption:
                quality = "no_caption" if candidates else "no_quest_image_evidence"
            elif (
                is_generic_image_description(caption) or GENERIC.fullmatch(caption.strip(" .!?"))
                or title_key(caption) == title_key(name.rsplit(".", 1)[0])
            ):
                quality = "generic"
            else:
                quality = "specific"
            current = image.get("description", "")
            protected = (
                approved or image.get("visual_review") == "verified"
                or image.get("caption_origin") == "Manually Edited"
            )
            has_curated_text = bool(current and not is_generic_image_description(current))
            eligible = quality == "specific" and not protected and not has_curated_text
            useful_description = quality == "specific" and len(caption.split()) >= 5
            suggest_title = eligible and len(caption) <= 80 and not image.get("title")
            manual_gap = not protected and not has_curated_text and not (eligible and useful_description)
            row = {
                "url": image.get("url"), "file": name, "match": match, "quality": quality,
                "current": current, "caption": caption, "protected": protected, "approved": approved,
                "suggested_title": caption if suggest_title else None,
                "suggested_description": caption if eligible and useful_description else None,
                "manual_description_gap": manual_gap,
                "wiki_order": [candidate[0] for candidate in gallery],
                "caption_context": "inline" if candidates and candidates[0][0] is None else (
                    "gallery" if gallery else None
                ),
                "source": page_url(page[0]) if page else None,
                "revision": page[1] if page else None, "timestamp": page[2] if page else None,
                "revision_url": f"{WIKI}Special:PermanentLink/{page[1]}" if page and page[1] else None,
                "history_url": f"{page_url(page[0])}?action=history" if page else None,
                "last_page_editor": page[5] if page else None,
                "file_source": page_url(file_page[0]) if file_page else image.get("source"),
                "caption_candidates": [candidate[2] for candidate in candidates],
                "original_wikitext": [candidate[1] for candidate in candidates],
                "freshness": "Unverified against the game version",
            }
            totals.update(["references", match, quality])
            if match in ("Exact Match", "Strong Match"):
                totals["identified_in_dump"] += 1
            if any(candidate[1] for candidate in gallery):
                totals["gallery_caption_present"] += 1
            if any(candidate[1] for candidate in embedded):
                totals["inline_caption_present"] += 1
            if approved and has_curated_text:
                totals["approved_description"] += 1
            if protected:
                totals["protected"] += 1
            if quality == "specific":
                totals["specific_descriptive" if useful_description else "specific_short"] += 1
            if eligible and useful_description:
                totals["auto_description"] += 1
            elif suggest_title:
                totals["title_only"] += 1
            if manual_gap:
                totals["manual_description_gap"] += 1
            rows.append(row)
        comparable = [row["wiki_order"][0] for row in rows if len(row["wiki_order"]) == 1
                      and row["match"] in ("Exact Match", "Strong Match")]
        inversions = sum(left > right for i, left in enumerate(comparable) for right in comparable[i+1:])
        results[quest_id] = {"name": guide["name"], "page_in_dump": page is not None, "rows": rows,
                             "comparable_order_pairs": len(comparable) * (len(comparable) - 1) // 2,
                             "order_inversions": inversions}
    with dump.open("rb") as stream:
        dump_sha256 = file_digest(stream, "sha256").hexdigest()
    return {
        "schema": 1, "dump": DUMP, "local_review_only": True,
        "dump_sha256": dump_sha256,
        "rights": {"statement": "CC BY-NC-SA 3.0 (Wiki text, subject to exceptions)", "url": RIGHTS,
                   "notice_url": RIGHTS_NOTICE,
                   "attribution": "Escape from Tarkov Wiki contributors", "file_rights": "Unverified"},
        "guide_count": len(results), "totals": dict(totals), "guides": results,
    }


def task_titles(cache):
    titles = {}
    for mode in ("regular", "pve"):
        path = cache / f"tasks_{mode}.json"
        if not path.exists():
            continue
        tasks = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(tasks, dict):
            tasks = tasks.get("data", tasks).get("tasks", [])
        for task in tasks:
            url = task.get("wikiLink") or task.get("wiki_link") or ""
            if url.startswith(WIKI):
                titles.setdefault(task["id"], unquote(url[len(WIKI):].split("#")[0]))
    return titles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output.resolve()
    if not output.is_relative_to(root / "test-output") or output.suffix.lower() != ".json":
        parser.error("Write JSON reports under the ignored test-output directory.")
    result = audit(args.dump, root / "guides", task_titles(root / "cache"), args.pilot)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps({"guides": result["guide_count"], **result["totals"]}, indent=2))


if __name__ == "__main__":
    main()
