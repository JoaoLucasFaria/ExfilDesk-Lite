"""Trader preference upgrades exercised with real temporary INI files."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QComboBox

from app.services.cache_manager import CacheManager
from app.services.progress_manager import ProgressManager
from app.ui.my_pmc_page import MyPMCPage


VERSION = 'll_semantics_version'


class RecordingSettings(QSettings):
    def __init__(self, path):
        super().__init__(str(path), QSettings.Format.IniFormat)
        self.setFallbacksEnabled(False)
        self.writes = []
        self.before_version_write = None

    def setValue(self, key, value):
        self.writes.append((key, value))
        if key.endswith('/' + VERSION):
            self.before_version_write = Path(self.fileName()).read_text(encoding='utf-8')
        super().setValue(key, value)


class FailingSettings(RecordingSettings):
    def __init__(self, path, fail_on_sync):
        super().__init__(path)
        self.calls = 0
        self.fail_on_sync = fail_on_sync

    def sync(self):
        self.calls += 1
        if self.calls < self.fail_on_sync:
            super().sync()

    def status(self):
        if self.calls >= self.fail_on_sync:
            return QSettings.Status.AccessError
        return super().status()


class TraderPreferencesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if QApplication.instance() is None:
            os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / 'preferences.ini'
        self.settings = QSettings(str(self.path), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)

    def seed(self, values):
        for key, value in values.items():
            self.settings.setValue(f'pmc/{key}', value)
        self.settings.sync()
        self.assertEqual(self.settings.status(), QSettings.Status.NoError)

    def open_page(self, settings):
        mode = QComboBox()
        mode.addItem('PvP', 'regular')
        mode.addItem('PvE', 'pve')
        page = MyPMCPage(ProgressManager(self.root / 'progress.db'), CacheManager(self.root / 'cache'),
                         mode, settings=settings)
        self.addCleanup(page.close)
        return page, mode

    def test_legacy_zero_is_persisted_before_version_and_survives_reopen(self):
        self.seed({'regular/traders/Prapor': 0})
        settings = RecordingSettings(self.path)
        page, _ = self.open_page(settings)
        self.assertEqual(page.trader_combos['Prapor'].currentData(), -1)
        self.assertIn(r'regular\traders\Prapor=-1', settings.before_version_write)
        self.assertNotIn(VERSION, settings.before_version_write)
        self.assertIn(f'regular\\{VERSION}=2', self.path.read_text(encoding='utf-8'))
        page.close()
        reopened, _ = self.open_page(RecordingSettings(self.path))
        self.assertEqual(reopened.trader_combos['Prapor'].currentData(), -1)

    def test_pvp_pve_pvp_switch_migrates_each_profile_independently(self):
        self.seed({'regular/traders/Prapor': 0, 'regular/traders/Skier': 3,
                   'pve/traders/Prapor': 4, 'pve/traders/Skier': 0})
        settings = RecordingSettings(self.path)
        page, mode = self.open_page(settings)
        self.assertFalse(settings.contains(f'pmc/pve/{VERSION}'))
        self.assertEqual(int(settings.value('pmc/pve/traders/Skier')), 0)
        mode.setCurrentIndex(1)
        self.assertEqual(page.trader_combos['Prapor'].currentData(), 4)
        self.assertEqual(page.trader_combos['Skier'].currentData(), -1)
        mode.setCurrentIndex(0)
        self.assertEqual(page.trader_combos['Prapor'].currentData(), -1)
        self.assertEqual(page.trader_combos['Skier'].currentData(), 3)
        self.assertEqual(int(settings.value(f'pmc/pve/{VERSION}')), 2)

    def test_already_migrated_locked_value_keeps_its_meaning(self):
        self.seed({f'regular/{VERSION}': 2, 'regular/traders/Prapor': 0})
        settings = RecordingSettings(self.path)
        page, _ = self.open_page(settings)
        self.assertEqual(page.trader_combos['Prapor'].currentData(), 0)
        self.assertEqual(settings.writes, [])

    def test_repeated_loads_do_not_rewrite_migrated_preferences(self):
        self.seed({f'regular/{VERSION}': 1, 'regular/traders/Prapor': 0})
        settings = RecordingSettings(self.path)
        page, _ = self.open_page(settings)
        initial = self.path.read_bytes()
        settings.writes.clear()
        page._load_profile('regular')
        page._load_profile('regular')
        self.assertEqual(settings.writes, [])
        self.assertEqual(self.path.read_bytes(), initial)

    def test_preserves_other_loyalty_levels_and_profile_values(self):
        traders = {'Prapor': 0, 'Therapist': 1, 'Skier': 2, 'Mechanic': 3, 'Jaeger': 4, 'Ragman': -1}
        self.seed({**{f'regular/traders/{name}': value for name, value in traders.items()},
                   'regular/faction': 'BEAR', 'regular/level': 25})
        settings = RecordingSettings(self.path)
        page, _ = self.open_page(settings)
        for name, value in dict(traders, Prapor=-1).items():
            with self.subTest(name=name):
                self.assertEqual(page.trader_combos[name].currentData(), value)
                self.assertEqual(int(settings.value(f'pmc/regular/traders/{name}')), value)
        self.assertEqual(page.faction_combo.currentText(), 'BEAR')
        self.assertEqual(page.level_spin.value(), 25)
        self.assertFalse(settings.contains('pmc/regular/traders/Ref'))

    def test_failed_value_sync_leaves_version_unset(self):
        self.seed({'regular/traders/Prapor': 0})
        original = self.path.read_bytes()
        settings = FailingSettings(self.path, fail_on_sync=1)
        page, _ = self.open_page(settings)
        self.assertEqual(page.trader_combos['Prapor'].currentData(), -1)
        self.assertFalse(page.trader_combos['Prapor'].isEnabled())
        self.assertEqual(settings.writes, [('pmc/regular/traders/Prapor', -1)])
        self.assertFalse(settings.contains(f'pmc/regular/{VERSION}'))
        self.assertEqual(self.path.read_bytes(), original)

    def test_failed_version_sync_has_already_persisted_safe_values(self):
        self.seed({'regular/traders/Prapor': 0})
        settings = FailingSettings(self.path, fail_on_sync=2)
        page, _ = self.open_page(settings)
        saved = self.path.read_text(encoding='utf-8')
        self.assertIn(r'regular\traders\Prapor=-1', saved)
        self.assertNotIn(VERSION, saved)
        self.assertFalse(page.trader_combos['Prapor'].isEnabled())


if __name__ == '__main__':
    unittest.main()
