"""Small, local thumbnails for the published Hideout station images."""

from app.services.item_hideout_requirements import station_icon_url
from app.services.thumbnail_cache import ThumbnailCache


class HideoutStationIcons(ThumbnailCache):
    def __init__(self, cache_dir, network=None, parent=None):
        super().__init__(cache_dir, network, parent, normalize=station_icon_url)
