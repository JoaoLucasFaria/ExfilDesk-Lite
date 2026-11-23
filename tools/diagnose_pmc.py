
"""Read-only My PMC progression diagnostic."""

import argparse
from collections import Counter
from pathlib import Path

from app.services.pmc_enriched import load_requirements
from app.models.pmc_availability import evaluate_quests
from app.services.cache_manager import CacheManager
from app.services.progress_manager import ProgressManager


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=("regular", "pve"),
        default="regular",
    )

    parser.add_argument(
        "--faction",
        type=str.upper,
        choices=("USEC", "BEAR"),
        required=True,
    )

    parser.add_argument(
        "--level",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]

    cache = CacheManager(root / "cache")
    progress = ProgressManager(root / "data" / "progress.db")

    tasks = cache.load_tasks(args.mode)

    if not tasks:
        print("Quest cache unavailable. Open Quests first.")
        return

    completed = progress.get_completed_quest_ids(args.mode)

    enriched = load_requirements()

    if not enriched:
        raise RuntimeError(
            "Supplemental requirements cache unavailable. "
            "Run: python -m app.services.pmc_enriched"
        )

    print(f"Supplemental records loaded: {len(enriched)}")

    evaluations = evaluate_quests(
        tasks,
        completed,
        args.level,
        args.faction,
        enriched,
    )

    counts = Counter(
        entry.state for entry in evaluations.values()
    )

    print("\n=== MY PMC DIAGNOSTIC ===")
    print(f"Mode: {args.mode}")
    print(f"Faction: {args.faction}")
    print(f"Level: {args.level}")
    print(f"Quests evaluated: {len(evaluations)}")

    for state in (
        "potentially_available",
        "upcoming",
        "needs_review",
        "completed",
        "faction_locked",
    ):
        print(f"{state}: {counts[state]}")

    print("\n=== POTENTIALLY AVAILABLE QUESTS ===")

    available = sorted(
        (
            entry
            for entry in evaluations.values()
            if entry.state == "potentially_available"
        ),
        key=lambda entry: entry.name.casefold(),
    )

    for entry in available[:25]:
        print(f"  - {entry.name}")

    print("\n=== EXAMPLE UPCOMING QUESTS ===")

    upcoming = sorted(
        (
            entry
            for entry in evaluations.values()
            if entry.state == "upcoming"
        ),
        key=lambda entry: entry.name.casefold(),
    )

    for entry in upcoming[:10]:
        print(f"  - {entry.name}")
        for reason in entry.reasons[:2]:
            print(f"      {reason}")
        if entry.missing_quests:
            print(
                f"      Missing prerequisite IDs: "
                f"{', '.join(entry.missing_quests[:3])}"
            )


if __name__ == "__main__":
    main()
