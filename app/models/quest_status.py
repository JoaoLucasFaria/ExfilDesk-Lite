"""Canonical manually recorded quest states shared by storage and My PMC."""

NOT_STARTED = "not_started"
ACTIVE = "active"
COMPLETED = "completed"
FAILED = "failed"

STATUS_LABELS = {
    NOT_STARTED: "Not Started",
    ACTIVE: "Active",
    COMPLETED: "Completed",
    FAILED: "Failed",
}


COMPLETE = frozenset({"complete", "completed", "success"})
TRACKED_REQUIREMENT_STATUSES = COMPLETE | {ACTIVE, FAILED}


def status_matches(recorded: str, accepted: frozenset[str]) -> bool:
    """Match saved statuses against the catalog's acceptance vocabulary."""
    if recorded == COMPLETED:
        return bool(COMPLETE & accepted)
    return recorded in (ACTIVE, FAILED) and recorded in accepted
