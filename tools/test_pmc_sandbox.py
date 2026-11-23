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
    from PySide6.QtWidgets import QApplication, QLabel

    import main
    from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED
    from app.services.progress_manager import ProgressManager, sqlite3
    from app.ui import companion_window, main_window, my_pmc_page

    opener = "5d24b81486f77439c92d6ba8"
    gated = "5d25e46e86f77409453bce7c"
    chemical = "597a0f5686f774273b74f676"
    big_customer = "597a171586f77405ba6887d3"
    rows = [
        {"id": chemical, "name": "Chemical - Part 4", "trader": "Skier"},
        {
            "id": big_customer, "name": "Big Customer", "trader": "Prapor",
            "taskRequirements": [{"task": chemical, "status": ["active"]}],
            "failConditions": [{"type": "taskStatus", "task": chemical, "status": ["complete"]}],
        },
        {"id": opener, "name": "Acquaintance", "trader": "Jaeger"},
        {
            "id": gated, "name": "First Aid", "trader": "Jaeger",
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
            (cache / f"tasks_{mode}.json").write_text(json.dumps(rows), encoding="utf-8")
        progress = ProgressManager(database)
        progress.set_completed("regular", opener, True)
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
                        button = pmc.status_buttons[status]
                        assert button.isEnabled()
                        button.click()
                        assert window.progress.get_state("regular", qid)["status"] == status
                        assert pmc.tabs.currentWidget() is pmc._tables[pmc._lane(pmc.evaluations[qid])]

                    pmc._focus_quest(gated)
                    pmc.force_available_button.click()
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    assert window.progress.get_quest_statuses("regular") == {}
                    mark(gated, ACTIVE)
                    assert pmc._lane(pmc.evaluations[gated]) == "Active"
                    mark(gated, NOT_STARTED)
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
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
                    assert pmc._lane(pmc.evaluations[chemical]) == "Active"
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
                    mark(gated, COMPLETED)
                    assert pmc._lane(pmc.evaluations[gated]) == "Completed"
                    mark(gated, NOT_STARTED)
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"
                    window.mode.setCurrentIndex(window.mode.findData("pve"))
                    assert not pmc.boreas_c1_checkbox.isChecked()
                    assert pmc._tour_stage() == 0
                    assert window.progress.get_quest_statuses("pve") == {}
                    assert pmc._lane(pmc.evaluations[gated]) == "Upcoming"
                    window.mode.setCurrentIndex(window.mode.findData("regular"))
                    assert pmc._lane(pmc.evaluations[gated]) == "Available"

                    assert pmc._tour_stage() == 2
                    window.progress.set_pinned("regular", opener, True)
                    window.progress.set_objective_progress("regular", opener, "test-objective", 1)
                    window.open_page("home")
                    assert window.home_card_buttons[opener][1] == "[DONE]"
                    window.open_pinned_quest(opener)
                    assert window.get_selected_quest()["id"] == opener
                    assert window.completed_button.isChecked()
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
                    assert any("Acquaintance" in label.text()
                               for label in companion.scroll.widget().findChildren(QLabel))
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
    exercise_sandbox()
