"""Bootstrap, offline resources and recovery in isolated profiles."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.quest_status import COMPLETED
from app.services.pmc_catalog_bundle import load_bundle
from app.services.pmc_enriched import SOURCE_MIRROR_URL, SOURCE_URL
from app.ui.main_window import TarkovWikiLite
from tools.prepare_pmc_catalog_bundle import prepare_bundle


ITEM = "59faff1d86f7746c51718c9c"
COLLECTOR = "5c51aac186f77432ea65c552"


class CatalogTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.bundle = self.root / "read-only" / "pmc_catalogs"
        common = [{"id": f"common-{n}", "name": f"Task {n}", "minPlayerLevel": 1}
                  for n in range(400)]
        self.tasks = {
            mode: common + [
                {"id": f"{mode}-prior", "name": f"{mode} prerequisite", "minPlayerLevel": 1},
                {"id": f"{mode}-gated", "name": "Gated task", "factionName": "BEAR", "minPlayerLevel": 7,
                 "taskRequirements": [{"task": f"{mode}-prior", "status": ["complete"]}],
                 "objectives": [{"id": "handover", "type": "giveItem", "count": 2,
                                 "items": [ITEM], "foundInRaid": False}]},
                {"id": COLLECTOR, "name": "Collector"},
            ] for mode in ("regular", "pve")
        }
        ids = {row["id"] for rows in self.tasks.values() for row in rows}
        self.supplement = {"schemaVersion": 2, "quests": [{"id": key} for key in sorted(ids)]}
        self.write(self.inputs / "pmc_requirements.json", self.supplement)
        for mode, rows in self.tasks.items():
            self.write(self.inputs / f"tasks_{mode}.json", rows)
            stations = [
                {"station_id": f"{n+1000:024x}", "station_name": f"{mode} station {n}", "levels": [
                    {"level": 1, "items": [{"id": ITEM, "count": 3}], "verify": []},
                ]}
                for n in range(10)
            ]
            self.write(self.inputs / f"item_hideout_requirements_{mode}.json",
                       {"version": 4, "mode": mode, "fetched_at": 1, "stations": stations})

    @staticmethod
    def write(path, content):
        path.write_text(json.dumps(content), encoding="utf-8")

    def build(self):
        return prepare_bundle(self.inputs, self.bundle, "test-snapshot", "Synthetic test-owned fixtures")

    def open_window(self, preview=False):
        self.network = self.enterContext(patch("app.ui.main_window.TarkovApi.get_json"))
        with patch("app.ui.main_window.BUNDLE_DIR", self.bundle), patch(
            "app.ui.main_window.CACHE_DIR", self.root / "absent-legacy-cache",
        ):
            window = TarkovWikiLite(sandbox_root=self.root / "profile", onboarding_preview=preview)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_offline_first_run_uses_all_essential_catalogs_without_cache_writes(self):
        counts = self.build()
        self.assertEqual(counts["tasks_regular.json"], 403)
        files = {path: path.read_bytes() for path in self.bundle.iterdir()}
        window = self.open_window(preview=True)
        page = window.onboarding_page
        page.mode.setCurrentIndex(page.mode.findData("pve"))
        page.faction.setCurrentText("BEAR")
        page.start_button.click()
        self.assertEqual(window.mode.currentData(), "pve")
        window.open_page("my_pmc")
        pmc = window.pmc_page
        self.assertIn("Offline baseline: test-snapshot", pmc.status.text())
        self.assertIn("pve-gated", pmc.evaluations)
        self.assertNotIn("regular-gated", pmc.evaluations)
        self.assertEqual(pmc.evaluations["pve-gated"].state, "upcoming")
        pmc.level_spin.setValue(7)
        self.assertEqual(pmc.evaluations["pve-gated"].missing_quests, ("pve-prior",))
        window.progress.set_quest_status("pve", "pve-prior", COMPLETED)
        pmc.refresh()
        self.assertEqual(pmc.evaluations["pve-gated"].state, "potentially_available")
        pmc.faction_combo.setCurrentText("USEC")
        self.assertEqual(pmc.evaluations["pve-gated"].state, "faction_locked")
        pmc.sections.setCurrentWidget(pmc.hideout)
        self.assertEqual(len(pmc.hideout.catalog.stations("regular")), 10)
        self.assertEqual(pmc.hideout.catalog.stations("pve")[0]["station_name"], "pve station 0")
        report, *_ = pmc._build_needed_report()
        self.assertIn(ITEM, report.by_item)
        window.progress.set_quest_status("pve", COLLECTOR, COMPLETED)
        pmc.sections.setCurrentWidget(pmc.main_goals)
        pmc.refresh()
        self.assertEqual(pmc._main_goal_results["kappa_container"].state.value, "completed")
        window.open_page("quests")
        self.assertEqual(len(window.tasks), 403)
        self.network.assert_not_called()
        self.assertFalse(window.cache.cache_dir.exists())
        self.assertTrue(all(path.read_bytes() == raw for path, raw in files.items()))

    def test_version_integrity_and_missing_files_are_rejected(self):
        self.build()
        path = self.bundle / "manifest.json"
        original = json.loads(path.read_bytes())
        for version in (2, True):
            self.write(path, {**original, "version": version})
            with self.assertRaisesRegex(ValueError, "format or version"):
                load_bundle(self.bundle)
        self.write(path, original)
        quest = self.bundle / "tasks_regular.json"
        valid = quest.read_bytes()
        quest.write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "checksum"):
            load_bundle(self.bundle)
        quest.write_bytes(valid)
        quest.unlink()
        with self.assertRaises(FileNotFoundError):
            load_bundle(self.bundle)
        window = self.open_window()
        self.assertIn("Offline bundle could not be loaded", window.pmc_page.status.text())
        self.network.assert_not_called()

    def test_missing_supplement_keeps_recorded_quests_with_explicit_warning(self):
        window = self.open_window()
        window.cache.save_tasks("regular", self.tasks["regular"])
        window.progress.set_quest_status("regular", "regular-prior", COMPLETED)
        window.pmc_page.refresh()
        self.assertIn("lack supplemental rules", window.pmc_page.status.text())
        self.assertEqual(window.pmc_page.evaluations["regular-prior"].state, COMPLETED)
        self.assertEqual(window.pmc_page.evaluations["common-0"].state, "needs_review")
        path = window.cache.cache_dir / "pmc_requirements.json"
        path.write_bytes(b"corrupt")
        window.pmc_page.refresh()
        self.assertIn("lack supplemental rules", window.pmc_page.status.text())
        self.assertEqual(window.progress.get_quest_statuses("regular"), {"regular-prior": COMPLETED})

    def test_ui_download_is_opt_in_and_keeps_last_valid_rules_on_failure(self):
        window = self.open_window()
        requests = []
        self.network.assert_not_called()

        def receive(url, callback):
            requests.append(url)
            if url == SOURCE_URL:
                return callback(None, "offline primary")
            if url == SOURCE_MIRROR_URL:
                return callback(self.supplement, None)
            if url.endswith("/tasks"):
                return callback({"data": self.tasks["regular"]}, None)
            if url.endswith("/tasks_en"):
                return callback({"data": {"example": "Example"}}, None)
            return callback(None, "Hideout unavailable")

        self.network.side_effect = receive
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            window.pmc_page.catalog_download.click()
        self.assertFalse(requests)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            window.pmc_page.catalog_download.click()
        self.assertIn(SOURCE_MIRROR_URL, requests)
        self.assertEqual(window.pmc_page.evaluations["common-0"].state, "potentially_available")
        self.assertIn("Hideout catalog unavailable", window.pmc_page.status.text())
        supplement = window.cache.cache_dir / "pmc_requirements.json"
        before = supplement.read_bytes()
        self.network.side_effect = lambda url, callback: callback({"schemaVersion": 99, "quests": []}, None)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            window.pmc_page.catalog_download.click()
        self.assertIn("Existing data was kept", window.pmc_page.catalog_message.text())
        self.assertEqual(supplement.read_bytes(), before)
