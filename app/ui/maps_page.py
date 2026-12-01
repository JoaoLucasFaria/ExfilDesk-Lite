"""Native, static community map gallery."""

from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap, QTransform
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFrame, QGraphicsPixmapItem, QGraphicsScene, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app.models import builtin_maps
from app.models.builtin_maps import BuiltinMap
from app.models.maps_catalog import MAPS
from app.services.local_map_images import LocalMapImages, LocalMapPreview, read_local_map
from app.services.map_images import load_map
from app.services.map_pins import MapPins, PinnedMap
from app.ui.guide_viewer import ZoomView
from app.ui.scroll_safe_controls import ScrollSafeComboBox


class MapView(ZoomView):
    _fitted = True
    _fit_scale = 1.0

    def fit_image(self):
        self._fitted = True
        super().fit_image()
        self._fit_scale = self.transform().m11()

    def original_size(self):
        center = self.mapToScene(self.viewport().rect().center())
        self._fitted = False
        self.resetTransform()
        self.centerOn(center)

    def zoom_by(self, factor):
        target = self.transform().m11() * factor
        if min(0.01, self._fit_scale / 4) <= target <= max(5.0, self._fit_scale * 5):
            self._fitted = False
            self.scale(factor, factor)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._fitted:
            self.fit_image()


class MapsPage(QWidget):
    def __init__(self, settings: QSettings, cache_dir: Path, parent=None, *,
                 local_dir: Path, catalog=MAPS, loader=load_map, builtin_dir=None):
        super().__init__(parent)
        self._settings = settings
        self._catalog = catalog
        self._cache_dir = cache_dir
        self._loader = loader
        self._store = LocalMapImages(local_dir)
        resource_dir = builtin_dir if builtin_dir is not None else builtin_maps.RESOURCE_DIR
        self._builtins = ()
        if (resource_dir / "manifest.json").is_file():
            try:
                self._builtins = builtin_maps.read_builtin_maps(resource_dir)
            except (OSError, ValueError):
                logging.getLogger(__name__).warning("Could not load built-in maps", exc_info=True)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="maps")
        self.destroyed.connect(lambda _object=None, pool=self._pool: pool.shutdown(wait=False, cancel_futures=True))
        self._future = None
        self._import_future = None
        self._fullscreen = None
        self.pins = MapPins(settings, self._resolve_pin, self._pool.submit, self)
        self._poll = QTimer(self, interval=30)
        self._poll.timeout.connect(self._check_load)
        self._import_poll = QTimer(self, interval=30)
        self._import_poll.timeout.connect(self._check_import)

        self._layout = QVBoxLayout(self)
        self._panel = QWidget(self)
        self._layout.addWidget(self._panel)
        self._layout.setContentsMargins(0, 0, 0, 0)
        panel = QVBoxLayout(self._panel)
        panel.setContentsMargins(12, 8, 12, 8)
        panel.setSpacing(6)
        controls = QFrame()
        controls.setProperty("role", "card")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(8, 6, 8, 6)
        controls_layout.setSpacing(5)
        panel.addWidget(controls)
        navigation = QHBoxLayout()
        self.back_button = QPushButton("Back to Maps")
        self.pin_button = QPushButton("Pin Map")
        navigation.addWidget(self.back_button)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.title.setProperty("role", "sectionTitle")
        navigation.addWidget(self.title, 1)
        navigation.addWidget(self.pin_button)
        controls_layout.addLayout(navigation)
        self.pin_button.clicked.connect(self._toggle_pin)
        self.pins.changed.connect(self._reflect_pin)
        selection = QHBoxLayout()
        self.location = ScrollSafeComboBox()
        self.location.setAccessibleName("Location")
        self.location.addItems(catalog)
        self.edition = ScrollSafeComboBox()
        self.edition.setAccessibleName("Map edition")
        self.images = ScrollSafeComboBox()
        self.images.setAccessibleName("Installed map image")
        self.images.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.images.setMinimumContentsLength(10)
        self.add_button = QPushButton("Add Map Image")
        self.remove_button = QPushButton("Remove Image")
        for widget in (self.location, self.edition, self.images, self.add_button, self.remove_button):
            selection.addWidget(widget)
        selection.setStretchFactor(self.images, 1)
        controls_layout.addLayout(selection)

        toolbar = QHBoxLayout()
        self.fit_button = QPushButton("Fit to Window")
        self.original_button = QPushButton("Original Size")
        self.fullscreen_button = QPushButton("Fullscreen")
        self.source_button = QPushButton("Open Source")
        self.retry_button = QPushButton("Retry")
        for widget in (self.fit_button, self.original_button, self.fullscreen_button,
                       self.retry_button, self.source_button):
            toolbar.addWidget(widget)
        toolbar.addStretch()
        controls_layout.addLayout(toolbar)
        self.credit = QLabel()
        self.credit.setTextFormat(Qt.TextFormat.PlainText)
        self.credit.setWordWrap(True)
        self.credit.setProperty("role", "muted")
        self.feedback = QLabel()
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.feedback.setWordWrap(True)
        self.feedback.setProperty("role", "status")
        self.feedback.hide()
        panel.addWidget(self.feedback)

        self._body = QStackedWidget()
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self._body.addWidget(self.status)
        self._scene = QGraphicsScene(self)
        self._pixmap = QGraphicsPixmapItem()
        self._pixmap.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self._pixmap)
        self.view = MapView(self._scene)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._body.addWidget(self.view)
        panel.addWidget(self._body, 1)
        panel.addWidget(self.credit)

        self.location.setCurrentText(settings.value("maps/location", "", str))
        self._set_editions(settings.value("maps/edition", "", str), settings.value("maps/image", "", str))
        self.location.currentIndexChanged.connect(self._location_changed)
        self.edition.currentIndexChanged.connect(self._edition_changed)
        self.images.currentIndexChanged.connect(self._image_changed)
        self.add_button.clicked.connect(self._add_image)
        self.remove_button.clicked.connect(self._remove_image)
        self.fit_button.clicked.connect(self.view.fit_image)
        self.original_button.clicked.connect(self.view.original_size)
        self.fullscreen_button.clicked.connect(self._toggle_fullscreen)
        self.source_button.clicked.connect(self._open_source)
        self.retry_button.clicked.connect(self._selection_changed)

    def _pin_key(self):
        image = self.images.currentData()
        if image is None:
            return None
        return (self.location.currentText(), self.edition.currentData().id, self._image_key(image))

    def _resolve_pin(self, key):
        location, edition_id, image_id = key
        edition = next((edition for edition in self._catalog.get(location, ())
                        if edition.id == edition_id), None)
        if edition is None:
            return None
        images = self._builtin_editions(location, edition_id)
        if not image_id.startswith("builtin:"):
            images = self._store.installed(location, edition_id)
        for image in images:
            if self._image_key(image) != image_id or not image.path.is_file():
                continue
            if isinstance(image, BuiltinMap):
                credit = f"{image.author} · {image.license_name}"
            else:
                credit = edition.author if image.catalog_credit else "Unknown author"
            parts = list(dict.fromkeys((location, edition.title, image.title)))
            return PinnedMap(" · ".join(parts), credit, image.path)
        return None

    def _reflect_pin(self):
        key = self._pin_key()
        pinned = key is not None and key in self.pins.keys()
        self.pin_button.setEnabled(pinned or (key is not None and self._resolve_pin(key) is not None))
        self.pin_button.setText("Unpin Map" if pinned else "Pin Map")

    def _toggle_pin(self):
        key = self._pin_key()
        if key is not None:
            self.pins.toggle(key)

    def _set_editions(self, preferred="", image=""):
        self.edition.blockSignals(True)
        self.edition.clear()
        location = self.location.currentText()
        editions = self._catalog[location]
        for edition in editions:
            self.edition.addItem(edition.title, edition)
        default = next((entry.edition_id for entry in self._builtins
                        if entry.location == location and entry.default), None)
        choices = [
            i for i, edition in enumerate(editions)
            if self._builtin_editions(location, edition.id) or self._store.installed(location, edition.id)
        ]
        index = next((i for i, edition in enumerate(editions)
                      if edition.id == preferred and (i in choices or not choices)), None)
        if index is None:
            index = next((i for i, edition in enumerate(editions) if edition.id == default),
                         choices[0] if choices else 0)
        self.edition.setCurrentIndex(index)
        self.edition.setEnabled(len(editions) > 1)
        self.edition.blockSignals(False)
        self._set_images(image)
        self._selection_changed()

    def installed_image_count(self, location):
        bundled = sum(entry.location == location for entry in self._builtins)
        try:
            imported = sum(len(self._store.installed(location, edition.id))
                           for edition in self._catalog[location])
        except OSError:
            return None
        return bundled + imported

    def _builtin_editions(self, location, edition_id):
        return [entry for entry in self._builtins
                if entry.location == location and entry.edition_id == edition_id]

    @staticmethod
    def _image_key(image):
        if isinstance(image, BuiltinMap):
            return "builtin:" + image.id
        return image.path.name if image else ""

    def _set_images(self, preferred=""):
        self.images.blockSignals(True)
        self.images.clear()
        location = self.location.currentText()
        edition_id = self.edition.currentData().id
        bundled = sorted(self._builtin_editions(location, edition_id), key=lambda entry: not entry.default)
        for image in bundled:
            self.images.addItem(f"{image.title} (Built-in)", image)
        for image in self._store.installed(location, edition_id):
            self.images.addItem(f"{image.title} (Imported)", image)
        for i in range(self.images.count()):
            if self._image_key(self.images.itemData(i)) == preferred:
                self.images.setCurrentIndex(i)
                break
        self.images.setVisible(self.images.count() > 0)
        self.images.setEnabled(self.images.count() > 1)
        self.images.blockSignals(False)

    def _location_changed(self):
        self._set_editions()
        self._save_selection()

    def _edition_changed(self):
        self._set_images()
        self._image_changed()

    def _image_changed(self):
        self._selection_changed()
        self._save_selection()

    def _save_selection(self):
        installed = self.images.currentData()
        self._settings.setValue("maps/location", self.location.currentText())
        self._settings.setValue("maps/edition", self.edition.currentData().id)
        self._settings.setValue("maps/image", self._image_key(installed))

    def showEvent(self, event):
        super().showEvent(event)
        if self._fullscreen is None and self._future is None and self._import_future is None:
            self._selection_changed()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._fullscreen is None:
            self._cancel_load()
            self._pixmap.setPixmap(QPixmap())

    def _cancel_load(self):
        self._poll.stop()
        if self._future is not None:
            self._future.cancel()
            self._future = None

    def _message(self, text=""):
        self.feedback.setText(text)
        self.feedback.setVisible(bool(text))

    def _selection_changed(self, *, preview=None):
        edition = self.edition.currentData()
        installed = self.images.currentData()
        location = self.location.currentText()
        self.title.setText(f"{location} · {edition.title}" if edition.title != location else location)
        bundled = isinstance(installed, BuiltinMap)
        self.remove_button.setVisible(installed is not None and not bundled)
        if bundled:
            self.title.setText(f"{location} · {installed.title}")
            credit = f"Built-in · {installed.author} · {installed.license_name} · {installed.license_url}"
        elif installed and not installed.catalog_credit:
            credit = "Local image · Unknown author"
        else:
            credit = edition.author
            if edition.license_url:
                credit += " · " + edition.license_url
        self.credit.setText(credit)
        self._reflect_pin()
        self._message()
        self._cancel_load()
        self._pixmap.setPixmap(QPixmap())
        self._body.setCurrentWidget(self.status)
        self._enable_view(False)
        self.retry_button.hide()
        if not installed and not edition.image_url:
            self.status.setText("Add a map image to view it here.\n" + edition.note)
        elif self.isVisible() or self._fullscreen is not None:
            if preview is not None:
                self._show_image(preview)
                return
            self.status.setText("Loading map…")
            if installed:
                self._future = self._pool.submit(read_local_map, installed.path)
            else:
                self._future = self._pool.submit(self._loader, edition, self._cache_dir)
            self._poll.start()

    def _enable_view(self, ready):
        self.fit_button.setEnabled(ready)
        self.original_button.setEnabled(ready)
        self.fullscreen_button.setEnabled(ready or self._fullscreen is not None)

    def _check_load(self):
        if not self._future.done():
            return
        self._poll.stop()
        future, self._future = self._future, None
        try:
            self._show_image(future.result())
        except (OSError, ValueError, SyntaxError):
            self.status.setText("Map unavailable. Try again, add another image or open the original site.")
            self.retry_button.show()

    def _show_image(self, preview):
        if isinstance(preview, LocalMapPreview):
            image = preview.image
            original = QSize(preview.original_width, preview.original_height)
        else:
            image = preview
            original = image.size()
        self._pixmap.setPixmap(QPixmap.fromImage(image))
        self._pixmap.setTransform(QTransform.fromScale(original.width() / image.width(),
                                                       original.height() / image.height()))
        self._scene.setSceneRect(self._pixmap.sceneBoundingRect())
        self._body.setCurrentWidget(self.view)
        self.view.fit_image()
        self._enable_view(True)
        if original != image.size():
            self._message(f"Original: {original.width()} × {original.height()} px. "
                          f"Displayed at {image.width()} × {image.height()} px.")

    def _set_import_busy(self, busy):
        self.location.setEnabled(not busy)
        self.edition.setEnabled(not busy and self.edition.count() > 1)
        self.images.setEnabled(not busy and self.images.count() > 1)
        self.add_button.setEnabled(not busy)
        self.remove_button.setEnabled(not busy)

    def _add_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self._panel, "Add Map Image", "", "Map images (*.png *.jpg *.jpeg *.webp)",
        )
        if not path:
            return
        edition = self.edition.currentData()
        answers = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self._panel, "Map image source",
            f"Is this image from the selected catalog source ({edition.author})?\n"
            "Choose No if the author or source is unknown or differs.",
            answers.Yes | answers.No | answers.Cancel, answers.No,
        )
        if answer == answers.Cancel:
            return
        self._set_import_busy(True)
        self._message("Importing map image…")
        self._import_future = self._pool.submit(
            self._store.add, self.location.currentText(), edition.id, Path(path), answer == answers.Yes,
        )
        self._import_poll.start()

    def _check_import(self):
        if not self._import_future.done():
            return
        self._import_poll.stop()
        future, self._import_future = self._import_future, None
        self._set_import_busy(False)
        try:
            installed, preview = future.result()
        except (OSError, ValueError, SyntaxError) as error:
            self._message(f"Could not import map image. {error}")
            return
        self._set_images(installed.path.name)
        self._selection_changed(preview=preview)
        self._save_selection()

    def _remove_image(self):
        installed = self.images.currentData()
        if installed is None or isinstance(installed, BuiltinMap):
            return
        answers = QMessageBox.StandardButton
        if QMessageBox.question(
            self._panel, "Remove Map Image",
            f'Remove "{installed.title}" and delete the copy stored by ExfilDesk?',
            answers.Yes | answers.Cancel, answers.Cancel,
        ) != answers.Yes:
            return
        try:
            self._store.remove(self.location.currentText(), self.edition.currentData().id, installed)
        except OSError as error:
            self._message(f"Could not remove map image. {error}")
            return
        self.pins.discard(self._pin_key())
        self._set_images()
        self._image_changed()

    def _open_source(self):
        image = self.images.currentData()
        source = image.source_url if isinstance(image, BuiltinMap) else self.edition.currentData().source_url
        QDesktopServices.openUrl(QUrl(source))

    def close_fullscreen(self):
        if self._fullscreen is not None:
            self._fullscreen.close()

    def _toggle_fullscreen(self):
        if self._fullscreen is not None:
            self.close_fullscreen()
            return
        dialog = QDialog(self, Qt.WindowType.Window)
        dialog.setWindowTitle(self.title.text())
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._fullscreen = dialog
        self.fullscreen_button.setText("Exit Fullscreen")
        QVBoxLayout(dialog).addWidget(self._panel)
        dialog.finished.connect(self._restore_panel)
        dialog.showFullScreen()

    def _restore_panel(self):
        dialog, self._fullscreen = self._fullscreen, None
        self._layout.addWidget(self._panel)
        self._panel.show()
        self.fullscreen_button.setText("Fullscreen")
        self._enable_view(not self._pixmap.pixmap().isNull())
        dialog.deleteLater()
