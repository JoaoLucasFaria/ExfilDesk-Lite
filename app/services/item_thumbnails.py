"""Shared item icons for Items and the visible rows of Needed Items."""

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from app.services.item_recipe_catalog import _valid_id
from app.services.thumbnail_cache import THUMBNAIL_SIZE, ThumbnailCache


_ITEM_ICON = re.compile(r"https://assets\.tarkov\.dev/[a-f0-9]{24}-icon\.webp")


def _icon_url(item_id):
    return f"https://assets.tarkov.dev/{item_id.lower()}-icon.webp" if _valid_id(item_id) else ""


def _validate_url(url):
    return url if _ITEM_ICON.fullmatch(url) else ""


class ItemThumbnails(ThumbnailCache):
    max_pending = 4

    def __init__(self, cache_dir, network=None, parent=None):
        super().__init__(cache_dir, network, parent, normalize=_validate_url)

    def cached(self, item_id):
        return self._icons.get(_icon_url(item_id), QIcon())

    def request(self, item_id):
        return self.icon(_icon_url(item_id))

    def remember_item(self, item_id, pixmap):
        """Reuse an image already decoded by the Items detail view."""
        url = _icon_url(item_id)
        if not url or url in self._icons or pixmap.isNull():
            return
        small = pixmap.scaled(THUMBNAIL_SIZE, THUMBNAIL_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
        self._remember(url, small)
        self._failed.discard(url)
        self._write_thumbnail(self._thumbnail_path(url), small)
        self.updated.emit(url)
