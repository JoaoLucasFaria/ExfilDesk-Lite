"""Bounded memory and disk cache for small catalog thumbnails."""
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QUrl, Signal
from PySide6.QtGui import QIcon, QImageReader, QPixmap
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest

from app.services.item_image_decoder import decode_item_pixmap


THUMBNAIL_SIZE = 64
MAX_DOWNLOAD_BYTES = 256 * 1024
MAX_THUMBNAIL_BYTES = 32 * 1024
MAX_THUMBNAILS = 64


class ThumbnailCache(QObject):
    updated = Signal(str)
    settled = Signal(str)
    max_pending = None
    image_size = THUMBNAIL_SIZE
    max_download_bytes = MAX_DOWNLOAD_BYTES
    max_cached_image_bytes = MAX_THUMBNAIL_BYTES
    max_cached_images = MAX_THUMBNAILS

    def __init__(self, cache_dir: Path, network=None, parent=None, *, normalize):
        super().__init__(parent)
        self.cache_dir = cache_dir
        self.network = network
        self._normalize = normalize
        self._icons = OrderedDict()
        self._pending = set()
        self._failed = set()
        self._generation = 0

    def invalidate(self):
        """Drop memory entries and ignore downloads started before clearing."""
        self._generation += 1
        self._icons.clear()
        self._failed.clear()
        self.updated.emit("")

    def retry_failures(self):
        self._failed.clear()

    def icon(self, url: str) -> QIcon:
        url = self._normalize(url)
        if not url:
            return QIcon()
        if url in self._icons:
            self._icons.move_to_end(url)
            return self._icons[url]
        if url in self._pending or url in self._failed:
            return QIcon()
        path = self._thumbnail_path(url)
        pixmap = self._read_thumbnail(path)
        if pixmap is not None:
            self._remember(url, pixmap)
            return self._icons[url]
        if self.network is not None and (self.max_pending is None or len(self._pending) < self.max_pending):
            self._pending.add(url)
            generation = self._generation
            self._download(url, lambda data: self._received(url, path, data, generation))
        return self._icons.get(url, QIcon())

    def _thumbnail_path(self, url):
        return self.cache_dir / (sha256(url.encode("utf-8")).hexdigest() + ".png")

    def _read_thumbnail(self, path):
        try:
            if path.stat().st_size > self.max_cached_image_bytes:
                return None
        except OSError:
            return None
        reader = QImageReader(str(path))
        size = reader.size()
        if not size.isValid() or max(size.width(), size.height()) > self.image_size:
            return None
        image = reader.read()
        return None if image.isNull() else QPixmap.fromImage(image)

    def _remember(self, url, pixmap):
        self._icons[url] = QIcon(pixmap)
        self._icons.move_to_end(url)
        if len(self._icons) > self.max_cached_images:
            self._icons.popitem(last=False)

    def _received(self, url, path, data, generation):
        self._pending.discard(url)
        if generation != self._generation:
            self.settled.emit(url)
            return
        if data:
            pixmap, _ = decode_item_pixmap(data, self.image_size)
            if pixmap is not None:
                self._remember(url, pixmap)
                self._write_thumbnail(path, pixmap)
                self.updated.emit(url)
                self.settled.emit(url)
                return
        self._failed.add(url)
        self.settled.emit(url)

    def _write_thumbnail(self, path, pixmap):
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            writer = QSaveFile(str(path))
            if writer.open(QIODevice.OpenModeFlag.WriteOnly):
                if pixmap.save(writer, "PNG"):
                    writer.commit()
                else:
                    writer.cancelWriting()
            files = sorted(self.cache_dir.glob("*.png"), key=lambda file: file.stat().st_mtime)
            for old in files[:-self.max_cached_images]:
                old.unlink(missing_ok=True)
        except OSError:
            pass

    def _download(self, url, callback):
        request = QNetworkRequest(QUrl(url))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.SameOriginRedirectPolicy)
        request.setTransferTimeout(7500)
        request.setRawHeader(b"User-Agent", b"TarkovWikiLite/0.3")
        request.setRawHeader(b"Accept", b"image/png, image/webp")
        reply = self.network.get(request)
        limit = self.max_download_bytes
        reply.setReadBufferSize(limit + 1)
        data = bytearray()
        oversized = False

        def receive():
            nonlocal oversized
            if oversized or not reply.isOpen():
                return
            data.extend(bytes(reply.read(limit + 1 - len(data))))
            if len(data) > limit:
                oversized = True
                reply.abort()

        def finish():
            receive()
            success = not oversized and reply.error() == QNetworkReply.NetworkError.NoError
            reply.deleteLater()
            callback(bytes(data) if success else None)

        reply.readyRead.connect(receive)
        reply.finished.connect(finish)
