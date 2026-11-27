"""Validated campaign facts and manual checklist evaluation."""

from dataclasses import dataclass
import json
import re

from app.models.story_catalog_data import AQUAPADO, C1_OBJECTIVE, REVISION, ROWS, SECONDARY

STORY_PROGRESS_FIELD = "story/checklist"
_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_KEY = re.compile(r"[a-z0-9-]+/[a-z0-9-]+")


@dataclass(frozen=True)
class Objective:
    key: str
    description: str
    location: str = ""
    items: str = ""
    prerequisite: str = ""
    decision: str = ""
    choice: str = ""
    optional: bool = False


@dataclass(frozen=True)
class Decision:
    key: str
    prompt: str
    options: tuple[tuple[str, str], ...]
    consequence: str


@dataclass(frozen=True)
class Chapter:
    id: str
    title: str
    entry: str
    gaps: str
    objectives: tuple[Objective, ...]
    decisions: tuple[Decision, ...]
    sources: tuple[str, ...]
    revision: str = REVISION

    @property
    def coverage(self):
        return "Partial coverage" if self.objectives else "Objectives not verified"


def _qualified(chapter, value):
    return value if not value or "/" in value else f"{chapter}/{value}"


def load_catalog(rows):
    chapters = {}
    seen_objectives = set()
    decisions_by_key = {}
    for chapter_id, title, entry, gaps, raw, *branches in rows:
        if not _ID.fullmatch(chapter_id) or chapter_id in chapters:
            raise ValueError(f"Invalid or duplicate chapter ID: {chapter_id}")
        if len(branches) > 1 or not all(isinstance(value, str) and value.strip() for value in (title, entry, gaps)):
            raise ValueError(f"Invalid chapter metadata: {chapter_id}")
        chapter_decisions = []
        for key, prompt, options, consequence in branches[0] if branches else ():
            key = _qualified(chapter_id, key)
            if (not _KEY.fullmatch(key) or key in decisions_by_key or len(options) < 2
                    or any(not _ID.fullmatch(option) or not label for option, label in options.items())):
                raise ValueError(f"Invalid decision: {key}")
            decision = Decision(key, prompt, tuple(options.items()), consequence)
            decisions_by_key[key] = decision
            chapter_decisions.append(decision)

        objectives = []
        for objective_id, text, *fields in raw:
            key = f"{chapter_id}/{objective_id}"
            if not _ID.fullmatch(objective_id) or key in seen_objectives or not text or len(fields) > 5:
                raise ValueError(f"Invalid or duplicate objective: {key}")
            location, items, prerequisite, condition, optional = (fields + ["", "", "", "", False])[:5]
            prerequisite = _qualified(chapter_id, prerequisite)
            if prerequisite and prerequisite not in seen_objectives:
                raise ValueError(f"Prerequisite must precede {key}: {prerequisite}")
            decision_key, _, choice = condition.partition(":")
            if condition and not (decision_key and choice):
                raise ValueError(f"Invalid branch condition: {key}")
            objectives.append(Objective(key, text, location, items, prerequisite,
                                        _qualified(chapter_id, decision_key), choice, bool(optional)))
            seen_objectives.add(key)
        sources = (f"{AQUAPADO}{chapter_id}/",)
        if chapter_id in SECONDARY:
            sources += (SECONDARY[chapter_id],)
        chapters[chapter_id] = Chapter(chapter_id, title, entry, gaps, tuple(objectives),
                                       tuple(chapter_decisions), sources)
    for chapter in chapters.values():
        for objective in chapter.objectives:
            if objective.decision:
                decision = decisions_by_key.get(objective.decision)
                if decision is None or objective.choice not in dict(decision.options):
                    raise ValueError(f"Unknown branch choice for {objective.key}")
    return chapters


CHAPTERS = load_catalog(ROWS)
OBJECTIVES = {objective.key: objective for chapter in CHAPTERS.values() for objective in chapter.objectives}
DECISIONS = {decision.key: decision for chapter in CHAPTERS.values() for decision in chapter.decisions}


def load_progress(value):
    """Retain valid unknown IDs so a catalog revision does not erase history."""
    data = json.loads(value)
    if not isinstance(data, dict) or set(data) != {"done", "choices"}:
        raise ValueError("Invalid story progress")
    done, choices = data["done"], data["choices"]
    if (not isinstance(done, list) or not isinstance(choices, dict)
            or len(done) > 4096 or len(choices) > 256
            or any(not isinstance(key, str) or not _KEY.fullmatch(key) for key in done)
            or any(not _KEY.fullmatch(key) or not isinstance(choice, str) or not _ID.fullmatch(choice)
                   for key, choice in choices.items())):
        raise ValueError("Invalid story progress identifiers")
    return set(done), choices


def active_objectives(chapter, choices):
    return tuple(obj for obj in chapter.objectives
                 if not obj.decision or choices.get(obj.decision) == obj.choice)


def blocked(objective, done):
    return bool(objective.prerequisite and objective.prerequisite not in done)


def next_objective(chapter, done, choices):
    return next((obj for obj in active_objectives(chapter, choices)
                 if not obj.optional and obj.key not in done and not blocked(obj, done)), None)
