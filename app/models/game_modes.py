"""Game API modes and season-qualified local profile keys."""

import json
import re
from dataclasses import dataclass
from time import time


LEGACY_MODES = ("regular", "pve")
SEASONAL_API_MODE = "pvp-season"
SEASON_URL = "https://json.tarkov.dev/pvp-season/season"
MODE_NAMES = {"regular": "PvP", "pve": "PvE", SEASONAL_API_MODE: "Seasonal PvP"}
_SEASON_ID = re.compile(r"[0-9a-f]{24}")
_SEASON_PREFIX = SEASONAL_API_MODE + "-"
# An explicit length and character check mirrors the Python profile key validator.
SQL_PROFILE_MODE = (
    "mode IN ('regular', 'pve') OR (length(mode) = 35 "
    "AND substr(mode, 1, 11) = 'pvp-season-' "
    "AND substr(mode, 12) NOT GLOB '*[^0-9a-f]*')"
)


def is_seasonal(mode):
    return (isinstance(mode, str) and mode.startswith(_SEASON_PREFIX)
            and _SEASON_ID.fullmatch(mode[len(_SEASON_PREFIX):]) is not None)


def valid_profile_mode(mode):
    return mode in LEGACY_MODES or is_seasonal(mode)


def api_mode(mode):
    if not valid_profile_mode(mode):
        raise ValueError("Invalid game profile.")
    return SEASONAL_API_MODE if is_seasonal(mode) else mode


def mode_name(mode):
    return MODE_NAMES.get(SEASONAL_API_MODE if is_seasonal(mode) else mode, "")


@dataclass(frozen=True)
class Season:
    id: str
    start: int
    end: int

    @property
    def profile_key(self):
        return _SEASON_PREFIX + self.id

    @property
    def short_label(self):
        return f"Season {self.id[:8]}"

    @property
    def active(self):
        return self.start <= time() * 1000 < self.end


def parse_season(payload):
    row = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(row, dict):
        return None
    identifier, start, end = row.get("id"), row.get("start"), row.get("end")
    if (not isinstance(identifier, str) or not _SEASON_ID.fullmatch(identifier)
            or type(start) is not int or type(end) is not int or not 0 < start < end <= 2**53):
        return None
    return Season(identifier, start, end)

def stored_season(settings):
    try:
        return parse_season(json.loads(settings.value("seasonal/identity", "{}", str)))
    except (TypeError, ValueError):
        return None


def require_active_season(payload, mode):
    season = parse_season(payload)
    if not season or not season.active or season.profile_key != mode:
        raise ValueError("Seasonal catalog identity could not be verified. Cached data was kept.")
