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

    personal_fields = guide.get("personal_fields", ())
    if personal_fields:
        parts.append("<p><small>Personal Edit</small></p>")
    where = guide.get("where_to_use")
    location = guide.get("lock_location")
    for field, heading, entries in (
        ("loot_sources", "Where to Find" if catalog is not None else "Where to find", guide.get("loot_sources")),
        ("fixed_spawns", "Fixed Spawns", guide.get("fixed_spawns")),
        ("wiki_lock_location", "Lock Location" if catalog is not None else "Where to use",
         guide.get("wiki_lock_location", list(dict.fromkeys(filter(None, (where, location, guide.get("unlocks"))))))),
        ("behind_lock", "Behind the Lock", guide.get("behind_lock")),
        ("related_quests", "Related Quests", guide.get("related_quests")),
        ("notes", "Notes", guide.get("notes")),
    ):
        if field in personal_fields:
            heading += " <small>(Personal Edit)</small>"
        if entries:
            parts.append(f"<h4>{heading}</h4><ul>")
            parts.extend(f"<li>{e(entry)}</li>" for entry in entries)
            parts.append("</ul>")
        elif field in personal_fields:
            parts.append(f"<h4>{heading}</h4><p><small>No entries.</small></p>")
        elif field in ("loot_sources", "behind_lock", "related_quests") or (
            field == "wiki_lock_location" and catalog is not None
        ):
            parts.append(f"<h4>{heading}</h4><p><small>Not documented.</small></p>")
    if guide.get("editorial_notes"):
        heading = "Editorial Notes" if "notes" in personal_fields else "Notes"
        if not guide.get("notes") or heading == "Editorial Notes":
            parts.append(f"<h4>{heading}</h4>")
        parts.append("<ul>")
        parts.extend(f"<li>{e(entry)}</li>" for entry in guide["editorial_notes"])
        parts.append("</ul>")

    references = guide.get("visual_references", [])
    links = [
        f'<li><a href="{e(ref["url"])}">{e(ref["title"])}</a></li>'
        for ref in references if is_visual_reference_url(ref["url"])
    ]
    if links:
        parts.extend(("<h4>Reference images</h4><ul>", *links, "</ul>"))
    if gallery and guide.get("images"):
        parts.append(f'<p><a href="key-details://gallery">Reference Images ({len(guide["images"])})</a></p>')
    if catalog is not None:
        actions = ['<a href="key-details://edit">Edit Key Details</a>']
        if personal_fields:
            actions.append('<a href="key-details://restore">Restore Wiki Details</a>')
        parts.append("<p>" + " &middot; ".join(actions) + "</p>")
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
