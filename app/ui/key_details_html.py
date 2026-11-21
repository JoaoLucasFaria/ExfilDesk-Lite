"""Pure HTML formatter for Key Details, with explicit draft labels and escaping."""
from __future__ import annotations

from html import escape
from urllib.parse import urlparse

from app.services.item_key_guides import get_key_guide, is_key_item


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

    draft = guide.get("review_status") == "draft_auto"
    if draft:
        parts.append(
            "<p><b>Provisional key guide — not yet reviewed.</b> "
            "Based on catalog metadata and, where stated, hints in the item name. "
            "Exact doors, contents and spawn locations are not verified.</p>"
        )

    parts.append(f"<p><b>Map:</b> {e(guide['map'])}</p>")
    parts.append(f"<p><b>Unlocks:</b> {e(guide['unlocks'])}</p>")
    parts.append(f"<p><b>Lock location:</b> {e(guide['lock_location'])}</p>")

    sections = (
        ("Behind the lock (possible loot)", "behind_lock"),
        ("Where to find — loot sources", "loot_sources"),
        ("Where to find — documented fixed spawns", "fixed_spawns"),
        ("Notes", "notes"),
    )
    for heading, key in sections:
        entries = guide.get(key) or []
        if not entries:
            continue
        parts.append(f"<h4>{e(heading)}</h4><ul>")
        for entry in entries:
            parts.append(f"<li>{e(entry)}</li>")
        parts.append("</ul>")

    if draft:
        parts.append(
            "<p><small>Possible loot, containers and fixed spawns have not been "
            "documented for this key yet. Follow the wiki link if available; "
            "do not treat name-based location hints as confirmed.</small></p>"
        )
    else:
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
