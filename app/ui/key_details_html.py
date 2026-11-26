"""Pure HTML formatter for Key Details, with explicit draft labels and escaping."""
from __future__ import annotations

from html import escape
from urllib.parse import urlparse

from app.services.item_key_guides import (
    get_key_guide, is_key_item, is_provisional_key_guide, is_visual_reference_url,
)


def key_details_html(item: dict, catalog=None, gallery=False) -> list[str]:
    if not is_key_item(item):
        return []

    parts = ["<hr><h3>Key Details</h3>"]
    guide = catalog.lookup(item) if catalog is not None else get_key_guide(item)
    if not guide:
        parts.append(
            "<p>No reviewed key guide available for this item yet. "
            "The specific lock, loot and spawn locations need verification.</p>"
            "<p><small>Use the original wiki link above for current details.</small></p>"
        )
        return parts

    def e(value: object) -> str:
        return escape(str(value), quote=True)

    draft = is_provisional_key_guide(guide)
    if draft:
        parts.append(
            "<p><b>Provisional key guide &mdash; not yet reviewed.</b> "
            "Verify access, contents and location in-game.</p>"
        )

    if guide.get("map") or guide.get("relevance"):
        parts.append("<h4>Overview</h4>")
    if guide.get("map"):
        parts.append(f"<p><b>Map:</b> {e(guide['map'])}</p>")
    if guide.get("relevance"):
        parts.append(f"<p><b>Relevance:</b> {e(', '.join(guide['relevance']))}</p>")

    where = guide.get("where_to_use")
    location = guide.get("lock_location")
    for heading, entries in (
        ("Where to Find" if catalog is not None else "Where to find", guide.get("loot_sources")),
        ("Fixed Spawns", guide.get("fixed_spawns")),
        ("Lock Location" if catalog is not None else "Where to use",
         guide.get("wiki_lock_location", list(dict.fromkeys(filter(None, (where, location, guide.get("unlocks"))))))),
        ("Behind the Lock", guide.get("behind_lock")),
        ("Related Quests", guide.get("related_quests")),
        ("Notes", [*guide.get("notes", []), *guide.get("editorial_notes", [])]),
    ):
        if entries:
            parts.append(f"<h4>{heading}</h4><ul>")
            parts.extend(f"<li>{e(entry)}</li>" for entry in entries)
            parts.append("</ul>")
        elif heading in ("Where to Find", "Where to find", "Lock Location", "Behind the Lock", "Related Quests"):
            parts.append(f"<h4>{heading}</h4><p><small>Not documented.</small></p>")

    references = guide.get("visual_references", [])
    links = [
        f'<li><a href="{e(ref["url"])}">{e(ref["title"])}</a></li>'
        for ref in references if is_visual_reference_url(ref["url"])
    ]
    if links:
        parts.extend(("<h4>Reference images</h4><ul>", *links, "</ul>"))
    if gallery and guide.get("images"):
        parts.append(f'<p><a href="key-details://gallery">Reference Images ({len(guide["images"])})</a></p>')
    if not draft:
        parts.append(
            "<p><small>Community-documented information; loot is potential, "
            "not guaranteed. Game updates may change spawns and access.</small></p>"
        )
    source = str(guide.get("source") or "")
    p = urlparse(source)
    if p.scheme == "https" and p.hostname == "escapefromtarkov.fandom.com":
        label = "Item wiki reference (EFT Wiki)" if draft else "Key guide source (EFT Wiki)"
        parts.append(f'<p><a href="{e(source)}">{label}</a></p>')
    revision = str(guide.get("wiki_revision", ""))
    if revision.isascii() and revision.isdigit():
        parts.append(
            '<p><small>Wiki baseline text: Escape from Tarkov Wiki contributors · '
            f'<a href="https://escapefromtarkov.fandom.com/wiki/Special:PermanentLink/{revision}">Revision {revision}</a> · '
            '<a href="https://creativecommons.org/licenses/by-nc-sa/3.0/">CC BY-NC-SA 3.0</a>'
            '</small></p>'
        )
    return parts
