
"""Verified opening trader dialogue gates.

These quest IDs are taken from the regular task snapshot.
They require a dialogue with their issuing trader.

The PMC availability engine must still validate trader
access, loyalty, level, faction and other prerequisites.
"""

OPENING_DIALOGUE_QUEST_IDS = frozenset({
    "657315e270bb0b8dba00cc48",  # Burning Rubber
    "657315ddab5a49b71f098853",  # First in Line
    "5ae448f286f77448d73c0131",  # Fuel Crisis
    "5ac23c6186f7741247042bad",  # Gunsmith - MP-133
    "5d2495a886f77425cd51e403",  # Introduction
    "5ae448bf86f7744d733e55ee",  # Make ULTRA Great Again
    "59689fbd86f7740d137ebfc4",  # Operation Aquarius
    "675c1570526ff496850895d9",  # Passion for Ergonomics
    "5ae449c386f7744bde357697",  # Pathfinder
    "657315e4a6af4ab4b50f3459",  # Saving the Mole
    "596b36c586f77450d6045ad2",  # Supplier
    "596a0e1686f7741ddf17dbee",  # Supply Plans
})


def _get_id(value):
    if isinstance(value, dict):
        return value.get("id")
    return value


def is_opening_trader_dialogue(task: dict) -> bool:
    """Recognize a known dialogue with the issuing trader.

    Does not independently authorize the quest to unlock.
    """

    if not isinstance(task, dict):
        return False

    quest_id = _get_id(task.get("id"))

    if quest_id not in OPENING_DIALOGUE_QUEST_IDS:
        return False

    issuer_id = _get_id(task.get("trader"))
    requirements = task.get("otherRequirements")

    if not isinstance(issuer_id, str):
        return False

    if not isinstance(requirements, list) or not requirements:
        return False

    for requirement in requirements:
        if not isinstance(requirement, dict):
            return False

        if requirement.get("type") != "dialogue":
            return False

        traders = requirement.get("traders")

        if not isinstance(traders, list) or len(traders) != 1:
            return False

        if _get_id(traders[0]) != issuer_id:
            return False

    return True
