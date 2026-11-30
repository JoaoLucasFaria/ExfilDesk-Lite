"""Combine trader gates from cached Tarkov quest sources conservatively.

Do not assume that a missing ``traderRequirements`` field means LL1:
``loyalty`` is a separate field in the supplemental dataset. Sources can
also disagree; keep both gates rather than silently dropping a stricter one.

Curated gates are keyed by immutable quest IDs and have review URLs below.
They should be revalidated after meaningful game patches.
"""
from __future__ import annotations

from app.models.pmc_trader_levels import trader_name

# As of 2026-11-23 these two gates are present on the wiki-derived quest
# guides, but omitted from both tarkov.dev and the August supplemental file.
CURATED_TRADER_GATES = {
    '5d25e2e286f77444001e2e48': (
        ('Jaeger', 2),  # The Huntsman Path - Sellout
    ),
    '60c0c018f7afb4354815096a': (
        ('Jaeger', 2),  # The Huntsman Path - Factory Chief
    ),
}
CURATED_GATE_SOURCES = {
    '5d25e2e286f77444001e2e48':
        'https://tarkov.aquapado.com/guide/en/quest/the-huntsman-path-sellout/',
    '60c0c018f7afb4354815096a':
        'https://tarkov.aquapado.com/guide/en/quest/the-huntsman-path-factory-chief/',
}


# Public sources disagree on the starting level and Mechanic loyalty for
# A Helping Hand. Keep it in Verify until the current in-game gate is known.
UNRESOLVED_START_REQUIREMENTS = {
    '6752f6d83038f7df520c83e8': 'Verify starting requirements: sources disagree on PMC level and Mechanic loyalty',
}
UNRESOLVED_START_SOURCES = {
    '6752f6d83038f7df520c83e8': (
        'https://escapefromtarkov.fandom.com/wiki/A_Helping_Hand',
        'https://tarkov.aquapado.com/guide/en/quest/a-helping-hand/',
    ),
}


def collect_trader_requirements(task: dict, enriched: dict, *, include_curated=True) -> tuple[list[dict], tuple[str, ...]]:
    """Return all known trader gates, plus schema warnings.

    Current snapshot has three shapes:
      * task.traderRequirements (base API, trader ID, requirementType='level')
      * enriched.traderRequirements (trader name, kind='loyalty')
      * enriched.loyalty (trader name, level) -- previously ignored!

    Repeated requirements are safe; their conjunction keeps the stricter
    minimum instead of allowing a weaker source to override another source.
    """
    warnings = []
    result = []
    for label, raw in (
        ('Base trader requirements', task.get('traderRequirements')),
        ('Supplemental trader requirements', enriched.get('traderRequirements')),
    ):
        if raw is None:
            continue
        if not isinstance(raw, list):
            warnings.append(f'{label}: unrecognized format')
            continue
        for item in raw:
            if not isinstance(item, dict):
                warnings.append(f'{label}: unrecognized entry')
            else:
                result.append(item)

    loyalty = enriched.get('loyalty')
    if loyalty is not None:
        if not isinstance(loyalty, list):
            warnings.append('Supplemental loyalty: unrecognized format')
        else:
            for item in loyalty:
                if not isinstance(item, dict):
                    warnings.append('Supplemental loyalty: unrecognized entry')
                    continue
                trader = trader_name(item.get('trader'))
                level = item.get('level')
                if not trader or type(level) is not int or not 1 <= level <= 4:
                    warnings.append('Supplemental loyalty: unknown trader or level')
                    continue
                result.append({
                    'trader': trader,
                    'kind': 'loyalty',
                    'compareMethod': '>=',
                    'value': level,
                })

    qid = task.get('id')
    for trader, level in (CURATED_TRADER_GATES.get(qid, ()) if include_curated else ()):
        result.append({
            'trader': trader, 'kind': 'loyalty',
            'compareMethod': '>=', 'value': level,
        })

    # Deduplicate identical gates, preserving independent reputation or
    # exact-LL constraints for evaluate_trader_gates to assess separately.
    seen = set()
    unique = []
    for row in result:
        key = (
            str(row.get('trader')), str(row.get('kind', row.get('requirementType'))),
            str(row.get('compareMethod')), str(row.get('value')),
        )
        if key not in seen:
            seen.add(key)
            unique.append(row)
    return unique, tuple(dict.fromkeys(warnings))
