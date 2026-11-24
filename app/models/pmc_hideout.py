"""Hideout progression queries independent of Qt, cache refresh, and SQLite."""
from dataclasses import dataclass

from app.models.pmc_special_rules import read_prerequisite_groups
from app.models.pmc_trader_levels import evaluate_trader_gates
from app.models.quest_status import NOT_STARTED, TRACKED_REQUIREMENT_STATUSES, status_matches
from app.services.item_recipe_catalog import _first, _valid_id


@dataclass(frozen=True)
class UpgradeReadiness:
    """Readiness covers requirements. Material ownership is evaluated separately."""

    blocked: tuple[str, ...]
    verify: tuple[str, ...]
    station_blockers: tuple[tuple[str, int], ...] = ()
    other_blockers: tuple[str, ...] = ()

    @property
    def status(self) -> str:
        if self.blocked:
            return "blocked"
        return "verify" if self.verify else "met"


@dataclass(frozen=True)
class StationPlan:
    current_level: int | None
    maximum_level: int
    next_upgrade: dict | None
    remaining: tuple[dict, ...] | None
    level_issue: str | None = None


def _ref_id(value):
    if isinstance(value, dict):
        value = value.get("id")
    return value.lower() if _valid_id(value) else None


def _station_condition(raw):
    if not isinstance(raw, dict):
        return None, None
    station_id = _ref_id(_first(raw, "station", "stationId"))
    level = _first(raw, "level", "requiredLevel")
    return station_id, level if type(level) is int and level >= 1 else None


class HideoutPlanner:
    """One catalog for a single mode. Each query receives that mode's profile."""

    def __init__(self, stations):
        self.stations = {row["station_id"]: row for row in stations}

    def station_name(self, station_id):
        return self.stations.get(station_id, {}).get("station_name") or f"Station {station_id}"

    def allowed_levels(self, station_id) -> tuple[int, ...]:
        station = self.stations[station_id]
        levels = tuple(row["level"] for row in station["levels"])
        return levels if station.get("minimum_level", 0) == 1 else (0, *levels)

    def initial_zero_stations(self) -> tuple[str, ...]:
        """Stations eligible for explicit initialization of a blank profile."""
        return tuple(station_id for station_id, station in self.stations.items()
                     if self.allowed_levels(station_id)[0] == 0 and not station.get("review_initial_level"))

    def adjacent_level(self, station_id, current, direction) -> int | None:
        """Return the adjacent published level for a manual card adjustment."""
        choices = self.allowed_levels(station_id)
        if current is None:
            return choices[0] if direction > 0 else None
        if direction > 0:
            return next((level for level in choices if level > current), None)
        return next((level for level in reversed(choices) if level < current), None)

    def plan(self, station_id, station_levels) -> StationPlan:
        station = self.stations[station_id]
        current = station_levels.get(station_id)
        maximum = station["levels"][-1]["level"]
        if current is None:
            return StationPlan(None, maximum, None, None, "Record the current station level to see what remains.")
        if current not in self.allowed_levels(station_id):
            return StationPlan(current, maximum, None, None, "The saved level is outside this snapshot. Verify it.")
        remaining = tuple(row for row in station["levels"] if row["level"] > current)
        next_upgrade = next((row for row in remaining if row["level"] == current + 1), None)
        issue = "The next level is missing from this snapshot." if remaining and not next_upgrade else None
        return StationPlan(current, maximum, next_upgrade, remaining, issue)

    def remaining_upgrades(self, station_levels) -> dict[str, tuple[dict, ...] | None]:
        """Return published upgrades still needed. None means the start level is uncertain."""
        return {key: self.plan(key, station_levels).remaining for key in self.stations}

    def downstream(self, station_id, target_level, station_levels):
        """List unfinished upgrades that depend directly on attaining this level."""
        matches = []
        for key, station in self.stations.items():
            if key == station_id:
                continue
            current = station_levels.get(key)
            recorded = current in self.allowed_levels(key)
            for upgrade in station["levels"]:
                if recorded and upgrade["level"] <= current:
                    continue
                requirements = upgrade.get("other", {}).get("station", [])
                if isinstance(requirements, list) and any(
                    _station_condition(row) == (station_id, target_level) for row in requirements
                ):
                    matches.append((key, upgrade["level"]))
        return tuple(sorted(matches, key=lambda item: (self.station_name(item[0]), item[1])))

    def recorded_level_blockers(self, station_id, level, station_levels, trader_levels, **profile):
        """Check the published tiers that would already be built at a recorded level."""
        blockers = []
        for upgrade in self.stations[station_id]["levels"]:
            tier = upgrade["level"]
            if tier > level:
                break
            # Recording several tiers implies the previous tiers of this same
            # station were already built when each upgrade was completed.
            at_upgrade = {**station_levels, station_id: tier - 1}
            blockers.extend(self.evaluate(upgrade, at_upgrade, trader_levels, **profile).blocked)
        return tuple(dict.fromkeys(blockers))

    def evaluate(self, upgrade, station_levels, trader_levels, *,
                 pmc_level=None, skill_levels=None, quest_statuses=None):
        """Evaluate recorded gates and surface data or profile values still to verify."""
        other = upgrade.get("other", {})
        blocked = []
        station_blockers = []
        verify = list(upgrade.get("verify", ()))
        for material in upgrade["items"]:
            if material.get("found_in_raid") is None or material.get("attributes_to_verify"):
                name = material.get("name") or material["id"]
                verify.append(f"Verify material restrictions for {name}")

        station_requirements = other.get("station", [])
        if not isinstance(station_requirements, list):
            verify.append("Unrecognized station requirements")
            station_requirements = []
        for raw in station_requirements:
            station_id, level = _station_condition(raw)
            station = self.stations.get(station_id)
            if not station or level is None:
                detail = station_id or "unknown station"
                verify.append(f"Verify station dependency ({detail})")
                continue
            name = self.station_name(station_id)
            if level not in self.allowed_levels(station_id):
                verify.append(f"Verify {name} level {level} in this snapshot")
                continue
            current = station_levels.get(station_id)
            if current not in self.allowed_levels(station_id):
                verify.append(f"Verify {name} level {level} (current level unrecorded or invalid)")
            elif current < level:
                blocked.append(f"Requires {name} level {level} (recorded level {current})")
                station_blockers.append((station_id, level))

        station_warning_count = len(blocked)
        trader_requirements = other.get("trader", [])
        if isinstance(trader_requirements, list):
            trader_requirements = [
                {"trader": row["trader"], "kind": "loyalty", "compareMethod": ">=", "value": row["level"]}
                if isinstance(row, dict) and "trader" in row and set(row) <= {"trader", "level", "id"}
                and "level" in row else row
                for row in trader_requirements
            ]
        trader_blocked, trader_verify = evaluate_trader_gates(trader_requirements, trader_levels or {})
        blocked.extend(trader_blocked)
        verify.extend(trader_verify)

        skill_requirements = other.get("skill", [])
        if not isinstance(skill_requirements, list):
            verify.append("Unrecognized skill requirements")
            skill_requirements = []
        for row in skill_requirements:
            name = row.get("skill") if isinstance(row, dict) else None
            minimum = row.get("level") if isinstance(row, dict) else None
            if not isinstance(name, str) or not name or type(minimum) is not int or minimum < 1:
                verify.append("Unrecognized skill requirement")
                continue
            current = (skill_levels or {}).get(name)
            if type(current) is not int or current < 0:
                verify.append(f"Verify {name} skill level {minimum} (skill level unrecorded)")
            elif current < minimum:
                blocked.append(f"Requires {name} skill level {minimum} (recorded level {current})")

        if "pmc_level" in other:
            minimum = other["pmc_level"]
            if type(minimum) is not int or minimum < 1:
                verify.append("Unrecognized PMC level requirement")
            elif type(pmc_level) is not int:
                verify.append(f"Verify PMC level {minimum}")
            elif pmc_level < minimum:
                blocked.append(f"Requires PMC level {minimum} (recorded level {pmc_level})")

        tasks, _, warnings = read_prerequisite_groups({"taskRequirements": other.get("task", [])}, {})
        verify.extend(warnings)
        for edge in tasks:
            if (quest_statuses is None or not edge.statuses
                    or edge.statuses - TRACKED_REQUIREMENT_STATUSES):
                verify.append(f"Verify quest requirement ({edge.quest_id})")
            elif not status_matches(quest_statuses.get(edge.quest_id, NOT_STARTED), edge.statuses):
                blocked.append(f"Quest {edge.quest_id} requires {' or '.join(sorted(edge.statuses))}")

        return UpgradeReadiness(tuple(dict.fromkeys(blocked)), tuple(dict.fromkeys(verify)),
                                tuple(dict.fromkeys(station_blockers)),
                                tuple(dict.fromkeys(blocked[station_warning_count:])))
