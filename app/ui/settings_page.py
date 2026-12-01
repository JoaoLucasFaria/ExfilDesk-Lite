"""Application preferences and the scope of future settings sections."""

import sqlite3
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QKeySequenceEdit, QLabel, QMessageBox, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from app.models.game_modes import stored_season
from app.models.pmc_main_goals import main_goals_catalog_available, main_goals_catalog_bytes
from app.services.companion_preferences import RANGES, WINDOW_FIELDS
from app.services.pmc_profile_settings import PMCProfileSettings
from app.ui.scroll_safe_controls import ScrollSafeComboBox, ScrollSafeSpinBox


PLACEMENT_FIELDS = {
    "second_screen": WINDOW_FIELDS,
    "overlay": (*WINDOW_FIELDS, "panel_height"),
}


def request_progress_replacement(parent, transfer, label, report, directory="", *, setup_mode=None):
    path, _ = QFileDialog.getOpenFileName(parent, label, directory, "Progress (*.json)")
    if not path:
        return
    try:
        payload = transfer.read(path)
    except (OSError, ValueError) as error:
        report(f"Could not open progress file. {error}")
        return
    answer = QMessageBox.question(
        parent, label,
        "Replace PvP and PvE progress and any Seasonal profiles listed in the file? "
        "This includes quests and deliveries, My PMC profile and trader levels, Hideout, "
        "inventory and Main Goals. A safety backup will be saved first. "
        "App and Companion preferences will be preserved.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel,
    )
    if answer != QMessageBox.StandardButton.Yes:
        return
    try:
        backup = transfer.replace(payload, setup_mode=setup_mode)
    except (OSError, ValueError, sqlite3.Error) as error:
        report(f"Could not replace progress. {error}")
        return
    return backup


class SettingsPage(QWidget):
    auto_hide_delay_changed = Signal(int)

    def __init__(self, preferences, mode, transfer, on_progress_replaced, clear_cache, *,
                 guide_catalog=None, guide_settings=None, on_guides_changed=None,
                 pmc_catalog_store=None, installed_pmc_catalog=None, main_goals_path=None,
                 download_catalogs=None):
        super().__init__()
        self.preferences = preferences
        self.transfer = transfer
        self.on_progress_replaced = on_progress_replaced
        self.clear_cache = clear_cache
        self.main_goals_path = main_goals_path
        self.controls = {}
        layout = QVBoxLayout(self)
        title = QLabel("Settings")
        title.setProperty("role", "pageTitle")
        layout.addWidget(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(scroll)
        body = QWidget()
        sections = QVBoxLayout(body)
        scroll.setWidget(body)

        companion = self._card("Companion Preferences")
        sections.addWidget(companion)
        companion_layout = QVBoxLayout(companion)
        companion_layout.addWidget(self._note(
            "Save, then use Open Companion in the sidebar to apply changes. Placement is saved separately "
            "for Second Screen and In-Game Overlay. Drag the PMC tab to move the overlay or use its "
            "gear to adjust width, height and opacity. Overlay shortcuts are optional. "
            "Try Ctrl+Shift+F11, or clear the field to disable."
        ))
        groups = QHBoxLayout()
        placement_column = QVBoxLayout()
        interaction_column = QVBoxLayout()
        groups.addLayout(placement_column, 1)
        groups.addLayout(interaction_column, 1)
        companion_layout.addLayout(groups)
        form = self._preference_group(placement_column, "Placement and Size")
        self._choice(form, "display_mode", "Display Mode", (
            ("Second Screen", "second_screen"), ("In-Game Overlay", "overlay"),
        ))
        self.monitor = self._choice(form, "monitor", "Monitor", (("Automatic", ""),))
        self.monitor.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.monitor.setMinimumContentsLength(12)
        self._choice(form, "position", "Position", (("Left", "left"), ("Right", "right")))
        self._number(form, "vertical_position", "Vertical Position", "%", "0% at the top, 100% at the bottom.")
        self._number(form, "panel_width", "Panel Width", " px")
        self._number(form, "panel_height", "Height Limit (Overlay)", "%")
        form = self._preference_group(interaction_column, "Hover and Auto-hide")
        hover = QCheckBox("Open on Hover (Overlay)")
        self.controls["open_on_hover"] = hover
        form.addRow(hover)
        self._number(form, "hover_delay", "Hover Delay (Overlay)", " ms")
        low, high = RANGES["auto_hide_delay"]
        self._choice(form, "auto_hide_delay", "Auto-hide Delay (Overlay)",
                     (("Instant (0.0 s)" if value == 0 else f"{value / 1000:.1f} s", value)
                      for value in range(low, high + 1, 100)))
        form = self._preference_group(interaction_column, "Global Shortcut")
        shortcut = QKeySequenceEdit()
        shortcut.setMinimumWidth(135)
        shortcut.setMaximumSequenceLength(1)
        shortcut.setClearButtonEnabled(True)
        shortcut.setAccessibleName("Keyboard Shortcut")
        self.controls["keyboard_shortcut"] = shortcut
        form.addRow("Keyboard Shortcut (Overlay)", shortcut)

        form = self._preference_group(placement_column, "Panel and Gallery Opacity")
        self._number(form, "background_opacity", "Background Opacity (Overlay)", "%")
        self._number(form, "gallery_background_opacity", "Gallery Background Opacity", "%")

        placement_column.addStretch()
        interaction_column.addStretch()

        actions = QHBoxLayout()
        self.message = self._note("")
        actions.addWidget(self.message, 1)
        self.save_button = QPushButton("Save preferences")
        self.save_button.setProperty("role", "primary")
        self.save_button.clicked.connect(self._save)
        actions.addWidget(self.save_button)
        companion_layout.addLayout(actions)

        if guide_catalog is not None:
            self.guide_catalog = guide_catalog
            self.guide_settings = guide_settings
            self.on_guides_changed = on_guides_changed
            self._add_guide_references(sections)
        data = self._add_data_management(sections)
        self._add_maintenance(data)
        self._add_pmc_management(data)
        if pmc_catalog_store is not None:
            self.pmc_catalog_store = pmc_catalog_store
            self._add_pmc_data(sections, installed_pmc_catalog, download_catalogs)
        mode.currentIndexChanged.connect(lambda: self._show_profile(mode))
        self._show_profile(mode)
        sections.addStretch()
        QApplication.instance().screenAdded.connect(self._update_monitors)
        QApplication.instance().screenRemoved.connect(self._update_monitors)
        self._load()
        self.controls["display_mode"].currentIndexChanged.connect(self._switch_placement)

    @staticmethod
    def _card(title, *, warning=False):
        group = QGroupBox(title)
        group.setProperty("role", "settingsWarning" if warning else "settingsCard")
        return group

    @classmethod
    def _preference_group(cls, column, title):
        card = cls._card(title)
        column.addWidget(card)
        form = QFormLayout(card)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(5)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return form

    @staticmethod
    def _note(text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setProperty("role", "settingsNote")
        return label

    def _add_guide_references(self, sections):
        group = self._card("Guide References")
        layout = QVBoxLayout(group)
        self.guide_source = self._note("")
        self.guide_source.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.guide_source)
        self.guide_actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        layout.addLayout(self.guide_actions)
        for label, action in (
            ("Import Guide Folder", self._import_guides),
            ("Use External Folder", self._choose_external_guides),
            ("Clear External Folder", lambda: self._set_external_guides("")),
        ):
            button = QPushButton(label)
            button.clicked.connect(action)
            self.guide_actions.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        self.guide_actions.addStretch()
        self.guide_message = self._note("")
        self.guide_message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.guide_message)
        self._show_guide_source()
        sections.addWidget(group)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "guide_actions"):
            buttons = [self.guide_actions.itemAt(i).widget() for i in range(self.guide_actions.count() - 1)]
            row_width = sum(button.sizeHint().width() for button in buttons)
            row_width += (len(buttons) - 1) * self.guide_actions.spacing()
            # Allow for the page margins, section padding and scrollbar.
            direction = (QBoxLayout.Direction.LeftToRight
                         if self.width() >= row_width + 80
                         else QBoxLayout.Direction.TopToBottom)
            self.guide_actions.setDirection(direction)

    def _show_guide_source(self):
        label, _ = self.guide_catalog.source()
        self.guide_source.setText(f"Active source: {label}")

    def _choose_external_guides(self):
        folder = QFileDialog.getExistingDirectory(self, "Select External Guide Folder")
        if folder:
            self._set_external_guides(folder)

    def _set_external_guides(self, folder):
        key = "guides/external_folder"
        if folder:
            self.guide_settings.setValue(key, folder)
        else:
            self.guide_settings.remove(key)
        self.guide_settings.sync()
        status = self.guide_settings.status()
        if status != type(status).NoError:
            self.guide_message.setText("Could not save the external folder preference.")
            return
        self.guide_catalog.external = folder
        self.guide_message.clear()
        self._show_guide_source()
        self.on_guides_changed()

    def _import_guides(self):
        folder = QFileDialog.getExistingDirectory(self, "Import Guide Folder")
        if not folder:
            return
        try:
            result = self.guide_catalog.scan(folder)
            summary = f"{len(result.entries)} valid, {result.rejected} rejected."
            if not result.entries:
                self.guide_message.setText(f"{summary} Existing references were kept.")
                return
            if self.guide_catalog.personal is not None:
                answer = QMessageBox.question(
                    self, "Replace Imported Guide Catalog",
                    f"{summary} Replace the current imported catalog with the valid guides?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.guide_message.setText(f"{summary} Import canceled.")
                    return
            self.guide_catalog.import_personal(result)
        except (OSError, ValueError, RuntimeError) as error:
            self.guide_message.setText(f"Import failed. Existing references were kept. {error}")
            return
        self.guide_message.setText(f"{summary} Valid guides imported.")
        self._show_guide_source()
        self.on_guides_changed()

    def _add_pmc_data(self, sections, installed, download_catalogs):
        group = self._card("My PMC Data")
        layout = QVBoxLayout(group)
        if download_catalogs is not None:
            self.catalog_download = QPushButton("Download PMC Catalogs")
            self.catalog_download.clicked.connect(download_catalogs)
            layout.addWidget(self.catalog_download)
            self.catalog_message = self._note("")
            self.catalog_message.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(self.catalog_message)
        layout.addWidget(self._note("Local snapshots are for internal testing. Importing leaves player progress intact."))
        self.pmc_data_status = self._note("")
        self.pmc_data_status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.pmc_data_status)
        self._show_pmc_data(installed)
        self.pmc_data_message = self._note("")
        self.pmc_data_message.setTextFormat(Qt.TextFormat.PlainText)
        button = QPushButton("Import My PMC Snapshot")
        button.clicked.connect(self._import_pmc_snapshot)
        layout.addWidget(button)
        layout.addWidget(self.pmc_data_message)
        if self.main_goals_path is not None:
            status = "Main Goals rules available." if main_goals_catalog_available() else (
                "Main Goals rules are missing. Import an authorized Main Goals catalog to enable this view."
            )
            layout.addWidget(self._note(status))
            rules_button = QPushButton("Import Main Goals Rules")
            rules_button.clicked.connect(self._import_main_goals_rules)
            layout.addWidget(rules_button)
        sections.addWidget(group)

    def _import_main_goals_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Main Goals Rules", "", "Catalog (*.json)")
        if not path:
            return
        try:
            content = main_goals_catalog_bytes(Path(path))
            self.main_goals_path.parent.mkdir(parents=True, exist_ok=True)
            output = QSaveFile(str(self.main_goals_path))
            if not output.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            if output.write(content) != len(content):
                output.cancelWriting()
                raise OSError(output.errorString())
            if not output.commit():
                raise OSError(output.errorString())
        except (OSError, ValueError) as error:
            self.pmc_data_message.setText(f"Main Goals import failed. {error}")
            return
        self.pmc_data_message.setText("Main Goals rules installed. Restart ExfilDesk to use them.")


    def _show_pmc_data(self, installed):
        bundle = installed.bundle
        detail = f"{bundle.snapshot} (revision {bundle.revision}) | Declared origin: {bundle.origin}\n" if bundle else ""
        self.pmc_data_status.setText(detail + installed.integrity)

    def _import_pmc_snapshot(self):
        directory = QFileDialog.getExistingDirectory(self, "Import My PMC Snapshot")
        if not directory:
            return
        try:
            installed = self.pmc_catalog_store.install(directory)
        except (OSError, ValueError, RecursionError) as error:
            self.pmc_data_message.setText(f"Import failed. The existing snapshot was kept. {error}")
            return
        self._show_pmc_data(installed)
        self.pmc_data_message.setText("Snapshot verified and installed. Restart to use it in all views.")

    def _add_maintenance(self, sections):
        group = self._card("Cache Maintenance")
        layout = QVBoxLayout(group)
        layout.addWidget(self._note(
            "Clear downloaded item and quest guide images. They load again on demand. "
            "Catalogs, backups and profiles are kept."
        ))
        self.clear_cache_button = QPushButton("Clear Cache")
        self.clear_cache_button.clicked.connect(self._clear_cache)
        layout.addWidget(self.clear_cache_button)
        self.cache_message = self._note("")
        self.cache_message.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.cache_message)
        layout.addWidget(self._note(
            "Data Integrity and Catalog Updates are informational in this release."
        ))
        sections.addWidget(group)

    def _clear_cache(self):
        answer = QMessageBox.question(
            self, "Clear Cache",
            "Remove downloaded item and quest guide images? Images may be unavailable "
            "offline until downloaded again. Catalogs and progress are kept.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        result = self.clear_cache()
        message = f"Removed {result.removed} cached image(s)."
        if result.failed:
            message += f" Could not clear {len(result.failed)} entry(s). {result.failed[0]}"
        self.cache_message.setText(message)

    def _add_pmc_management(self, sections):
        group = self._card("Reset PMC", warning=True)
        layout = QVBoxLayout(group)
        self.active_profile = self._note("")
        layout.addWidget(self.active_profile)
        layout.addWidget(self._note("Select the PMC profile whose recorded progress you want to clear."))
        controls = QHBoxLayout()
        self.reset_mode = ScrollSafeComboBox()
        self.reset_mode.setAccessibleName("Mode to reset")
        self.reset_mode.addItem("Select a mode", None)
        self.reset_mode.addItem("PvP", "regular")
        self.reset_mode.addItem("PvE", "pve")
        self.reset_mode.addItem("Seasonal PvP", "pvp-season")
        self.reset_button = QPushButton("Reset PMC")
        self.reset_button.setProperty("role", "destructive")
        self.reset_button.setEnabled(False)
        self.reset_mode.currentIndexChanged.connect(self.refresh_reset_target)
        self.reset_button.clicked.connect(self._reset_pmc)
        controls.addWidget(self.reset_mode, 1)
        controls.addWidget(self.reset_button)
        layout.addLayout(controls)
        self.reset_message = self._note("")
        self.reset_message.setTextFormat(Qt.TextFormat.PlainText)
        self.reset_message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.reset_message)
        sections.addWidget(group)

    def refresh_reset_target(self, *_):
        mode = self.reset_mode.currentData()
        if mode == "pvp-season":
            season = stored_season(self.transfer.settings)
            self.reset_button.setEnabled(bool(season and season.active))
            self.reset_message.setText(
                f"Reset target: Seasonal PvP ({season.short_label})." if season and season.active
                else "Identify the current season in the sidebar to reset its Seasonal PvP profile."
            )
        else:
            self.reset_button.setEnabled(mode in ("regular", "pve"))
            self.reset_message.clear()

    def _reset_pmc(self):
        mode = self.reset_mode.currentData()
        if mode is None:
            return
        label = self.reset_mode.currentText()
        if mode == "pvp-season":
            season = stored_season(self.transfer.settings)
            if season is None or not season.active:
                self.refresh_reset_target()
                return
            mode = season.profile_key
            label = f"{label} ({season.short_label})"
        try:
            profile = PMCProfileSettings(self.transfer.progress, self.transfer.settings)
            name = profile.value(f"pmc/{mode}/name", "")
        except sqlite3.Error as error:
            self.reset_message.setText(f"Could not read the {label} profile. {error}")
            return
        character = f"{label} character ({name})" if name else f"{label} character"
        answer = QMessageBox.question(
            self, "Reset PMC progress",
            f"Reset the {character}? This clears its quest progress, quest pins and deliveries, "
            "PMC level, trader levels, Hideout, recorded inventory, quest overrides, Story Quests and "
            "recorded Main Goals outcomes. Your PMC name, faction, tracked goals and desired ending "
            "are kept. A verified backup of recorded progress will be saved first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            backup = self.transfer.reset_mode(mode)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.reset_message.setText(f"Could not reset {label} progress. {error}")
            return
        self.on_progress_replaced()
        self.reset_mode.setCurrentIndex(0)
        self.reset_message.setText(f"{label} PMC reset. Safety backup saved to {backup}"
                                   + self.transfer.normalization_notice())

    def _add_data_management(self, sections):
        group = self._card("Data Management")
        layout = QVBoxLayout(group)
        layout.addWidget(self._note(
            "Export or back up PvP, PvE and recorded Seasonal profiles. Imports and restores replace PvP, PvE and listed seasons "
            "after saving a safety backup. Companion and app preferences stay on this computer."
        ))
        groups = QHBoxLayout()
        self.data_buttons = {}
        for title, actions in (
            ("Export and Backup", (
                ("Export Progress", self._export_progress),
                ("Create Backup", self._create_backup),
            )),
            ("Recovery", (
                ("Import Progress", lambda: self._replace_progress(False)),
                ("Restore Backup", lambda: self._replace_progress(True)),
            )),
        ):
            card = self._card(title)
            groups.addWidget(card, 1)
            buttons = QVBoxLayout(card)
            for label, action in actions:
                button = QPushButton(label)
                button.clicked.connect(action)
                buttons.addWidget(button)
                self.data_buttons[label] = button
        layout.addLayout(groups)
        self.data_message = self._note("")
        self.data_message.setTextFormat(Qt.TextFormat.PlainText)
        self.data_message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.data_message)
        sections.addWidget(group)
        return layout

    def _export_progress(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Progress", "tarkov-progress.json", "Progress (*.json)")
        if not path:
            return
        if not Path(path).suffix:
            path += ".json"
        self._write_progress("Exported progress", self.transfer.export, path)

    def _create_backup(self):
        self._write_progress("Backup saved", self.transfer.create_backup)

    def _write_progress(self, label, operation, *args):
        try:
            result = operation(*args)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.data_message.setText(f"Could not save progress. {error}")
            return
        self.data_message.setText(f"{label} to {result or args[0]}" + self.transfer.normalization_notice())

    def _replace_progress(self, restoring):
        label = "Restore Backup" if restoring else "Import Progress"
        directory = str(self.transfer.backup_directory) if restoring else ""
        backup = request_progress_replacement(self, self.transfer, label, self.data_message.setText, directory)
        if backup is None:
            return
        self.on_progress_replaced()
        self.data_message.setText(f"Progress replaced. Safety backup saved to {backup}"
                                  + self.transfer.normalization_notice())

    def _show_profile(self, mode):
        self.active_profile.setText(f"Active profile | {mode.currentText()}")

    def _choice(self, form, key, label, choices):
        field = ScrollSafeComboBox()
        for text, value in choices:
            field.addItem(text, value)
        self.controls[key] = field
        form.addRow(label, field)
        return field

    def _number(self, form, key, label, suffix, hint=""):
        field = ScrollSafeSpinBox()
        field.setRange(*RANGES[key])
        field.setSuffix(suffix)
        if hint:
            field.setToolTip(hint)
        self.controls[key] = field
        form.addRow(label, field)

    def _update_monitors(self, *_):
        selected = self.monitor.currentData() or ""
        self.monitor.clear()
        self.monitor.addItem("Automatic", "")
        for index, screen in enumerate(QApplication.screens(), 1):
            name = screen.name()
            if name and self.monitor.findData(name) < 0:
                self.monitor.addItem(f"{index} - {name}", name)
        self._select_monitor(selected)

    def _select_monitor(self, name):
        if self.monitor.findData(name) < 0:
            self.monitor.addItem(f"Unavailable - {name}", name)
        self.monitor.setCurrentIndex(self.monitor.findData(name))

    def _load(self):
        self.saved = self.preferences.load()
        overlay = self.preferences.overlay_options()
        self._placement_saved = {
            "second_screen": {key: self.saved[key] for key in WINDOW_FIELDS},
            "overlay": {key: overlay[key] for key in PLACEMENT_FIELDS["overlay"]},
        }
        self._placements = {mode: values.copy() for mode, values in self._placement_saved.items()}
        self._placement_mode = self.saved["display_mode"]
        self._update_monitors()
        self._fill(self.saved)
        self._show_placement()

    def _fill(self, values):
        for key, value in values.items():
            field = self.controls[key]
            if key == "monitor":
                self._select_monitor(value)
            elif isinstance(field, QComboBox):
                field.setCurrentIndex(field.findData(value))
            elif isinstance(field, QSpinBox):
                field.setValue(value)
            elif isinstance(field, QCheckBox):
                field.setChecked(value)
            else:
                field.setKeySequence(QKeySequence.fromString(value, QKeySequence.SequenceFormat.PortableText))

    def _values(self, keys):
        values = {}
        for key in keys:
            field = self.controls[key]
            if isinstance(field, QComboBox):
                values[key] = field.currentData()
            elif isinstance(field, QSpinBox):
                values[key] = field.value()
            elif isinstance(field, QCheckBox):
                values[key] = field.isChecked()
            else:
                values[key] = field.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        return values

    def _show_placement(self):
        self._fill({"panel_height": self._placements["overlay"]["panel_height"]}
                   | self._placements[self._placement_mode])
        self.controls["panel_height"].setEnabled(self._placement_mode == "overlay")

    def _remember_placement(self):
        self._placements[self._placement_mode] = self._values(PLACEMENT_FIELDS[self._placement_mode])

    def _switch_placement(self, *_):
        self._remember_placement()
        self._placement_mode = self.controls["display_mode"].currentData()
        self._show_placement()

    def reflect_overlay_changes(self, changes):
        """Update untouched fields while retaining explicit unsaved Settings edits."""
        self._remember_placement()
        placement = self._placements["overlay"]
        baseline = self._placement_saved["overlay"]
        for key, value in changes.items():
            if key.startswith("overlay/"):
                field = key.removeprefix("overlay/")
                if field not in PLACEMENT_FIELDS["overlay"]:
                    continue
                if placement[field] == baseline[field]:
                    placement[field] = value
                    if self._placement_mode == "overlay" or field == "panel_height":
                        self._fill({field: value})
                baseline[field] = value
            else:
                if self._values((key,))[key] == self.saved[key]:
                    self._fill({key: value})
                self.saved[key] = value

    def _save(self):
        self._remember_placement()
        values = self._values(key for key in self.controls if key not in PLACEMENT_FIELDS["overlay"])
        changes = {key: value for key, value in values.items() if value != self.saved[key]}
        for mode, placement in self._placements.items():
            group = "overlay/" if mode == "overlay" else ""
            changes.update({
                group + key: value for key, value in placement.items()
                if value != self._placement_saved[mode][key]
            })
        try:
            self.preferences.save(changes)
        except OSError as error:
            self.message.setText(str(error))
            return
        self.saved = self.preferences.load()
        self._placement_saved = {mode: values.copy() for mode, values in self._placements.items()}
        self.message.setText("Preferences saved.")
        if "auto_hide_delay" in changes:
            self.auto_hide_delay_changed.emit(self.saved["auto_hide_delay"])
