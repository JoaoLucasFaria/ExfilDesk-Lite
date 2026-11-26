"""Build a local Wiki Baseline from the offline audit and authorized parse snapshots."""

import argparse
from collections import Counter, defaultdict
from html.parser import HTMLParser
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from app.models.guide_catalog import GuideCatalog, _catalog_bytes, image_order, is_generic_image_description
from app.models.wiki_baseline import atomic_json
from tools.wiki_caption_audit import FILE, GENERIC, WIKI, filename, identity, page_url, title_key

ROOT = Path(__file__).resolve().parents[1]


class RenderedGallery(HTMLParser):
    """Read visible MediaWiki gallerytext and figcaption tied to a file."""

    def __init__(self, html):
        super().__init__()
        self.rows = []
        self.stack = []
        self.entry = None
        self.caption_depth = None
        self.feed(html)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        classes = set(attrs.get("class", "").split())
        if tag not in {"img", "br", "hr", "meta", "input", "link", "wbr", "source", "area", "embed", "param"}:
            self.stack.append(tag)
        if self.entry is None and (classes & {"gallerybox", "thumbinner"} or tag == "figure"):
            self.entry = (len(self.stack), set(), [], "gallerybox" in classes)
        if self.entry is None:
            return
        if tag == "figcaption" or classes & {"gallerytext", "thumbcaption"}:
            self.caption_depth = len(self.stack)
            return
        if self.caption_depth is None and tag == "a":
            url = urlsplit(attrs.get("href", ""))
            if url.hostname in (None, "escapefromtarkov.fandom.com"):
                target = unquote(url.path.removeprefix("/wiki/").removeprefix("./"))
                match = FILE.fullmatch(target)
                if match:
                    self.entry[1].add(filename(match[1]))
        if self.caption_depth is not None and tag == "br":
            self.entry[2].append(" ")

    def handle_endtag(self, tag):
        if tag not in self.stack:
            return
        index = len(self.stack) - 1 - self.stack[::-1].index(tag)
        del self.stack[index:]
        if self.caption_depth is not None and len(self.stack) < self.caption_depth:
            self.caption_depth = None
        if self.entry is not None and len(self.stack) < self.entry[0]:
            _, names, parts, gallery = self.entry
            if len(names) == 1:
                self.rows.append((next(iter(names)), " ".join("".join(parts).split()), gallery))
            self.entry = None

    def handle_data(self, text):
        if self.caption_depth is not None:
            self.entry[2].append(text)


def rendered_pages(directory):
    pages = {}
    if directory is None:
        return pages
    for path in sorted(directory.glob("*.json")):
        parse = json.loads(path.read_bytes())["parse"]
        revision = int(parse["revid"])
        if revision <= 0:
            raise ValueError("Rendered snapshots require a source revision.")
        html = parse["text"]
        key = title_key(parse["title"])
        if key in pages:
            raise ValueError("Choose one rendered revision per page.")
        pages[key] = (revision, RenderedGallery(html["*"] if isinstance(html, dict) else html).rows)
    return pages


def build(guides_dir, audit, rendered=None):
    totals = Counter()
    guides = {}
    for quest, audited in audit["guides"].items():
        guide = json.loads((guides_dir / f"{quest}.json").read_bytes())
        images = guide["images"]
        positions = [image_order(image) for image in images]
        if None not in positions and len(set(positions)) == len(positions):
            images = sorted(images, key=image_order)
        rows = defaultdict(list)
        for row in audited["rows"]:
            rows[row["url"]].append(row)
        source = next((row["source"] for row in audited["rows"] if row.get("source")), None)
        rendered_page = (rendered or {}).get(title_key(unquote(source[len(WIKI):]))) if source else None
        rendered_by_file = defaultdict(list)
        if rendered_page:
            for number, (name, caption, gallery) in enumerate(rendered_page[1], 1):
                rendered_by_file[name].append((number, caption, gallery))
        output = []
        hashes = Counter(image["url"] for image in images)
        for index, image in enumerate(images):
            candidates = rows[image["url"]]
            row = candidates[0] if len(candidates) == 1 else {}
            names = {name for name in identity(image) if name}
            confident = names == {row.get("file")} and row.get("match") in ("Exact Match", "Strong Match")
            conflict = hashes[image["url"]] > 1 or len(candidates) != 1 or row.get("match") == "Ambiguous Match"
            order = row.get("wiki_order", [])
            caption = row.get("caption") if row.get("quality") == "specific" else None
            revision = row.get("revision")
            timestamp = row.get("timestamp")
            revision_url = row.get("revision_url")
            if rendered_page:
                occurrences = rendered_by_file[row.get("file")]
                confident = confident or bool(occurrences and names == {row.get("file")})
                preferred = [item for item in occurrences if item[2]] or occurrences
                order = [item[0] for item in preferred]
                caption = preferred[0][1] if len(preferred) == 1 and preferred[0][1] else None
                if caption and (GENERIC.fullmatch(caption.strip(" .!?")) or is_generic_image_description(caption)):
                    caption = None
                revision = str(rendered_page[0])
                revision_url = page_url(f"Special:PermanentLink/{revision}")
                timestamp = timestamp if revision == row.get("revision") else None
            conflict = conflict or len(order) > 1
            rank = order[0] if confident and not conflict and len(order) == 1 else None
            direct = caption if confident and not conflict else None
            existing = image.get("description", "")
            fallback = bool(existing and not is_generic_image_description(existing)
                            and image.get("visual_review") == "verified" and confident and row.get("file_source"))
            issues = []
            if not direct:
                issues.append("Wiki caption unavailable")
            if conflict or not confident:
                issues.append("Source Conflict")
            if not order and not conflict:
                issues.append("Additional")
            history = bool(direct and re.search(r"\b(formerly|previously|old (?:version|location)|outdated)\b", direct, re.I))
            meta = {"file": row.get("file"), "url": image["url"], "caption": direct, "wiki_order": rank,
                    "page": row.get("source"), "revision": revision, "timestamp": timestamp,
                    "revision_url": revision_url, "match": row.get("match", "No Match"), "issues": issues,
                    "possible_historical_text": history}
            output.append((rank is None, rank or index, dict(image, description=direct or (existing if fallback else ""),
                                                           wiki_baseline=meta)))
            totals["images"] += 1
            for key, value in (("direct_captions", direct), ("confirmed_order", rank), ("missing", not direct),
                               ("additional", "Additional" in issues), ("ambiguous", conflict),
                               ("unmatched_identity", not confident and not conflict),
                               ("historical_wording", history), ("original_caption_fallback", not direct and fallback)):
                totals[key] += bool(value)
        ordered = [entry[2] for entry in sorted(output, key=lambda entry: entry[:2])]
        for index, image in enumerate(ordered, 1):
            image["order"] = index * 10
        totals["ready_guides"] += bool(ordered) and all(not image["wiki_baseline"]["issues"] for image in ordered)
        guides[quest] = {**guide, "images": ordered}
    payload = {"format": 1, "version": "wiki-baseline-1", "origin": "Escape from Tarkov Wiki",
               "distribution": "local_review_only", "rights": audit["rights"],
               "dump_sha256": audit["dump_sha256"], "guides": guides}
    GuideCatalog._validate(payload, sha256(_catalog_bytes(payload)).hexdigest())
    return payload, dict(totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=ROOT / "test-output/wiki-captions/all.json")
    parser.add_argument("--rendered", type=Path, help="Authorized MediaWiki action=parse JSON snapshots.")
    args = parser.parse_args()
    payload, totals = build(ROOT / "guides", json.loads(args.audit.read_bytes()), rendered_pages(args.rendered))
    folder = ROOT / "test-output/wiki-baseline"
    path = folder / (sha256(_catalog_bytes(payload)).hexdigest() + ".json")
    atomic_json(path, payload)
    atomic_json(folder / "report.json", {"edition": path.name, "guides": len(payload["guides"]), **totals})
    print(json.dumps({"edition": str(path), "guides": len(payload["guides"]), **totals}, indent=2))


if __name__ == "__main__":
    main()
