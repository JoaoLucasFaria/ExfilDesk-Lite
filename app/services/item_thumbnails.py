"""Shared item icons for Items and the visible rows of Needed Items."""

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from app.services.item_recipe_catalog import _valid_id
from app.services.thumbnail_cache import THUMBNAIL_SIZE, ThumbnailCache


_ITEM_ICON = re.compile(r"https://assets\.tarkov\.dev/[a-f0-9]{24}-icon\.webp")
_ITEM_PREVIEW = re.compile(r"https://assets\.tarkov\.dev/[a-f0-9]{24}-512\.webp")


def _icon_url(item_id):
    return f"https://assets.tarkov.dev/{item_id.lower()}-icon.webp" if _valid_id(item_id) else ""


def _validate_url(url):
    return url if _ITEM_ICON.fullmatch(url) else ""


class ItemThumbnails(ThumbnailCache):
    max_pending = 4

    def __init__(self, cache_dir, network=None, parent=None):
        super().__init__(cache_dir, network, parent, normalize=_validate_url)
        self._previews = None

    def invalidate(self):
        if self._previews is not None:
            self._previews.invalidate()
        super().invalidate()

    def previews(self):
        """Use a separate bounded cache for item images opened on demand."""
        if self._previews is None:
            self._previews = ItemPreviewImages(self.cache_dir.parent / "item_previews", self.network, self)
        return self._previews

    def cached(self, item_id):
        return self._icons.get(_icon_url(item_id), QIcon())

    def request(self, item_id):
        return self.icon(_icon_url(item_id))

    def remember_item(self, item_id, pixmap):
        """Reuse an image already decoded by the Items detail view."""
        url = _icon_url(item_id)
        if not url or url in self._icons or pixmap.isNull():
            return
        small = pixmap
        if max(pixmap.width(), pixmap.height()) > THUMBNAIL_SIZE:
            small = pixmap.scaled(THUMBNAIL_SIZE, THUMBNAIL_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
        self._remember(url, small)
        self._failed.discard(url)
        self._write_thumbnail(self._thumbnail_path(url), small)
        self.updated.emit(url)


class ItemPreviewImages(ThumbnailCache):
    image_size = 512
    max_pending = 1
    max_download_bytes = 1024 * 1024
    max_cached_image_bytes = 1100 * 1024  # A 512px RGBA PNG plus its headers.
    max_cached_images = 12

    def __init__(self, cache_dir, network=None, parent=None):
        super().__init__(cache_dir, network, parent,
                         normalize=lambda url: url if _ITEM_PREVIEW.fullmatch(url) else "")

    def request(self, item_id):
        url = f"https://assets.tarkov.dev/{item_id.lower()}-512.webp" if _valid_id(item_id) else ""
        return self.icon(url)
