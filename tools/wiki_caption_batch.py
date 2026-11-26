"""Prepare and apply Wiki captions to local Editorial Review drafts."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

from PySide6.QtCore import QLockFile

from app.models.guide_catalog import MAX_GUIDE_BYTES, _parse_guide, is_generic_image_description
from tools.editorial_review_store import CUSTOMS, atomic_write, json_bytes
from tools.wiki_caption_audit import clean_caption, identity

CONFIDENT = {"Exact Match", "Strong Match"}
HISTORICAL = re.compile(r"\b(?:formerly|previously|outdated|old (?:location|version)|prior to patch)\b", re.I)


def prepare_wiki_captions(store, report):
    if report.get("schema") != 1 or report.get("local_review_only") is not True:
        raise ValueError("Load a local Wiki caption audit first.")
    rights = report.get("rights", {})
    if not all(rights.get(key) for key in ("statement", "url", "attribution")):
        raise ValueError("The audit is missing license or attribution information.")
    prepared = {
        "dump_sha256": report.get("dump_sha256"), "rights": rights,
        "distribution": "local_review_only", "guides": {},
    }
    for quest, guide in report["guides"].items():
        prepared["guides"][quest] = [
            {**row, "possible_historical_text": bool(HISTORICAL.search(row["caption"]))}
            for row in guide["rows"]
            if quest not in CUSTOMS and not row.get("protected") and row["match"] in CONFIDENT
            and row["quality"] == "specific" and row.get("caption") and row.get("url")
            and row.get("revision_url") and row.get("history_url")
            and any(clean_caption(raw) == row["caption"] for raw in row.get("original_wikitext", []))
            and (row.get("suggested_title") or row.get("suggested_description"))
        ]
    atomic_write(store.state / "wiki-prepared.json", json_bytes(prepared))
    return prepared


def batch_key(quests):
    if not 1 <= len(quests) <= 10 or len(set(quests)) != len(quests):
        raise ValueError("Select an editorial batch of up to ten distinct quests.")
    if any(not re.fullmatch(r"[0-9a-f]{24}", quest) for quest in quests):
        raise ValueError("The batch contains an invalid quest ID.")
    return sha256("\n".join(sorted(quests)).encode()).hexdigest()


def batch_plan(store, prepared, quests, decisions):
    batch_key(quests)
    planned = {}
    for quest in quests:
        if quest in CUSTOMS or store.wiki_draft(quest):
            continue
        document = store.open(quest)
        # Keep the original JSON array sequence as well as its explicit order fields.
        data = json.loads(document.raw)
        review = data.get("editorial_review", {})
        if not isinstance(review, dict) or review.get("approved_sha256"):
            continue
        rows = prepared["guides"].get(quest, [])
        changes = []
        for index, image in enumerate(data["images"]):
            url = image.get("url")
            candidates = [row for row in rows if row["url"] == url]
            if len(candidates) != 1 or sum(item.get("url") == url for item in data["images"]) != 1:
                continue
            row = candidates[0]
            decision = decisions.get((quest, url), {})
            names = {name for name in identity(image) if name}
            if ("rejected" in decision and decision["rejected"] == row["revision"]
                    or image.get("visual_review") == "verified" or image.get("caption_origin") == "Manually Edited"
                    or image.get("description", "") != row["current"] or names != {row["file"]}):
                continue
            current = image.get("description", "")
            if current and (not isinstance(current, str) or not is_generic_image_description(current)):
                continue
            fields = {}
            if row.get("suggested_title") == row["caption"] and not image.get("title"):
                fields["title"] = row["caption"]
            if row.get("suggested_description") == row["caption"] and current != row["caption"]:
                fields["description"] = row["caption"]
            if not fields:
                continue
            changes.append((index + 1, {key: image.get(key) for key in fields}, fields))
            image.update(fields)
            image["caption_origin"] = "Wiki Imported"
            image["wiki_caption"] = {
                key: row.get(key) for key in ("caption", "original_wikitext", "source", "revision",
                                              "revision_url", "history_url", "timestamp", "file_source",
                                              "match", "freshness", "possible_historical_text")
            }
            image["wiki_caption"].update(
                rights=prepared["rights"], dump_sha256=prepared["dump_sha256"],
                distribution="local_review_only",
            )
        if changes:
            data["editorial_review"] = {**review, "draft": True, "wiki_local_draft": True}
            raw = json_bytes(data)
            if len(raw) > MAX_GUIDE_BYTES:
                raise ValueError(f"The local draft for {quest} exceeds the supported file size.")
            _parse_guide(raw, quest)
            planned[quest] = (document.raw, raw, changes)
    return planned


def locked(path, locks):
    lock = QLockFile(str(path))
    if not lock.tryLock(0):
        raise ValueError("Another editor is writing these guides. Retry after it finishes.")
    locks.callback(lock.unlock)


def apply_batch(store, quests, plan):
    key = batch_key(quests)
    if not plan or plan.keys() - set(quests):
        raise ValueError("Prepare a nonempty plan for the selected batch first.")
    directory = store.state / "wiki-batches"
    directory.mkdir(parents=True, exist_ok=True)
    active = directory / key
    with ExitStack() as locks:
        locked(directory / "batch.lock", locks)
        if active.exists():
            raise ValueError("This batch already has a local draft.")
        for quest, (before, _, _) in sorted(plan.items()):
            locked(store.guides / f"{quest}.editorial-lock.tmp", locks)
            if store.wiki_draft(quest) or store.open(quest).raw != before:
                raise ValueError("A guide changed after the preview. Prepare the batch again.")
        with TemporaryDirectory(dir=store.state) as staging:
            draft = Path(staging) / "batch"
            manifest = {}
            for quest, (before, after, _) in plan.items():
                atomic_write(draft / "backups" / f"{quest}.json", before)
                atomic_write(draft / "drafts" / f"{quest}.json", after)
                manifest[quest] = {"before": sha256(before).hexdigest(), "after": sha256(after).hexdigest()}
            atomic_write(draft / "manifest.json", json_bytes(manifest))
            draft.rename(active)


def rollback_batch(store, quests):
    directory = store.state / "wiki-batches"
    key = batch_key(quests)
    active = directory / key
    if not active.is_dir():
        raise ValueError("This batch has no local draft to roll back.")
    archive = store.state / "wiki-rolled-back"
    archive.mkdir(parents=True, exist_ok=True)
    with ExitStack() as locks:
        locked(directory / "batch.lock", locks)
        manifest = json.loads((active / "manifest.json").read_bytes())
        if manifest.keys() - set(quests):
            raise ValueError("The rollback manifest does not match the selected batch.")
        for quest in sorted(manifest):
            locked(store.wiki_draft_lock(quest), locks)
        active.rename(archive / f"{key}-{uuid4().hex}")
