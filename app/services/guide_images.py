
"""On-demand image downloads with a bounded disk cache."""

import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QImageReader
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkReply,
    QNetworkRequest,
)


MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_CACHE_BYTES = 500 * 1024 * 1024


class GuideImageCache(QObject):
    """Download curated images without blocking the UI."""

    def __init__(self, cache_dir: Path, parent=None):
        super().__init__(parent)

        self.cache_dir = Path(cache_dir)
        self.network = QNetworkAccessManager(self)
        self.pending = {}

    def _trim_cache(self, incoming: int) -> None:
        files = sorted(
            self.cache_dir.glob("*.img"),
            key=lambda path: path.stat().st_mtime,
        )

        total = sum(path.stat().st_size for path in files)

        for path in files:
            if total + incoming <= MAX_CACHE_BYTES:
                break

            size = path.stat().st_size
            path.unlink()
            total -= size

    def load(self, url: str, callback) -> None:
        """Return a cached image or download it asynchronously."""

        try:
            parsed = urlsplit(url)
            permitted = (
                parsed.scheme == "https"
                and parsed.hostname == "static.wikia.nocookie.net"
                and parsed.port in (None, 443)
                and parsed.username is None
                and parsed.password is None
            )
        except ValueError:
            permitted = False
        if not permitted:
            callback(None, "Image source is not permitted.")
            return

        image_hash = hashlib.sha256(
            url.encode("utf-8")
        ).hexdigest()

        path = self.cache_dir / f"{image_hash}.img"

        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            if path.is_file():
                if QImageReader(str(path)).canRead():
                    path.touch()
                    callback(path, None)
                    return
                path.unlink(missing_ok=True)
        except OSError:
            callback(None, "Image cache could not be accessed.")
            return

        if url in self.pending:
            self.pending[url].append(callback)
            return

        self.pending[url] = [callback]

        temp_path = path.with_suffix(".part")

        try:
            output = temp_path.open("wb")
        except OSError:
            callbacks = self.pending.pop(url, [])
            for fn in callbacks:
                fn(None, "Image cache could not be written.")
            return

        request = QNetworkRequest(QUrl(url))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy)
        request.setTransferTimeout(20000)
        request.setRawHeader(
            b"User-Agent", b"Mozilla/5.0 TarkovWikiLite/0.4"
        )
        request.setRawHeader(
            b"Referer",
            b"https://escapefromtarkov.fandom.com/",
        )

        reply = self.network.get(request)
        received = 0
        oversized = False
        write_failed = False

        def read_chunks():
            nonlocal received, oversized, write_failed

            chunk = bytes(reply.readAll())
            received += len(chunk)

            if received > MAX_IMAGE_BYTES:
                oversized = True
                reply.abort()
                return

            if not oversized and not write_failed:
                try:
                    output.write(chunk)
                except OSError:
                    write_failed = True
                    reply.abort()

        def finished():
            error_message = None

            try:
                read_chunks()
                output.close()

                if oversized:
                    error_message = "Image exceeds the 12 MB limit."

                elif write_failed:
                    error_message = "Image cache could not be written."
                elif (
                    reply.error()
                    != QNetworkReply.NetworkError.NoError
                ):
                    error_message = f"Network error: {reply.errorString()}"

                elif not QImageReader(str(temp_path)).canRead():
                    error_message = "Image could not be loaded: invalid or unsupported format."

                else:
                    size = temp_path.stat().st_size
                    self._trim_cache(size)
                    temp_path.replace(path)

            except OSError:
                error_message = "Image cache could not be written."

            finally:
                if not output.closed:
                    output.close()

                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
                reply.deleteLater()

            callbacks = self.pending.pop(url, [])

            for fn in callbacks:
                fn(
                    path if error_message is None else None,
                    error_message,
                )

        reply.readyRead.connect(read_chunks)
        reply.finished.connect(finished)
