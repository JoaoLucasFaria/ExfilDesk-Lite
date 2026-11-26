"""Profile-local Wiki editions and quest-specific editorial corrections."""

from functools import lru_cache
from contextlib import contextmanager
from hashlib import sha256
import json
import re
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QLockFile

from app.models.guide_catalog import MAX_GUIDE_BYTES, _catalog_bytes, _read_regular


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
        candidate = type(path)(stream.name)
        try:
            stream.write(_catalog_bytes(value))
            stream.flush()
            stream.close()
            candidate.replace(path)
        finally:
            candidate.unlink(missing_ok=True)


class WikiBaseline:
    def __init__(self, directory, validate):
        self.root = directory / "wiki-baseline"
        self.validate = validate

    def active(self):
        try:
            version = json.loads(_read_regular(self.root / "active.json", 512))
            return version if isinstance(version, str) and re.fullmatch(r"[0-9a-f]{64}", version) else None
        except (OSError, ValueError):
            return None

    @lru_cache(maxsize=6)
    def load(self, version):
        path = self.root / "editions" / f"{version}.json"
        return self.validate(json.loads(_read_regular(path, 16 * 1024 * 1024)), version)

    def activate(self, payload):
        if payload.get("distribution") != "local_review_only" or payload.get("version") != "wiki-baseline-1":
            raise ValueError("Choose a local Wiki Baseline edition.")
        digest = sha256(_catalog_bytes(payload)).hexdigest()
        self.validate(payload, digest)
        with self.edit_lock():
            atomic_json(self.root / "editions" / f"{digest}.json", payload)
            atomic_json(self.root / "active.json", digest)
        return digest

    def deactivate(self):
        with self.edit_lock():
            atomic_json(self.root / "active.json", None)

    @contextmanager
    def edit_lock(self):
        self.root.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.root / "write.lock"))
        if not lock.tryLock(0):
            raise ValueError("Another window is updating this Wiki Baseline.")
        try:
            yield
        finally:
            lock.unlock()

    def correction(self, version, quest):
        try:
            state = json.loads(_read_regular(self.correction_path(version, quest), MAX_GUIDE_BYTES))
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            return {}

    def correction_path(self, version, quest):
        if not re.fullmatch(r"[0-9a-f]{24}", quest) or not re.fullmatch(r"[0-9a-f]{64}", version):
            raise ValueError("Invalid guide or baseline identity.")
        return self.root / "corrections" / version / f"{quest}.json"

    def lookup(self, version, quest, guide):
        correction = self.correction(version, quest).get("current", {})
        captions = correction.get("captions", {})
        order = correction.get("order", [])
        images = [dict(image) for image in guide.images]
        for image in images:
            if image["url"] in captions:
                image["description"] = captions[image["url"]]
                image["wiki_baseline"] = {**image.get("wiki_baseline", {}), "customized": True}
        if order:
            positions = {url: index for index, url in enumerate(order)}
            images.sort(key=lambda image: positions.get(image["url"], len(order)))
            for index, image in enumerate(images, 1):
                image["order"] = index * 10
        return type(guide)(tuple(images), guide.message)

    def apply(self, version, quest, images, expected):
        with self.edit_lock():
            self._apply(version, quest, images, expected)

    def _apply(self, version, quest, images, expected):
        if self.active() != version or self.correction(version, quest) != expected:
            raise ValueError("The edition or correction changed. Reopen the quest.")
        baseline = self.load(version)[quest].images
        original = {image["url"]: image.get("description", "") for image in baseline}
        sequence = [image["url"] for image in images]
        if sorted(sequence) != sorted(original):
            raise ValueError("Image identities changed or are duplicated.")
        current = {"captions": {image["url"]: image.get("description", "") for image in images
                                if image.get("description", "") != original[image["url"]]}}
        if sequence != list(original):
            current["order"] = sequence
        record = {"current": current, "history": [*expected.get("history", []), expected.get("current", {})]}
        if len(_catalog_bytes(record)) > MAX_GUIDE_BYTES:
            raise ValueError("The correction and its history exceed the local size limit.")
        atomic_json(self.correction_path(version, quest), record)

    def rollback(self, version, quest, expected):
        with self.edit_lock():
            if self.active() != version or self.correction(version, quest) != expected:
                raise ValueError("The edition or correction changed. Reopen the quest.")
            history = expected.get("history", [])
            if history:
                atomic_json(self.correction_path(version, quest), {"current": history[-1], "history": history[:-1]})
