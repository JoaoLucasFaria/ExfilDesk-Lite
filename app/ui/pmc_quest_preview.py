"""Format published quest content for the read-only My PMC preview."""

from html import escape

from app.models.pmc_map_progress import MAPS
from app.models.quest_dependencies import get_quest_id


def _text(value):
    if isinstance(value, dict):
        value = value.get("text") or value.get("description")
    return value.strip() if isinstance(value, str) else ""


def _map_name(value):
    if isinstance(value, dict) and value.get("name"):
        return str(value["name"])
    map_id = get_quest_id(value)
    return MAPS.get(map_id, ("Unknown map",))[0] if map_id else ""


def _objective_items(objective):
    for field in ("items", "item", "questItem", "markerItem", "useAny", "containsAll",
                  "usingWeapon", "usingWeaponMods", "wearing", "requiredKeys"):
        raw = objective.get(field)
        options = raw if isinstance(raw, list) else (raw,)
        for option in options:
            group = option if isinstance(option, list) else (option,)
            for value in group:
                item_id = get_quest_id(value)
                if item_id:
                    embedded = value.get("name") if isinstance(value, dict) else None
                    yield item_id, embedded


def quest_preview_html(task, item_names, objective_progress=None):
    """Use cached text and named constraints. The markup carries no actions."""
    description = next((text for field in ("description", "taskDescription", "shortDescription", "text")
                        if (text := _text(task.get(field)))), "")
    lines = ["<h3>Description</h3>"]
    if description:
        lines.append("<p>" + escape(description).replace("\n", "<br>") + "</p>")
    else:
        lines.append("<p>Description unavailable in the local catalog.</p>")

    destination = _map_name(task.get("map"))
    if destination:
        lines.append(f"<p><b>Quest map</b> · {escape(destination)}</p>")
    raw = task.get("objectives")
    if isinstance(raw, dict):
        raw = list(raw.values())
    objectives = [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []
    lines.append("<h3>Objectives</h3>")
    if not objectives:
        return "".join((*lines, "<p>Objectives unavailable in the local catalog.</p>"))

    related = [tuple(dict(_objective_items(row)).items()) for row in objectives]
    names = item_names({item_id for items in related for item_id, _ in items})
    for index, (objective, items) in enumerate(zip(objectives, related), 1):
        caption = _text(objective.get("description")) or "Objective description unavailable."
        if objective.get("optional") is True:
            caption += " (Optional)"
        details = []
        objective_id = get_quest_id(objective.get("id"))
        saved = (objective_progress or {}).get(objective_id)
        if saved is not None:
            details.append(f"Recorded progress: {saved:,}")
        count = objective.get("count")
        if type(count) is int and count > 0:
            details.append(f"Required count · {count:,}")
        fir = objective.get("foundInRaid")
        if type(fir) is bool:
            details.append("Found in Raid required" if fir else "Found in Raid not required")
        if items:
            details.append("Related items · " + ", ".join(
                str(names.get(item_id) or name or f"Item {item_id}") for item_id, name in items
            ))
        raw_maps = objective.get("maps")
        maps = list(raw_maps) if isinstance(raw_maps, list) else []
        locations = objective.get("possibleLocations")
        if isinstance(locations, list):
            maps.extend(location.get("map") for location in locations if isinstance(location, dict))
        maps.append(objective.get("map"))
        map_names = tuple(dict.fromkeys(name for value in maps if (name := _map_name(value))))
        if map_names:
            details.append("Maps · " + ", ".join(map_names))
        lines.append(f"<p><b>{index}. {escape(caption)}</b>")
        lines.extend(f"<br>{escape(detail)}" for detail in details)
        lines.append("</p>")
    return "".join(lines)
