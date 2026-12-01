"""Independent companion window for pinned Tarkov quests."""

import json

from PySide6.QtCore import QEvent, Qt, QSize, Signal, QTimer
from PySide6.QtGui import QImageReader, QKeySequence, QPixmap, QColor, QShortcut
from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsPixmapItem,
    QSizePolicy,
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from app.branding import COMPANION_TITLE
from app.models.game_modes import mode_name, valid_profile_mode
from app.models.quest import name_of
from app.models.seasonal_questline import with_seasonal_questline
from app.models.quest_status import ACTIVE, FAILED, STATUS_LABELS
from app.services.cache_manager import CacheManager
from app.services.progress_manager import ProgressManager
from PySide6.QtCore import QSettings, QByteArray
from app.models.guide_catalog import lookup_quest_guide
from app.services.guide_images import GuideImageCache
from app.ui import desktop_theme as theme
from app.ui.companion_items_page import CompanionItemsPage
from app.ui.companion_maps_page import CompanionMapsPage
from app.ui.quest_completion_button import QuestCompletionButton
from app.ui.guide_viewer import GuideDialog, ZoomView
from app.ui.scroll_safe_controls import ScrollSafeSpinBox

def pinned_tasks(progress, cache, mode):
    pinned = progress.get_pinned_quests(mode, include_completed=False)
    if not pinned:
        return []
    indexed = {
        str(task["id"]): task for task in with_seasonal_questline(mode, cache.load_tasks(mode) or [])
        if isinstance(task, dict) and task.get("id")
    }
    return [(quest_id, indexed.get(quest_id)) for quest_id in pinned]


def quest_objectives(task):
    values = task.get("objectives")
    if isinstance(values, dict):
        values = list(values.values())
    return [row for row in values if isinstance(row, dict)] if isinstance(values, list) else []


class ClickableGuideLabel(QLabel):
    """A label that opens a quest's visual guide when clicked."""

    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

        super().mouseReleaseEvent(event)



class ResponsiveGuidePreview(ZoomView):
    """Large, interactive quest-map preview."""

    clicked = Signal()

    def __init__(self, text="Loading preview..."):
        scene = QGraphicsScene()
        super().__init__(scene)

        self._scene = scene
        self._auto_fit = True
        self._press_pos = None

        self._image_item = QGraphicsPixmapItem()
        scene.addItem(self._image_item)

        self._status_item = scene.addText(text)
        self._status_item.setDefaultTextColor(
            QColor("#9babad")
        )
        self._status_item.setPos(12, 12)

        scene.setSceneRect(0, 0, 560, 120)

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        self.setMinimumHeight(400)

        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.setToolTip(
            "Mouse wheel: zoom | Drag: move | "
            "Click: open image gallery"
        )

    def setText(self, text):
        """Display a loading or error message."""

        self._image_item.setPixmap(QPixmap())
        self._status_item.setPlainText(text)
        self._status_item.setVisible(True)
        self._scene.setSceneRect(0, 0, 560, 120)

    def set_image(self, pixmap):
        """Set the original image for interactive zoom."""

        self._status_item.setVisible(False)
        self._image_item.setPixmap(pixmap)
        self._scene.setSceneRect(
            self._image_item.boundingRect()
        )

        self._auto_fit = True
        QTimer.singleShot(0, self.fit_image)

    def fit_image(self):
        """Fit the entire map inside the available area."""

        if self._image_item.pixmap().isNull():
            return

        self.resetTransform()
        super().fit_image()
        self._auto_fit = True

    def wheelEvent(self, event):
        """Use the mouse wheel to zoom over the map."""

        if self._image_item.pixmap().isNull():
            event.ignore()
            return

        self._auto_fit = False
        super().wheelEvent(event)

    def resizeEvent(self, event):
        """Adapt to window resizing unless manually zoomed."""

        super().resizeEvent(event)

        if (
            self._auto_fit
            and not self._image_item.pixmap().isNull()
        ):
            QTimer.singleShot(0, self.fit_image)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position()
        else:
            self._press_pos = None

        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        """Open gallery on click, but not after dragging."""

        should_open = (
            event.button() == Qt.MouseButton.LeftButton
            and self._press_pos is not None
            and (
                event.position() - self._press_pos
            ).manhattanLength() < 7
        )

        self._press_pos = None
        super().mouseReleaseEvent(event)

        if should_open:
            self.clicked.emit()


class CompanionWindow(QWidget):
    """Display pinned quests in a separate desktop window."""

    objective_progress_changed = Signal(str)

    def __init__(
        self,
        progress: ProgressManager,
        cache: CacheManager,
        mode: str = "regular",
        *,
        settings: QSettings,
        image_cache: GuideImageCache | None = None,
        guide_lookup=None,
        on_quest_completed=None,
        items_catalog=None,
        map_pins=None,
    ) -> None:
        super().__init__()

        self.settings = settings

        self.geometry_restored = False

        self.progress = progress
        self._on_quest_completed = on_quest_completed or self.refresh
        self._guide_lookup = guide_lookup or lookup_quest_guide
        self.cache = cache
        self.mode = mode

        self.guide_images = image_cache if image_cache is not None else GuideImageCache(
            cache.cache_dir / "guide_images",
            self,
        )

        self._preview_generation = 0

        self._guide_previews = []

        self._collapsed_quests = {
            "regular": set(),
            "pve": set(),
        }

        self._hidden_previews = {
            "regular": set(),
            "pve": set(),
        }

        self._collapsed_quests.setdefault(mode, set())
        self._hidden_previews.setdefault(mode, set())
        self._restore_visibility_preferences()

        self.setObjectName("CompanionSecondScreen")
        self.setWindowTitle(COMPANION_TITLE)
        self.resize(420, 650)
        self.setMinimumSize(320, 350)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(7)

        # Header
        header = QHBoxLayout()

        title = QLabel("RAID COMPANION")
        title.setProperty("role", "companionHeading")

        self.mode_label = QLabel()
        self.mode_label.setProperty("role", "companionMuted")

        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh)

        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.mode_label)
        header.addWidget(refresh_button)

        root.addLayout(header)

        # Scrollable quest list
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items_page = CompanionItemsPage(items_catalog, mode) if items_catalog is not None else None
        self.maps_page = CompanionMapsPage(map_pins) if map_pins is not None else None
        self.categories = None
        if self.items_page is None and self.maps_page is None:
            root.addWidget(self.scroll, 1)
        else:
            self.categories = QTabBar()
            self.categories.addTab("Quests")
            self.categories.setExpanding(False)
            pages = QStackedWidget()
            pages.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
            pages.addWidget(self.scroll)
            if self.items_page is not None:
                search = self.items_page.search
                leave_search = QShortcut(QKeySequence(Qt.Key.Key_Escape), search)
                leave_search.setContext(Qt.ShortcutContext.WidgetShortcut)
                leave_search.activated.connect(search.clearFocus)
                self.categories.addTab("Items")
                self.items_page.quests_requested.connect(lambda: self.categories.setCurrentIndex(0))
                pages.addWidget(self.items_page)
            if self.maps_page is not None:
                index = self.categories.addTab("Maps")
                pages.addWidget(self.maps_page)
                self.categories.setTabVisible(index, self.maps_page.available)
                self.maps_page.availability_changed.connect(
                    lambda available: self._set_maps_visible(index, available)
                )
            self.categories.currentChanged.connect(pages.setCurrentIndex)
            self.categories.currentChanged.connect(lambda index: refresh_button.setVisible(index == 0))
            self.categories.currentChanged.connect(
                lambda index: self.mode_label.setVisible(pages.widget(index) is not self.items_page)
            )
            navigation = QHBoxLayout()
            navigation.addWidget(self.categories)
            navigation.addStretch()
            self.quests_button = QPushButton("← Quests")
            self.quests_button.setAccessibleName("Return to Quests")
            self.quests_button.clicked.connect(lambda: self.categories.setCurrentIndex(0))
            self.quests_button.hide()
            self.categories.currentChanged.connect(
                lambda index: self.quests_button.setVisible(
                    self.maps_page is not None and pages.widget(index) is self.maps_page
                )
            )
            navigation.addWidget(self.quests_button)
            root.addLayout(navigation)
            root.addWidget(pages, 1)

        footer = QLabel(
            "Manual tracking only - no game integration"
        )
        footer.setProperty("role", "companionMuted")
        root.addWidget(footer)

        self.setStyleSheet(theme.COMPANION_QSS)

        self.refresh()

        # Restore the previous window position and size
        saved_geometry = self.settings.value("companion/geometry")

        if isinstance(saved_geometry, QByteArray):
            self.geometry_restored = self.restoreGeometry(
                saved_geometry
            )

    def set_mode(self, mode: str) -> None:
        """Change the displayed game mode."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")

        self.mode = mode
        self._collapsed_quests.setdefault(mode, set())
        self._hidden_previews.setdefault(mode, set())
        if self.items_page is not None:
            self.items_page.set_mode(mode)
        self.refresh()

    def refresh(self) -> None:
        """Reload pinned quests and their saved objectives."""
        self._preview_generation += 1
        self._guide_previews.clear()
        self.mode_label.setText(
            mode_name(self.mode)
        )

        # Replace the previous content
        scroll_position = self.scroll.verticalScrollBar().value()
        old_widget = self.scroll.takeWidget()

        if old_widget is not None:
            old_widget.hide()
            old_widget.deleteLater()

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(6)

        pinned = pinned_tasks(self.progress, self.cache, self.mode)

        if not pinned:
            empty = QLabel(
                "No pinned quests.\n\n"
                "Pin a quest in Quests or My PMC Tasks."
            )
            empty.setWordWrap(True)
            layout.addWidget(empty)

        states = self.progress.get_quest_statuses(self.mode) if pinned else {}
        for quest_id, task in pinned:

            if task is None:
                layout.addWidget(
                    QLabel(
                        f"Quest {quest_id[:8]}: "
                        "cached data unavailable."
                    )
                )
                continue

            self.add_quest_card(
                layout, task, quest_id, states.get(quest_id)
            )

        layout.addStretch()
        self.scroll.setWidget(container)
        container.setAutoFillBackground(False)
        self.scroll.verticalScrollBar().setValue(scroll_position)

    def _set_maps_visible(self, index, visible):
        if not visible and self.categories.currentIndex() == index:
            self.categories.setCurrentIndex(0)
        self.categories.setTabVisible(index, visible)

    def showEvent(self, event):
        super().showEvent(event)
        if self.maps_page is not None:
            self.maps_page.refresh()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (event.type() == QEvent.Type.WindowStateChange and self.isMinimized()
                and getattr(self, "categories", None) is not None):
            self.categories.setCurrentIndex(0)

    def closeEvent(self, event) -> None:
        """Save window geometry when the companion closes."""

        if self.categories is not None:
            self.categories.setCurrentIndex(0)
        self._save_visibility_preferences()
    
        self.settings.setValue(
            "companion/geometry",
            self.saveGeometry()
        )
    
        self.settings.sync()
    
        super().closeEvent(event)

    def add_quest_card(
        self,
        parent_layout: QVBoxLayout,
        task: dict,
        quest_id: str,
        state=None,
    ) -> None:
        """Create a card with interactive quest objectives."""

        card = QFrame()
        card.setObjectName("QuestCard")

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(8, 7, 8, 7)
        card_layout.setSpacing(5)

        header = QHBoxLayout()
        card_layout.addLayout(header)

        content = QWidget(card)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        guide = self._guide_lookup(task)
        images = guide.images

        if images:
            name = ClickableGuideLabel(
                name_of(task.get("name"))
            )
            name.setCursor(Qt.CursorShape.PointingHandCursor)
            name.setToolTip("Click to open all quest images")

            name.clicked.connect(
                lambda t=task, imgs=images:
                    self.open_quest_gallery(t, imgs)
            )
        else:
            name = QLabel(name_of(task.get("name")))

        name.setWordWrap(True)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setProperty("role", "companionTitle")
        identity = QVBoxLayout()
        identity.setSpacing(1)
        identity.addWidget(name)
        if state in (ACTIVE, FAILED):
            status = QLabel(STATUS_LABELS[state])
            status.setProperty("role", "companionPositive" if state == ACTIVE else "companionWarning")
            identity.addWidget(status)
        header.addLayout(identity, 1)

        collapse_button = QPushButton()
        collapse_button.setFixedWidth(64)
        header.addWidget(collapse_button)

        card_layout.addWidget(content)

        card_mode = self.mode

        collapsed = (
            quest_id in self._collapsed_quests[card_mode]
        )

        content.setVisible(not collapsed)

        collapse_button.setText(
            "▶ Show" if collapsed else "▼ Hide"
        )

        def toggle_details():
            if content.isHidden():
                content.show()
                collapse_button.setText("▼ Hide")

                self._collapsed_quests[card_mode].discard(
                    quest_id
                )
            else:
                content.hide()
                collapse_button.setText("▶ Show")

                self._collapsed_quests[card_mode].add(
                    quest_id
                )
            self._save_visibility_preferences()

        collapse_button.clicked.connect(toggle_details)

        
        if images:
            self.add_guide_preview(layout, task, images)
        else:
            message = QLabel(guide.message)
            message.setWordWrap(True)
            layout.addWidget(message)

        for objective in quest_objectives(task):
            description = objective.get("description")
            objective_id = str(objective.get("id") or "")

            if not description:
                continue

            label = QLabel(str(description))
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)

            raw_count = objective.get("count")

            required = (
                int(raw_count)
                if isinstance(raw_count, (int, float))
                and not isinstance(raw_count, bool)
                and raw_count > 1
                else 1
            )

            saved = 0

            if objective_id:
                saved = self.progress.get_objective_progress(
                    self.mode, quest_id, objective_id
                )

            if required > 1:
                counter = ScrollSafeSpinBox()
                counter.setRange(0, required)
                counter.setValue(min(saved, required))
                counter.setSuffix(f" / {required}")
                counter.setFixedWidth(125)

                counter.setButtonSymbols(
                    QAbstractSpinBox.ButtonSymbols.PlusMinus
                )

                counter.setEnabled(bool(objective_id))

                if objective_id:
                    counter.valueChanged.connect(
                        lambda value,
                        m=self.mode,
                        q=quest_id,
                        o=objective_id:
                            self._save_objective_progress(
                                m, q, o, value
                            )
                    )

                layout.addWidget(counter)

            else:
                checkbox = QCheckBox("Completed")
                checkbox.setChecked(saved >= 1)
                checkbox.setEnabled(bool(objective_id))

                if objective_id:
                    checkbox.toggled.connect(
                        lambda checked,
                        m=self.mode,
                        q=quest_id,
                        o=objective_id:
                            self._save_objective_progress(
                                m, q, o, int(checked)
                            )
                    )

                layout.addWidget(checkbox)

        complete = QuestCompletionButton(self.progress, card_mode, quest_id, self._on_quest_completed)
        layout.addWidget(complete, alignment=Qt.AlignmentFlag.AlignLeft)
        parent_layout.addWidget(card)


    def _save_objective_progress(self, mode, quest_id, objective_id, value):
        self.progress.set_objective_progress(mode, quest_id, objective_id, value)
        self.objective_progress_changed.emit(mode)

    def open_quest_gallery(self, task: dict, images: list) -> None:
        """Open all quest images without leaving Companion."""

        if not images:
            return

        dialog = GuideDialog(
            name_of(task.get("name")),
            images,
            self.guide_images,
            self,
        )

        dialog.exec()

    def add_guide_preview(
        self,
        layout: QVBoxLayout,
        task: dict,
        images: list,
    ) -> None:
        """Show a clickable preview of the quest's main image."""

        candidates = [
            image for image in images
            if isinstance(image, dict)
            and isinstance(image.get("url"), str)
            and image["url"]
        ]

        if not candidates:
            return

        def is_map(image):
            title = str(image.get("title") or "").lower()
            return "map" in title

        main_image = next(
            (image for image in candidates if is_map(image)),
            candidates[0],
        )

        caption = QLabel(
            "MAP PREVIEW — CLICK TO EXPAND"
            if is_map(main_image)
            else "REFERENCE IMAGE — CLICK TO EXPAND"
        )

        caption.setProperty("role", "companionMuted")
        layout.addWidget(caption)

        preview = ResponsiveGuidePreview("Loading preview...")

        preview.setFixedHeight(
            self._map_preview_height()
        )

        self._guide_previews.append(preview)

        preview.setCursor(Qt.CursorShape.PointingHandCursor)

        preview.setProperty("role", "companionImage")

        preview.clicked.connect(
            lambda t=task, imgs=images:
                self.open_quest_gallery(t, imgs)
        )

        layout.addWidget(preview)

        
        controls = QHBoxLayout()

        quest_id = str(task.get("id") or "")
        mode = self.mode

        hidden_set = self._hidden_previews[mode]
        is_hidden = quest_id in hidden_set

        # Hide the map without hiding quest objectives
        preview.setHidden(is_hidden)
        caption.setHidden(is_hidden)

        toggle_button = QPushButton(
            "Show Map" if is_hidden else "Hide Map"
        )
        controls.addWidget(toggle_button)

        fit_button = QPushButton("Fit Map")
        fit_button.clicked.connect(preview.fit_image)
        fit_button.setHidden(is_hidden)
        controls.addWidget(fit_button)

        gallery_button = QPushButton("View All Images")
        gallery_button.clicked.connect(
            lambda checked=False, t=task, imgs=images:
                self.open_quest_gallery(t, imgs)
        )
        controls.addWidget(gallery_button)


        def toggle_preview():
            hidden = quest_id in hidden_set

            if hidden:
                hidden_set.remove(quest_id)
            else:
                hidden_set.add(quest_id)

            now_hidden = not hidden

            preview.setHidden(now_hidden)
            caption.setHidden(now_hidden)
            fit_button.setHidden(now_hidden)

            toggle_button.setText(
                "Show Map" if now_hidden else "Hide Map"
            )

            if not now_hidden:
                preview.fit_image()

            self._save_visibility_preferences()


        toggle_button.clicked.connect(toggle_preview)

        layout.addLayout(controls)

        generation = self._preview_generation

        self.guide_images.load(
            main_image["url"],
            lambda path, error, label=preview, gen=generation:
                self.on_guide_preview_loaded(
                    label, path, error, gen
                ),
        )


    def on_guide_preview_loaded(
        self,
        label: QLabel,
        path,
        error,
        generation: int,
    ) -> None:
        """Load a responsive, high-resolution preview."""

        if generation != self._preview_generation:
            return

        try:
            if error or path is None:
                label.setText(
                    f"{error or 'Image could not be loaded.'} Open the gallery to retry."
                )
                return

            reader = QImageReader(str(path))
            reader.setAutoTransform(True)

            original_size = reader.size()

            if original_size.isValid():
                bounded_size = original_size.scaled(
                    QSize(1800, 1200),
                    Qt.AspectRatioMode.KeepAspectRatio,
                )

                if bounded_size != original_size:
                    reader.setScaledSize(bounded_size)

            decoded = reader.read()

            if decoded.isNull():
                label.setText(
                    "Preview unavailable — click to open gallery"
                )
                return

            pixmap = QPixmap.fromImage(decoded)
            label.set_image(pixmap)

        except RuntimeError:
            return


    def _map_preview_height(self) -> int:
        """Calculate map height based on Companion viewport."""

        if not hasattr(self, "scroll"):
            return 520

        available_height = self.scroll.viewport().height()

        return max(
            520,
            min(900, int(available_height * 0.92)),
        )

    def resizeEvent(self, event):
        """Resize map previews with the Companion window."""

        super().resizeEvent(event)

        if not hasattr(self, "_guide_previews"):
            return

        if not hasattr(self, "scroll"):
            return

        height = self._map_preview_height()

        for preview in self._guide_previews:
            try:
                preview.setFixedHeight(height)
            except RuntimeError:
                pass


    def _restore_visibility_preferences(self) -> None:
        """Restore collapsed quests and hidden maps from disk."""

        preferences = (
            ("_collapsed_quests", "collapsed"),
            ("_hidden_previews", "hidden_maps"),
        )

        modes = set(self._collapsed_quests) | {self.mode}
        modes.update(key.rsplit("/", 1)[-1] for key in self.settings.allKeys()
                     if key.startswith(("companion/collapsed/", "companion/hidden_maps/")))
        for mode in modes:
            if not valid_profile_mode(mode):
                continue
            for attribute, key in preferences:
                getattr(self, attribute).setdefault(mode, set())
                setting_key = f"companion/{key}/{mode}"

                raw = self.settings.value(
                    setting_key, "[]"
                )

                try:
                    values = (
                        json.loads(raw)
                        if isinstance(raw, str)
                        else raw
                    )
                except (ValueError, TypeError):
                    values = []

                if not isinstance(values, list):
                    continue

                valid_ids = {
                    quest_id
                    for quest_id in values
                    if isinstance(quest_id, str)
                    and quest_id.strip()
                }

                getattr(self, attribute)[mode] = valid_ids

    def _save_visibility_preferences(self) -> None:
        """Persist Companion visibility preferences."""

        for mode in self._collapsed_quests:
            self.settings.setValue(
                f"companion/collapsed/{mode}",
                json.dumps(
                    sorted(self._collapsed_quests[mode])
                ),
            )

            self.settings.setValue(
                f"companion/hidden_maps/{mode}",
                json.dumps(
                    sorted(self._hidden_previews[mode])
                ),
            )

        self.settings.sync()
