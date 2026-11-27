"""Managed, profile-local map originals and bounded display images."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4

from PIL import Image, ImageOps
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage

from app.services.map_images import DISPLAY_LIMIT

_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
_MAX_BYTES = 100 * 1024 * 1024
_MAX_PIXELS = 120_000_000
_MANAGED_NAME = re.compile(r"[a-f0-9]{32}-(source|unknown)-(.+)\.(png|jpe?g|webp)")


@dataclass(frozen=True)
class InstalledMap:
    path: Path
    title: str
    catalog_credit: bool


@dataclass(frozen=True)
class LocalMapPreview:
    image: QImage
    original_width: int
    original_height: int


def read_local_map(path: Path, suffix=None) -> LocalMapPreview:
    """Decode one image off the GUI thread, retaining its original dimensions."""
    expected = _FORMATS.get(suffix or path.suffix.lower())
    if expected is None:
        raise ValueError("Choose a PNG, JPEG, or WebP image.")
    if path.stat().st_size > _MAX_BYTES:
        raise ValueError("Map images must be at most 100 MB.")
    try:
        with Image.open(path, formats=(expected,)) as original:
            width, height = original.size
            if max(width, height) > 20_000 or width * height > _MAX_PIXELS:
                raise ValueError("Map images must be at most 20,000 pixels per side and 120 megapixels.")
            orientation = original.getexif().get(274)
            rotated = orientation in (5, 6, 7, 8)
            bounds = DISPLAY_LIMIT.transposed() if rotated else DISPLAY_LIMIT
            if width > bounds.width() or height > bounds.height():
                size = QSize(width, height).scaled(bounds, Qt.AspectRatioMode.KeepAspectRatio)
                original.thumbnail((max(1, size.width()), max(1, size.height())),
                                   Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(original, in_place=True)
            mode = "RGBA" if "A" in original.getbands() or "transparency" in original.info else "RGB"
            pixels = original if original.mode == mode else original.convert(mode)
            image_format = QImage.Format.Format_RGBA8888 if mode == "RGBA" else QImage.Format.Format_RGB888
            image = QImage(pixels.tobytes(), pixels.width, pixels.height,
                           pixels.width * len(mode), image_format).copy()
    except Image.DecompressionBombError as error:
        raise ValueError("This image exceeds the supported resolution.") from error
    if image.isNull():
        raise ValueError("Could not decode this map image.")
    if rotated:
        width, height = height, width
    return LocalMapPreview(image, width, height)


class LocalMapImages:
    def __init__(self, root: Path):
        self.root = root

    def _directory(self, location: str, edition_id: str) -> Path:
        key = sha256(f"{location}\0{edition_id}".encode()).hexdigest()[:24]
        return self.root / key

    def installed(self, location: str, edition_id: str) -> list[InstalledMap]:
        try:
            paths = list(self._directory(location, edition_id).iterdir())
        except FileNotFoundError:
            return []
        installed = []
        for path in paths:
            match = _MANAGED_NAME.fullmatch(path.name)
            if match and path.is_file():
                installed.append(InstalledMap(path, match[2], match[1] == "source"))
        return sorted(installed, key=lambda item: (item.title.casefold(), item.path.name))

    def add(self, location: str, edition_id: str, source: Path, catalog_credit: bool):
        suffix = source.suffix.lower()
        if suffix not in _FORMATS:
            raise ValueError("Choose a PNG, JPEG, or WebP image.")
        title = re.sub(r"[^\w .()&+-]", "_", source.stem).strip(" .")[:75].rstrip(" .") or "Map"
        directory = self._directory(location, edition_id)
        credit = "source" if catalog_credit else "unknown"
        path = directory / f"{uuid4().hex}-{credit}-{title}{suffix}"
        directory.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with source.open("rb") as original, NamedTemporaryFile(dir=directory, delete=False) as target:
                temporary = Path(target.name)
                remaining = _MAX_BYTES
                while chunk := original.read(1024 * 1024):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ValueError("Map images must be at most 100 MB.")
                    target.write(chunk)
            preview = read_local_map(temporary, suffix)
            temporary.replace(path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return InstalledMap(path, title, catalog_credit), preview

    def remove(self, location: str, edition_id: str, installed: InstalledMap) -> None:
        if installed.path.parent != self._directory(location, edition_id):
            raise ValueError("The image does not belong to the selected map.")
        installed.path.unlink(missing_ok=True)
