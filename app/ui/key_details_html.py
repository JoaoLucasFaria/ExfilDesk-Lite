"""Pure HTML formatter for Key Details, with explicit draft labels and escaping."""
from __future__ import annotations

from html import escape
from urllib.parse import urlparse

from app.services.item_key_guides import (
    get_key_guide, is_key_item, is_provisional_key_guide, is_visual_reference_url,
)


def key_details_html(item: dict) -> list[str]:
    if not is_key_item(item):
        return []

    parts = ["<hr><h3>Key Details</h3>"]
    guide = get_key_guide(item)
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

    parts.append("<h4>Overview</h4>")
    parts.append(f"<p><b>Map:</b> {e(guide.get('map') or 'Not documented')}</p>")
    if guide.get("relevance"):
        parts.append(f"<p><b>Relevance:</b> {e(', '.join(guide['relevance']))}</p>")

    where = guide.get("where_to_use")
    location = guide.get("lock_location")
    parts.append("<h4>Where to use</h4>")
    parts.append(f"<p>{e(where or location or 'Not documented.')}</p>")
    if where and location:
        parts.append(f"<p><b>How to locate it:</b> {e(location)}</p>")
    parts.append(f"<h4>What it unlocks</h4><p>{e(guide.get('unlocks') or 'Not documented.')}</p>")

    for heading, entries in (
        ("What is behind it", guide.get("behind_lock")),
        ("Related quests", guide.get("related_quests")),
        ("Where to find &mdash; loot sources", guide.get("loot_sources")),
        ("Where to find &mdash; documented fixed spawns", guide.get("fixed_spawns")),
        ("Notes", [*guide.get("notes", []), *guide.get("editorial_notes", [])]),
    ):
        if entries:
            parts.append(f"<h4>{heading}</h4><ul>")
            parts.extend(f"<li>{e(entry)}</li>" for entry in entries)
            parts.append("</ul>")
        elif heading in ("What is behind it", "Related quests"):
            parts.append(f"<h4>{heading}</h4><p><small>Not documented.</small></p>")

    references = guide.get("visual_references", [])
    links = [
        f'<li><a href="{e(ref["url"])}">{e(ref["title"])}</a></li>'
        for ref in references if is_visual_reference_url(ref["url"])
    ]
    if links:
        parts.extend(("<h4>Reference images</h4><ul>", *links, "</ul>"))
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
    return parts
