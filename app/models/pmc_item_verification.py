"""Shared diagnostic categories for unranked item sources, filters, and audits."""

from app.models.pmc_needed_items import CONSUMABLE_KINDS


# Ordering assigns one cause to a multi-source item. A possible consumable
# takes precedence over its informational references.
VERIFICATION_LABELS = {
    "exclusive": "Exclusive quest path",
    "alternative": "Item choice or optional objective",
    "association": "Item or objective association",
    "api": "Incomplete published data",
    "progress": "Objective progress not confirmed",
    "story": "Story or Tour prerequisite",
    "trader": "Trader access or loyalty level",
    "profile": "PMC profile or skill not recorded",
    "station": "Station level or upgrade missing",
    "known_gate": "Known gate with no verified distance",
    "quest_route": "Unverified quest route",
    "hideout_route": "Unverified Hideout route",
    "reusable": "Reusable equipment",
    "context": "Acquisition, use or quest context",
}
CONTEXT_REASONS = frozenset({"context", "reusable"})
_REUSABLE_KINDS = {"equipment", "key", "possession", "assembly_component", "assembly"}
_ASSOCIATION_CODES = {
    "ambiguous_duplicate_item", "invalid_delivery_progress", "invalid_item_id",
    "missing_objective_id", "objective_id_collision", "duplicate_hideout_material",
}
_API_CODES = {
    "invalid_item_list", "incomplete_item_options", "invalid_item_option",
    "missing_item_options", "unknown_fir", "unknown_material_restriction", "unknown_required_quantity",
}


def primary_reason(codes):
    return next(code for code in VERIFICATION_LABELS if code in codes)


def _gate_reasons(messages, *, blocked=False):
    codes = set()
    for message in messages:
        text = message.casefold()
        if "story milestone" in text or "tour milestone" in text:
            codes.add("story")
        elif "exclusive branch" in text:
            codes.add("exclusive")
        elif ("current level unrecorded" in text or
              ("station" in text and ("unrecorded" in text or "dependency" in text or "missing" in text))):
            codes.add("station")
        elif ("skill level unrecorded" in text or "verify pmc level" in text
              or "quest statuses unavailable" in text):
            codes.add("profile")
        elif (" ll" in text or "loyalty" in text or "trader is locked" in text or "ll not set" in text):
            codes.add("trader")
        elif blocked:
            if not text.startswith(("prerequisite ", "one alternative must be met:")):
                codes.add("known_gate")
        elif text.startswith(("unknown prerequisite", "an alternate prerequisite", "verify prerequisite",
                              "verify alternate prerequisite", "verify quest requirement")):
            codes.add("quest_route")
        else:
            codes.add("api")
    return codes


class VerificationDiagnostics:
    def __init__(self, report, readiness):
        self.report = report
        self.readiness = readiness
        self._quest_cache = {}
        self._upgrade_cache = {}

    def _quest_reasons(self, quest_id):
        if quest_id in self._quest_cache:
            return self._quest_cache[quest_id]
        result, visited, pending = set(), set(), [quest_id]
        while pending:
            key = pending.pop()
            if key in visited:
                continue
            visited.add(key)
            entry = self.report.quest_evaluations.get(key)
            if entry is None or entry.state in {"failed", "faction_locked"}:
                result.add("quest_route")
                continue
            if entry.incompatible or self.report.quest_rivals.get(key):
                result.add("exclusive")
            if entry.state in {"active", "completed", "potentially_available"}:
                continue
            result.update(_gate_reasons(entry.uncertainties))
            result.update(_gate_reasons(entry.non_prerequisite_blockers, blocked=True))
            if entry.pending_pmc_level is not None:
                result.add("known_gate" if self.report.profile.level_recorded else "profile")
            if entry.pending_tour_stage is not None:
                result.add("story")
            pending.extend(entry.missing_quests)
            if not entry.satisfied_alternatives:
                pending.extend(entry.alternative_quests)
        self._quest_cache[quest_id] = result
        return result

    def _upgrade_reasons(self, key):
        if key in self._upgrade_cache:
            return self._upgrade_cache[key]
        result, visited, pending = set(), set(), [key]
        while pending:
            station_id, tier = current_key = pending.pop()
            if current_key in visited:
                continue
            visited.add(current_key)
            entry = self.readiness.get(current_key)
            if entry is None:
                result.add("station")
                continue
            result.update(_gate_reasons(entry.verify))
            result.update(_gate_reasons(entry.other_blockers, blocked=True))
            pending.extend(entry.station_blockers)
            current = self.report.profile.station_levels.get(station_id)
            if current is not None and current < tier - 1:
                pending.append((station_id, tier - 1))
        self._upgrade_cache[key] = result
        return result

    def for_need(self, need):
        if need.kind not in CONSUMABLE_KINDS:
            return ("reusable" if need.kind in _REUSABLE_KINDS else "context",)
        flags = frozenset((*need.conditions, *need.uncertainty))
        source = need.source
        codes = set()
        if "exclusive_quest_path" in flags:
            codes.add("exclusive")
        if flags & {"item_alternative", "optional_objective"}:
            codes.add("alternative")
        if flags & _ASSOCIATION_CODES:
            codes.add("association")
        if flags & _API_CODES:
            codes.add("api")
        if flags & {"unverified_delivery_progress", "unverified_objective_progress"}:
            codes.add("progress")
        if flags & {"station_level_unverified", "intermediate_upgrade_missing"}:
            codes.add("station")
        if source.source_type == "quest":
            codes.update(self._quest_reasons(source.source_id))
            fallback = "quest_route"
        else:
            codes.update(_gate_reasons(source.verify))
            codes.update(self._upgrade_reasons((source.source_id, source.upgrade_level)))
            fallback = "hideout_route"
        return tuple(code for code in VERIFICATION_LABELS if code in codes) or (fallback,)
