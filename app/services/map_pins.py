"""Ordered, mode-independent references to installed map images."""

from dataclasses import dataclass
import json
from pathlib import Path

from PySide6.QtCore import QObject, Signal


@dataclass(frozen=True)
class PinnedMap:
    title: str
    credit: str
    path: Path


class MapPins(QObject):
    changed = Signal()

    def __init__(self, settings, resolve, submit, parent=None):
        super().__init__(parent)
        self._settings = settings
        self.resolve = resolve
        self.submit = submit

    def keys(self):
        try:
            rows = json.loads(self._settings.value("maps/pins", "[]", str))
        except ValueError:
            return []
        if not isinstance(rows, list):
            return []
        return list(dict.fromkeys(tuple(row) for row in rows if isinstance(row, list)
                                 and len(row) == 3 and all(isinstance(value, str) for value in row)))

    def _save(self, keys):
        self._settings.setValue("maps/pins", json.dumps(keys, ensure_ascii=False))
        self.changed.emit()

    def toggle(self, key):
        keys = self.keys()
        if key in keys:
            keys.remove(key)
        elif self.resolve(key) is not None:
            keys.append(key)
        else:
            return
        self._save(keys)

    def discard(self, key):
        keys = self.keys()
        if key in keys:
            keys.remove(key)
            self._save(keys)
