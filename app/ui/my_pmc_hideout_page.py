"""The My PMC Hideout tab and its manual station controls."""
from datetime import datetime, timezone
from html import escape
import sqlite3

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSplitter, QStyle, QTextBrowser,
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


class MyPMCHideoutPage(QWidget):
    levels_changed = Signal(str)

    def __init__(self, progress, catalog, item_names, quest_name=None):
        super().__init__()
        self.progress = progress
        self.catalog = catalog
        self.item_names = item_names
        self.quest_name = quest_name or (lambda quest_id: quest_id)
        self.mode = "regular"
        self.trader_levels = {}
        self.pmc_level = None
        self.levels = {}
        self.records = None
        self.planner = HideoutPlanner([])
        self.selected_by_mode = {}
        self.placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon)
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
        self.initialize_button = QPushButton("Initialize Unbuilt Stations")
        self.initialize_button.clicked.connect(self._initialize_levels)
        pane.addWidget(self.initialize_button)

        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details_max_height = self.details.maximumHeight()
        pane.addWidget(self.details, 1)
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
            self.levels = self.progress.get_hideout_levels(self.mode)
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
        self.reload_button.setEnabled(self.catalog is not None and status not in ("loading", "refreshing"))
        metadata = self.catalog.metadata(self.mode) if self.catalog is not None else {}
        error = self.catalog.error(self.mode) if self.catalog is not None else ""
        parts = [mode]
        if self.records:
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
        self.details.setMaximumHeight(self.details_max_height if selected else 155)
        self.initialize_button.setVisible(bool(self.grid.cards) and not self.levels
                                          and bool(self.planner.initial_zero_stations()))
        if not selected:
            self._show_overview()
            return

        plan = self.planner.plan(station_id, self.levels)
        self.detail_title.setText(self.planner.station_name(station_id))
        current = "Not recorded" if plan.current_level is None else f"Level {plan.current_level}"
        self.detail_level.setText(f"{current} / Max {plan.maximum_level}")
        self.detail_icon.setPixmap(self._icon(self.grid.cards[station_id].icon_url).pixmap(48, 48))
        self.level_choice.addItem("Not recorded", None)
        for level in self.planner.allowed_levels(station_id):
            self.level_choice.addItem(f"Level {level}", level)
        self.level_choice.setCurrentIndex(max(0, self.level_choice.findData(plan.current_level)))

        parts = []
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
            parts.extend(self._upgrade_details(station_id, plan.next_upgrade, readiness))
        elif plan.remaining == ():
            parts.append("<p>Maximum published level reached.</p>")
        self.details.setHtml("".join(parts))

    def _show_overview(self):
        self.detail_title.setText("Hideout Overview")
        if not self.grid.cards:
            self.detail_level.setText("")
            self.details.setPlainText("Refresh Hideout Data to download this mode's station catalog.")
            return
        levels = [self.levels.get(station_id) for station_id in self.grid.cards]
        self.detail_level.setText(f"{len(levels)} stations")
        self.details.setHtml(
            f"<p><b>{sum(level is not None for level in levels)}</b> recorded<br>"
            f"<b>{levels.count(0)}</b> unbuilt<br><b>{levels.count(None)}</b> not recorded</p>"
            "<p>Select a station to see its next upgrade. Use the card controls to correct a recorded level.</p>"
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

    def _upgrade_details(self, station_id, upgrade, readiness):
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
        parts.extend(self._materials(upgrade["items"]))
        dependents = self.planner.downstream(station_id, level, self.levels)
        if dependents:
            parts.extend(("<h4>Upgrades that require this level</h4>",
                          _bullets(f"{self.planner.station_name(dep)} level {tier}" for dep, tier in dependents)))
        return parts

    def _materials(self, materials):
        parts = ["<h4>Listed materials</h4>"]
        if not materials:
            return parts + ["<p>No materials listed.</p>"]
        names = self.item_names({row["id"] for row in materials})
        parts.append("<table cellspacing='6'><tr><th>Item</th><th>Qty</th><th>Found in Raid</th></tr>")
        for row in materials:
            item_id = row["id"]
            name = names.get(item_id) or row.get("name") or "Unknown item"
            fir = {True: "Required", False: "Not required"}.get(row.get("found_in_raid"), "Verify")
            parts.append(f"<tr><td>{escape(name)}<br><small>{escape(item_id)}</small></td>"
                         f"<td>{row['count']:g}</td><td>{fir}</td></tr>")
        parts.append("</table>")
        return parts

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
        if station_id not in self.grid.cards or level == self.levels.get(station_id):
            return
        if level is not None:
            if level not in self.planner.allowed_levels(station_id):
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
        station_ids = self.planner.initial_zero_stations()
        if self.levels or not self.grid.cards or not station_ids:
            return
        eligible = set(station_ids)
        review = ", ".join(sorted(self.planner.station_name(station_id)
                                  for station_id in self.grid.cards if station_id not in eligible))
        notes = (f"Review these stations separately: {review}.",) if review else ()
        if not self._confirm(
            "Initialize unbuilt stations",
            f"Record level 0 for {len(station_ids)} stations? "
            "Choose Yes only if those stations are unbuilt in the game.",
            notes,
        ):
            return
        if (mode != self.mode or not self.grid.cards or station_ids != self.planner.initial_zero_stations()):
            return
        try:
            self.progress.initialize_hideout_levels(mode, station_ids)
        except (sqlite3.Error, ValueError):
            self.message.setText("Could not initialize station levels.")
            return
        self._reload()
        self.message.setText("Unbuilt stations initialized.")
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
            level is not None and level not in self.planner.allowed_levels(station_id)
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
