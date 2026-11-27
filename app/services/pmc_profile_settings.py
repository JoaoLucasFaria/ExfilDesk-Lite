"""Read legacy PMC settings or the profile stored with imported SQLite progress."""

import json
import sqlite3
from contextlib import closing

from PySide6.QtCore import QSettings

from app.models.game_modes import valid_profile_mode
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.story_catalog import STORY_PROGRESS_FIELD
from app.models.pmc_trader_levels import LOYALTY_TRADERS
from app.services.progress_manager import ProgressManager


PROFILE_FIELDS = (
    "name", "level", "faction", "tour_stage", "ll_semantics_version",
    "visible_quests", "hidden_quests", f"story/{BOREAS_C1_HANDOFF}", STORY_PROGRESS_FIELD,
    *(f"traders/{trader}" for trader in LOYALTY_TRADERS),
)
PROFILE_KEYS = tuple(
    f"pmc/{mode}/{field}" for mode in ProgressManager.VALID_MODES for field in PROFILE_FIELDS
)


def is_profile_key(key):
    if not isinstance(key, str):
        return False
    parts = key.split("/", 2)
    return (len(parts) == 3 and parts[0] == "pmc"
            and valid_profile_mode(parts[1]) and parts[2] in PROFILE_FIELDS)


def profile_snapshot(connection, settings):
    row = connection.execute("SELECT preferences FROM pmc_profile_snapshot WHERE id = 1").fetchone()
    if row is not None:
        return json.loads(row[0])
    if settings is not None:
        return {key: settings.value(key) for key in settings.allKeys() if is_profile_key(key)}
    return None


def store_profile(connection, values):
    connection.execute(
        "INSERT INTO pmc_profile_snapshot VALUES (1, ?) "
        "ON CONFLICT(id) DO UPDATE SET preferences = excluded.preferences",
        (json.dumps(values, ensure_ascii=False),),
    )


class PMCProfileSettings:
    """Keep the existing INI path for profiles that have never been imported."""

    def __init__(self, progress, settings):
        self.progress = progress
        self.settings = settings
        self.reload()

    def reload(self):
        with closing(self.progress._connect()) as connection:
            self._values = profile_snapshot(connection, None)
        self._pending = {}
        self._status = QSettings.Status.NoError

    def value(self, key, default=None):
        if self._values is None:
            return self.settings.value(key, default)
        return self._values.get(key, default)

    def contains(self, key):
        return self.settings.contains(key) if self._values is None else key in self._values

    def setValue(self, key, value):
        if self._values is None:
            self.settings.setValue(key, value)
        else:
            self._pending[key] = self._values[key] = value

    def sync(self):
        if self._values is None:
            self.settings.sync()
        elif self._pending:
            try:
                with closing(self.progress._connect()) as connection, connection:
                    connection.execute("BEGIN IMMEDIATE")
                    values = profile_snapshot(connection, None)
                    values.update(self._pending)
                    store_profile(connection, values)
                self._values = values
                self._pending.clear()
                self._status = QSettings.Status.NoError
            except sqlite3.Error:
                self._status = QSettings.Status.AccessError

    def status(self):
        return self.settings.status() if self._values is None else self._status
