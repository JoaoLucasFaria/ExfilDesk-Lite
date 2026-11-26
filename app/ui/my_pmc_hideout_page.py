"""The My PMC Hideout tab and its manual station controls."""
from datetime import datetime, timezone
from html import escape
import sqlite3

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStyle, QToolButton,
    QVBoxLayout, QWidget,
)

from app.models.pmc_hideout import HideoutPlanner, _station_condition
from app.models.pmc_special_rules import read_prerequisite_groups
from app.models.pmc_trader_levels import trader_name
from app.services.hideout_station_icons import HideoutStationIcons
from app.ui.hideout_station_grid import HideoutStationGrid


def _bullets(rows):
    return "<ul>" + "".join(f"<li>{escape(row)}</li>" for row in rows) + "</ul>"


def _published_rows(other, kind):
    rows = other.get(kind)
    return rows if isinstance(rows, list) else ()


def _duration(seconds):
    if seconds is None:
        return "Unknown"
    if seconds == 0:
        return "Instant"
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return " ".join(f"{value} {unit}" for value, unit in ((hours, "h"), (minutes, "min"), (seconds, "s"))
                    if value)


class MaterialCard(QToolButton):
    """Keep long names on one line while retaining the full name in the tooltip."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        margins = self.layout().contentsMargins()
        available = self.width() - margins.left() - margins.right() - self.thumbnail.width() - self.layout().spacing()
        self.item_name.setText(self.item_name.fontMetrics().elidedText(
            self.toolTip(), Qt.TextElideMode.ElideRight, max(0, available)
        ))


class MyPMCHideoutPage(QWidget):
    levels_changed = Signal(str)
    item_requested = Signal(str, str)

    def __init__(self, progress, catalog, item_names, quest_name=None, *, progress_transfer=None, item_thumbnails=None):
        super().__init__()
        self.progress = progress
        self.progress_transfer = progress_transfer
        self.catalog = catalog
        self.item_names = item_names
        self.item_thumbnails = item_thumbnails
        self.material_cards = []
        self._material_rows = ()
        self._material_timer = QTimer(self)
        self._material_timer.setSingleShot(True)
        self._material_timer.timeout.connect(self._load_material_icons)
        if item_thumbnails is not None:
            item_thumbnails.updated.connect(self._material_icon_updated)
            item_thumbnails.settled.connect(self._schedule_material_icons)
        self.quest_name = quest_name or (lambda quest_id: quest_id)
        self.mode = "regular"
        self.trader_levels = {}
        self.pmc_level = None
        self.levels = {}
        self.records = None
        self.planner = HideoutPlanner([])
        self.selected_by_mode = {}
        self.placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
        self.material_placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        self.icons = None
        if catalog is not None:
            self.icons = HideoutStationIcons(catalog.cache_dir / "hideout_icons",
                                             getattr(catalog.api, "network", None), self)
            self.icons.updated.connect(self._icon_updated)

        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        self.snapshot = QLabel()
        self.snapshot.setWordWrap(True)
        header.addWidget(self.snapshot, 1)
        self.reload_button = QPushButton("Refresh Hideout Data")
        self.reload_button.setEnabled(catalog is not None)
        self.reload_button.clicked.connect(self._request_refresh)
        header.addWidget(self.reload_button)
        layout.addLayout(header)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.grid = HideoutStationGrid()
        self.grid.station_selected.connect(self._select_station)
        self.grid.station_adjusted.connect(self._step_level)
        self.grid.visible_cards_changed.connect(self._load_visible_icons)
        self.splitter.addWidget(self.grid)

        details_panel = QWidget()
        details_panel.setMinimumWidth(238)
        pane = QVBoxLayout(details_panel)
        pane.setContentsMargins(6, 0, 0, 0)
        detail_header = QHBoxLayout()
        self.detail_icon = QLabel()
        self.detail_icon.setFixedSize(48, 48)
        self.detail_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail_header.addWidget(self.detail_icon)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.detail_title = QLabel()
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        self.detail_title.setWordWrap(True)
        self.detail_title.setStyleSheet("font-size: 17px; font-weight: bold;")
        self.detail_level = QLabel()
        titles.addWidget(self.detail_title)
        titles.addWidget(self.detail_level)
        detail_header.addLayout(titles, 1)
        self.overview_button = QPushButton("Overview")
        self.overview_button.clicked.connect(self._clear_selection)
        detail_header.addWidget(self.overview_button)
        pane.addLayout(detail_header)
        self.initialize_button = QPushButton("Convert Unrecorded Levels to 0")
        self.initialize_button.clicked.connect(self._initialize_levels)
        pane.addWidget(self.initialize_button)

        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.details_max_height = self.detail_scroll.maximumHeight()
        self.detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(8, 4, 8, 4)
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.RichText)
        self.details.setWordWrap(True)
        content_layout.addWidget(self.details)
        self.materials_panel = QWidget()
        self.materials_layout = QVBoxLayout(self.materials_panel)
        self.materials_layout.setContentsMargins(0, 0, 0, 0)
        self.materials_layout.setSpacing(4)
        self.materials_heading = QLabel("<b>Listed materials</b>")
        self.materials_layout.addWidget(self.materials_heading)
        self.empty_materials = QLabel("No materials listed.")
        self.materials_layout.addWidget(self.empty_materials)
        content_layout.addWidget(self.materials_panel)
        self.downstream_details = QLabel()
        self.downstream_details.setTextFormat(Qt.TextFormat.RichText)
        self.downstream_details.setWordWrap(True)
        content_layout.addWidget(self.downstream_details)
        content_layout.addStretch()
        self.detail_scroll.setWidget(content)
        pane.addWidget(self.detail_scroll, 1)
        self.level_controls = QWidget()
        controls = QHBoxLayout(self.level_controls)
        controls.setContentsMargins(0, 0, 0, 0)
        self.level_choice = QComboBox()
        self.level_choice.setAccessibleName("Current station level")
        controls.addWidget(self.level_choice, 1)
        self.set_level_button = QPushButton("Set Current Level")
        self.set_level_button.setToolTip("Manually correct the station level recorded in your profile.")
        self.set_level_button.clicked.connect(self._set_current_level)
        controls.addWidget(self.set_level_button)
        pane.addWidget(self.level_controls)
        self.complete_button = QPushButton("Mark Upgrade Completed")
        self.complete_button.setToolTip("Record construction already completed in the game.")
        self.complete_button.clicked.connect(self._complete_upgrade)
        pane.addWidget(self.complete_button)
        self.completion_note = QLabel()
        self.completion_note.setTextFormat(Qt.TextFormat.PlainText)
        self.completion_note.setWordWrap(True)
        pane.addWidget(self.completion_note)
        self.message = QLabel()
        self.message.setWordWrap(True)
        pane.addWidget(self.message)
        self.overview_space = QWidget()
        pane.addWidget(self.overview_space, 1)
        self.splitter.addWidget(details_panel)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([640, 340])
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter, 1)
        self._show_details()

    def show_profile(self, mode, trader_levels, pmc_level):
        self.mode = mode
        self.trader_levels = trader_levels
        self.pmc_level = pmc_level
        self.message.clear()
        if self.catalog is not None:
            self.catalog.ensure(mode, self._reload)
        self._reload()

    def _request_refresh(self):
        if self.catalog is not None:
            self.icons.retry_failures()
            self.grid.schedule_icons()
            self.catalog.ensure(self.mode, self._reload, force=True)
            self._reload()

    def _reload(self):
        records = self.catalog.stations(self.mode) if self.catalog is not None else []
        changed = records is not self.records
        if changed:
            self.records = records
            self.planner = HideoutPlanner(records)
        self._show_snapshot_status()
        try:
            self.levels = self.progress.get_hideout_levels(self.mode, station_ids=self.planner.stations)
        except sqlite3.Error:
            self.levels = {}
            self.message.setText("Could not read station progress.")
            self.grid.set_stations(())
            self._show_details()
            return

        if changed or len(self.grid.cards) != len(self.planner.stations):
            entries = sorted(self.planner.stations.items(),
                             key=lambda pair: self.planner.station_name(pair[0]).casefold())
            old_urls = {station_id: card.icon_url for station_id, card in self.grid.cards.items()}
            self.grid.set_stations(tuple(
                (station_id, self.planner.station_name(station_id), record.get("icon_url", ""))
                for station_id, record in entries
            ))
            for station_id, card in self.grid.cards.items():
                if old_urls.get(station_id) != card.icon_url:
                    card.icon_button.setIcon(self.placeholder)
        for station_id, card in self.grid.cards.items():
            level = self.levels.get(station_id)
            planner = self.planner
            card.set_level(level, planner.allowed_levels(station_id)[-1],
                           planner.adjacent_level(station_id, level, -1),
                           planner.adjacent_level(station_id, level, 1))
        self._show_details()

    def _icon(self, url):
        icon = self.icons.icon(url) if self.icons is not None else self.placeholder
        return self.placeholder if icon.isNull() else icon

    def _load_visible_icons(self):
        for card in self.grid.visible_cards():
            card.icon_button.setIcon(self._icon(card.icon_url))

    def _icon_updated(self, url):
        icon = self._icon(url)
        for card in self.grid.cards.values():
            if card.icon_url == url:
                card.icon_button.setIcon(icon)
        station_id = self._selected()
        if station_id is not None and self.grid.cards[station_id].icon_url == url:
            self.detail_icon.setPixmap(icon.pixmap(48, 48))

    def _show_snapshot_status(self):
        mode = "PvE" if self.mode == "pve" else "PvP"
        status = self.catalog.status(self.mode) if self.catalog is not None else "empty"
        metadata = self.catalog.metadata(self.mode) if self.catalog is not None else {}
        installed = metadata.get("installed_snapshot")
        self.reload_button.setEnabled(
            self.catalog is not None and not installed and status not in ("loading", "refreshing")
        )
        self.reload_button.setToolTip("Import a newer snapshot in Settings." if installed else "")
        error = self.catalog.error(self.mode) if self.catalog is not None else ""
        parts = [mode]
        if self.records and installed:
            parts.append(f"Installed snapshot: {installed} (revision {metadata['installed_revision']})")
            self.snapshot.setToolTip("Import a newer snapshot in Settings.")
        elif self.records:
            stamp = datetime.fromtimestamp(metadata["fetched_at"], timezone.utc)
            parts.append(f"Snapshot downloaded {stamp:%Y-%m-%d %H:%M UTC}")
            if status == "refreshing":
                parts.append("Refreshing")
            if self.catalog.is_stale(self.mode) or status == "stale":
                parts.append("Cached snapshot may be outdated")
            source = metadata.get("source", "Legacy local cache")
            if source.startswith("https://json.tarkov.dev/"):
                parts.append("Tarkov.dev")
            elif source.startswith("https://api.tarkov-stammtisch.de/"):
                parts.append("Tarkov Stammtisch mirror")
            else:
                parts.append("Legacy local cache")
            self.snapshot.setToolTip(f"{source}\nRevision: {metadata.get('revision', 'Unknown')}")
        else:
            self.snapshot.setToolTip("")
            parts.append("Loading Hideout data" if status == "loading" else "No offline Hideout snapshot")
        if error:
            parts.append(error)
        self.snapshot.setText(" · ".join(parts))

    def _selected(self):
        station_id = self.selected_by_mode.get(self.mode)
        return station_id if station_id in self.grid.cards else None

    def _select_station(self, station_id):
        self.selected_by_mode[self.mode] = station_id
        self.message.clear()
        self._show_details()
        self.detail_scroll.verticalScrollBar().setValue(0)

    def _clear_selection(self):
        self.selected_by_mode.pop(self.mode, None)
        self.message.clear()
        self._show_details()

    def _show_details(self, *_):
        station_id = self._selected()
        selected = station_id is not None
        for key, card in self.grid.cards.items():
            card.set_selected(key == station_id)
        self.level_choice.clear()
        self.level_choice.setEnabled(selected)
        self.set_level_button.setEnabled(selected)
        self.level_controls.setVisible(selected)
        self.complete_button.setEnabled(False)
        self.complete_button.setVisible(selected)
        self.completion_note.hide()
        self.overview_button.setVisible(selected)
        self.detail_icon.setVisible(selected)
        self.overview_space.setVisible(not selected)
        self.detail_scroll.setMaximumHeight(self.details_max_height if selected else 155)
        self.initialize_button.setVisible(not selected and self.progress_transfer is not None
                                          and bool(self.grid.cards.keys() - self.levels.keys()))
        self.downstream_details.hide()
        if not selected:
            self._show_materials(None)
            self._show_overview()
            return

        plan = self.planner.plan(station_id, self.levels)
        self.detail_title.setText(self.planner.station_name(station_id))
        current = {None: "Confirm level", 0: "Level 0 (Not built)"}.get(
            plan.current_level, f"Level {plan.current_level}"
        )
        self.detail_level.setText(f"{current} / Max {plan.maximum_level}")
        self.detail_icon.setPixmap(self._icon(self.grid.cards[station_id].icon_url).pixmap(48, 48))
        for level in self.planner.allowed_levels(station_id):
            self.level_choice.addItem(f"Level {level}" if level else "Level 0 (Not built)", level)
        self.level_choice.setCurrentIndex(self.level_choice.findData(plan.current_level))

        parts = []
        materials = None
        if plan.level_issue:
            parts.append(f"<p>{escape(plan.level_issue)}</p>")
        if plan.next_upgrade is not None:
            readiness = self._evaluate_upgrade(plan.next_upgrade)
            self.complete_button.setEnabled(not readiness.blocked)
            if readiness.blocked:
                self.completion_note.setText(f"Completion blocked. {readiness.blocked[0]}")
                self.completion_note.show()
            elif readiness.verify:
                self.completion_note.setText("Some requirements need verification. Confirmation required.")
                self.completion_note.show()
            upgrade = plan.next_upgrade
            parts.extend(self._upgrade_details(upgrade, readiness))
            materials = upgrade["items"]
            dependents = self.planner.downstream(station_id, upgrade["level"], self.levels)
            if dependents:
                self.downstream_details.setText(
                    "<h4>Upgrades that require this level</h4>"
                    + _bullets(f"{self.planner.station_name(dep)} level {tier}" for dep, tier in dependents)
                )
                self.downstream_details.show()
        elif plan.remaining == ():
            parts.append("<p>Maximum published level reached.</p>")
        self.details.setText("".join(parts))
        self._show_materials(materials)

    def _show_overview(self):
        self.detail_title.setText("Hideout Overview")
        if not self.grid.cards:
            self.detail_level.setText("")
            self.details.setText("Refresh Hideout Data to download this mode's station catalog.")
            return
        levels = [self.levels.get(station_id) for station_id in self.grid.cards]
        self.detail_level.setText(f"{len(levels)} stations")
        built = sum(level is not None and level > 0 for level in levels)
        unknown = levels.count(None)
        pending = f"<br><b>{unknown}</b> awaiting confirmation" if unknown else ""
        self.details.setText(
            f"<p><b>{built}</b> built<br><b>{levels.count(0)}</b> not built{pending}</p>"
            "<p>Select a station to see its next upgrade or correct its level.</p>"
        )

    def _requirement_inputs(self, upgrades):
        statuses = None
        if any(upgrade.get("other", {}).get("task") for upgrade in upgrades):
            try:
                statuses = self.progress.get_quest_statuses(self.mode)
            except sqlite3.Error:
                pass
        return {"pmc_level": self.pmc_level, "quest_statuses": statuses}

    def _evaluate_upgrade(self, upgrade):
        return self.planner.evaluate(upgrade, self.levels, self.trader_levels,
                                     **self._requirement_inputs((upgrade,)))

    def _upgrade_details(self, upgrade, readiness):
        level = upgrade["level"]
        label = {"met": "Known requirements met", "blocked": "Blocked", "verify": "Verify"}[readiness.status]
        parts = [f"<h3>Next upgrade: Level {level}</h3><p>{label} · Build time: {_duration(upgrade.get('construction_time'))}</p>"]
        parts.append("<p>Material ownership is untracked.</p>")
        other = upgrade.get("other", {})
        rows = []
        for raw in _published_rows(other, "station"):
            dep, minimum = _station_condition(raw)
            if dep is not None and minimum is not None:
                rows.append(f"{self.planner.station_name(dep)} level {minimum}")
        for raw in _published_rows(other, "trader"):
            if isinstance(raw, dict):
                trader = trader_name(raw.get("trader")) or "Unknown trader"
                target = raw.get("value", raw.get("level"))
                rows.append(f"{trader} {raw.get('compareMethod', '>=')} {target} "
                            f"({raw.get('requirementType', raw.get('kind', 'loyalty'))})")
        for raw in _published_rows(other, "skill"):
            if isinstance(raw, dict):
                rows.append(f"{raw.get('skill', 'Unknown skill')} skill level {raw.get('level', 'Unknown')}")
        if "pmc_level" in other:
            rows.append(f"PMC level {other['pmc_level']}")
        tasks, _, _ = read_prerequisite_groups({"taskRequirements": other.get("task", [])}, {})
        for task in tasks:
            states = " or ".join(sorted(task.statuses))
            rows.append(f"{self.quest_name(task.quest_id)} ({states})")
        if rows:
            parts.extend(("<h4>Published prerequisites</h4>", _bullets(rows)))
        for heading, messages in (("Blockers", readiness.blocked), ("Needs verification", readiness.verify)):
            if messages:
                parts.extend((f"<h4>{heading}</h4>", _bullets(messages)))
        return parts

    def _show_materials(self, materials):
        self.materials_panel.setVisible(materials is not None)
        self.empty_materials.setVisible(not materials)
        names = self.item_names({row["id"] for row in materials}) if materials else {}
        rows = tuple(
            (row["id"], names.get(row["id"]) or row.get("name") or "Unknown item",
             row["count"], row.get("found_in_raid"))
            for row in materials or ()
        )
        if rows != self._material_rows:
            self._material_rows = rows
            for card in self.material_cards:
                self.materials_layout.removeWidget(card)
                card.hide()
                card.deleteLater()
            self.material_cards = [self._make_material_card(*row) for row in rows]
            for card in self.material_cards:
                self.materials_layout.addWidget(card)
        self._schedule_material_icons()

    def _make_material_card(self, item_id, name, count, found_in_raid):
        card = MaterialCard()
        card.setObjectName("HideoutMaterial")
        card.setStyleSheet("""
            QToolButton#HideoutMaterial {
                background: #1b252b; border: 1px solid #344148; border-radius: 5px;
            }
            QToolButton#HideoutMaterial:hover, QToolButton#HideoutMaterial:focus {
                border-color: #91ad82;
            }
            QToolButton#HideoutMaterial QLabel { background: transparent; }
        """)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        card.setToolTip(name)
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        card.clicked.connect(lambda: self.item_requested.emit(item_id, name))
        row = QHBoxLayout(card)
        row.setContentsMargins(5, 3, 5, 3)
        row.setSpacing(7)
        card.has_thumbnail = False
        card.thumbnail = QLabel()
        card.thumbnail.setFixedSize(40, 40)
        card.thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.thumbnail.setPixmap(self.material_placeholder.pixmap(22, 22))
        card.thumbnail.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(card.thumbnail)
        labels = QVBoxLayout()
        labels.setSpacing(0)
        card.item_name = QLabel(name)
        card.item_name.setTextFormat(Qt.TextFormat.PlainText)
        card.item_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        card.item_name.setMinimumWidth(0)
        card.item_name.setStyleSheet("font-weight: bold;")
        fir = {True: "Required", False: "Not required"}.get(found_in_raid, "Verify")
        card.requirements = QLabel(f"Qty: {count:g} · FIR: {fir}")
        card.requirements.setWordWrap(True)
        for label in (card.item_name, card.requirements):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            labels.addWidget(label)
        row.addLayout(labels, 1)
        card.setFixedHeight(row.minimumSize().height())
        card.setAccessibleName(f"{name}. {card.requirements.text()}. Open in Items")
        return card

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_material_icons()

    def _schedule_material_icons(self, *_):
        if self.item_thumbnails is not None and self.material_cards and self.isVisible():
            self._material_timer.start()

    def _material_icon_updated(self, url):
        if not url:
            for card in self.material_cards:
                card.has_thumbnail = False
                card.thumbnail.setPixmap(self.material_placeholder.pixmap(22, 22))
        self._schedule_material_icons()

    def _load_material_icons(self):
        if not self.isVisible():
            return
        for card, (item_id, *_) in zip(self.material_cards, self._material_rows):
            if card.has_thumbnail:
                continue
            icon = self.item_thumbnails.request(item_id)
            if not icon.isNull():
                card.has_thumbnail = True
                card.thumbnail.setPixmap(icon.pixmap(40, 40))

    def _confirm(self, title, message, reasons):
        text = "\n".join((message, "", *reasons))
        return QMessageBox.question(
            self, title, text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Yes

    def _set_current_level(self):
        self._set_recorded_level(self._selected(), self.level_choice.currentData())

    def _step_level(self, station_id, direction):
        if station_id in self.grid.cards:
            target = self.planner.adjacent_level(station_id, self.levels.get(station_id), direction)
            if target is not None:
                self._set_recorded_level(station_id, target)

    def _set_recorded_level(self, station_id, level):
        mode = self.mode
        if (station_id not in self.grid.cards or level == self.levels.get(station_id)
                or level not in self.planner.allowed_levels(station_id)):
            return
        tiers = self.planner.stations[station_id]["levels"]
        blockers = self.planner.recorded_level_blockers(
            station_id, level, self.levels, self.trader_levels,
            **self._requirement_inputs(upgrade for upgrade in tiers if upgrade["level"] <= level),
        )
        if blockers and not self._confirm(
            "Confirm current station level",
            "This level conflicts with recorded prerequisites. Set it to match your progress in the game?",
            blockers,
        ):
            return
        if mode == self.mode:
            self._save_level(station_id, level)

    def _initialize_levels(self):
        mode = self.mode
        station_ids = tuple(self.planner.stations)
        missing = self.grid.cards.keys() - self.levels.keys()
        if self.progress_transfer is None or not missing:
            return
        if not self._confirm(
            "Convert unrecorded Hideout levels",
            f"Record level 0 for {len(missing)} unrecorded stations in this mode?",
            ("A progress backup will be saved first. Existing levels will be preserved.",),
        ):
            return
        if mode != self.mode or station_ids != tuple(self.planner.stations):
            return
        try:
            self.progress_transfer.convert_hideout_levels(mode, tuple(sorted(missing)))
        except (OSError, sqlite3.Error, ValueError):
            self.message.setText("Could not convert station levels. Your progress was not changed.")
            return
        self._reload()
        self.message.setText("Unrecorded levels converted. A progress backup was saved.")
        self.levels_changed.emit(mode)

    def _complete_upgrade(self):
        mode, station_id = self.mode, self._selected()
        if station_id is None:
            return
        upgrade = self.planner.plan(station_id, self.levels).next_upgrade
        if upgrade is None:
            return
        readiness = self._evaluate_upgrade(upgrade)
        if readiness.blocked:
            self._show_details()
            return
        if readiness.verify:
            if not self._confirm(
                "Verify upgrade completion",
                "Some requirements could not be verified. Record this upgrade as completed in the game?",
                readiness.verify,
            ):
                return
            if (mode, station_id) != (self.mode, self._selected()):
                return
            if (self.planner.plan(station_id, self.levels).next_upgrade is not upgrade
                    or self._evaluate_upgrade(upgrade) != readiness):
                self._show_details()
                return
        self._save_level(station_id, upgrade["level"])

    def _save_level(self, station_id, level):
        if station_id not in self.planner.stations or (
            level not in self.planner.allowed_levels(station_id)
        ):
            return
        try:
            self.progress.set_hideout_level(self.mode, station_id, level)
        except (sqlite3.Error, ValueError):
            self.message.setText("Could not save the station level.")
            return
        self._reload()
        self.message.setText("Station level saved.")
        self.levels_changed.emit(self.mode)
