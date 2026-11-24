"""Collector's real image-cache paths and bounded gallery behavior."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.models.pmc_main_goals import Evidence, HandIn
from app.models.quest_status import ACTIVE, COMPLETED, NOT_STARTED
from app.services.item_thumbnails import ItemThumbnails
from app.ui.pmc_collector_gallery import CollectorGallery, hand_in_state


ITEM = "5bc9c1e2d4351e00367fbcf0"


def record(item_id=ITEM, *, owned=None, fir=None, delivered=None):
    return HandIn("collector", "objective", item_id, "Hand over the item: Antique axe", 3, True,
                  delivered, owned, fir, Evidence("catalog", ()))


def pixmap(side, color):
    result = QPixmap(side, side)
    result.fill(QColor(color))
    return result


def png(image):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


class CollectorGalleryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def show_gallery(self, service, records):
        gallery = CollectorGallery(service, lambda ids: {ITEM: "Antique axe"} if ITEM in ids else {})
        self.addCleanup(gallery.deleteLater)
        self.addCleanup(gallery.close)
        gallery.set_rows("regular", records, NOT_STARTED)
        gallery.resize(355, 350)
        gallery.show()
        gallery.heading.setChecked(True)
        self.app.processEvents()
        return gallery

    def test_gallery_uses_id_for_each_thumbnail_and_requests_visible_cards_only(self):
        with TemporaryDirectory() as folder:
            thumbs = ItemThumbnails(Path(folder) / "thumbs")
            second_id = "1" * 24
            thumbs.remember_item(ITEM, pixmap(40, "red"))
            thumbs.remember_item(second_id, pixmap(40, "blue"))
            rows = [record(ITEM), record(second_id)] + [record(f"{i:024x}") for i in range(42)]
            with patch.object(thumbs, "request", wraps=thumbs.request) as request:
                gallery = self.show_gallery(thumbs, rows)
                gallery._request_visible()
                self.assertEqual(gallery.heading.text(), "Collector — Required FIR Items (44)")
                self.assertEqual(len(gallery.cards), 44)
                asked = {call.args[0] for call in request.call_args_list}
                self.assertIn(ITEM, asked)
                self.assertLess(len(asked), 44)
                first = gallery.cards[ITEM].icon().pixmap(20).toImage().pixelColor(1, 1)
                self.assertEqual(first, QColor("red"))
                gallery.scroll.ensureWidgetVisible(gallery.cards[second_id])
                gallery._paint_icons()
                other = gallery.cards[second_id].icon().pixmap(20).toImage().pixelColor(1, 1)
                self.assertEqual(other, QColor("blue"))
                last = rows[-1].item_id
                gallery.scroll.ensureWidgetVisible(gallery.cards[last])
                self.app.processEvents()
                self.assertIn(gallery.cards[last], tuple(gallery.visible_cards()))

    def test_large_image_is_requested_on_click_then_reopened_from_offline_cache(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "thumbs"
            thumbs = ItemThumbnails(directory)
            large = thumbs.previews()
            large.network = object()
            data = png(pixmap(384, "orange"))

            def download(_url, callback):
                callback(data)

            gallery = self.show_gallery(thumbs, [record()])
            self.assertEqual(large._icons, {})
            with patch.object(large, "_download", side_effect=download) as request:
                gallery.cards[ITEM].click()
                self.app.processEvents()
                request.assert_called_once()
                self.assertEqual(request.call_args.args[0], f"https://assets.tarkov.dev/{ITEM}-512.webp")
                dialog = gallery.preview_dialog
                self.assertEqual(dialog.item_id, ITEM)
                self.assertGreater(dialog.displayed_size.width(), 64)
                QTest.keyClick(dialog, Qt.Key.Key_Escape)
                self.app.processEvents()
                self.assertIsNone(gallery.preview_dialog)
            offline_gallery = self.show_gallery(ItemThumbnails(directory), [record()])
            offline_gallery.cards[ITEM].click()
            self.app.processEvents()
            self.assertGreater(offline_gallery.preview_dialog.displayed_size.width(), 64)
            offline_gallery.preview_dialog.reject()

    def test_offline_lightbox_uses_thumbnail_without_enlarging_it(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "thumbs"
            thumbs = ItemThumbnails(directory)
            thumbs.remember_item(ITEM, pixmap(46, "blue"))
            gallery = self.show_gallery(ItemThumbnails(directory), [record(owned=4, fir=1)])
            gallery.cards[ITEM].click()
            self.app.processEvents()
            dialog = gallery.preview_dialog
            self.assertEqual(dialog.windowTitle(), "Antique axe")
            self.assertEqual(dialog.displayed_size.width(), 46)
            dialog.reject()

    def test_missing_needs_known_inventory_and_a_known_remaining_count(self):
        self.assertEqual(hand_in_state(record(), NOT_STARTED), "Unknown")
        self.assertEqual(hand_in_state(record(owned=0, fir=0), ACTIVE), "Unknown")
        self.assertEqual(hand_in_state(record(owned=0, fir=0), COMPLETED), "Unknown")
        self.assertEqual(hand_in_state(record(owned=0, fir=0), NOT_STARTED), "Missing")
        self.assertEqual(hand_in_state(record(owned=3, fir=1, delivered=2), ACTIVE), "Owned FIR")
        self.assertEqual(hand_in_state(record(delivered=3), ACTIVE), "Delivered")
