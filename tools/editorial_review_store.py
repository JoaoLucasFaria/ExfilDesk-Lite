"""Repository-only storage for the development guide editor."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QLockFile, QSettings

from app.models.guide_catalog import (
    MAX_GUIDE_BYTES, GuideCatalog, _catalog_bytes, _parse_guide, _read_regular, _unique_keys,
    image_order, is_generic_image_description,
)

CUSTOMS = (
    "5936da9e86f7742d65037edf", "596b43fb86f77457ca186186", "59689fbd86f7740d137ebfc4",
    "675c047fa46173572a0bd878", "5979f9ba86f7740f6c3fe9f2", "5ac3462b86f7741d6118b983",
    "597a0b2986f77426d66c0633", "5979eee086f774311955e614",
)


def atomic_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def json_bytes(document):
    return (json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def approval_digest(document):
    fields = {key: value for key, value in document.items() if key != "editorial_review"}
    return hashlib.sha256(_catalog_bytes(fields)).hexdigest()


def editorial_status(document):
    review = document.get("editorial_review")
    review = review if isinstance(review, dict) else {}
    if review.get("approved_sha256"):
        return "Approved" if review["approved_sha256"] == approval_digest(document) else "Needs Attention"
    if review.get("wiki_local_draft") and review.get("draft"):
        return "In Review"
    images = document["images"]
    if not images or any(i.get("visual_review") == "pending" or i.get("editorial_note") for i in images):
        return "Needs Attention"
    if review.get("draft"):
        return "In Review"
    if any(i.get("order") or i.get("visual_review") == "verified" for i in images):
        return "Prepared"
    return "Not Started"


def effective_catalog(profile):
    """Read source preferences without opening a profile session or writing settings."""
    settings = QSettings(str(profile / "config" / "preferences.ini"), QSettings.Format.IniFormat)
    settings.setFallbacksEnabled(False)
    return GuideCatalog(profile / "guide_catalogs", external=settings.value("guides/external_folder", "", str))


class GuideDocument:
    def __init__(self, path, raw, lock_path=None):
        self.path = path
        self.lock_path = lock_path or path.with_suffix(".editorial-lock.tmp")
        self.raw = raw
        self.data = json.loads(raw, object_pairs_hook=_unique_keys)
        parsed = _parse_guide(raw, path.stem)
        self.data["images"] = [deepcopy(image) for image in parsed.images]
        self.saved = deepcopy(self.data)

    @property
    def images(self):
        return self.data["images"]

    @property
    def dirty(self):
        return self.data != self.saved

    def revert(self):
        self.data = deepcopy(self.saved)

    def normalize_order(self):
        for index, image in enumerate(self.images, 1):
            image["order"] = index * 10

    def move(self, source, destination):
        self.images.insert(destination, self.images.pop(source))
        self.normalize_order()

    def player_images(self):
        return _parse_guide(json_bytes(self.data), self.path.stem).images

    def save(self, backups, *, approve=False):
        document = deepcopy(self.data)
        if not document["images"]:
            raise ValueError("A guide needs at least one image.")
        positions = [row.get("order") for row in document["images"]]
        if any(type(value) is not int or value <= 0 for value in positions) or len(set(positions)) != len(positions):
            raise ValueError("Assign a unique positive order to every image. Use Normalize order to do this automatically.")
        if approve:
            for index, row in enumerate(document["images"], 1):
                if not all(isinstance(row.get(key), str) and row[key].strip() for key in ("title", "description")):
                    raise ValueError(f"Image {index} needs a title and caption before approval.")
                if is_generic_image_description(row["description"]):
                    raise ValueError(f"Image {index} needs a specific caption before approval.")
                if row.get("visual_review") != "verified":
                    raise ValueError(f"Image {index} must be marked Reviewed before approval.")

        review = document.get("editorial_review", {})
        if not isinstance(review, dict):
            raise ValueError("The existing editorial_review metadata is incompatible.")
        review["draft"] = not approve
        if approve:
            review["approved_sha256"] = approval_digest(document)
        document["editorial_review"] = review
        raw = json_bytes(document)
        if len(raw) > MAX_GUIDE_BYTES:
            raise ValueError("The guide exceeds the supported file size.")
        _parse_guide(raw, self.path.stem)
        lock = QLockFile(str(self.lock_path))
        if not lock.tryLock(0):
            raise ValueError("This guide is currently being saved by another editor.")
        try:
            current = _read_regular(self.path, MAX_GUIDE_BYTES)
            if current != self.raw:
                raise ValueError("The file changed on disk. Copy any unsaved text before reopening it.")
            if raw != current:
                digest = hashlib.sha256(current).hexdigest()
                atomic_write(backups / self.path.stem / f"{digest}.json", current)
                atomic_write(self.path, raw)
        finally:
            lock.unlock()
        self.__init__(self.path, raw, self.lock_path)


class ReviewStore:
    def __init__(self, guides, state, tasks):
        self.guides = guides.resolve()
        self.state = state
        self.tasks = tasks
        self.summaries = {}
        self.invalid = {}
        for path in sorted(self.guides.glob("*.json")):
            if not re.fullmatch(r"[0-9a-f]{24}", path.stem):
                continue
            try:
                self.refresh(path.stem)
            except (OSError, ValueError, RecursionError) as error:
                self.invalid[path.stem] = str(error)
        self.last = self._read_session()

    def _read_session(self):
        try:
            result = json.loads((self.state / "session.json").read_bytes())
            return result if isinstance(result, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember(self, quest_id):
        data = {"quest_id": quest_id}
        if data != self.last:
            atomic_write(self.state / "session.json", json_bytes(data))
            self.last = data

    def open(self, quest_id):
        if not re.fullmatch(r"[0-9a-f]{24}", quest_id):
            raise ValueError("Invalid quest ID.")
        draft = self.wiki_draft(quest_id)
        if draft:
            return GuideDocument(draft, _read_regular(draft, MAX_GUIDE_BYTES), self.wiki_draft_lock(quest_id))
        return self.open_checkout(quest_id)

    def open_checkout(self, quest_id):
        if not re.fullmatch(r"[0-9a-f]{24}", quest_id):
            raise ValueError("Invalid quest ID.")
        path = self.guides / f"{quest_id}.json"
        return GuideDocument(path, _read_regular(path, MAX_GUIDE_BYTES))

    def wiki_draft(self, quest_id):
        return next((self.state / "wiki-batches").glob(f"*/drafts/{quest_id}.json"), None)

    def wiki_draft_lock(self, quest_id):
        return self.state / "wiki-batches" / f"{quest_id}.editorial-lock.tmp"

    def refresh(self, quest_id):
        document = self.open(quest_id)
        name = self.tasks.get(quest_id, {}).get("name") or document.data.get("name") or quest_id
        reviewed = sum(i.get("visual_review") == "verified" for i in document.images)
        status = editorial_status(document.data)
        positions = Counter(map(image_order, document.images))
        pending = sum(
            i.get("visual_review") != "verified" or bool(i.get("editorial_note"))
            or image_order(i) is None or positions[image_order(i)] > 1
            or any(not isinstance(i.get(field), str) or not i[field].strip()
                   for field in ("title", "description"))
            or is_generic_image_description(i["description"])
            for i in document.images
        )
        self.summaries[quest_id] = (str(name), len(document.images), reviewed, status, pending)
        return self.summaries[quest_id]

    def batches(self):
        pilot = [quest for quest in CUSTOMS if quest in self.summaries]
        others = sorted(self.summaries.keys() - set(pilot), key=lambda q: (self.summaries[q][0].casefold(), q))
        batches = [("Customs pilot", pilot)] if pilot else []
        batches.extend((f"Batch {i // 10 + 1}", others[i:i + 10]) for i in range(0, len(others), 10))
        return batches

    def missing(self):
        return sorted(self.tasks.keys() - self.summaries.keys() - self.invalid.keys(),
                      key=lambda q: (str(self.tasks[q].get("name", q)).casefold(), q))
