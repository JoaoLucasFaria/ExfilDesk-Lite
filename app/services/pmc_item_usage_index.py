"""Share Needed Items reports between My PMC and read-only consumers."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

from app.models.pmc_hideout import HideoutPlanner
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items


@dataclass(frozen=True)
class NeededItemsInputs:
    profile: NeededItemsProfile
    tasks: list
    stations: list
    names: dict
    supplemental: dict
    hideout_source: str | None = None

    def build(self):
        return calculate_needed_items(
            self.profile, self.tasks, hideout=HideoutPlanner(self.stations) if self.stations else None,
            item_names=self.names, enriched_by_id=self.supplemental, hideout_evidence=self.hideout_source,
        )


class PmcItemUsageIndex(QObject):
    """Keep one report per mode for the owning PMC profile.

    Consumers supply snapshots from the same local profile and catalogs. Qt
    consumers receive completion on their own thread, and a superseded task is
    never exposed as the current report.
    """

    ready = Signal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="PMC-item-usage")
        self._entries = {}

    def request(self, inputs):
        mode = inputs.profile.mode
        previous = self._entries.get(mode)
        if previous is not None:
            old_inputs, old_future = previous
            if inputs == old_inputs and not old_future.cancelled() and (
                not old_future.done() or old_future.exception() is None
            ):
                return old_future
            old_future.cancel()
        future = self._pool.submit(inputs.build)
        self._entries[mode] = (inputs, future)
        future.add_done_callback(lambda done: self._notify(mode, done))
        return future

    def is_current(self, mode, future):
        entry = self._entries.get(mode)
        return entry is not None and entry[1] is future

    def _notify(self, mode, future):
        if not future.cancelled():
            try:
                self.ready.emit(mode, future)
            except RuntimeError:
                pass  # The profile window closed while the worker was running.


def usage_horizon(need):
    """Project a report row without calculating eligibility or inventory again."""
    source = need.source
    unknown_material = set(need.uncertainty) - {
        "unknown_required_quantity", "unknown_fir", "unverified_objective_progress",
        "invalid_delivery_progress", "unverified_delivery_progress",
    }
    if need.conditions or unknown_material:
        return "Verify"
    if source.source_type == "quest":
        if source.availability in {"active", "potentially_available"}:
            return "Current"
        if source.availability == "upcoming":
            return "Future"
    elif source.upgrade_steps is not None:
        return "Current" if source.upgrade_steps == 1 else "Future"
    return "Verify"
