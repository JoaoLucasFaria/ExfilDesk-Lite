
"""Lightweight quest image gallery with zoom."""

from PySide6.QtCore import Qt, QSize, Signal, QTimer, QUrl
from PySide6.QtGui import (
    QColor, QDesktopServices,
    QImageReader,
    QPixmap,
    QPainter,
)
from PySide6.QtWidgets import (
    QDialog,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout, QWidget,
)

from app.models.guide_catalog import is_generic_image_description
from app.services.guide_images import GuideImageCache
from app.ui import desktop_theme as theme


def _image_text(image, field):
    value = image.get(field)
    return value.strip() if isinstance(value, str) else ""


class ZoomView(QGraphicsView):
    """Zoomable image view with mouse-wheel support."""

    def __init__(self, scene):
        super().__init__(scene)

        self.zoom_level = 1.0
        self.setDragMode(
            QGraphicsView.DragMode.ScrollHandDrag
        )
        self.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse
        )
        self.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )

    def zoom_by(self, factor: float):
        new_level = self.zoom_level * factor

        if 0.25 <= new_level <= 5.0:
            self.scale(factor, factor)
            self.zoom_level = new_level

    def wheelEvent(self, event):
        factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
        self.zoom_by(factor)
        event.accept()

    def fit_image(self):
        if self.scene() and not self.scene().sceneRect().isEmpty():
            self.fitInView(
                self.scene().sceneRect(),
                Qt.AspectRatioMode.KeepAspectRatio,
            )
            self.zoom_level = 1.0

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.property("fitOnResize") and self.zoom_level == 1.0:
            self.fit_image()


class GuideGallery(QWidget):
    """Show curated quest images one at a time."""

    image_changed = Signal(int)

    def __init__(
        self,
        quest_name: str,
        images: list[dict],
        cache: GuideImageCache,
        parent=None,
        *, show_source=True, transparent_background=False, desktop=False,
    ):
        super().__init__(parent)

        self.images = images
        self._desktop = desktop
        self.cache = cache
        self.index = 0
        self._request_generation = 0


        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        self.scroll.setWidget(content)

        self.title = QLabel()
        self.title.setAccessibleName(quest_name)
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        if desktop:
            self.title.setProperty("role", "sectionTitle")
        else:
            self.title.setStyleSheet("font-size: 19px; font-weight: bold; color: #bdd393;")
        body.addWidget(self.title)

        self.description = QLabel()
        self.description.setTextFormat(Qt.TextFormat.PlainText)
        self.description.setWordWrap(True)
        if desktop:
            self.description.setProperty("role", "dashboardDetail")
        body.addWidget(self.description)

        self.scene = QGraphicsScene(self)
        self.image_item = QGraphicsPixmapItem()
        self.scene.addItem(self.image_item)

        self.viewer = ZoomView(self.scene)
        self.viewer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.viewer.setMinimumHeight(120)
        if desktop:
            self.viewer.setObjectName("QuestGuideImage")
            self.viewer.setProperty("fitOnResize", True)
        body.addWidget(self.viewer, 1)

        self.objective_section = QWidget()
        objective_layout = QVBoxLayout(self.objective_section)
        objective_layout.setContentsMargins(0, 0, 0, 0)
        objective_layout.setSpacing(2)
        heading = QLabel("Objective")
        if desktop:
            heading.setProperty("role", "positive")
        else:
            heading.setStyleSheet("font-size: 11px; font-weight: bold;")
        objective_layout.addWidget(heading)
        self.objective = QLabel()
        self.objective.setTextFormat(Qt.TextFormat.PlainText)
        self.objective.setWordWrap(True)
        objective_layout.addWidget(self.objective)
        body.addWidget(self.objective_section)

        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        if desktop:
            self.status.setProperty("role", "dashboardDetail")
        body.addWidget(self.status)

        controls = QHBoxLayout()

        previous = QPushButton("Previous")
        previous.clicked.connect(self.previous_image)
        controls.addWidget(previous)
        self.previous_button = previous

        self.page_label = QLabel()
        controls.addWidget(self.page_label)

        next_button = QPushButton("Next")
        next_button.clicked.connect(self.next_image)
        controls.addWidget(next_button)
        self.next_button = next_button

        controls.addStretch()

        zoom_out = QPushButton("-")
        zoom_out.setAccessibleName("Zoom out")
        zoom_out.clicked.connect(
            lambda: self.viewer.zoom_by(1 / 1.25)
        )
        controls.addWidget(zoom_out)

        zoom_in = QPushButton("+")
        zoom_in.setAccessibleName("Zoom in")
        zoom_in.clicked.connect(
            lambda: self.viewer.zoom_by(1.25)
        )
        controls.addWidget(zoom_in)

        fit_button = QPushButton("Fit")
        fit_button.setAccessibleName("Fit image to viewport")
        fit_button.clicked.connect(self.viewer.fit_image)
        controls.addWidget(fit_button)

        source_button = QPushButton("Open source" if desktop else "Source")
        self.source_button = source_button
        source_button.clicked.connect(self.open_source)
        controls.addWidget(source_button)
        source_button.setVisible(show_source)

        layout.addLayout(controls)

        if transparent_background:
            self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
            content.setStyleSheet("background: transparent;")
            self.scroll.viewport().setAutoFillBackground(False)
            self.viewer.setStyleSheet("background: transparent; border: none;")
            self.viewer.setBackgroundBrush(QColor(0, 0, 0, 0))
            self.viewer.viewport().setAutoFillBackground(False)
            self.setStyleSheet("QLabel { color: white; } QPushButton { background: #263238; }")
        elif not desktop:
            self._style_second_screen()

        self.show_image()

    def _style_second_screen(self):
        self.setStyleSheet("""
            QDialog {
                background: #151e23;
                color: #e6ecef;
            }

            QLabel {
                color: #e6ecef;
            }

            QGraphicsView {
                background: #10171b;
                border: 1px solid #405348;
            }

            QPushButton {
                background: #263238;
                color: #e6ecef;
                border: 1px solid #405348;
                border-radius: 5px;
                padding: 8px 12px;
            }

            QPushButton:hover {
                background: #3b5144;
            }
        """)

    def refresh_metadata(self):
        image = self.images[self.index]
        kind = _image_text(image, "image_type").replace("_", " ").replace("-", " ").capitalize()
        self.title.setText(_image_text(image, "title") or kind or "Reference image")
        caption = _image_text(image, "description")
        if is_generic_image_description(caption):
            caption = ""
        stage = _image_text(image, "stage")
        objective = _image_text(image, "objective_id")
        if not stage and " " in objective:
            stage = objective
        if stage == caption:
            stage = ""
        self.description.setText(caption)
        self.description.setVisible(bool(caption))
        self.objective.setText(stage)
        self.objective_section.setVisible(bool(stage))

    def show_image(self):
        self.refresh_metadata()
        if self._desktop:
            self.source_button.setEnabled(bool(self.images[self.index].get("source")))
        self.scroll.verticalScrollBar().setValue(0)
        image = self.images[self.index]
        self.page_label.setText(
            f"{self.index + 1} / {len(self.images)}"
        )

        self.previous_button.setEnabled(self.index > 0)
        self.next_button.setEnabled(
            self.index < len(self.images) - 1
        )

        # Release the previous image from the view
        self.image_item.setPixmap(QPixmap())
        self.scene.setSceneRect(self.image_item.boundingRect())

        self.status.setText("Loading image...")

        self._request_generation += 1
        generation = self._request_generation

        self.cache.load(
            image["url"],
            lambda path, error: self.image_loaded(
                generation, path, error
            ),
        )
        self.image_changed.emit(self.index)

    def cancel_pending(self):
        self._request_generation += 1

    def image_loaded(self, generation, path, error):
        if generation != self._request_generation:
            return

        if error or path is None:
            self.status.setText(error or "Image could not be loaded.")
            return

        reader = QImageReader(str(path))
        size = reader.size()

        if not size.isValid():
            self.status.setText("Image could not be loaded: invalid dimensions.")
            return

        # Decode at a bounded resolution to save RAM
        max_dimension = 2200
        scale = min(
            1.0,
            max_dimension / max(size.width(), size.height()),
        )

        if scale < 1:
            reader.setScaledSize(QSize(
                max(1, round(size.width() * scale)),
                max(1, round(size.height() * scale)),
            ))

        decoded = reader.read()

        if decoded.isNull():
            self.status.setText(f"Image could not be loaded: {reader.errorString()}")
            return

        self.image_item.setPixmap(
            QPixmap.fromImage(decoded)
        )
        self.scene.setSceneRect(
            self.image_item.boundingRect()
        )

        self.status.setText(
            "Use the mouse wheel to zoom. Drag to pan."
        )

        QTimer.singleShot(0, self.viewer.fit_image)

    def previous_image(self):
        if self.index > 0:
            self.index -= 1
            self.show_image()

    def next_image(self):
        if self.index < len(self.images) - 1:
            self.index += 1
            self.show_image()

    def open_source(self):
        source = self.images[self.index].get("source")

        if source:
            QDesktopServices.openUrl(QUrl(source))


class GuideDialog(QDialog):
    """Host the shared gallery in the existing Second Screen dialog."""

    def __init__(self, quest_name, images, cache, parent=None, *, desktop=False):
        super().__init__(parent)
        self.setWindowTitle(f"Location Guide - {quest_name}")
        self.resize(950, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        if desktop:
            self.setStyleSheet(theme.DESKTOP_QSS)
            layout.setContentsMargins(12, 10, 12, 10)
            header = QLabel(quest_name)
            header.setTextFormat(Qt.TextFormat.PlainText)
            header.setWordWrap(True)
            header.setProperty("role", "sectionTitle")
            layout.addWidget(header)
        self.gallery = GuideGallery(quest_name, images, cache, self, desktop=desktop)
        self.finished.connect(self.gallery.cancel_pending)
        layout.addWidget(self.gallery)
