"""Audit local quest and key guide JSON without changing source files."""
import argparse
import json
from collections import Counter
from pathlib import Path

from app.models.guide_catalog import (
    GUIDES_DIR, MAX_GUIDE_BYTES, _parse_guide, _unique_keys, image_order,
    is_generic_image_description,
)
from app.services.item_key_guides import GUIDES_DIRECTORY, _validate, is_provisional_key_guide


def quest_issues(path: Path, data: dict, raw: bytes) -> tuple[list[dict], Counter]:
    _parse_guide(raw, path.stem)
    images = data["images"]
    if not images:
        return [{"issue": "no_images"}], Counter()

    positions = Counter(image_order(image) for image in images)
    findings = []
    visual_counts = Counter()
    for index, image in enumerate(images, 1):
        title = image.get("title") or ""
        caption = image.get("description")
        position = image_order(image)
        issues = []
        review = image.get("visual_review", "unrecorded")
        if review not in ("verified", "pending", "unrecorded"):
            review = "invalid"
        visual_counts[review] += 1
        if review in ("pending", "invalid"):
            issues.append(f"visual_review_{review}")
        if not isinstance(caption, str) or not caption.strip():
            issues.append("missing_description")
        elif is_generic_image_description(caption) or (
            isinstance(title, str) and title.strip().casefold() == caption.strip().casefold()
        ):
            issues.append("generic_description")
        if position is None:
            issues.append("missing_order" if "order" not in image else "invalid_order")
        elif positions[position] > 1:
            issues.append("duplicate_order")
        findings.extend({"image": index, "title": title, "issue": issue} for issue in issues)
    return findings, visual_counts


def key_issues(data: dict) -> list[dict]:
    if _validate(data, data.get("item_name", "")) is None:
        raise ValueError("Invalid key guide.")
    issues = []
    if is_provisional_key_guide(data):
        issues.append("provisional")
    for field in ("map", "where_to_use", "unlocks", "lock_location", "behind_lock",
                  "relevance", "related_quests", "visual_references"):
        value = data.get(field)
        if not value:
            issues.append(f"missing_{field}")
        elif isinstance(value, str) and (
            "not verified" in value.casefold() or "unverified" in value.casefold()
            or "(name-based)" in value.casefold() or value.casefold().startswith("name suggests")
        ):
            issues.append(f"provisional_{field}")
    return [{"issue": issue} for issue in issues]


def audit(directory: Path, kind: str) -> dict:
    if not directory.is_dir():
        raise ValueError(f"Guide directory unavailable: {directory}")
    results = []
    visual_by_guide = {}
    paths = sorted(directory.glob("*.json"))
    for path in paths:
        try:
            limit = MAX_GUIDE_BYTES if kind == "quests" else 20_000
            with path.open("rb") as stream:
                raw = stream.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("Guide exceeds the size limit.")
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object.")
            if kind == "quests":
                findings, visual_counts = quest_issues(path, data, raw)
                visual_by_guide[path.name] = dict(sorted(visual_counts.items()))
            else:
                findings = key_issues(data)
        except (OSError, ValueError, RecursionError) as error:
            data = {}
            findings = [{"issue": "invalid_guide", "detail": str(error)}]
        name = data.get("name") if kind == "quests" else data.get("item_name")
        results.extend({"file": path.name, "name": name or path.stem, **row} for row in findings)
    report = {
        "guides": len(paths),
        "guides_with_findings": len({row["file"] for row in results}),
        "counts": dict(sorted(Counter(row["issue"] for row in results).items())),
        "findings": results,
    }
    if kind == "quests":
        report["visual_review_by_guide"] = visual_by_guide
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("quests", "keys"))
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--output", type=Path, help="Write a new UTF-8 JSON report.")
    args = parser.parse_args()
    directory = args.directory or (GUIDES_DIR if args.kind == "quests" else GUIDES_DIRECTORY)
    try:
        report = json.dumps(audit(directory, args.kind), ensure_ascii=True, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(report)
        else:
            print(report, end="")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
