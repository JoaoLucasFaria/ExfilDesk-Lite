"""Fetch and decode catalog-authorized static maps off the GUI thread."""

from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from urllib.request import HTTPRedirectHandler, build_opener

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader

MAX_DOWNLOAD = 40 * 1024 * 1024
MAX_SOURCE_PIXELS = 80_000_000
DISPLAY_LIMIT = QSize(5600, 3600)


@dataclass(frozen=True)
class MapEdition:
    id: str
    title: str
    author: str
    source_url: str
    image_url: str = ""
    license_url: str = ""
    cache_allowed: bool = False
    note: str = "This map is available on the original site."


class _HttpsRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("Map downloads require HTTPS")
        return super().redirect_request(request, fp, code, message, headers, newurl)


def _download(url: str) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("Map downloads require HTTPS")
    deadline = monotonic() + 20
    data = bytearray()
    try:
        with build_opener(_HttpsRedirects()).open(url, timeout=8) as response:
            while len(data) <= MAX_DOWNLOAD:
                if monotonic() >= deadline:
                    raise TimeoutError("Map download timed out")
                chunk = response.read1(min(256 * 1024, MAX_DOWNLOAD + 1 - len(data)))
                if not chunk:
                    return bytes(data)
                data.extend(chunk)
    except HTTPException as error:
        raise OSError("Map download failed") from error
    raise ValueError("Map exceeds the download limit")


def _decode(data: bytes) -> QImage:
    if not data or len(data) > MAX_DOWNLOAD:
        raise ValueError("Map exceeds the download limit or is empty")
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    reader.setDecideFormatFromContent(True)
    size = reader.size()
    if (
        reader.format() not in (b"jpeg", b"png", b"webp")
        or not size.isValid() or size.isEmpty()
        or size.width() * size.height() > MAX_SOURCE_PIXELS
    ):
        raise ValueError("Unsupported map size or image format")
    if size.width() > DISPLAY_LIMIT.width() or size.height() > DISPLAY_LIMIT.height():
        reader.setScaledSize(size.scaled(DISPLAY_LIMIT, Qt.AspectRatioMode.KeepAspectRatio))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise ValueError(reader.errorString())
    return image


def load_map(edition: MapEdition, cache_dir: Path, download=_download) -> QImage:
    """Return a decoded map, optionally from its authorized offline copy."""
    if not edition.image_url.startswith("https://") or not edition.license_url:
        raise ValueError("This edition has no approved image endpoint")
    cache_file = None
    if edition.cache_allowed:
        digest = sha256(edition.image_url.encode()).hexdigest()
        cache_file = cache_dir / digest
        try:
            with cache_file.open("rb") as cached:
                return _decode(cached.read(MAX_DOWNLOAD + 1))
        except (OSError, ValueError):
            pass

    data = download(edition.image_url)
    image = _decode(data)
    if cache_file is not None:
        temporary = None
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=cache_dir, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(data)
            temporary.replace(cache_file)
        except OSError:
            pass
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass
    return image
