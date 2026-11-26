"""Exercise the real Sandbox CLI in a separate Qt process with guarded storage."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


class PmcSandboxTests(unittest.TestCase):
    def test_cli_isolates_progress_and_preferences_then_discards_the_profile(self):
        result = subprocess.run(
            [sys.executable, __file__, "--exercise-sandbox"],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
            capture_output=True, text=True, timeout=40,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def exercise_sandbox():
    from tempfile import TemporaryDirectory
    from unittest.mock import patch

    from PySide6.QtCore import QSettings, QTimer
    from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTreeWidgetItemIterator

    import main
    from app.models.pmc_item_inventory import ItemInventory
    from app.models.pmc_main_goals import GoalState, MainGoalsEvaluator, MainGoalsObservations
    from app.models.pmc_needed_items import NeededItemsProfile
    from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED
    from app.services.progress_manager import ProgressManager, sqlite3
    from app.ui import companion_window, main_window, my_pmc_page
    from app.services.item_hideout_requirements import ItemHideoutRequirements
    from tools.test_pmc_hideout import GENERATOR, ITEM, SECURITY, WORKBENCH, catalog as hideout_fixture

    opener = "5d24b81486f77439c92d6ba8"
    gated = "5d25e46e86f77409453bce7c"
    chemical = "597a0f5686f774273b74f676"
    big_customer = "597a171586f77405ba6887d3"
    old_patterns = "666314a50aa5c7436c00908a"
    collector = "5c51aac186f77432ea65c552"
    rows = [
        {"id": collector, "name": "Collector", "trader": "Fence"},
        {"id": chemical, "name": "Chemical - Part 4", "trader": "Skier"},
        {
            "id": big_customer, "name": "Big Customer", "trader": "Prapor",
            "taskRequirements": [{"task": chemical, "status": ["active"]}],
            "failConditions": [{"type": "taskStatus", "task": chemical, "status": ["complete"]}],
        },
        {"id": opener, "name": "Acquaintance", "trader": "Jaeger"},
        {"id": old_patterns, "name": "Old Patterns", "trader": "Ragman",
         "description": "Published Ragman description.",
         "objectives": [{"id": "bitcoin", "description": "Hand over Physical Bitcoin.", "type": "giveItem",
                         "items": ["59faff1d86f7746c51718c9c"], "count": 15, "foundInRaid": False}]},
        {
            "id": gated, "name": "First Aid", "trader": "Jaeger",
            "objectives": [{"id": "give-medical", "type": "giveItem", "items": [ITEM],
                            "count": 3, "foundInRaid": True}],
            "otherRequirements": [{
                "type": "globalVariable", "variableId": "6a43a01ccc83aceedd35f09c",
                "compareMethod": ">=", "value": 1,
            }],
        },
    ]

    with TemporaryDirectory(prefix="pmc-test-production-") as directory:
        production = Path(directory)
        database = production / "data" / "progress.db"
        preferences = production / "config" / "preferences.ini"
        cache = production / "cache"
        cache.mkdir()
        for mode in ("regular", "pve"):
            (cache / f"tasks_{mode}.json").write_text(json.dumps(rows if mode == "regular" else rows[1:]), encoding="utf-8")
        class FixtureApi:
            def get_json(self, url, callback):
                if url.endswith("_en"):
                    callback({"data": {}}, None)
                else:
                    payload = hideout_fixture(7 if "/pve/" in url else 3)
                    payload["data"][SECURITY].pop("imageLink", None)
                    payload["data"][WORKBENCH]["levels"][1]["taskRequirements"][0]["task"] = opener
                    callback(payload, None)

        hideout_cache = ItemHideoutRequirements(FixtureApi(), cache)
        (cache / "item_names_en.json").write_text(json.dumps({ITEM: "Gas analyzer"}), encoding="utf-8")
        for mode in ("regular", "pve"):
            hideout_cache.ensure(mode, lambda: None)
        progress = ProgressManager(database)
        progress.set_hideout_level("regular", WORKBENCH, 2)
        progress.set_completed("regular", opener, True)
        progress.set_item_inventory("regular", ITEM, ItemInventory(99, 50))
        preferences.parent.mkdir()
        preferences.write_text("[pmc]\nregular\\level=42\n", encoding="utf-8")
        original = {p: p.read_bytes() for p in (database, preferences)}

        roots = []
        failures = []
        connect = sqlite3.connect

        def guarded_connect(path, *args, **kwargs):
            assert roots and Path(path).resolve() == roots[-1] / "data" / "progress.db", path
            return connect(path, *args, **kwargs)

        class GuardedSettings(QSettings):
            def __init__(self, path, *args):
                assert roots and Path(path).resolve() == roots[-1] / "config" / "preferences.ini", path
                super().__init__(path, *args)

        def create_window(*, sandbox_root):
            assert sandbox_root is not None
            root = sandbox_root.resolve()
            assert not root.is_relative_to(production) and not production.is_relative_to(root)
            roots.append(root)
            window = main_window.TarkovWikiLite(sandbox_root=root)

            def run_checks():
                try:
                    pmc = window.pmc_page
                    assert window.stack.currentWidget() is pmc
                    assert "SANDBOX" in window.windowTitle()
                    assert any("PMC SANDBOX" in label.text() for label in window.findChildren(QLabel))
                    assert pmc.level_spin.value() == 1
                    assert window.progress.get_completed_quest_ids("regular") == set()

                    pmc.faction_combo.setCurrentText("BEAR")
                    pmc.level_spin.setValue(50)
                    combo = pmc.trader_combos["Jaeger"]
                    combo.setCurrentIndex(combo.findData(1))
                    pmc.tour_combo.setCurrentIndex(2)
                    pmc.boreas_c1_checkbox.setChecked(True)
                    assert int(pmc.settings.value("pmc/regular/tour_stage")) == 2
                    assert pmc.settings is window.settings
                    assert pmc.settings.value("pmc/regular/faction") == "BEAR"
                    assert int(pmc.settings.value("pmc/regular/level")) == 50
                    assert int(pmc.settings.value("pmc/regular/traders/Jaeger")) == 1
                    assert pmc._story_flags()
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"

                    def mark(qid, status):
                        pmc._focus_quest(qid)
                        tab = pmc.tabs.currentWidget()
                        button = pmc.status_buttons[status]
                        assert button.isEnabled()
                        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                            button.click()
                        assert window.progress.get_state("regular", qid)["status"] == status
                        assert button.isHidden()
                        assert pmc.tabs.currentWidget() is tab
                        if pmc._tables[pmc._lane(pmc.evaluations[qid])] is tab:
                            assert pmc._selected_quest_id == qid
                        else:
                            assert pmc._selected_quest_id is None

                    pmc._focus_quest(gated)
                    pmc.force_available_button.click()
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    assert window.progress.get_quest_statuses("regular") == {}
                    assert pmc.task_tracking_controls.isHidden()
                    assert not pmc.status_buttons[ACTIVE].isHidden()
                    assert "Blocked" in pmc.quest_status_summary.text()
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel) as confirm:
                        pmc.status_buttons[ACTIVE].click()
                        confirm.assert_called_once()
                    assert window.progress.get_quest_statuses("regular") == {}
                    mark(gated, ACTIVE)
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    pmc._focus_quest(gated)
                    assert "differs" in pmc.quest_status_summary.text()
                    reopened = ProgressManager(root / "data" / "progress.db")
                    assert reopened.get_state("regular", gated)["status"] == ACTIVE
                    assert reopened.get_state("pve", gated)["status"] == NOT_STARTED
                    pmc.open_quests_button.click()
                    assert window.quest_recorded_status.text() == "Recorded Status | Active"
                    assert not window.completed_button.isChecked()
                    window.open_page("my_pmc")
                    mark(gated, NOT_STARTED)
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    pmc._focus_quest(gated)
                    pmc.force_unavailable_button.click()
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"
                    pmc.clear_override_button.click()
                    assert gated not in pmc._visible_ids and gated not in pmc._hidden_ids

                    for trader in ("Skier", "Prapor"):
                        combo = pmc.trader_combos[trader]
                        combo.setCurrentIndex(combo.findData(1))
                    assert pmc._lane(pmc.evaluations[big_customer]) == "Upcoming"
                    assert any("Recorded: Not Started" in msg for msg in pmc.evaluations[big_customer].reasons)
                    mark(chemical, ACTIVE)
                    assert pmc._lane(pmc.evaluations[chemical]) == "Available"
                    assert pmc._lane(pmc.evaluations[big_customer]) == "Available"
                    pmc._focus_quest(big_customer)
                    assert "Active [MET]" in pmc.details.toPlainText()
                    mark(chemical, COMPLETED)
                    assert pmc.evaluations[big_customer].state == "needs_review"
                    warnings = " ".join(pmc.evaluations[big_customer].reasons)
                    assert "exclusive branch" in warnings and "Recorded: Completed" in warnings
                    mark(chemical, NOT_STARTED)
                    assert pmc._lane(pmc.evaluations[big_customer]) == "Upcoming"
                    assert not any("exclusive branch" in msg for msg in pmc.evaluations[big_customer].reasons)

                    mark(opener, ACTIVE)
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"
                    mark(opener, FAILED)
                    assert pmc._lane(pmc.evaluations[opener]) == "Failed"
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"
                    mark(opener, COMPLETED)
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    window._save_objective_progress("regular", gated, "give-medical", 2)
                    pmc._focus_quest(gated)
                    assert "Recorded progress: 2" in pmc.details.toPlainText()
                    assert pmc.details.isReadOnly()
                    mark(gated, COMPLETED)
                    assert pmc._lane(pmc.evaluations[gated]) == "Completed"
                    assert pmc.count_labels["completed"].text() == "2"
                    assert not any(need.objective_id == "give-medical"
                                   for need in pmc._build_needed_report()[0].for_item(ITEM).sources)
                    pmc.open_quests_button.click()
                    assert window.completed_button.isChecked()
                    assert window.quest_recorded_status.text() == "Recorded Status | Completed"
                    reopened = ProgressManager(root / "data" / "progress.db")
                    assert reopened.get_state("regular", gated)["status"] == COMPLETED
                    assert reopened.get_state("pve", gated)["status"] == NOT_STARTED
                    window.open_page("my_pmc")
                    mark(gated, ACTIVE)
                    assert window.progress.get_quest_objective_progress("regular", gated) == {"give-medical": 2}
                    assert any(need.objective_id == "give-medical"
                               for need in pmc._build_needed_report()[0].for_item(ITEM).sources)
                    mark(gated, NOT_STARTED)
                    assert window.progress.get_quest_objective_progress("regular", gated) == {"give-medical": 2}
                    window._save_objective_progress("regular", gated, "give-medical", 0)
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    window.mode.setCurrentIndex(window.mode.findData("pve"))
                    assert not pmc.boreas_c1_checkbox.isChecked()
                    assert pmc._tour_stage() == 0
                    assert window.progress.get_quest_statuses("pve") == {}
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"
                    window.mode.setCurrentIndex(window.mode.findData("regular"))
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"

                    assert pmc._tour_stage() == 2
                    hideout = pmc.hideout
                    assert hideout.catalog is window.items_page.hideout_requirements
                    pmc.sections.setCurrentWidget(hideout)
                    assert len(hideout.grid.cards) == 5
                    assert window.progress.get_hideout_levels("regular") == {}

                    def station(station_id):
                        hideout.grid.cards[station_id].icon_button.click()

                    def set_level(level):
                        hideout.level_choice.setCurrentIndex(hideout.level_choice.findData(level))
                        hideout.set_level_button.click()

                    station(WORKBENCH)
                    assert not hideout.complete_button.isEnabled()
                    assert hideout.level_choice.findData(3) == -1
                    workbench_card = hideout.grid.cards[WORKBENCH]
                    assert workbench_card.level_note.text() == "Not built"
                    assert workbench_card.level_label.text() == "0 / 2"
                    assert not workbench_card.minus_button.isEnabled()
                    assert hideout.grid.cards[WORKBENCH] is workbench_card
                    text = hideout.details.text()
                    assert "Requires Security level 1" in text
                    material, = hideout.material_cards
                    assert material.item_name.text() == "Gas analyzer"
                    assert material.requirements.text().endswith("FIR: Required")
                    assert ITEM not in text + material.toolTip()
                    material.click()
                    assert window.stack.currentWidget() is window.items_page
                    assert window.items_page.browser.selected_item_id == ITEM
                    assert window.progress.get_hideout_levels("regular") == {}
                    window.open_page("my_pmc")
                    assert window._hideout_item_names({ITEM}) == {ITEM: "Gas analyzer"}
                    assert "Blocked" in text
                    assert not hideout.complete_button.isEnabled()
                    station(SECURITY)
                    hideout.complete_button.click()
                    station(WORKBENCH)
                    assert "Known requirements met" in hideout.details.text()
                    hideout.complete_button.click()
                    assert window.progress.get_hideout_levels("regular")[WORKBENCH] == 1

                    mechanic = pmc.trader_combos["Mechanic"]
                    mechanic.setCurrentIndex(mechanic.findData(1))
                    assert not hideout.complete_button.isEnabled()
                    assert "Mechanic LL2" in hideout.completion_note.text()
                    mechanic.setCurrentIndex(mechanic.findData(2))
                    assert hideout.complete_button.isEnabled()
                    assert "Confirmation required" in hideout.completion_note.text()
                    mark(opener, ACTIVE)
                    assert not hideout.complete_button.isEnabled()
                    mark(opener, COMPLETED)
                    assert hideout.complete_button.isEnabled()
                    pmc.level_spin.setValue(9)
                    assert not hideout.complete_button.isEnabled()
                    pmc.level_spin.setValue(50)
                    assert hideout.complete_button.isEnabled()

                    set_level(0)
                    window.mode.setCurrentIndex(window.mode.findData("pve"))
                    assert window.progress.get_hideout_levels("pve") == {}
                    station(SECURITY)
                    set_level(1)
                    station(WORKBENCH)
                    set_level(1)
                    window.mode.setCurrentIndex(window.mode.findData("regular"))
                    assert window.progress.get_hideout_levels("regular")[WORKBENCH] == 0
                    assert window.progress.get_hideout_levels("pve")[WORKBENCH] == 1
                    assert all(path.read_bytes() == content for path, content in original.items())

                    window.progress.set_pinned("regular", opener, True)
                    window.progress.set_objective_progress("regular", opener, "test-objective", 1)
                    window.open_page("home")
                    assert opener not in window.home_card_buttons
                    assert window.progress.get_state("regular", opener)["pinned"]
                    window.open_pinned_quest(opener)
                    assert window.get_selected_quest()["id"] == opener
                    assert window.completed_button.isChecked()
                    assert pmc._lane(pmc.evaluations[opener]) == "Completed"
                    window.completed_button.click()
                    assert window.progress.get_state("regular", opener)["status"] == NOT_STARTED
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"
                    window.completed_button.click()
                    assert window.progress.get_state("regular", opener)["status"] == COMPLETED
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    assert window.progress.get_objective_progress("regular", opener, "test-objective") == 1

                    window.open_companion_mode()
                    companion = window.companion_window
                    assert companion.settings is window.settings
                    assert companion.progress is window.progress
                    assert "SANDBOX" in companion.windowTitle()
                    assert not any("Acquaintance" in label.text()
                               for label in companion.scroll.widget().findChildren(QLabel))
                    window.progress.set_quest_status("regular", gated, ACTIVE)
                    window.open_page("my_pmc")
                    needed = pmc.needed_items
                    pmc.sections.setCurrentWidget(needed)
                    QApplication.processEvents()
                    assert needed._selected_id == ITEM
                    assert window.progress.get_item_inventory("regular") == {}
                    assert "Remaining 3" in needed.details.toPlainText()
                    needed.editor.owned.plus.click()
                    needed.editor.fir.plus.click()
                    assert window.progress.get_item_inventory("regular") == {ITEM: ItemInventory(1, 1)}
                    companion._save_objective_progress("regular", gated, "give-medical", 1)
                    QApplication.processEvents()
                    assert "Remaining 2" in needed.details.toPlainText()
                    window._save_objective_progress("regular", gated, "give-medical", 2)
                    QApplication.processEvents()
                    assert "Remaining 1" in needed.details.toPlainText()
                    assert "Workbench" in needed.details.toPlainText()
                    pmc.sections.setCurrentWidget(hideout)
                    station(WORKBENCH)
                    hideout.complete_button.click()
                    pmc.sections.setCurrentWidget(needed)
                    QApplication.processEvents()
                    assert "Workbench" not in needed.details.toPlainText()
                    assert "Generator" in needed.details.toPlainText()
                    pmc.sections.setCurrentWidget(hideout)
                    station(GENERATOR)
                    hideout.complete_button.click()
                    pmc.sections.setCurrentWidget(needed)
                    QApplication.processEvents()
                    assert "Generator" not in needed.details.toPlainText()
                    assert window.progress.get_item_inventory("regular") == {ITEM: ItemInventory(1, 1)}
                    pmc.sections.setCurrentIndex(0)
                    QApplication.processEvents()
                    overview = pmc.needed_overview
                    assert overview.selected_id == ITEM and set(overview.preview) == {1, 2}
                    preview_button, preview_counts = overview.preview[1][2][0]
                    assert not preview_button.icon().isNull()
                    assert "Need 1" in preview_counts.text() and "Owned 1" in preview_counts.text()
                    assert "Missing 0" in preview_counts.text()
                    overview.editor.owned.plus.click()
                    assert window.progress.get_item_inventory("regular") == {ITEM: ItemInventory(2, 1)}
                    overview.editor.owned.minus.click()
                    overview.open_button.click()
                    QApplication.processEvents()
                    assert pmc.sections.currentWidget() is needed and needed._selected_id == ITEM
                    assert needed.editor.owned.spin.value() == 1
                    pmc.sections.setCurrentIndex(0)
                    overview.list_button.click()
                    QApplication.processEvents()
                    assert needed.need_filter.currentText() == "P1 & P2"
                    assert needed.sections[3].isHidden() and needed.sections[4].isHidden()
                    needed.need_filter.setCurrentText("All Needs")
                    window.mode.setCurrentIndex(window.mode.findData("pve"))
                    QApplication.processEvents()
                    assert needed.editor.owned.spin.text() == "Not recorded"
                    needed.editor.owned.plus.click()
                    assert window.progress.get_item_inventory("pve") == {ITEM: ItemInventory(1, None)}
                    window.mode.setCurrentIndex(window.mode.findData("regular"))
                    QApplication.processEvents()
                    assert needed.editor.fir.spin.value() == 1
                    mark(collector, COMPLETED)
                    pmc.sections.setCurrentWidget(pmc.main_goals)
                    assert pmc.main_goals.goals["kappa_container"].state == GoalState.COMPLETED
                    sandbox_db = roots[-1] / "data" / "progress.db"
                    sandbox_before = sandbox_db.read_bytes()
                    for mode, kappa_state in (("regular", GoalState.COMPLETED), ("pve", GoalState.UNKNOWN)):
                        profile = NeededItemsProfile.from_progress(window.progress, mode)
                        observations = MainGoalsObservations(mode, expanded_pockets=True if mode == "pve" else None)
                        goals = {goal.id: goal for goal in MainGoalsEvaluator(mode, rows if mode == "regular" else rows[1:]).evaluate(
                            profile, observations=observations, inventory=window.progress.get_item_inventory(mode),
                        )}
                        assert goals["kappa_container"].state == kappa_state
                        assert (goals["bigger_pockets"].state == GoalState.COMPLETED) == (mode == "pve")
                    assert sandbox_db.read_bytes() == sandbox_before
                    assert not any("main_goals" in key for key in window.settings.allKeys())
                    pmc.sections.setCurrentWidget(pmc.main_goals)
                    goals_tab = pmc.main_goals
                    goals_tab.cards["bigger_pockets"].title.click()
                    goals_tab.cards["bigger_pockets"].track.click()
                    goals_tab.pocket_choice.setCurrentIndex(1)
                    assert goals_tab.detail_state.text() == "Completed"
                    assert window.progress.get_main_goals_selection("regular").tracked == {"bigger_pockets"}
                    assert window.progress.get_main_goals_selection("regular").observations.expanded_pockets is True
                    window.mode.setCurrentIndex(window.mode.findData("pve"))
                    assert not goals_tab.cards["bigger_pockets"].track.isChecked()
                    assert goals_tab.pocket_choice.currentText() == "Not recorded"
                    assert window.progress.get_main_goals_selection("pve").tracked == frozenset()
                    window.mode.setCurrentIndex(window.mode.findData("regular"))
                    assert goals_tab.cards["bigger_pockets"].track.isChecked()
                    assert goals_tab.detail_state.text() == "Completed"
                    iterator = QTreeWidgetItemIterator(goals_tab.detail)
                    while iterator.value() and iterator.value().text(0) != "Open quest details":
                        iterator += 1
                    assert iterator.value() is not None
                    before_preview = sandbox_db.read_bytes()
                    goals_tab._open_tree_quest(iterator.value(), 0)
                    assert pmc._selected_quest_id == old_patterns
                    assert "Published Ragman description." in pmc.details.toPlainText()
                    pmc.open_quests_button.click()
                    assert window.stack.currentIndex() == window.page_ids["quests"]
                    assert window.get_selected_quest()["id"] == old_patterns
                    assert window.mode.currentData() == "regular"
                    assert sandbox_db.read_bytes() == before_preview
                    assert not any("main_goals" in key for key in window.settings.allKeys())
                    companion.close()
                    assert companion.settings.contains("companion/geometry")
                    assert all(path.read_bytes() == content for path, content in original.items())
                except Exception as exc:
                    failures.append(exc)
                finally:
                    QApplication.instance().exit(0)

            QTimer.singleShot(0, run_checks)
            return window

        with (
            patch.object(main_window, "APP_DIR", production),
            patch.object(main_window, "CACHE_DIR", cache),
            patch.object(main_window, "QSettings", GuardedSettings),
            patch.object(my_pmc_page, "QSettings", GuardedSettings),
            patch.object(companion_window, "QSettings", GuardedSettings),
            patch.object(my_pmc_page, "load_requirements", return_value={row["id"]: {} for row in rows}),
            patch.object(main_window.TarkovApi, "get_json"),
            patch.object(main_window.ItemThumbnails, "_download", side_effect=lambda url, callback: callback(None)),
            patch.object(sqlite3, "connect", side_effect=guarded_connect),
            patch.object(main, "TarkovWikiLite", side_effect=create_window),
        ):
            assert main.main(["--pmc-sandbox"]) == 0

        if failures:
            raise failures[0]
        assert len(roots) == 1 and not roots[0].exists()
        assert all(path.read_bytes() == content for path, content in original.items())


if __name__ == "__main__" and sys.argv[1:] == ["--exercise-sandbox"]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools.pmc_profile_safety import isolated_sqlite

    with isolated_sqlite():
        exercise_sandbox()
