"""Pure, offline task visibility policy for My PMC.

The model predicts eligible tasks from the evaluated requirements.
Player overrides correct *display only*; they never mutate task progress,
trader loyalty, story state, or the evaluation of dependencies.
"""
from __future__ import annotations

from app.models.quest_status import ACTIVE, COMPLETED, FAILED, STATUS_LABELS

RECORDED_LANES = {status: STATUS_LABELS[status] for status in (ACTIVE, COMPLETED, FAILED)}

TOUR_QUEST_ID = "__my_pmc_tour__"  # legacy identifier; not a side task


def lane_for(entry, forced_available: set[str] | None = None,
             tour_stage: int | None = None,
             forced_unavailable: set[str] | None = None) -> str:
    """Place recorded quests in their status lane and predict the remaining lanes.

    The historical third argument is intentionally ignored.  Tour's steps are
    handled exclusively in Story Quests, never a blanket side-task gate.
    """
    if entry.state in RECORDED_LANES:
        return RECORDED_LANES[entry.state]
    if entry.quest_id in (forced_unavailable or ()):
        return 'Upcoming'
    if entry.quest_id in (forced_available or ()):
        return 'Available'
    return 'Available' if entry.state == 'potentially_available' else 'Upcoming'


def availability_label(entry, forced_available: set[str] | None = None,
                       forced_unavailable: set[str] | None = None) -> str:
    if entry.state in RECORDED_LANES:
        return RECORDED_LANES[entry.state]
    if entry.quest_id in (forced_unavailable or ()):
        return 'Manual: unavailable'
    if entry.quest_id in (forced_available or ()):
        return 'Manual: available'
    if entry.state == 'potentially_available':
        return 'Predicted available'
    if entry.state == 'upcoming':
        return 'Requirements pending'
    if entry.state == 'needs_review':
        return 'Requirements uncertain'
    if entry.state == 'faction_locked':
        return 'Other faction'
    return 'Unknown'


# These Tour milestones are a lightweight manual checklist, not a substitute
# for a complete, patch-verified storyline objective database.
TOUR_STAGES = (
    ('Ground Zero tutorial', 'Complete the introductory raid on Ground Zero.'),
    ('First trader contacts', 'Visit Therapist and Ragman; follow the Tour dialogue in game.'),
    ('Therapist hand-in', 'Talk to Therapist and hand over 250,000 roubles to unlock Streets.'),
    ('Ragman / Interchange', 'Complete the Ragman Interchange Tour step to unlock Skier and Customs.'),
    ('Skier / Customs', 'Complete the Skier Customs Tour step to unlock Mechanic and Factory.'),
    ('Mechanic / Factory', 'Complete the Mechanic Factory Tour step to unlock Prapor and Woods.'),
    ('Skier / Woods', 'Complete the Skier Woods Tour step to unlock Peacekeeper and Shoreline.'),
    ('Later Tour stages', 'Continue the Tour through Shoreline, Reserve, Lighthouse and The Lab.'),
    ('Tour completed', 'The initial Tour storyline has been completed.'),
)

# Chapter names are included for navigation; detailed steps for other chapters
# are deliberately not synthesized from incomplete public task records.
STORY_CHAPTERS = (
    'Tour', 'Falling Skies', 'Batya', 'The Unheard', 'Blue Fire',
    'They Are Already Here', 'Accidental Witness', 'The Labyrinth',
    'The Ticket', 'Boreas',
)
