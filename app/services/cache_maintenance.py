"""Clear only known, regenerable item image files."""

import re
import stat
from dataclasses import dataclass
from pathlib import Path


IMAGE_CACHE_DIRS = ("item_thumbnails", "item_previews")
_IMAGE_NAME = re.compile(r"[a-f0-9]{64}\.png")


@dataclass(frozen=True)
class CacheClearResult:
    removed: int
    failed: tuple[str, ...]


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def clear_item_image_cache(cache_root):
    return _clear_image_cache(cache_root, {name: _IMAGE_NAME for name in IMAGE_CACHE_DIRS})


def clear_downloaded_image_cache(cache_root):
    patterns = {name: _IMAGE_NAME for name in IMAGE_CACHE_DIRS}
    patterns["guide_images"] = re.compile(r"[a-f0-9]{64}\.img")
    return _clear_image_cache(cache_root, patterns)


def _clear_image_cache(cache_root, patterns):
    root = Path(cache_root).absolute()
    failed = []
    removed = 0
    try:
        info = root.lstat()
        if _linked(info) or not stat.S_ISDIR(info.st_mode) or root.resolve() != root:
            return CacheClearResult(0, ("The cache directory is not a local application directory.",))
    except FileNotFoundError:
        return CacheClearResult(0, ())
    except (OSError, RuntimeError) as error:
        return CacheClearResult(0, (str(error),))

    for name, pattern in patterns.items():
        folder = root / name
        try:
            info = folder.lstat()
            if _linked(info) or not stat.S_ISDIR(info.st_mode) or folder.resolve() != folder:
                failed.append(f"{name}: linked or invalid directory.")
                continue
            entries = tuple(folder.iterdir())
        except FileNotFoundError:
            continue
        except (OSError, RuntimeError) as error:
            failed.append(f"{name}: {error}")
            continue
        for path in entries:
            if not pattern.fullmatch(path.name):
                continue
            try:
                info = path.lstat()
                if _linked(info) or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1):
                    failed.append(f"{name}/{path.name}: linked file.")
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue
                if path.resolve() != path:
                    failed.append(f"{name}/{path.name}: path outside the cache.")
                    continue
                path.unlink()
                removed += 1
            except FileNotFoundError:
                continue
            except (OSError, RuntimeError) as error:
                failed.append(f"{name}/{path.name}: {error}")
    return CacheClearResult(removed, tuple(failed))
