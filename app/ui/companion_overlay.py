"""Read-only in-game Companion in an independent, Qt window with explicit search activation."""

from math import ceil
from time import monotonic

from PySide6.QtCore import QEvent, QPointF, QRect, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QScrollArea, QSizePolicy,
    QStackedWidget, QStyle, QStyleOptionButton, QStylePainter, QTabBar, QVBoxLayout, QWidget,
)

from app.branding import OVERLAY_TITLE
from app.models.guide_catalog import lookup_quest_guide
from app.models.quest import name_of
from app.models.quest_status import ACTIVE, FAILED, STATUS_LABELS
from app.services.companion_hotkey import CompanionHotkey
from app.services.companion_preferences import DEFAULTS, OVERLAY_HEIGHT, RANGES
from app.ui import desktop_theme as theme
from app.ui.companion_items_page import CompanionItemsPage
from app.ui.companion_maps_page import CompanionMapsPage
from app.ui.quest_completion_button import QuestCompletionButton
from app.ui.companion_window import pinned_tasks, quest_objectives
from app.ui.guide_viewer import GuideGallery
from app.ui.scroll_safe_controls import ScrollSafeSlider


TAB_WIDTH = 34
TAB_HEIGHT = 86


def handle_top(area, options):
    travel = max(0, area.height() - TAB_HEIGHT)
    return area.top() + travel * options["vertical_position"] // 100


def overlay_geometry(area, options, state, *, minimum_height=TAB_HEIGHT):
    if state == "collapsed":
        width, height = TAB_WIDTH, TAB_HEIGHT
    else:
        width = max(650, options["panel_width"]) if state == "images" else options["panel_width"]
        height = area.height() * options.get("panel_height", OVERLAY_HEIGHT) // 100
    width = min(width, area.width())
    height = min(max(minimum_height, height), area.height())
    left = area.left() if options["position"] == "left" else area.left() + area.width() - width
    # Center the panel on the fixed handle when it fits. Near a work-area
    # edge, clamp the panel and let the handle sit off-center inside it.
    centered_top = handle_top(area, options) - (height - min(TAB_HEIGHT, height)) // 2
    top = min(max(area.top(), centered_top), area.top() + area.height() - height)
    return QRect(left, top, width, height)


def snap_placement(screens, point, offset, height):
    def distance(screen):
        area = screen.geometry()
        dx = max(area.left() - point.x(), 0, point.x() - area.right())
        dy = max(area.top() - point.y(), 0, point.y() - area.bottom())
        return dx * dx + dy * dy

    screen = min(screens, key=distance)
    area = screen.availableGeometry()
    travel = max(0, area.height() - min(height, area.height()))
    top = min(travel, max(0, point.y() - offset - area.top()))
    return {
        "monitor": screen.name(),
        "position": "left" if point.x() <= area.center().x() else "right",
        "vertical_position": round(100 * top / travel) if travel else 0,
    }


class OverlayTab(QPushButton):
    drag_moved = Signal(object, int)
    drag_finished = Signal(object, int)

    def __init__(self):
        super().__init__("PMC")
        self.origin = None
        self.dragging = False
        self.points_right = True
        self.brand_icon = theme.icon("brand", 16, color_override="#C6CFD2")

    def set_direction(self, points_right):
        if self.points_right != points_right:
            self.points_right = points_right
            self.update()

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text = ""
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
        center = self.rect().center()
        self.brand_icon.paint(painter, QRect(center.x() - 7, center.y() - 24, 16, 16),
                              mode=QIcon.Mode.Active if self.underMouse() else QIcon.Mode.Normal)

        painter.setPen(QColor("#E0E5E6"))
        text_rect = QRect(0, center.y() - 7, self.width(), 16)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#A0AAAD"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        direction = 1 if self.points_right else -1
        x, y = self.width() / 2, center.y() + 20
        painter.drawPolyline(QPolygonF([QPointF(x - 2 * direction, y - 4),
                                       QPointF(x + 2 * direction, y),
                                       QPointF(x - 2 * direction, y + 4)]))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.globalPosition().toPoint()
            self.offset = int(event.position().y())
            self.dragging = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        point = event.globalPosition().toPoint()
        if self.origin is not None and (
            self.dragging or (point - self.origin).manhattanLength() >= QApplication.startDragDistance()
        ):
            self.dragging = True
            self.drag_moved.emit(point, self.offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = None
            if self.dragging:
                self.dragging = False
                self.setDown(False)
                self.drag_finished.emit(event.globalPosition().toPoint(), self.offset)
                event.accept()
                return
        super().mouseReleaseEvent(event)


class CompanionOverlay(QWidget):
    preferences_changed = Signal(dict)

    def __init__(self, progress, cache, image_cache, preferences, *, guide_lookup=None, on_quest_completed=None,
                 items_catalog=None, map_pins=None):
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(OVERLAY_TITLE)
        self.setStyleSheet(theme.COMPANION_QSS)
        self.progress, self.cache, self.image_cache = progress, cache, image_cache
        self._on_quest_completed = on_quest_completed or self.refresh
        self.preferences = preferences
        self._guide_lookup = guide_lookup or lookup_quest_guide
        self.expanded_quests = set()
        self._drag_base = None
        self.mode = None
        self.options = {}
        self.preferred_screen = None
        self.state = "collapsed"
        self.hover_open = False
        self._mouse_engaged = False
        self._hide_at = None
        self._layout_departure = None
        self._preview_key = None
        self.gallery = None
        self._items_selected = False
        self.hotkey = CompanionHotkey(QApplication.instance(), self.toggle)
        self.expand_timer = QTimer(self, singleShot=True)
        self.expand_timer.timeout.connect(self._expand_on_hover)
        self.collapse_timer = QTimer(self, singleShot=True)
        self.collapse_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.collapse_timer.timeout.connect(self._collapse_on_leave)
        self.search_cursor_timer = QTimer(self, interval=100)
        self.search_cursor_timer.timeout.connect(self._check_search_cursor)
        self.row = QHBoxLayout(self)
        self.row.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(0)
        self.tab = OverlayTab()
        self.tab.setAccessibleName("Open or collapse In-Game Companion")
        self.tab.setFixedWidth(TAB_WIDTH)
        self.tab.setObjectName("CompanionHandle")
        self.tab.setFixedHeight(TAB_HEIGHT)
        self.tab.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tab.clicked.connect(self.toggle)
        self.tab.pressed.connect(self.expand_timer.stop)
        self.tab.drag_moved.connect(self._drag_tab)
        self.tab.drag_finished.connect(self._drop_tab)
        self.handle_layout = QVBoxLayout()
        self.handle_layout.setSpacing(0)
        self.handle_layout.setContentsMargins(0, 0, 0, 0)
        self.handle_layout.addWidget(self.tab)
        self.handle_layout.addStretch()
        self.row.addLayout(self.handle_layout)
        self.panel = QWidget()
        self.row.addWidget(self.panel, 1)
        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(8, 6, 8, 6)
        panel_layout.setSpacing(5)
        header = QHBoxLayout()
        header.setSpacing(4)
        self.back = QPushButton("Objectives")
        self.back.clicked.connect(self.show_objectives)
        self.items_page = CompanionItemsPage(items_catalog) if items_catalog is not None else None
        self.maps_page = CompanionMapsPage(map_pins) if map_pins is not None else None
        self._maps_index = -1
        self.categories = None
        self.quests_button = None
        if self.items_page is not None or self.maps_page is not None:
            self.categories = QTabBar()
            self.categories.setExpanding(False)
            self.categories.addTab("Quests")
            if self.items_page is not None:
                self.categories.addTab("Items")
            if self.maps_page is not None:
                self._maps_index = self.categories.addTab("Maps")
                self.categories.setTabVisible(self._maps_index, self.maps_page.available)
                self.maps_page.availability_changed.connect(self._map_availability_changed)
            self.categories.currentChanged.connect(self._category_changed)
            header.addWidget(self.categories)
        header.addStretch()
        if self.categories is not None:
            self.quests_button = QPushButton("← Quests")
            self.quests_button.setAccessibleName("Return to Quests")
            self.quests_button.clicked.connect(self.show_objectives)
            self.quests_button.hide()
            header.addWidget(self.quests_button)
        header.addWidget(self.back)
        panel_layout.addLayout(header)
        self.pages = QStackedWidget()
        self.pages.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        panel_layout.addWidget(self.pages, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pages.addWidget(self.scroll)
        if self.items_page is not None:
            self.items_page.quests_requested.connect(self.show_objectives)
            self.pages.addWidget(self.items_page)
        if self.maps_page is not None:
            self.pages.addWidget(self.maps_page)
        if self.categories is not None:
            self.pages.currentChanged.connect(self._panel_page_changed)
        self._create_quick_settings()
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setProperty("role", "companionDivider")
        panel_layout.addWidget(divider)
        footer = QHBoxLayout()
        self.gear = QPushButton(theme.icon("settings", 16), "")
        self.gear.setAccessibleName("Quick settings")
        self.gear.setToolTip("Quick settings")
        self.gear.clicked.connect(self._toggle_quick_settings)
        footer.addWidget(self.gear)
        footer.addStretch()
        self.exit_button = QPushButton("Exit Companion")
        self.exit_button.setProperty("role", "companionExit")
        self.exit_button.setToolTip("Close the overlay. Open it again from Home.")
        self.exit_button.clicked.connect(self.close)
        footer.addWidget(self.exit_button)
        panel_layout.addLayout(footer)
        self.panel.hide()
        app = QApplication.instance()
        app.screenAdded.connect(self.reposition)
        app.screenRemoved.connect(self.reposition)

    def open_overlay(self, mode, options, preferred_screen):
        self.mode, self.options = mode, options
        if self.items_page is not None:
            self.items_page.set_mode(mode)
        if self.maps_page is not None:
            self.maps_page.refresh()
        self.expanded_quests.clear()
        self.preferred_screen = preferred_screen.name() if preferred_screen is not None else None
        self.collapse()
        error = self.hotkey.register(options["keyboard_shortcut"])
        self.tab.setToolTip(error or "Open or collapse In-Game Companion")
        if not self.isVisible():
            QApplication.instance().installEventFilter(self)
        self.show()
        return error

    def reposition(self, *_):
        screens = QApplication.screens()
        requested = self.options.get("monitor") or self.preferred_screen
        screen = next((screen for screen in screens if screen.name() == requested), QApplication.primaryScreen())
        if screen is not None and self.options:
            left = self.options["position"] == "left"
            self.row.setDirection(QHBoxLayout.Direction.LeftToRight if left
                                  else QHBoxLayout.Direction.RightToLeft)
            self.tab.set_direction(left == (self.state == "collapsed"))
            area = screen.availableGeometry()
            minimum_height = TAB_HEIGHT
            if self.state == "expanded" and self.items_page is not None and self.pages.currentWidget() is self.items_page:
                # At low panel heights the stack may shrink, but its fixed Items
                # header and a usable slice of the scroll area must still fit.
                page_layout = self.items_page.layout()
                minimum_height = max(
                    minimum_height,
                    self.panel.minimumSizeHint().height()
                    + self.items_page.header.sizeHint().height() + 2 * page_layout.spacing()
                    + self.items_page.search.sizeHint().height() + 20,
                )
            bounds = overlay_geometry(area, self.options, self.state, minimum_height=minimum_height)
            cursor = QCursor.pos()
            if self.isVisible() and self.geometry().contains(cursor) and not bounds.contains(cursor):
                # A layout change such as returning from Images can uncover a stationary cursor.
                self._layout_departure = cursor
            self.tab.setFixedHeight(min(TAB_HEIGHT, bounds.height()))
            self.handle_layout.setContentsMargins(0, handle_top(area, self.options) - bounds.top(), 0, 0)
            self.setGeometry(bounds)
            self.row.activate()

    def _drag_tab(self, point, offset):
        if self.state != "collapsed":
            return
        screens = QApplication.screens()
        if screens:
            self.expand_timer.stop()
            if self._drag_base is None:
                self._drag_base = {key: self.options[key] for key in ("monitor", "position", "vertical_position")}
            self.options.update(snap_placement(screens, point, offset, TAB_HEIGHT))
            self.reposition()

    def _drop_tab(self, point, offset):
        self._drag_tab(point, offset)
        if self._drag_base is None:
            return
        base, self._drag_base = self._drag_base, None
        changes = {f"overlay/{key}": self.options[key] for key in base}
        try:
            self.preferences.save(changes)
        except OSError as error:
            self.options.update(base)
            self.reposition()
            self.tab.setToolTip(str(error))
            return
        self.preferences_changed.emit(changes)

    def _create_quick_settings(self):
        self.quick = QScrollArea()
        self.quick.setWidgetResizable(True)
        self.quick.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.quick.viewport().setAutoFillBackground(False)
        contents = QWidget()
        self.quick.setWidget(contents)
        contents.setAutoFillBackground(False)
        layout = QVBoxLayout(contents)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.quick_sliders = {}
        for key, title, unit in (
            ("panel_width", "Panel Width", " px"),
            ("background_opacity", "Background Opacity", "%"),
            ("gallery_background_opacity", "Gallery Background Opacity", "%"),
            ("panel_height", "Panel Height Limit", "%"),
        ):
            label = self._label(title)
            label.setProperty("role", "companionQuickValue")
            slider = ScrollSafeSlider(Qt.Orientation.Horizontal)
            slider.setAccessibleName(title)
            slider.valueChanged.connect(lambda value, text=title, suffix=unit, target=label:
                                        target.setText(f"{text}  {value}{suffix}"))
            if key.endswith("opacity"):
                slider.valueChanged.connect(lambda _, field=key: self._preview_background(field))
            slider.setRange(*RANGES[key])
            layout.addWidget(label)
            layout.addWidget(slider)
            self.quick_sliders[key] = slider
        self.quick_message = self._label("")
        apply = QPushButton("Apply")
        apply.setProperty("role", "companionAction")
        apply.clicked.connect(self._apply_quick_settings)
        layout.addWidget(apply)
        layout.addWidget(self.quick_message)
        layout.addStretch()
        self.pages.addWidget(self.quick)

    def _toggle_quick_settings(self):
        if self.state == "quick":
            self.show_objectives()
            return
        self.hover_open = False
        self._cancel_auto_hide()
        self._discard_gallery()
        saved = self.preferences.overlay_options()
        self._quick_baseline = {key: saved[key] for key in self.quick_sliders}
        for key, slider in self.quick_sliders.items():
            slider.setValue(self._quick_baseline[key])
        self._preview_key = None
        self.state = "quick"
        self.quick_message.clear()
        self.pages.setCurrentWidget(self.quick)
        self.update()
        self.back.show()
        self.reposition()

    def _apply_quick_settings(self):
        values = {key: slider.value() for key, slider in self.quick_sliders.items()}
        changes = {key if key.endswith("opacity") else f"overlay/{key}": value
                   for key, value in values.items() if value != self._quick_baseline[key]}
        try:
            self.preferences.save(changes)
        except OSError as error:
            self.quick_message.setText(str(error))
            return
        saved = self.preferences.overlay_options()
        self._quick_baseline = {key: saved[key] for key in self.quick_sliders}
        for key, slider in self.quick_sliders.items():
            slider.setValue(self._quick_baseline[key])
        self.options.update(self._quick_baseline)
        self.reposition()
        self.update()
        self.quick_message.setText("Saved")
        self.preferences_changed.emit(changes)

    def _preview_background(self, key):
        if self.state == "quick":
            self._preview_key = key
            self.update()

    def _background_alpha(self):
        if self.state == "quick" and self._preview_key is not None:
            opacity = self.quick_sliders[self._preview_key].value()
        else:
            key = "gallery_background_opacity" if self.state == "images" else "background_opacity"
            opacity = self.options[key]
        # Keep an input surface even at the visually transparent setting.
        return max(1, opacity * 255 // 100)

    def paintEvent(self, event):
        if self.options and not self.panel.isHidden():
            painter = QPainter(self)
            painter.fillRect(self.panel.geometry(), QColor(0, 0, 0, self._background_alpha()))

    def set_mode(self, mode):
        if self.mode != mode:
            self.mode = mode
            if self.items_page is not None:
                self.items_page.set_mode(mode)
            self.expanded_quests.clear()
            if self.state != "collapsed":
                self._cancel_auto_hide()
                self._show_category()
                self._schedule_auto_hide()

    @staticmethod
    def _label(text):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        return label

    def refresh(self):
        if self.state != "expanded":
            return
        scroll_position = self.scroll.verticalScrollBar().value()
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(3)
        rows = pinned_tasks(self.progress, self.cache, self.mode)
        self.expanded_quests.intersection_update(quest_id for quest_id, _ in rows)
        if not rows:
            layout.addWidget(self._label("No pinned quests. Pin a quest in Quests or My PMC Tasks."))
        states = self.progress.get_quest_statuses(self.mode) if rows else {}
        for quest_id, task in rows:
            if task is None:
                layout.addWidget(self._label(f"Quest {quest_id[:8]} - cached data unavailable."))
                continue
            name = name_of(task.get("name"))
            title = QPushButton()
            title.setProperty("role", "companionQuest")
            title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            title.setCheckable(True)
            title.setToolTip(name)
            title.setProperty("quest_id", quest_id)
            header = QHBoxLayout()
            header.setSpacing(6)
            header.addWidget(title, 1)
            state = states.get(quest_id)
            if state in (ACTIVE, FAILED):
                badge = self._label(STATUS_LABELS[state])
                badge.setProperty("role", "companionPositive" if state == ACTIVE else "companionWarning")
                header.addWidget(badge)
            layout.addLayout(header)
            details = QWidget()
            details_layout = QVBoxLayout(details)
            details_layout.setContentsMargins(10, 2, 0, 5)
            details_layout.setSpacing(3)
            objectives = []
            for row in quest_objectives(task):
                description = row.get("description")
                if not isinstance(description, str) or not description.strip():
                    continue
                label = self._label(description)
                details_layout.addWidget(label)
                count, objective_id = row.get("count"), row.get("id")
                if isinstance(count, (int, float)) and 1 < count < float("inf") and objective_id:
                    objectives.append((label, description, str(objective_id), int(count)))
            if not details_layout.count():
                details_layout.addWidget(self._label("Objective text unavailable."))
            guide = self._guide_lookup(task)
            images = guide.images
            if images:
                image_button = QPushButton("Reference images")
                image_button.clicked.connect(lambda checked=False, n=name, imgs=images: self.show_images(n, imgs))
                details_layout.addWidget(image_button)
            else:
                details_layout.addWidget(self._label(guide.message))
            complete = QuestCompletionButton(self.progress, self.mode, quest_id, self._on_quest_completed)
            details_layout.addWidget(complete, alignment=Qt.AlignmentFlag.AlignLeft)
            layout.addWidget(details)
            expanded = quest_id in self.expanded_quests
            title.setChecked(expanded)
            self._show_quest_details(expanded, quest_id, name, title, details, objectives)
            title.toggled.connect(lambda checked, key=quest_id, n=name, button=title, section=details, counters=objectives:
                                  self._show_quest_details(checked, key, n, button, section, counters))
        layout.addStretch()
        old_content = self.scroll.takeWidget()
        if old_content is not None:
            old_content.hide()
            old_content.deleteLater()
        self.scroll.setWidget(content)
        content.setAutoFillBackground(False)
        self.scroll.verticalScrollBar().setValue(scroll_position)

    def _show_quest_details(self, expanded, quest_id, name, button, details, objectives):
        if expanded and objectives:
            saved = self.progress.get_quest_objective_progress(self.mode, quest_id)
            for label, description, objective_id, count in objectives:
                label.setText(f"{description}  ·  {saved.get(objective_id, 0)}/{count}")
        button.setText(("- " if expanded else "+ ") + name)
        details.setVisible(expanded)
        if expanded:
            self.expanded_quests.add(quest_id)
        else:
            self.expanded_quests.discard(quest_id)

    def _discard_gallery(self):
        if self.gallery is not None:
            self.gallery.cancel_pending()
            self.pages.removeWidget(self.gallery)
            self.gallery.deleteLater()
            self.gallery = None

    def show_objectives(self):
        self._discard_gallery()
        self._items_selected = False
        self.state = "expanded"
        self.back.hide()
        if self.categories is not None:
            with QSignalBlocker(self.categories):
                self.categories.setCurrentIndex(0)
        self.pages.setCurrentWidget(self.scroll)
        self.panel.show()
        self.reposition()
        self.refresh()

    def _category_changed(self, index):
        if index == self._maps_index and self._maps_index >= 0:
            self.show_maps()
        elif index == 1 and self.items_page is not None:
            self.show_items()
        else:
            self.show_objectives()

    def _map_availability_changed(self, available):
        if not available and self.pages.currentWidget() is self.maps_page:
            self.show_objectives()
        self.categories.setTabVisible(self._maps_index, available)

    def show_maps(self):
        if not self.maps_page.available:
            self.show_objectives()
            return
        self._discard_gallery()
        self._items_selected = False
        self.state = "expanded"
        self.back.hide()
        self.pages.setCurrentWidget(self.maps_page)
        self.panel.show()
        self.reposition()

    def _show_category(self):
        if self.maps_page is not None:
            self.maps_page.refresh()
        if (self.maps_page is not None and self.maps_page.available
                and self.categories.currentIndex() == self._maps_index):
            self.show_maps()
        elif self._items_selected:
            self.show_items()
        else:
            self.show_objectives()

    def show_items(self):
        if self.items_page is None:
            return
        self._discard_gallery()
        self._items_selected = True
        self.state = "expanded"
        self.back.hide()
        with QSignalBlocker(self.categories):
            self.categories.setCurrentIndex(1)
        self.pages.setCurrentWidget(self.items_page)
        self.panel.show()
        self.reposition()

    def _panel_page_changed(self):
        page = self.pages.currentWidget()
        self.categories.setVisible(page in (self.scroll, self.items_page, self.maps_page))
        self.quests_button.setVisible(self.maps_page is not None and page is self.maps_page)
        if page is not self.items_page:
            self._release_search_focus()

    def _release_search_focus(self, *, return_focus=True):
        self.search_cursor_timer.stop()
        handle = self.windowHandle()
        no_focus = Qt.WindowType.WindowDoesNotAcceptFocus
        if self.items_page is None or handle is None or handle.flags() & no_focus:
            return
        self.items_page.search.clearFocus()
        self._set_search_focus_flag(handle, accepts_focus=False)
        if return_focus and self.isVisible() and self.isActiveWindow():
            # Setting the native flag prevents future activation but does not
            # deactivate an already focused window on Windows.
            self.hide()
            self.show()

    def _set_search_focus_flag(self, handle, *, accepts_focus):
        no_focus = Qt.WindowType.WindowDoesNotAcceptFocus
        if bool(handle.flags() & no_focus) == (not accepts_focus):
            return
        handle.setFlag(no_focus, not accepts_focus)
        # Windows can discard the composition of a layered window when Qt
        # changes its activation style. Repaint the whole overlay, including
        # the siblings of the search field whose focus repaint cannot restore them.
        self.update()

    def show_images(self, name, images):
        self.hover_open = False
        self._cancel_auto_hide()
        self._discard_gallery()
        self.state = "images"
        self.reposition()
        self.gallery = GuideGallery(
            name, images, self.image_cache, show_source=False, transparent_background=True,
        )
        self.pages.addWidget(self.gallery)
        self.pages.setCurrentWidget(self.gallery)
        self.back.show()

    def collapse(self, *, return_focus=True):
        self.expand_timer.stop()
        self._cancel_auto_hide()
        self._discard_gallery()
        self.hover_open = False
        self.state = "collapsed"
        self._mouse_engaged = False
        self._layout_departure = None
        self.panel.hide()
        self._items_selected = False
        if self.categories is not None:
            was_showing_maps = self.pages.currentWidget() is self.maps_page
            with QSignalBlocker(self.categories):
                self.categories.setCurrentIndex(0)
            if was_showing_maps:
                self.pages.setCurrentWidget(self.scroll)
        self.reposition()
        self._release_search_focus(return_focus=return_focus)

    def toggle(self):
        if self.tab.dragging:
            return
        if self.state == "collapsed":
            self.expand_timer.stop()
            self._show_category()
        elif self.hover_open:
            self.hover_open = False
            self._cancel_auto_hide()
        else:
            self.collapse()

    def _contains_pointer(self, point):
        local = self.mapFromGlobal(point)
        return (self.tab.geometry().contains(local)
                or (not self.panel.isHidden() and self.panel.geometry().contains(local)))

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.state != "collapsed" and not self._contains_pointer(QCursor.pos()):
            return
        self._layout_departure = None
        self._cancel_auto_hide()
        if self.state == "collapsed" and self.tab.origin is None and self.options.get("open_on_hover"):
            self.expand_timer.start(self.options["hover_delay"])

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.expand_timer.stop()
        self._end_departed_search_press(QCursor.pos())
        self._schedule_auto_hide()

    def _end_departed_search_press(self, cursor):
        handle = self.windowHandle()
        if (self.items_page is not None and self.pages.currentWidget() is self.items_page
                and handle is not None and not handle.flags() & Qt.WindowType.WindowDoesNotAcceptFocus
                and not self._contains_pointer(cursor)):
            # Native activation during a search click can lose its Qt mouse
            # release. True departure ends the press; actual grabs still guard auto-hide.
            self._mouse_engaged = False

    def _expand_on_hover(self):
        if self.isVisible() and self.state == "collapsed" and self.tab.origin is None:
            self.hover_open = True
            self._show_category()

    def _owns_widget(self, widget):
        while isinstance(widget, QWidget):
            if widget is self:
                return True
            widget = widget.parentWidget()
        return False

    def eventFilter(self, watched, event):
        if self.state == "collapsed" or not isinstance(watched, QWidget):
            return False
        kind = event.type()
        owns_target = self._owns_widget(watched)
        if owns_target and kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.collapse()
            return True
        if watched is self and kind == QEvent.Type.WindowDeactivate and self.pages.currentWidget() is self.items_page:
            self._mouse_engaged = False
            self._release_search_focus(return_focus=False)
            self._schedule_auto_hide()
        mouse_press = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)
        mouse_end = (QEvent.Type.MouseButtonRelease, QEvent.Type.UngrabMouse)
        search = self.items_page.search if self.items_page is not None else None
        if watched is search and self.pages.currentWidget() is self.items_page:
            if kind in mouse_press:
                self.hover_open = False
                handle = self.windowHandle()
                if handle is not None:
                    self._set_search_focus_flag(handle, accepts_focus=True)
                    handle.requestActivate()
                search.setFocus(Qt.FocusReason.MouseFocusReason)
                self.search_cursor_timer.start()
        if owns_target:
            if kind == QEvent.Type.MouseMove and self._mouse_engaged and event.buttons() == Qt.MouseButton.NoButton:
                self._end_departed_search_press(event.globalPosition().toPoint())
                if not self._mouse_engaged:
                    self._schedule_auto_hide()
            if kind in mouse_press:
                self._mouse_engaged = True
                self._cancel_auto_hide()
            elif kind in mouse_end:
                self._mouse_engaged = False
                self._schedule_auto_hide()
            elif watched is not self and watched.isWindow():
                if kind in (QEvent.Type.Enter, QEvent.Type.Show):
                    self._cancel_auto_hide()
                elif kind in (QEvent.Type.Leave, QEvent.Type.Hide):
                    if kind == QEvent.Type.Hide:
                        self._mouse_engaged = False
                    self._schedule_auto_hide(exclude=watched)
        elif kind in mouse_press and not self._interaction_active(event.globalPosition().toPoint()):
            # Qt only sends clicks received by this application. Leave the event with its original target.
            self.collapse()
        return False

    def _interaction_active(self, cursor, exclude=None):
        if self._contains_pointer(cursor) or self._mouse_engaged or self.tab.origin is not None:
            return True
        for widget in (QApplication.activePopupWidget(), QApplication.activeModalWidget(), QWidget.mouseGrabber()):
            if widget is not exclude and self._owns_widget(widget):
                return True
        return any(window is not self and window is not exclude and window.isVisible()
                   and window.frameGeometry().contains(cursor) and self._owns_widget(window)
                   for window in QApplication.topLevelWidgets())

    def _check_search_cursor(self):
        if not self.isVisible() or self.state != "expanded" or self.pages.currentWidget() is not self.items_page:
            self.search_cursor_timer.stop()
            return
        cursor = QCursor.pos()
        if self._contains_pointer(cursor):
            self._cancel_auto_hide()
            return
        self._end_departed_search_press(cursor)
        # A focused search session also needs to retract if its first
        # observation already finds the pointer outside the expanded window.
        self._layout_departure = None
        self._schedule_auto_hide(cursor=cursor)

    def set_auto_hide_delay(self, delay):
        old_delay = self.options.get("auto_hide_delay", DEFAULTS["auto_hide_delay"])
        self.options["auto_hide_delay"] = delay
        if self._hide_at is not None:
            self._hide_at += (delay - old_delay) / 1000
            self._collapse_on_leave()

    def _cancel_auto_hide(self):
        self._hide_at = None
        self.collapse_timer.stop()

    def _schedule_auto_hide(self, exclude=None, *, cursor=None):
        cursor = QCursor.pos() if cursor is None else cursor
        if self.state == "collapsed" or self._interaction_active(cursor, exclude):
            self._cancel_auto_hide()
            return
        if self._hide_at is None:
            delay = self.options.get("auto_hide_delay", DEFAULTS["auto_hide_delay"])
            self._hide_at = monotonic() + delay / 1000
            self.collapse_timer.start(delay)

    def _collapse_on_leave(self):
        if self._hide_at is None:
            return
        cursor = QCursor.pos()
        if (self.state == "collapsed" or cursor == self._layout_departure
                or self._interaction_active(cursor)):
            self._cancel_auto_hide()
            return
        remaining = self._hide_at - monotonic()
        if remaining > 0:
            self.collapse_timer.start(ceil(remaining * 1000))
            return
        self.collapse()

    def closeEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        self.hotkey.close()
        self.collapse(return_focus=False)
        super().closeEvent(event)
