
"""Local JSON cache management for Tarkov Wiki Lite."""

import json
from tempfile import NamedTemporaryFile
from pathlib import Path

from app.models.game_modes import is_seasonal, valid_profile_mode
from app.services.pmc_catalog_bundle import MIN_QUESTS, quest_records, read_resource


class CacheManager:
    """Read and write cached quest data."""

    def __init__(self, cache_dir: Path, *, bundle=None, bundle_error="", prefer_bundle=False) -> None:
        self.cache_dir = cache_dir
        self.bundle = bundle
        self.bundle_error = bundle_error
        self.prefer_bundle = prefer_bundle

    def get_cache_path(self, mode: str) -> Path:
        """Return the cache file for a game mode."""

        if not valid_profile_mode(mode):
            raise ValueError(f"Invalid game mode: {mode}")

        return self.cache_dir / f"tasks_{mode}.json"

    def load_tasks(self, mode: str) -> list[dict] | None:
        """Load cached quests, if valid data exists."""

        path = self.get_cache_path(mode)
        if self.prefer_bundle and not is_seasonal(mode):
            return quest_records(self.bundle.files[path.name])

        try:
            return quest_records(read_resource(path), minimum=MIN_QUESTS if self.bundle and not is_seasonal(mode) else 1)
        except (OSError, ValueError, UnicodeError):
            if self.bundle and not is_seasonal(mode):
                return quest_records(self.bundle.files[path.name])
            return None

    def save_tasks(
        self, mode: str, tasks: list[dict]
    ) -> None:
        """Save quest data to the local cache."""

        path = self.get_cache_path(mode)

        self.cache_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        with NamedTemporaryFile(dir=self.cache_dir, suffix=".tmp", delete=False) as output:
            temporary = Path(output.name)
            try:
                output.write(json.dumps(tasks, ensure_ascii=False).encode("utf-8"))
                output.close()
                temporary.replace(path)
            finally:
                output.close()
                temporary.unlink(missing_ok=True)
