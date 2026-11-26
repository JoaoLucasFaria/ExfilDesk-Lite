"""Validated preferences for the current and planned Companion modes."""

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence


PREFIX = "companion/preferences/"
CHOICES = {
    "display_mode": ("second_screen", "overlay"),
    "position": ("right", "left"),
}
RANGES = {
    "vertical_position": (0, 100),
    "background_opacity": (0, 100),
    "gallery_background_opacity": (0, 100),
    "panel_width": (320, 1200),
    "hover_delay": (0, 2000),
    "auto_hide_delay": (0, 2500),
    "panel_height": (30, 70),
}
DEFAULTS = {
    "display_mode": "second_screen",
    "monitor": "",
    "position": "right",
    "vertical_position": 0,
    "background_opacity": 85,
    "gallery_background_opacity": 45,
    "panel_width": 420,
    "open_on_hover": False,
    "hover_delay": 300,
    "auto_hide_delay": 1000,
    "keyboard_shortcut": "",
}
OVERLAY_HEIGHT = 50

WINDOW_FIELDS = ("monitor", "position", "vertical_position", "panel_width")


def _validated(key, value):
    if key in CHOICES and value in CHOICES[key]:
        return value
    if key in RANGES:
        low, high = RANGES[key]
        if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 4:
            value = int(value)
        if type(value) is int and low <= value <= high and (key != "auto_hide_delay" or value % 100 == 0):
            return value
    if key == "monitor" and isinstance(value, str) and (not value or value.isprintable()):
        return value
    if key == "open_on_hover":
        if type(value) is bool:
            return value
        if value in ("true", "false"):
            return value == "true"
    if key == "keyboard_shortcut" and isinstance(value, str):
        sequence = QKeySequence.fromString(value, QKeySequence.SequenceFormat.PortableText)
        if sequence.count() == 1 and sequence[0].key() != Qt.Key.Key_unknown:
            return sequence.toString(QKeySequence.SequenceFormat.PortableText)
    return None


class CompanionPreferences:
    def __init__(self, settings):
        self.settings = settings

    def load(self):
        values = DEFAULTS.copy()
        values.update(self._read(DEFAULTS))
        return values

    def window_options(self):
        """Keep legacy geometry until a placement or size is explicitly configured."""
        return self._read(WINDOW_FIELDS)

    def overlay_options(self):
        options = self.load()
        options.update(monitor="", position="left", vertical_position=50, panel_width=420, panel_height=OVERLAY_HEIGHT)
        options.update(self._read((*WINDOW_FIELDS, "panel_height"), "overlay/"))
        return options

    def _read(self, keys, group=""):
        return {
            key: value for key in keys
            if (value := _validated(key, self.settings.value(PREFIX + group + key))) is not None
        }

    def save(self, changes):
        for path, value in changes.items():
            key = path.removeprefix("overlay/")
            validated = _validated(key, value)
            fallback = OVERLAY_HEIGHT if key == "panel_height" else DEFAULTS[key]
            self.settings.setValue(PREFIX + path, fallback if validated is None else validated)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            raise OSError("Companion preferences could not be saved.")
