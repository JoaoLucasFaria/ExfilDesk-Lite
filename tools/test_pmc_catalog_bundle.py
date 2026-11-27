"""Bootstrap, offline resources and recovery in isolated profiles."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.quest_status import COMPLETED
from app.services.pmc_catalog_bundle import PmcCatalogStore, load_bundle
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

    def installable(self, revision=1, snapshot=None):
        target = self.root / f"candidate-{revision}"
        prepare_bundle(self.inputs, target, snapshot or f"revision-{revision}",
                       "Synthetic test-owned fixtures", revision=revision, origin="Synthetic fixtures")
        return target

    def test_install_reopen_and_idempotence(self):
        store = PmcCatalogStore(self.root / "store")
        self.assertIsNone(store.load().bundle)
        source = self.installable()
        installed = store.install(source)
        self.assertEqual(installed.bundle.snapshot, "revision-1")
        self.assertEqual(PmcCatalogStore(store.root).load().bundle, installed.bundle)
        pointer = store.pointer.read_bytes()
        self.assertEqual(store.install(source), installed)
        self.assertEqual(store.pointer.read_bytes(), pointer)
        self.assertEqual(len(list(store.snapshots.iterdir())), 1)

    def test_reject_invalid_candidates_without_replacing_active_snapshot(self):
        store = PmcCatalogStore(self.root / "store")
        active = store.install(self.installable()).bundle
        path = "tasks_regular.json"
        for revision, problem in enumerate(("missing", "hash", "schema", "app_version", "prerequisite"), 2):
            with self.subTest(problem=problem):
                candidate = self.installable(revision)
                manifest_path = candidate / "manifest.json"
                manifest = json.loads(manifest_path.read_bytes())
                target = candidate / path
                if problem == "missing":
                    target.unlink()
                elif problem == "hash":
                    target.write_bytes(b"[]")
                elif problem == "app_version":
                    manifest["app_catalog_format"] = 99
                else:
                    rows = json.loads(target.read_bytes())
                    if problem == "schema":
                        rows[0]["name"] = ""
                    else:
                        rows[0]["taskRequirements"] = [{"task": "pve-prior", "status": ["complete"]}]
                    self.write(target, rows)
                    manifest["files"][path]["sha256"] = sha256(target.read_bytes()).hexdigest()
                self.write(manifest_path, manifest)
                with self.assertRaises((ValueError, FileNotFoundError)):
                    store.install(candidate)
                self.assertEqual(store.load().bundle, active)

    def test_downgrade_and_reused_revision_are_rejected(self):
        older = self.installable(1)
        newer = self.installable(2)
        store = PmcCatalogStore(self.root / "store")
        active = store.install(newer)
        with self.assertRaisesRegex(ValueError, "newer"):
            store.install(older)
        manifest_path = newer / "manifest.json"
        manifest = json.loads(manifest_path.read_bytes())
        manifest["snapshot"] = "different snapshot"
        self.write(manifest_path, manifest)
        with self.assertRaisesRegex(ValueError, "revision reuse"):
            store.install(newer)
        self.assertEqual(store.load(), active)

    def test_abandoned_staging_is_never_selected(self):
        store = PmcCatalogStore(self.root / "store")
        old = store.install(self.installable())
        interrupted = store.root / ".staging-interrupted"
        interrupted.mkdir()
        (interrupted / "manifest.json").write_text("{", encoding="utf-8")
        self.assertEqual(PmcCatalogStore(store.root).load(), old)

    def test_interrupted_activation_can_retry_without_duplicate_snapshot(self):
        store = PmcCatalogStore(self.root / "store")
        old = store.install(self.installable())
        candidate = self.installable(2)
        previous_pointer = store.pointer.read_bytes()
        with patch.object(Path, "replace", side_effect=OSError("interrupted before pointer swap")):
            with self.assertRaises(OSError):
                store.install(candidate)
        self.assertEqual(store.pointer.read_bytes(), previous_pointer)
        self.assertEqual(PmcCatalogStore(store.root).load(), old)
        self.assertEqual(list(store.root.glob(".activate-*")), [])
        self.assertEqual(store.install(candidate).bundle.revision, 2)
        self.assertEqual(len(list(store.snapshots.iterdir())), 2)

    def test_corrupt_active_snapshot_recovers_previous_on_restart(self):
        store = PmcCatalogStore(self.root / "store")
        old = store.install(self.installable()).bundle
        store.install(self.installable(2))
        active = json.loads(store.pointer.read_bytes())["active"]
        (store.snapshots / active / "tasks_pve.json").write_bytes(b"corrupt")
        recovered = PmcCatalogStore(store.root).load()
        self.assertEqual(recovered.bundle, old)
        self.assertIn("previous verified snapshot", recovered.integrity)
        with self.assertRaisesRegex(ValueError, "newer"):
            store.install(self.root / "candidate-1")

    def test_parallel_installer_does_not_change_activation(self):
        store = PmcCatalogStore(self.root / "store")
        active = store.install(self.installable())
        candidate = self.installable(2)
        lock = QLockFile(str(store.root / "install.lock"))
        lock.setStaleLockTime(0)
        self.assertTrue(lock.tryLock(0))
        try:
            with self.assertRaisesRegex(OSError, "lock"):
                store.install(candidate)
            self.assertEqual(store.load(), active)
        finally:
            lock.unlock()

    def test_settings_install_preserves_progress_and_uses_one_snapshot_offline(self):
        window = self.open_window()
        source = self.installable()
        profile = window.progress
        profile.set_completed("regular", "regular-prior", True)
        profile.set_pinned("regular", "regular-prior", True)
        profile.set_objective_progress("pve", "pve-gated", "handover", 1)
        profile.set_hideout_level("pve", f"{1000:024x}", 1)
        window.pmc_page.level_spin.setValue(12)
        window.pmc_page.faction_combo.setCurrentText("BEAR")
        window.settings.sync()
        database = profile.database_path
        preferences = Path(window.settings.fileName())
        before = (database.read_bytes(), preferences.read_bytes())
        self.assertIn("No local snapshot", window.settings_page.pmc_data_status.text())
        with patch("app.ui.settings_page.QFileDialog.getExistingDirectory", return_value=str(source)):
            window.settings_page._import_pmc_snapshot()
        self.assertIn("Restart", window.settings_page.pmc_data_message.text())
        self.assertIn("Synthetic fixtures", window.settings_page.pmc_data_status.text())
        self.assertEqual((database.read_bytes(), preferences.read_bytes()), before)
        self.assertEqual(list((self.root / "profile" / "backups").glob("*")), [])
        self.assertFalse(window.cache.prefer_bundle)

        window.cache.save_tasks("regular", [{"id": "legacy", "name": "Legacy cache"}])
        foreign_supplement = {"schemaVersion": 2, "quests": [
            {"id": key} for key in sorted({row["id"] for row in self.tasks["regular"]})
        ]}
        foreign_supplement["quests"].append({"id": "pve-gated", "minPlayerLevel": 99})
        self.write(window.cache.cache_dir / "pmc_requirements.json", foreign_supplement)
        hideout = json.loads((self.inputs / "item_hideout_requirements_pve.json").read_bytes())
        hideout["stations"][0]["station_name"] = "Stale cached station"
        self.write(window.cache.cache_dir / "item_hideout_requirements_pve.json", hideout)
        window.close()
        reopened = self.open_window()
        reopened.open_page("quests")
        reopened.load_tasks(force=True)
        self.assertTrue(reopened.cache.prefer_bundle)
        self.assertTrue(reopened.progress.get_state("regular", "regular-prior")["pinned"])
        self.assertTrue(reopened.progress.get_state("regular", "regular-prior")["completed"])
        self.assertEqual(reopened.pmc_page.level_spin.value(), 12)
        self.assertEqual(reopened.pmc_page.faction_combo.currentText(), "BEAR")
        self.assertIn("regular-gated", {row["id"] for row in reopened.tasks})
        reopened.mode.setCurrentIndex(reopened.mode.findData("pve"))
        reopened.open_page("my_pmc")
        self.assertIn("pve-gated", reopened.pmc_page.evaluations)
        self.assertNotIn("regular-gated", reopened.pmc_page.evaluations)
        self.assertNotIn("minPlayerLevel", reopened.pmc_page.enriched_by_id["pve-gated"])
        self.assertEqual(reopened.progress.get_quest_objective_progress("pve", "pve-gated"), {"handover": 1})
        self.assertEqual(reopened.progress.get_hideout_levels("pve"), {f"{1000:024x}": 1})
        stations = reopened.items_page.hideout_requirements
        self.assertEqual(stations.stations("pve")[0]["station_name"], "pve station 0")
        reopened.pmc_page.sections.setCurrentWidget(reopened.pmc_page.hideout)
        self.assertIn("Installed snapshot: revision-1 (revision 1)", reopened.pmc_page.hideout.snapshot.text())
        self.assertFalse(reopened.pmc_page.hideout.reload_button.isEnabled())
        stations.ensure("pve", lambda: None, force=True)
        reopened.settings_page.catalog_download.click()
        self.assertIn("installed offline snapshot", reopened.settings_page.catalog_message.text())
        self.assertEqual(reopened.settings_page.catalog_message.text(), reopened.pmc_page.catalog_message.text())
        reopened.settings_page.clear_cache()
        self.assertIsNotNone(reopened.pmc_catalog_store.load().bundle)
        self.network.assert_not_called()
