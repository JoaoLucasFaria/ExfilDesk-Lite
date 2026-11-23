"""Conservative evaluation of configured trader loyalty levels.

The base Tarkov API and the supplemental requirements dataset use different
field names and trader IDs. Keep parsing independent of Qt and storage.
"""
from __future__ import annotations

from app.services.traders import TRADER_NAMES

# Standard loyalty-based traders exposed in My PMC.  Some other NPCs have no
# normal LL progression, so they must not be treated as LL1-LL4 traders.
LOYALTY_TRADERS = (
    "Prapor", "Therapist", "Fence", "Skier", "Peacekeeper",
    "Mechanic", "Ragman", "Jaeger", "Ref",
)

_ALIASES = {name.casefold(): name for name in LOYALTY_TRADERS}
_ALIASES.update({trader_id.casefold(): name for trader_id, name in TRADER_NAMES.items()
                 if name in LOYALTY_TRADERS})


def trader_name(value: object) -> str | None:
    """Return canonical trader name from an ID, name or embedded object."""
    if isinstance(value, dict):
        value = value.get("id") or value.get("name")
    if not isinstance(value, str):
        return None
    return _ALIASES.get(value.strip().casefold())


def configured_levels(value: dict | None) -> dict[str, int]:
    """Only values in LL1..LL4 count as confirmed by the user."""
    result = {}
    if not isinstance(value, dict):
        return result
    for key, level in value.items():
        trader = trader_name(key)
        if trader and type(level) is int and 1 <= level <= 4:
            result[trader] = level
    return result


def evaluate_issuer_access(
    trader: object,
    levels: dict | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return (blocked, unknown) for accessing a quest's issuing trader.

    A quest with no loyalty requirement is still inaccessible if the trader
    has not been unlocked through the Tour or another story path. Unknown and
    LL0 must remain different: unknown is unverified, LL0 is locked.
    """
    if trader is None:
        # Synthetic tests and non-trader quests may legitimately omit issuer.
        return (), ()
    name = trader_name(trader)
    if not name:
        return (), ("Trader access not tracked (special/story trader)",)
    if levels is None:  # old callers without a configured PMC profile
        return (), ()
    current = levels.get(name)
    if current is None:
        return (), (f"Verify whether {name} is unlocked (LL not set)",)
    if type(current) is not int or current not in range(0, 5):
        return (), (f"Invalid/unknown access level for {name}",)
    if current == 0:
        return (f"{name} is locked (LL0); unlock the trader first",), ()
    return (), ()


def evaluate_trader_gates(
    requirements: object,
    levels: dict | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return (known blockers, unknown checks) for trader requirements.

    Only a reported loyalty >= condition is a sufficient basis to mark a
    known lower level as blocked. An unknown player LL remains unverified,
    never treated as LL1. Legacy callers that do not supply a profile at all
    retain the old LL1 baseline convention; an explicit empty profile does not.
    """
    if requirements is None:
        requirements = []
    if not isinstance(requirements, list):
        return (), ("Unrecognized trader requirements",)

    known = configured_levels(levels)
    blockers = []
    unverified = []
    for raw in requirements:
        if not isinstance(raw, dict):
            unverified.append("Unrecognized trader requirement")
            continue
        trader = trader_name(raw.get("trader"))
        kind = raw.get("kind", raw.get("requirementType"))
        operator = raw.get("compareMethod")
        minimum = raw.get("value")
        if not trader or kind not in ("loyalty", "level") or operator not in (">=", "==") \
                or type(minimum) is not int or not 1 <= minimum <= 4:
            label = trader or str(raw.get("trader") or "Unknown trader")
            unverified.append(f"Unverified trader requirement: {label} {kind} {operator} {minimum}")
            continue

        current = known.get(trader)
        if current is None:
            if levels is not None and levels.get(trader) == 0:
                blockers.append(f"Requires {trader} LL{minimum}; trader locked (LL0)")
                continue
            if levels is None and operator == ">=" and minimum == 1:
                # Preserve the legacy standalone engine behavior when no
                # manually configured profile is being supplied at all.
                continue
            unverified.append(f"Verify {trader} LL{minimum} (not configured)")
        elif operator == ">=":
            if current < minimum:
                blockers.append(f"Requires {trader} LL{minimum}; configured LL{current}")
        elif operator == "==":
            if current < minimum:
                blockers.append(f"Requires {trader} LL{minimum}; configured LL{current}")
            elif current > minimum:
                unverified.append(f"Check exact {trader} LL{minimum}; configured LL{current}")
    return tuple(dict.fromkeys(blockers)), tuple(dict.fromkeys(unverified))
