"""Patch-verified story unlocks absent from the tarkov.dev side-quest API.

A *small*, explicit overlay by quest ID. Do not infer that an empty API
``taskRequirements`` array means the game offers the quest immediately.

Sources checked 2026-11-23:
* https://tarkovraiders.com/story?chapter=boreas
* https://tarkovforge.com/story-guide/boreas
* https://tarkov.aquapado.com/guide/en/quest/burning-rubber/

Each rule is ID based so translated quest titles cannot change its identity.
More story milestones should be added only once their effects are validated.
"""
from __future__ import annotations

BOREAS_C1_HANDOFF = 'boreas_c1_handoff'

STORY_FLAG_LABELS = {
    BOREAS_C1_HANDOFF: (
        'Boreas: hand over the three Compartment C-1 hard drives to Mechanic'
    ),
}

# These four side quests are unlocked by the same hand-in in Boreas.
# Public side-quest cache lists empty taskRequirements for all four.
STORY_GATES_BY_QUEST = {
    '69ce1cfb298a6529b30d712b': (BOREAS_C1_HANDOFF,),  # A Wedge Between Us
    '69ce21e990144e437802b1e0': (BOREAS_C1_HANDOFF,),  # Fresh Stock
    '69ce1de03e15cd80bd06f6c9': (BOREAS_C1_HANDOFF,),  # Oil Change
    '69ce204c8702b378f9091e4b': (BOREAS_C1_HANDOFF,),  # War Never Changes
}

# The overlay's Talk to <trader> objectives are confirmed once the
# matching section of the existing Tour checklist has been completed.
# Source: TarkovTracker 1.185 tasks-core (both modes) and English strings.
TOUR_GATES_BY_QUEST = {
    # Talk to Therapist (68c81d6e82b7593afaa638e0)
    '657315ddab5a49b71f098853': (2, 'Therapist'),  # First in Line
    '59689fbd86f7740d137ebfc4': (2, 'Therapist'),  # Operation Aquarius
    '596a0e1686f7741ddf17dbee': (2, 'Therapist'),  # Supply Plans
    # Talk to Ragman (68c15e129c0090b717977bd4)
    '5ae448bf86f7744d733e55ee': (2, 'Ragman'),  # Make ULTRA Great Again
    '5ae448f286f77448d73c0131': (2, 'Ragman'),  # Fuel Crisis
    '5ae449c386f7744bde357697': (2, 'Ragman'),  # Pathfinder
    # Talk to Skier (68c2c0907a45d1fc06b150a2)
    '657315e270bb0b8dba00cc48': (5, 'Skier'),  # Burning Rubber
    '596b36c586f77450d6045ad2': (5, 'Skier'),  # Supplier
    # Talk to Mechanic (68c41dde2ddd4581cfc7531c)
    '657315e4a6af4ab4b50f3459': (6, 'Mechanic'),  # Saving the Mole
    '5ac23c6186f7741247042bad': (6, 'Mechanic'),  # Gunsmith - MP-133
    '5d2495a886f77425cd51e403': (6, 'Mechanic'),  # Introduction
    '675c1570526ff496850895d9': (6, 'Mechanic'),  # Passion for Ergonomics
}


def evaluate_tour_gate(
    quest_id: str, tour_stage: int | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    requirement = TOUR_GATES_BY_QUEST.get(quest_id)
    if requirement is None:
        return (), ()
    minimum, trader = requirement
    if type(tour_stage) is not int:
        return (), (f'Verify Tour milestone: talk to {trader}',)
    if tour_stage < minimum:
        return (f'Complete Tour milestone: talk to {trader}',), ()
    return (), ()


# Narrow exceptions: opening dialogue tasks on Ground Zero. The API lists
# these in otherRequirements as dialogue, but they have no prior quest gate.
# Player-configured issuer LL1+ is enough to consider the conversation
# available for *prediction*. Later dialogue batches remain unverified.
BURNING_RUBBER_ID = '657315e270bb0b8dba00cc48'
BURNING_RUBBER_SKIER = '58330581ace78e27b8b10cee'
FIRST_IN_LINE_ID = '657315ddab5a49b71f098853'
SAVING_THE_MOLE_ID = '657315e4a6af4ab4b50f3459'

# The three opening trader dialogue tasks for Ground Zero. Verified as
# LL1 initial quests with no previously completed side quest prerequisite.
# https://tarkov.aquapado.com/guide/en/quest/first-in-line/
# https://tarkov.aquapado.com/guide/en/quest/saving-the-mole/
INITIAL_DIALOGUE_GATES = {
    BURNING_RUBBER_ID: ('Skier', BURNING_RUBBER_SKIER),
    FIRST_IN_LINE_ID: ('Therapist', '54cb57776803fa99248b456e'),
    SAVING_THE_MOLE_ID: ('Mechanic', '5a7c2eca46aef81a7ca2145d'),
}


def story_blockers(quest_id: str, story_flags: set[str] | None = None) -> tuple[str, ...]:
    flags = story_flags if isinstance(story_flags, (set, frozenset)) else set()
    return tuple(
        'Complete story milestone — ' + STORY_FLAG_LABELS[required]
        for required in STORY_GATES_BY_QUEST.get(quest_id, ())
        if required not in flags
    )


def resolved_initial_dialogue(task: dict, trader_levels: dict | None) -> bool:
    """Recognize only verified first-batch dialogue gates for Ground Zero."""
    spec = INITIAL_DIALOGUE_GATES.get(task.get('id'))
    if spec is None:
        return False
    trader_name, trader_id = spec
    if (not isinstance(trader_levels, dict)
            or type(trader_levels.get(trader_name)) is not int
            or trader_levels[trader_name] < 1):
        return False
    if task.get('trader') != trader_id:
        return False
    requirements = task.get('otherRequirements')
    if not isinstance(requirements, list) or len(requirements) != 1:
        return False
    requirement = requirements[0]
    return (
        isinstance(requirement, dict)
        and requirement.get('type') == 'dialogue'
        and requirement.get('traders') == [trader_id]
    )
