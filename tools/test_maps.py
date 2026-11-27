"""Synthetic desktop tests for the Maps tab and map image policy."""

import json
import os
import struct
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import sleep
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QImage, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.builtin_maps import RESOURCE_DEST, read_builtin_maps
from app.models.maps_catalog import MAPS
from app.services.map_images import MapEdition, load_map
from app.ui.maps_page import MapsPage
from tools.build_windows_internal import builtin_map_datas, collect_external, digest, make_zip


DIRECT = MapEdition("direct", "Main", "Synthetic", "https://example.test/",
                    "https://example.test/map.png", "https://example.test/license")
CACHED = MapEdition("cached", "Alternate", "Synthetic", DIRECT.source_url,
                    DIRECT.image_url, DIRECT.license_url, cache_allowed=True)
EXTERNAL = MapEdition("external", "Reference", "Synthetic", DIRECT.source_url)


def synthetic_image():
    image = QImage(1600, 1000, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.darkGreen)
    return image


def png_bytes():
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    synthetic_image().save(buffer, "PNG")
    return bytes(QByteArray(buffer.data()))


def write_builtin_fixture(root, specs):
    (root / "images").mkdir(parents=True)
    (root / "licenses").mkdir()
    (root / "licenses/test.txt").write_text("Synthetic test artwork.", encoding="utf-8")
    rows = []
    for key, location, edition, title, image_format in specs:
        image = f"images/{key}.{image_format.lower()}"
        Image.new("RGB", (1200, 800), "navy").save(root / image, image_format)
        rows.append({
            "id": key, "location": location, "edition_id": edition, "title": title,
            "image": image, "author": "Synthetic author", "source_url": "https://example.test/original",
            "license_name": "Synthetic license", "license_url": "https://example.test/license",
            "license_file": "licenses/test.txt", "default": True,
        })
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"version": 1, "maps": rows}), encoding="utf-8")
    return manifest


class BuiltinPackagingTests(unittest.TestCase):
    def test_explicit_pack_gates_collection_inventory_and_zip(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            pack = root / "input"
            manifest = write_builtin_fixture(pack, [("customs", "Customs", "customs", "Customs", "PNG")])
            (pack / "ignored.png").write_bytes(b"not listed")
            with patch.dict(os.environ, {"EXFILDESK_BUILTIN_MAPS": ""}):
                self.assertEqual(builtin_map_datas(), [])
            with patch.dict(os.environ, {"EXFILDESK_BUILTIN_MAPS": str(pack)}):
                datas = builtin_map_datas()
                entries = [(Path(folder, Path(source).name).as_posix(), source, "DATA")
                           for source, folder in datas]
                self.assertEqual(len(entries), 3)
                records = collect_external(entries, root)
                with self.assertRaisesRegex(ValueError, "missing from collection"):
                    collect_external(entries[:-1], root)
                staging = root / "ExfilDesk"
                source_by_name = {f"_internal/{name}": source for name, source, _ in entries}
                for name, row in records.items():
                    output = staging / name
                    output.parent.mkdir(parents=True, exist_ok=True)
                    output.write_bytes(Path(source_by_name[name]).read_bytes())
                    row["sha256"] = digest(output)
                zip_path = root / "synthetic.zip"
                make_zip(staging, zip_path, {"files": list(records.values())})
                with ZipFile(zip_path) as archive:
                    self.assertEqual(set(archive.namelist()), {f"ExfilDesk/{name}" for name in records})
                relocated = read_builtin_maps(staging / "_internal" / RESOURCE_DEST)
                self.assertEqual(relocated[0].author, "Synthetic author")
                self.assertTrue(relocated[0].license_file.is_file())
                payload = json.loads(manifest.read_text(encoding="utf-8"))
                payload["maps"][0]["image"] = "../ignored.png"
                manifest.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid bundled map resource path"):
                    builtin_map_datas()


class MapImageTests(unittest.TestCase):
    def test_cache_obeys_edition_policy_and_survives_offline(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "maps"
            data = png_bytes()

            def offline(_url):
                raise OSError("offline")

            self.assertEqual(load_map(DIRECT, cache, lambda _: data).width(), 1600)
            self.assertFalse(cache.exists())
            self.assertEqual(load_map(CACHED, cache, lambda _: data).width(), 1600)
            self.assertEqual(load_map(CACHED, cache, offline).height(), 1000)
            with self.assertRaises(OSError):
                load_map(DIRECT, cache, offline)
            with self.assertRaises(ValueError):
                load_map(EXTERNAL, cache, lambda _: self.fail("External map downloaded"))
            cache_file, = cache.iterdir()
            cache_file.write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                load_map(CACHED, cache, lambda _: b"<html>error</html>")
            self.assertEqual(cache_file.read_bytes(), b"invalid")
            self.assertEqual(load_map(CACHED, cache, lambda _: data).width(), 1600)
            self.assertEqual(cache_file.read_bytes(), data)

    def test_public_catalog_contains_external_sources(self):
        self.assertIn("The Lab", MAPS)
        self.assertGreater(len(MAPS["Lighthouse"]), 1)
        for editions in MAPS.values():
            for edition in editions:
                self.assertTrue(edition.source_url.startswith("https://"))
                self.assertFalse(edition.image_url)
                self.assertFalse(edition.cache_allowed)


class MapsPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = QSettings(str(self.root / "prefs.ini"), QSettings.Format.IniFormat)
        self.catalog = {"Local": (DIRECT, CACHED), "External": (EXTERNAL,)}

    def page(self, loader):
        page = MapsPage(self.settings, self.root, local_dir=self.root / "installed",
                        catalog=self.catalog, loader=loader)
        page.resize(900, 600)
        page.show()
        self.app.processEvents()

        def close():
            if page._fullscreen:
                page._fullscreen.close()
            page.close()
            page.deleteLater()
            self.app.processEvents()

        self.addCleanup(close)
        return page

    def wait_for(self, predicate):
        for _ in range(300):
            if predicate():
                return
            sleep(0.02)
            self.app.processEvents()
        self.assertTrue(predicate())

    def test_zoom_pan_fit_fullscreen_and_persistence(self):
        page = self.page(lambda *_: synthetic_image())
        self.wait_for(page.fit_button.isEnabled)
        self.assertEqual(self.settings.allKeys(), [])
        page.edition.setCurrentIndex(1)
        self.wait_for(page.fit_button.isEnabled)
        viewport = page.view.viewport()
        point = viewport.rect().center()
        fitted_scale = page.view.transform().m11()
        for _ in range(4):
            event = QWheelEvent(QPointF(point), QPointF(viewport.mapToGlobal(point)),
                                QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                                Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
            self.app.sendEvent(viewport, event)
        self.assertGreater(page.view.transform().m11(), fitted_scale)
        scrollbar = page.view.horizontalScrollBar()
        before = scrollbar.value()
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=point)
        QTest.mouseMove(viewport, point - QPoint(80, 0))
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=point - QPoint(80, 0))
        self.assertNotEqual(scrollbar.value(), before)
        page.fit_button.click()
        self.assertEqual(page.view.zoom_level, 1)
        page.fullscreen_button.click()
        self.assertTrue(page._fullscreen.isFullScreen())
        QTest.keyClick(page._fullscreen, Qt.Key.Key_Escape)
        self.assertIsNone(page._fullscreen)
        self.assertTrue(page.view.isVisible())
        previous_scale = page.view.transform().m11()
        page.resize(850, 550)
        self.app.processEvents()
        self.assertLess(page.view.transform().m11(), previous_scale)
        self.settings.sync()
        reopened = self.page(lambda *_: synthetic_image())
        self.assertEqual(reopened.location.currentText(), "Local")
        self.assertEqual(reopened.edition.currentData().id, "cached")

    def test_rapid_switch_loading_offline_retry_and_original_source(self):
        release = Event()
        started = Event()

        def loader(edition, _):
            if edition.id == "direct":
                started.set()
                release.wait(2)
                return synthetic_image()
            raise OSError("offline")

        page = self.page(loader)
        try:
            self.wait_for(started.is_set)
            self.assertIn("Loading", page.status.text())
            page.location.setCurrentText("External")
            self.assertIn("original site", page.status.text())
            with patch("app.ui.maps_page.QDesktopServices.openUrl") as open_url:
                page.source_button.click()
                self.assertEqual(open_url.call_args.args[0].toString(), EXTERNAL.source_url)
            release.set()
            QTest.qWait(80)
            self.assertFalse(page.fit_button.isEnabled())
            self.assertIn("original site", page.status.text())
            page.location.setCurrentText("Local")
            page.edition.setCurrentIndex(1)
            self.wait_for(page.retry_button.isVisible)
            self.assertIn("unavailable", page.status.text())
            page.retry_button.click()
            self.assertIn("Loading", page.status.text())
            self.wait_for(page.retry_button.isVisible)
        finally:
            release.set()


    def import_through_picker(self, page, path, source=False):
        answers = QMessageBox.StandardButton
        with patch("app.ui.maps_page.QFileDialog.getOpenFileName", return_value=(str(path), "")), \
             patch("app.ui.maps_page.QMessageBox.question", return_value=answers.Yes if source else answers.No):
            page.add_button.click()
        self.wait_for(page.add_button.isEnabled)

    def test_local_import_formats_multiple_associations_and_reopen(self):
        page = self.page(lambda *_: synthetic_image())
        page.location.setCurrentText("External")
        copies = []
        for extension, image_format in (("png", "PNG"), ("jpg", "JPEG"), ("webp", "WEBP")):
            original = self.root / f"Map {extension}.{extension}"
            self.assertTrue(synthetic_image().save(str(original), image_format))
            self.import_through_picker(page, original, source=extension == "png")
            installed = page.images.currentData()
            self.assertEqual(installed.path.read_bytes(), original.read_bytes())
            original.unlink()
            self.assertTrue(page.fit_button.isEnabled())
            self.assertEqual(page.credit.text(), "Synthetic" if extension == "png" else "Local image · Unknown author")
            copies.append(installed.path)
        self.assertEqual(page.images.count(), 3)
        page.original_button.click()
        self.assertEqual(page.view.transform().m11(), 1.0)

        page.location.setCurrentText("Local")
        page.edition.setCurrentIndex(1)
        alternate = self.root / "Alternate.jpeg"
        self.assertTrue(synthetic_image().save(str(alternate), "JPEG"))
        self.import_through_picker(page, alternate)
        self.assertEqual(page.images.count(), 1)
        page.location.setCurrentText("External")
        self.wait_for(page.fit_button.isEnabled)
        page.location.setCurrentText("Local")
        self.assertEqual(page.edition.currentData().id, "cached")
        self.wait_for(page.fit_button.isEnabled)
        page.location.setCurrentText("External")
        page.images.setCurrentText("Map webp (Imported)")
        self.settings.sync()

        reopened_settings = QSettings(self.settings.fileName(), QSettings.Format.IniFormat)
        self.settings = reopened_settings
        reopened = self.page(lambda *_: self.fail("Reopening an installed image must stay offline"))
        self.wait_for(reopened.fit_button.isEnabled)
        self.assertEqual(reopened.location.currentText(), "External")
        self.assertEqual(reopened.images.currentData().path, copies[-1])

        with patch("app.ui.maps_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel):
            reopened.remove_button.click()
        self.assertTrue(copies[-1].is_file())
        with patch("app.ui.maps_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            reopened.remove_button.click()
        self.assertFalse(copies[-1].exists())
        self.assertTrue(all(path.is_file() for path in copies[:-1]))
        self.assertEqual(reopened.images.count(), 2)
        self.wait_for(reopened.fit_button.isEnabled)

    def test_invalid_import_and_bounded_large_map_preview(self):
        page = self.page(lambda *_: synthetic_image())
        page.location.setCurrentText("External")
        invalid = self.root / "Corrupt.png"
        invalid.write_bytes(b"not a PNG")
        self.import_through_picker(page, invalid)
        self.assertIn("Could not import", page.feedback.text())
        self.assertEqual(page.images.count(), 0)
        self.assertFalse(list((self.root / "installed").rglob("*.png")))

        huge = self.root / "Oversized.png"
        header = struct.pack(">IIBBBBB", 21000, 100, 8, 2, 0, 0, 0)
        chunk = b"IHDR" + header
        huge.write_bytes(
            b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(header)) + chunk
            + struct.pack(">I", zlib.crc32(chunk)) + png_bytes()[33:],
        )
        self.import_through_picker(page, huge)
        self.assertIn("20,000 pixels", page.feedback.text())
        self.assertEqual(page.images.count(), 0)

        large = self.root / "Large.png"
        Image.new("RGB", (7200, 4500), "green").save(large)
        self.import_through_picker(page, large)
        self.assertTrue(page.fit_button.isEnabled())
        self.assertIn("Displayed at", page.feedback.text())
        self.assertLessEqual(page._pixmap.pixmap().width(), 5600)
        self.assertAlmostEqual(page._scene.sceneRect().width(), 7200)
        self.assertAlmostEqual(page._scene.sceneRect().height(), 4500)
        page.original_button.click()
        self.assertEqual(page.view.transform().m11(), 1.0)
        page.fullscreen_button.click()
        self.assertTrue(page._fullscreen.isFullScreen())
        page.fullscreen_button.click()
        self.assertIsNone(page._fullscreen)
        page.fit_button.click()
        self.assertLess(page.view.transform().m11(), 1.0)


    def test_built_in_defaults_offline_and_imported_override(self):
        resource = self.root / "resources"
        write_builtin_fixture(resource, [
            ("alternate", "Local", "cached", "Overview", "PNG"),
            ("reference", "External", "external", "Reference", "JPEG"),
        ])
        with patch("app.models.builtin_maps.RESOURCE_DIR", resource):
            page = self.page(lambda *_: self.fail("Built-in image must stay offline"))
            self.wait_for(page.fit_button.isEnabled)
            self.assertEqual(page.edition.currentData().id, "cached")
            self.assertEqual(page.images.currentText(), "Overview (Built-in)")
            self.assertIn("Synthetic author", page.credit.text())
            self.assertIn("Synthetic license", page.credit.text())
            self.assertFalse((self.root / "installed").exists())
            self.assertFalse(page.remove_button.isVisible())
            builtin = page.images.currentData()
            page._remove_image()
            self.assertTrue(builtin.path.is_file())
            with patch("app.ui.maps_page.QDesktopServices.openUrl") as open_url:
                page.source_button.click()
                self.assertEqual(open_url.call_args.args[0].toString(), builtin.source_url)
            page.location.setCurrentText("External")
            self.wait_for(page.fit_button.isEnabled)
            self.assertEqual(page.images.currentText(), "Reference (Built-in)")
            page.location.setCurrentText("Local")
            self.wait_for(page.fit_button.isEnabled)
            personal = self.root / "Personal.png"
            self.assertTrue(synthetic_image().save(str(personal), "PNG"))
            self.import_through_picker(page, personal)
            self.assertEqual(page.images.currentText(), "Personal (Imported)")
            self.assertTrue(page.remove_button.isVisible())
            self.settings.sync()
            self.settings = QSettings(self.settings.fileName(), QSettings.Format.IniFormat)
            reopened = self.page(lambda *_: self.fail("Imported image must stay offline"))
            self.wait_for(reopened.fit_button.isEnabled)
            self.assertEqual(reopened.images.currentText(), "Personal (Imported)")
            with patch("app.ui.maps_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                reopened.remove_button.click()
            self.wait_for(reopened.fit_button.isEnabled)
            self.assertEqual(reopened.images.currentText(), "Overview (Built-in)")
            self.assertTrue(builtin.path.is_file())
            self.assertEqual(list((self.root / "installed").rglob("*.png")), [])


if __name__ == "__main__":
    unittest.main()
