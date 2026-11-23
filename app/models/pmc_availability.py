
"""Conservative quest availability evaluation for My PMC."""

from dataclasses import dataclass

from app.models.quest import name_of
from app.models.quest_dependencies import (
    get_quest_id,
    get_task_requirements,
)


COMPLETE_STATES = {"complete", "completed", "success"}


@dataclass(frozen=True)
class QuestEvaluation:
    quest_id: str
    name: str
    state: str
    reasons: tuple[str, ...] = ()
    missing_quests: tuple[str, ...] = ()


def evaluate_quests(
    tasks: list[dict],
    completed_ids: set[str],
    level: int,
    faction: str,
    enriched_by_id: dict[str, dict] | None = None,
) -> dict[str, QuestEvaluation]:
    
    """Evaluate quests using known requirements and saved progress."""

    if type(level) is not int or level < 1:
        raise ValueError("PMC level must be a positive integer.")

    faction = faction.upper().strip()

    if faction not in {"USEC", "BEAR"}:
        raise ValueError("Faction must be USEC or BEAR.")

    known_ids = {
        get_quest_id(task.get("id"))
        for task in tasks
        if isinstance(task, dict)
    }
    known_ids.discard("")

    completed_ids = set(completed_ids)
    result = {}

    for task in tasks:
        if not isinstance(task, dict):
            continue

        quest_id = get_quest_id(task.get("id"))

        if not quest_id:
            continue

        quest_name = name_of(task.get("name"))
        reasons = []
        missing_quests = []
        needs_review = []


        enriched = (
            enriched_by_id.get(quest_id)
            if enriched_by_id is not None
            else None
        )

        if enriched_by_id is not None and enriched is None:
            needs_review.append(
                "Quest not found in supplemental source"
            )

        if not isinstance(enriched, dict):
            enriched = {}


        if quest_id in completed_ids:
            result[quest_id] = QuestEvaluation(
                quest_id, quest_name, "completed"
            )
            continue

        # Faction requirement
        required_faction = task.get("factionName")

        if isinstance(required_faction, dict):
            required_faction = required_faction.get("name")

        if required_faction is None:
            required_faction = "Any"

        if not isinstance(required_faction, str):
            needs_review.append("Unknown faction requirement")

        else:
            required_faction = required_faction.strip().upper()

            if required_faction in {"USEC", "BEAR"}:
                if required_faction != faction:
                    result[quest_id] = QuestEvaluation(
                        quest_id,
                        quest_name,
                        "faction_locked",
                        (f"Requires {required_faction}",),
                    )
                    continue

            elif required_faction not in {"ANY", "ALL", "ANY LOCATION", ""}:
                needs_review.append(
                    f"Unrecognized faction: {required_faction}"
                )

        # PMC level
        minimum = task.get("minPlayerLevel")

        extra_level = enriched.get("minPlayerLevel")

        if (
            type(extra_level) in (int, float)
            and extra_level > 0
        ):
            if type(minimum) in (int, float):
                minimum = max(minimum, extra_level)
            else:
                minimum = extra_level

        if minimum is None:
            minimum = 1

        if type(minimum) not in (int, float):
            needs_review.append("Unknown PMC level requirement")

        elif minimum > level:
            reasons.append(
                f"Requires level {int(minimum)}; current level {level}"
            )

        # Quest dependencies
        raw_requirements = task.get("taskRequirements") or []

        if not isinstance(raw_requirements, list):
            needs_review.append("Invalid quest dependency data")

        else:
            requirements = get_task_requirements(task)

            if len(requirements) != len(raw_requirements):
                needs_review.append(
                    "Some quest dependencies could not be read"
                )

            for required_id, statuses in requirements:
                accepted = {
                    status.strip().lower()
                    for status in statuses
                }

                if required_id not in known_ids:
                    needs_review.append(
                        f"Unknown prerequisite quest: {required_id}"
                    )
                    continue

                if not accepted:
                    needs_review.append(
                        f"Unspecified status for {required_id}"
                    )
                    continue

                if required_id in completed_ids:
                    if not accepted.isdisjoint(COMPLETE_STATES):
                        continue

                    needs_review.append(
                        f"Prerequisite {required_id} requires "
                        "a status other than completed"
                    )

                elif accepted.issubset(COMPLETE_STATES):
                    missing_quests.append(required_id)

                else:
                    needs_review.append(
                        f"Prerequisite {required_id} may require "
                        "an untracked quest status"
                    )

        # Requirements not yet supported by our progress model

        # Prefer supplemental trader requirements when supplied.
        trader_requirements = enriched.get(
            "traderRequirements",
            task.get("traderRequirements") or [],
        )

        if not isinstance(trader_requirements, list):
            needs_review.append(
                "Unrecognized trader requirements"
            )

        else:
            for requirement in trader_requirements:
                if not isinstance(requirement, dict):
                    needs_review.append(
                        "Unrecognized trader requirement"
                    )
                    continue

                trader = requirement.get("trader", "Unknown")
                kind = requirement.get("kind")
                operator = requirement.get("compareMethod")
                value = requirement.get("value")

                if (
                    kind == "loyalty"
                    and operator in (">=", "==")
                    and type(value) is int
                    and 1 <= value <= 4
                ):
                    needs_review.append(
                        f"Requires {trader} LL{value} "
                        "(verify in game)"
                    )
                else:
                    needs_review.append(
                        f"Unverified requirement for {trader}: "
                        f"{kind} {operator} {value}"
                    )

        # Do not silently ignore supplemental quest gates.
        if (
            enriched.get("requires")
            and not task.get("taskRequirements")
        ):
            needs_review.append(
                "Supplemental quest prerequisites need review"
            )

        if enriched.get("requiresAnyOf"):
            needs_review.append(
                "Alternative quest prerequisites need review"
            )

        if enriched.get("onlyAfterFailure"):
            needs_review.append(
                "Requires a failed prerequisite"
            )

        for field, description in (
            ("otherRequirements", "Additional requirements"),
            ("failConditions", "Quest failure conditions"),
        ):
            if task.get(field):
                needs_review.append(description)


        for field, description in (
            ("availableDelaySecondsMin", "Unlock delay"),
            ("availableDelaySecondsMax", "Unlock delay"),
            ("requiredPrestige", "Prestige requirement"),
        ):
            value = task.get(field)

            if value not in (None, 0, False, "0"):
                if description not in needs_review:
                    needs_review.append(description)

        if task.get("lightkeeperRequired"):
            needs_review.append("Lightkeeper requirement")

        # A known blocker takes precedence over uncertain gates.
        if reasons or missing_quests:
            state = "upcoming"

        elif needs_review:
            state = "needs_review"

        else:
            state = "potentially_available"

        result[quest_id] = QuestEvaluation(
            quest_id=quest_id,
            name=quest_name,
            state=state,
            reasons=tuple(reasons + needs_review),
            missing_quests=tuple(missing_quests),
        )

    return result
