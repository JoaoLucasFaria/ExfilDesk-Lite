"""Non-gating map travel hints based on the manual Tour milestone.

A task CAN appear at a trader even when its destination map is inaccessible.
Never use these hints to classify quest availability.
"""
from __future__ import annotations

# Map ids in the tarkov.dev quest cache. Values are (map display name,
# earliest Tour milestone index whose prior milestone unlocks travel).
# None means the map is governed by a different story branch or condition.
MAPS = {
    '653e6760052c01c1c805532f': ('Ground Zero', 0),
    '5714dc692459777137212e12': ('Streets of Tarkov', 3),
    '5714dbc024597771384a510d': ('Interchange', 3),
    '56f40101d2720b2a4d8b45d6': ('Customs', 4),
    '55f2d3fd4bdc2d5f408b4567': ('Factory', 5),
    '59fc81d786f774390775787e': ('Factory (night)', 5),
    '5704e3c2d2720bac5b8b4567': ('Woods', 6),
    '5704e554d2720bac5b8b456e': ('Shoreline', 7),
    '5704e5fad2720bc05b8b4567': ('Reserve', 8),
    '5704e4dad2720bb55b8b4567': ('Lighthouse', 8),
    '5b0fc42d86f7744a585f9105': ('The Lab', 8),
    '6733700029c367a3d40b02af': ('The Labyrinth', None),
    '69af492a4819ea4ba10a69c5': ('Icebreaker', None),
}


def map_travel_hint(task: dict, tour_stage: int) -> str | None:
    """Advisory, not a quest unlock condition."""
    map_id = task.get('map')
    if isinstance(map_id, dict):
        map_id = map_id.get('id')
    if not isinstance(map_id, str):
        return None
    data = MAPS.get(map_id)
    if not data:
        return 'Destination map not identified in this snapshot; travel access is unverified.'
    name, milestone = data
    if milestone is None:
        return f'{name}: travel access is governed by separate progression (not verified here).'
    if tour_stage >= milestone:
        return f'{name}: expected to be accessible from your recorded Tour progress.'
    return (f'{name}: may still be locked for travel at your recorded Tour milestone. '
            'The trader may nevertheless offer this task before the map opens.')
