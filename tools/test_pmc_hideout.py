"""Hideout data import, planning, offline reuse, and SQLite persistence."""
import json
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QIODevice, QSettings
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.pmc_hideout import HideoutPlanner
from app.models.pmc_needed_items import NeededItemsProfile
from app.models.quest_status import COMPLETED
from app.services.hideout_station_icons import HideoutStationIcons
from app.services.item_hideout_requirements import (
    CACHE_VERSION, DEFECTIVE_WALL_ID, ItemHideoutRequirements, index_hideout_items, parse_hideout_requirements,
)
from app.services.item_thumbnails import ItemThumbnails
from app.services.progress_manager import ProgressManager
from app.services.progress_transfer import ProgressTransfer
from app.ui.items_page import ItemsPage
from app.ui.my_pmc_hideout_page import MyPMCHideoutPage


SECURITY = 'a' * 24
WORKBENCH = 'b' * 24
STASH = 'c' * 24
GENERATOR = 'd' * 24
ITEM = '590a3efd86f77437d351a25b'
ICON_URL = 'https://assets.tarkov.dev/station-security.png'


def tier(number, **values):
    return {'level': number, 'itemRequirements': [], 'stationLevelRequirements': [],
            'traderRequirements': [], 'skillRequirements': [], 'constructionTime': 0} | values


def catalog(quantity=3):
    return {'data': {
        SECURITY: {'name': 'Security', 'imageLink': ICON_URL, 'levels': [tier(1)]},
        WORKBENCH: {'name': 'Workbench', 'levels': [
            tier(1, itemRequirements=[{'item': ITEM, 'count': quantity,
                                       'attributes': {'foundInRaid': True}}],
                 stationLevelRequirements=[{'station': SECURITY, 'level': 1}],
                 constructionTime=3600),
            tier(2, traderRequirements=[{'trader': 'Mechanic', 'requirementType': 'level',
                                         'value': 2, 'compareMethod': '>='}],
                 skillRequirements=[{'skill': 'Strength', 'level': 2}],
                 minPlayerLevel=10, taskRequirements=[{'task': 'quest', 'status': ['complete']}]),
        ]},
        STASH: {'name': 'Stash', 'normalizedName': 'stash', 'levels': [tier(1), tier(2), tier(3), tier(4)]},
        DEFECTIVE_WALL_ID: {'name': 'Defective Wall', 'levels': [tier(level) for level in range(1, 7)]},
        GENERATOR: {'name': 'Generator', 'levels': [
            tier(1, stationLevelRequirements=[{'station': SECURITY, 'level': 1}],
                 itemRequirements=[{'item': ITEM, 'count': 2, 'attributes': {'foundInRaid': False}}]),
        ]},
    }}


class HideoutPlannerTests(TestCase):
    def setUp(self):
        self.stations = parse_hideout_requirements(catalog())
        self.planner = HideoutPlanner(self.stations)

    def test_import_preserves_ids_quantities_nested_fir_and_duration(self):
        upgrade = self.planner.plan(WORKBENCH, {WORKBENCH: 0}).next_upgrade
        self.assertEqual(upgrade['items'], [{'id': ITEM, 'count': 3, 'found_in_raid': True}])
        self.assertEqual(upgrade['construction_time'], 3600)
        # Items sees the same template ID and quantities.
        index = index_hideout_items(self.stations)
        self.assertEqual(index[ITEM][0]['count'], 3)
        self.assertTrue(index[ITEM][0]['found_in_raid'])
        self.assertEqual(index[ITEM][0]['station_id'], WORKBENCH)

    def test_import_rejects_duplicate_or_empty_catalogs(self):
        for payload in ({'data': []}, {'data': [
            {'id': SECURITY, 'levels': [tier(1), tier(1)]},
        ]}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_hideout_requirements(payload)

    def test_different_limits_unrecorded_levels_and_downgrade(self):
        self.assertEqual(self.planner.allowed_levels(SECURITY), (0, 1))
        self.assertEqual(self.planner.allowed_levels(STASH), (0, 1, 2, 3, 4))
        self.assertIsNone(self.planner.plan(WORKBENCH, {}).remaining)
        self.assertIsNone(self.planner.plan(WORKBENCH, {WORKBENCH: 3}).next_upgrade)
        fully_built = self.planner.remaining_upgrades({WORKBENCH: 2})
        downgraded = self.planner.remaining_upgrades({WORKBENCH: 0})
        self.assertEqual(fully_built[WORKBENCH], ())
        self.assertEqual(tuple(x['level'] for x in downgraded[WORKBENCH]), (1, 2))

    def test_station_dependency_and_downstream(self):
        upgrade = self.planner.plan(WORKBENCH, {WORKBENCH: 0}).next_upgrade
        for recorded, expected in (({}, 'verify'), ({SECURITY: 0}, 'blocked'), ({SECURITY: 1}, 'met')):
            with self.subTest(recorded=recorded):
                self.assertEqual(self.planner.evaluate(upgrade, recorded, {}).status, expected)
        self.assertEqual(self.planner.downstream(SECURITY, 1, {}), ((GENERATOR, 1), (WORKBENCH, 1)))
        self.assertEqual(self.planner.downstream(SECURITY, 1, {WORKBENCH: 1, GENERATOR: 1}), ())

    def test_trader_skills_quest_and_level_are_independent(self):
        upgrade = self.planner.plan(WORKBENCH, {WORKBENCH: 1}).next_upgrade
        blocked = self.planner.evaluate(upgrade, {}, {'Mechanic': 0}, pmc_level=1,
                                        skill_levels={'Strength': 0}, quest_statuses={})
        self.assertEqual(blocked.status, 'blocked')
        self.assertEqual(len(blocked.blocked), 4)
        uncertain = self.planner.evaluate(upgrade, {}, {'Mechanic': 2}, pmc_level=20,
                                          quest_statuses={'quest': COMPLETED})
        self.assertEqual(uncertain.status, 'verify')
        self.assertIn('Strength', uncertain.verify[0])
        ready = self.planner.evaluate(upgrade, {}, {'Mechanic': 3}, pmc_level=20,
                                      skill_levels={'Strength': 2}, quest_statuses={'quest': COMPLETED})
        self.assertEqual(ready.status, 'met')

    def test_missing_fields_unrecognized_conditions_and_fir_stay_unverified(self):
        payload = catalog()
        payload['data'][SECURITY]['levels'][0] = {
            'level': 1, 'itemRequirements': [{'item': ITEM, 'count': 5}, {'item': ITEM}],
            'questRequirements': [{'code': 'unknown'}],
        }
        planner = HideoutPlanner(parse_hideout_requirements(payload))
        upgrade = planner.plan(SECURITY, {SECURITY: 0}).next_upgrade
        result = planner.evaluate(upgrade, {}, {})
        self.assertEqual(result.status, 'verify')
        self.assertIsNone(upgrade['items'][0]['found_in_raid'])
        self.assertEqual(len(upgrade['items']), 1)
        self.assertTrue(any('incomplete' in reason for reason in result.verify))
        self.assertTrue(any('questRequirements' in reason for reason in result.verify))

    def test_a_missing_intermediate_upgrade_never_allows_an_automatic_skip(self):
        payload = catalog()
        payload['data'][WORKBENCH]['levels'][1]['level'] = 3
        planner = HideoutPlanner(parse_hideout_requirements(payload))
        plan = planner.plan(WORKBENCH, {WORKBENCH: 1})
        self.assertEqual(plan.maximum_level, 3)
        self.assertIsNone(plan.next_upgrade)
        self.assertIn('missing', plan.level_issue)


    def test_manual_level_checks_all_prior_tiers_at_their_own_station_level(self):
        payload = catalog()
        level_two = payload['data'][WORKBENCH]['levels'][1]
        level_two['stationLevelRequirements'] = [{'station': WORKBENCH, 'level': 1}]
        planner = HideoutPlanner(parse_hideout_requirements(payload))
        blockers = planner.recorded_level_blockers(
            WORKBENCH, 2, {WORKBENCH: 0, SECURITY: 0}, {'Mechanic': 2},
            pmc_level=20, quest_statuses={'quest': COMPLETED},
        )
        self.assertEqual(blockers, ('Requires Security level 1 (recorded level 0)',))


class PublicHideoutCacheTests(TestCase):
    def test_mode_specific_refresh_and_offline_reopen(self):
        calls = []

        class Api:
            def get_json(self, url, callback):
                calls.append(url)
                if url.endswith('_en'):
                    callback({'data': {}}, None)
                else:
                    callback(catalog(7 if '/pve/' in url else 3), None)

        with TemporaryDirectory() as folder:
            svc = ItemHideoutRequirements(Api(), Path(folder))
            for mode, quantity in (('regular', 3), ('pve', 7)):
                svc.ensure(mode, lambda: None)
                self.assertEqual(svc.for_item(mode, ITEM)[0]['count'], quantity)
                self.assertEqual(svc.metadata(mode)['source'], f'https://json.tarkov.dev/{mode}/hideout')
                self.assertEqual(len(svc.metadata(mode)['revision']), 64)
            self.assertEqual(len(calls), 4)
            offline = ItemHideoutRequirements(object(), Path(folder))
            offline.ensure('regular', lambda: None)
            self.assertEqual(offline.for_item('regular', ITEM)[0]['count'], 3)
            self.assertEqual(offline.for_item('pve', ITEM)[0]['count'], 7)
            wrong_mode = Path(folder) / 'item_hideout_requirements_pve.json'
            wrong_mode.write_bytes((Path(folder) / 'item_hideout_requirements_regular.json').read_bytes())
            offline = ItemHideoutRequirements(object(), Path(folder))
            self.assertEqual(offline.stations('pve'), [])
            self.assertEqual(offline.status('pve'), 'empty')

    def test_legacy_snapshot_is_readable_but_marked_incomplete(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'item_hideout_requirements_regular.json'
            stations = parse_hideout_requirements(catalog())
            path.write_text(json.dumps({'version': 2, 'fetched_at': 0, 'stations': stations}), encoding='utf-8')
            cache = ItemHideoutRequirements(object(), Path(folder))
            self.assertEqual(cache.status('regular'), 'stale')
            planner = HideoutPlanner(cache.stations('regular'))
            upgrade = planner.plan(SECURITY, {SECURITY: 0}).next_upgrade
            self.assertEqual(planner.evaluate(upgrade, {}, {}).status, 'verify')


class HideoutProgressPersistenceTests(TestCase):
    def test_reopen_mode_isolation_reversal_and_quest_compatibility(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'progress.db'
            progress = ProgressManager(path)
            progress.set_completed('regular', 'quest', True)
            progress.set_hideout_level('regular', WORKBENCH, 2)
            progress.set_hideout_level('pve', WORKBENCH, 1)
            reopened = ProgressManager(path)
            self.assertEqual(reopened.get_hideout_levels('regular'), {WORKBENCH: 2})
            self.assertEqual(reopened.get_hideout_levels('pve'), {WORKBENCH: 1})
            reopened.set_hideout_level('regular', WORKBENCH, 0)
            self.assertEqual(ProgressManager(path).get_hideout_levels('regular'), {WORKBENCH: 0})
            reopened.set_hideout_level('regular', WORKBENCH, None)
            self.assertEqual(reopened.get_hideout_levels('regular'), {})
            self.assertEqual(reopened.get_hideout_levels('pve'), {WORKBENCH: 1})
            self.assertEqual(reopened.get_completed_quest_ids('regular'), {'quest'})
            with self.assertRaises(ValueError):
                reopened.set_hideout_level('regular', WORKBENCH, -1)


    def test_initialize_keeps_recorded_levels_and_is_idempotent(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'progress.db'
            progress = ProgressManager(path)
            progress.set_hideout_level('regular', GENERATOR, 1)
            progress.set_hideout_level('pve', SECURITY, 1)
            progress.initialize_hideout_levels('regular', (GENERATOR, SECURITY))
            progress.initialize_hideout_levels('regular', (GENERATOR, SECURITY))
            reopened = ProgressManager(path)
            self.assertEqual(reopened.get_hideout_levels('regular'), {GENERATOR: 1, SECURITY: 0})
            self.assertEqual(reopened.get_hideout_levels('pve'), {SECURITY: 1})
            self.assertNotIn(STASH, reopened.get_hideout_levels('regular'))


class HideoutCompletionControlTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.progress = ProgressManager(self.root / 'progress.db')

        class FixtureApi:
            def get_json(self, url, callback):
                callback({'data': {}} if url.endswith('_en') else catalog(), None)

        service = ItemHideoutRequirements(FixtureApi(), self.root)
        self.transfer = ProgressTransfer(
            self.progress, QSettings(str(self.root / 'profile.ini'), QSettings.Format.IniFormat),
            self.root / 'backups',
        )
        self.thumbnails = ItemThumbnails(self.root / 'item-thumbnails')
        self.page = MyPMCHideoutPage(
            self.progress, service, lambda item_ids: {}, progress_transfer=self.transfer,
            item_thumbnails=self.thumbnails,
        )
        self.addCleanup(self.page.close)
        self.refresh()

    def open_as_legacy_profile(self):
        with closing(self.progress._connect()) as connection, connection:
            connection.execute("DROP TABLE hideout_legacy_mode")
        self.progress = ProgressManager(self.progress.database_path)
        self.page.progress = self.transfer.progress = self.progress
        self.refresh()

    def refresh(self, ll=2, pmc_level=20):
        self.page.show_profile('regular', {'Mechanic': ll}, pmc_level)

    def select(self, station_id):
        self.page.grid.cards[station_id].icon_button.click()

    def set_current(self, level):
        index = self.page.level_choice.findData(level)
        self.assertGreaterEqual(index, 0)
        self.page.level_choice.setCurrentIndex(index)
        self.page.set_level_button.click()

    def test_material_images_share_cache_and_keep_placeholder_on_failure(self):
        pending = {}
        self.thumbnails.network = object()
        self.page.show()
        self.select(WORKBENCH)
        first, = self.page.material_cards
        placeholder = first.thumbnail.pixmap().cacheKey()
        with patch.object(self.thumbnails, '_download', side_effect=pending.__setitem__) as download:
            self.page._load_material_icons()
            self.select(GENERATOR)
            self.page._load_material_icons()
            self.select(WORKBENCH)
            card, = self.page.material_cards
            self.page._load_material_icons()
            download.assert_called_once()
            url = f'https://assets.tarkov.dev/{ITEM}-icon.webp'
            self.assertIn(url, pending)
            pending[url](None)
            self.app.processEvents()
            self.assertEqual(card.thumbnail.pixmap().cacheKey(), placeholder)
            self.assertFalse(card.has_thumbnail)
            self.assertIs(self.page.material_cards[0], card)

            image = QImage(32, 16, QImage.Format.Format_RGB32)
            image.fill(QColor('green'))
            self.thumbnails.remember_item(ITEM, QPixmap.fromImage(image))
            self.app.processEvents()
            self.assertTrue(card.has_thumbnail)
            self.assertGreater(card.thumbnail.pixmap().width(), card.thumbnail.pixmap().height())
            self.assertIs(self.page.material_cards[0], card)
            self.select(GENERATOR)
            self.page._load_material_icons()
            self.assertTrue(self.page.material_cards[0].has_thumbnail)
            self.assertEqual(self.page.material_cards[0].requirements.text(), 'Qty: 2 · FIR: Not required')
            self.select(SECURITY)
            self.assertFalse(self.page.material_cards)
            self.assertTrue(self.page.empty_materials.isVisible())
            download.assert_called_once()

    def test_generator_completion_tracks_security_and_blocks_again_on_reversal(self):
        self.select(GENERATOR)
        self.set_current(0)
        self.select(SECURITY)
        self.set_current(0)
        self.select(GENERATOR)
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertIn('Requires Security level 1', self.page.completion_note.text())
        with patch.object(QMessageBox, 'question') as dialog:
            self.page._complete_upgrade()
            dialog.assert_not_called()
        self.assertEqual(self.page.levels[GENERATOR], 0)

        self.select(SECURITY)
        self.page.complete_button.click()
        self.select(GENERATOR)
        self.assertTrue(self.page.complete_button.isEnabled())
        self.select(SECURITY)
        self.set_current(0)
        self.select(GENERATOR)
        self.assertFalse(self.page.complete_button.isEnabled())

    def test_trader_level_and_quest_status_update_the_same_control(self):
        self.progress.set_hideout_level('regular', WORKBENCH, 1)
        self.progress.set_quest_status('regular', 'quest', COMPLETED)
        self.refresh(ll=1)
        self.select(WORKBENCH)
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertIn('Mechanic LL2', self.page.completion_note.text())
        self.refresh(ll=2)
        # The skill is unrecorded and must be confirmed. The quest and LL gates pass.
        self.assertTrue(self.page.complete_button.isEnabled())
        self.assertIn('Confirmation required', self.page.completion_note.text())
        self.refresh(ll=2, pmc_level=9)
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertIn('Requires PMC level 10', self.page.completion_note.text())
        self.progress.set_completed('regular', 'quest', False)
        self.refresh(ll=2)
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertIn('Quest quest requires complete', self.page.completion_note.text())

    def test_verify_completion_can_be_cancelled_or_confirmed(self):
        self.open_as_legacy_profile()
        self.select(GENERATOR)
        self.set_current(0)
        self.assertTrue(self.page.complete_button.isEnabled())
        self.assertIn('Confirmation required', self.page.completion_note.text())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Cancel) as dialog:
            self.page.complete_button.click()
            self.assertIn('could not be verified', dialog.call_args.args[2])
            self.assertIn('Security', dialog.call_args.args[2])
            self.assertEqual(dialog.call_args.args[4], QMessageBox.StandardButton.Cancel)
        self.assertEqual(self.progress.get_hideout_levels('regular')[GENERATOR], 0)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes) as dialog:
            self.page.complete_button.click()
            dialog.assert_called_once()
        self.assertEqual(self.progress.get_hideout_levels('regular')[GENERATOR], 1)

    def test_confirmation_does_not_save_an_upgrade_that_became_blocked(self):
        self.open_as_legacy_profile()
        self.select(GENERATOR)
        self.set_current(0)

        def accept_after_security_changes(*args):
            self.progress.set_hideout_level('regular', SECURITY, 0)
            self.refresh()
            return QMessageBox.StandardButton.Yes

        with patch.object(QMessageBox, 'question', side_effect=accept_after_security_changes):
            self.page.complete_button.click()
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertEqual(self.progress.get_hideout_levels('regular')[GENERATOR], 0)

    def test_manual_level_conflict_can_be_confirmed_and_reverted(self):
        self.progress.set_hideout_level('regular', SECURITY, 0)
        self.progress.set_hideout_level('pve', GENERATOR, 0)
        self.progress.set_quest_status('regular', 'quest', COMPLETED)
        self.refresh()
        self.select(GENERATOR)
        self.assertTrue(self.page.set_level_button.isEnabled())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Cancel) as dialog:
            self.set_current(1)
            self.assertIn('conflicts with recorded prerequisites', dialog.call_args.args[2])
        self.assertEqual(self.progress.get_hideout_levels('regular'), {SECURITY: 0})
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes) as dialog:
            self.set_current(1)
            dialog.assert_called_once()
        reopened = ProgressManager(self.root / 'progress.db')
        self.assertEqual(reopened.get_hideout_levels('regular'), {SECURITY: 0, GENERATOR: 1})
        self.assertEqual(reopened.get_hideout_levels('pve'), {GENERATOR: 0})
        self.assertEqual(reopened.get_quest_statuses('regular'), {'quest': COMPLETED})
        with patch.object(QMessageBox, 'question') as dialog:
            self.set_current(0)
            dialog.assert_not_called()
        self.assertEqual(self.page.level_choice.findData(None), -1)
        self.assertEqual(reopened.get_hideout_levels('regular'), {SECURITY: 0, GENERATOR: 0})

    def test_known_gates_met_with_untracked_materials_and_max_level(self):
        self.progress.set_hideout_level('regular', SECURITY, 1)
        self.refresh()
        self.select(GENERATOR)
        self.set_current(0)
        self.assertTrue(self.page.complete_button.isEnabled())
        self.assertIn('Known requirements met', self.page.details.text())
        self.assertIn('Material ownership is untracked', self.page.details.text())
        self.assertNotIn(ITEM, self.page.details.text())
        self.assertEqual(self.page.material_cards[0].requirements.text(), 'Qty: 2 · FIR: Not required')
        with patch.object(QMessageBox, 'question') as dialog:
            self.page.complete_button.click()
            self.page._complete_upgrade()
            dialog.assert_not_called()
        self.assertEqual(self.progress.get_hideout_levels('regular')[GENERATOR], 1)
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertIn('Maximum published level reached', self.page.details.text())
        self.assertEqual(self.page.level_choice.findData(2), -1)

    def test_cards_select_by_icon_and_name_and_return_to_the_overview(self):
        self.assertEqual(self.page.detail_title.text(), 'Hideout Overview')
        self.assertEqual(self.page.detail_level.text(), '5 stations')
        self.assertIn('<b>0</b> built', self.page.details.text())
        self.assertIn('<b>5</b> not built', self.page.details.text())
        self.select(GENERATOR)
        self.assertEqual(self.page.detail_title.text(), 'Generator')
        self.assertTrue(self.page.grid.cards[GENERATOR].property('selected'))
        security = self.page.grid.cards[SECURITY]
        security.name_link.linkActivated.emit('select')
        self.assertEqual(self.page.detail_title.text(), 'Security')
        self.assertTrue(security.property('selected'))
        self.assertFalse(self.page.grid.cards[GENERATOR].property('selected'))
        self.page.overview_button.click()
        self.assertEqual(self.page.detail_title.text(), 'Hideout Overview')
        self.assertFalse(security.property('selected'))

    def test_new_profile_defaults_and_published_level_limits(self):
        security = self.page.grid.cards[SECURITY]
        stash = self.page.grid.cards[STASH]
        wall = self.page.grid.cards[DEFECTIVE_WALL_ID]
        self.assertTrue(self.page.initialize_button.isHidden())
        self.assertEqual(self.progress.get_hideout_levels('regular'), {})
        for card, maximum in ((security, 1), (stash, 4), (wall, 6)):
            self.assertEqual(card.level_label.text(), f'0 / {maximum}')
            self.assertEqual(card.level_note.text(), 'Not built')
            self.assertFalse(card.minus_button.isEnabled())
        self.select(WORKBENCH)
        self.assertIn('Next upgrade: Level 1', self.page.details.text())
        self.assertIn('Requires Security level 1', self.page.details.text())
        self.assertNotIn(ITEM, self.page.details.text())
        self.assertEqual(self.page.material_cards[0].requirements.text(), 'Qty: 3 · FIR: Required')

        security.plus_button.click()
        self.assertEqual(security.level_label.text(), '1 / 1')
        self.assertEqual(security.level_note.text(), '')
        self.assertFalse(security.plus_button.isEnabled())
        security.minus_button.click()
        self.assertEqual(self.progress.get_hideout_levels('regular')[SECURITY], 0)

        stash.plus_button.click()
        self.assertEqual(stash.level_label.text(), '1 / 4')
        self.assertTrue(stash.minus_button.isEnabled())
        self.select(DEFECTIVE_WALL_ID)
        self.set_current(5)
        wall.plus_button.click()
        self.assertEqual(wall.level_label.text(), '6 / 6')
        self.assertFalse(wall.plus_button.isEnabled())

    def test_manual_card_override_confirms_and_updates_selected_dependency(self):
        generator = self.page.grid.cards[GENERATOR]
        security = self.page.grid.cards[SECURITY]
        self.select(GENERATOR)
        self.assertFalse(self.page.complete_button.isEnabled())
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Cancel) as dialog:
            generator.plus_button.click()
            self.assertIn('Requires Security level 1', dialog.call_args.args[2])
        self.assertEqual(generator.level_label.text(), '0 / 1')
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes) as dialog:
            generator.plus_button.click()
            dialog.assert_called_once()
        self.assertEqual(generator.level_label.text(), '1 / 1')
        generator.minus_button.click()
        security.plus_button.click()
        self.assertEqual(self.page.detail_title.text(), 'Generator')
        self.assertTrue(self.page.complete_button.isEnabled())
        security.minus_button.click()
        self.assertFalse(self.page.complete_button.isEnabled())
        self.assertIs(self.page.grid.cards[GENERATOR], generator)

    def test_legacy_conversion_backs_up_and_preserves_recorded_levels(self):
        self.progress.set_hideout_level('regular', SECURITY, 1)
        self.progress.set_hideout_level('pve', GENERATOR, 1)
        self.progress.set_quest_status('regular', 'quest', COMPLETED)
        self.open_as_legacy_profile()
        self.assertFalse(self.page.initialize_button.isHidden())
        self.assertEqual(self.page.grid.cards[STASH].level_note.text(), 'Confirm level')
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Cancel):
            self.page.initialize_button.click()
        with (patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes),
              patch.object(self.transfer, '_backup', side_effect=OSError)):
            self.page.initialize_button.click()
        self.assertEqual(self.progress.get_hideout_levels('regular'), {SECURITY: 1})
        self.assertEqual(list(self.transfer.backup_directory.glob('*.json')), [])

        def confirm_after_a_level_is_recorded(*args):
            self.assertIn('backup', args[2])
            self.progress.set_hideout_level('regular', GENERATOR, 1)
            return QMessageBox.StandardButton.Yes

        with patch.object(QMessageBox, 'question', side_effect=confirm_after_a_level_is_recorded):
            self.page.initialize_button.click()
        backup, = self.transfer.backup_directory.glob('*.json')
        payload = self.transfer.read(backup)
        self.assertEqual(set(payload['legacy_hideout_modes']), {'regular', 'pve'})
        self.assertEqual(len(payload['tables']['hideout_station_progress']), 3)
        reopened = ProgressManager(self.progress.database_path)
        expected = {GENERATOR: 1, SECURITY: 1, WORKBENCH: 0, STASH: 0, DEFECTIVE_WALL_ID: 0}
        self.assertEqual(reopened.get_hideout_levels('regular'), expected)
        self.assertEqual(reopened.get_hideout_levels('pve'), {GENERATOR: 1})
        self.assertEqual(reopened.get_quest_statuses('regular'), {'quest': COMPLETED})
        profile = NeededItemsProfile.from_progress(reopened, 'regular', station_ids=self.page.planner.stations)
        self.assertEqual(profile.station_levels, expected)
        self.assertTrue(self.page.initialize_button.isHidden())
        self.assertIn('<b>2</b> built', self.page.details.text())
        self.assertIn('<b>3</b> not built', self.page.details.text())
        self.page.show_profile('pve', {}, 20)
        self.assertFalse(self.page.initialize_button.isHidden())

        self.transfer.replace(payload)
        self.refresh()
        self.assertFalse(self.page.initialize_button.isHidden())
        self.assertEqual(self.progress.get_hideout_levels('regular'), {SECURITY: 1, GENERATOR: 1})

    def test_grid_reflows_with_the_splitter_and_keeps_live_cards(self):
        self.page.resize(1150, 510)
        self.page.show()
        self.page.splitter.setSizes([760, 360])
        self.app.processEvents()
        card = self.page.grid.cards[GENERATOR]
        wide = self.page.grid.columns
        self.assertGreaterEqual(wide, 4)
        self.page.splitter.setSizes([265, 900])
        self.app.processEvents()
        self.assertLess(self.page.grid.columns, wide)
        self.assertIs(self.page.grid.cards[GENERATOR], card)
        self.select(GENERATOR)
        self.assertEqual(self.page.detail_title.text(), 'Generator')
        self.assertFalse(card.icon_button.icon().isNull())

    def test_icon_cache_reuses_pending_and_local_thumbnails_with_offline_fallback(self):
        image = QImage(96, 96, QImage.Format.Format_ARGB32)
        image.fill(QColor('green'))
        encoded = QBuffer()
        self.assertTrue(encoded.open(QIODevice.OpenModeFlag.WriteOnly))
        self.assertTrue(image.save(encoded, 'PNG'))

        cache = HideoutStationIcons(self.root / 'icons', network=object())
        requests = []
        with patch.object(cache, '_download', side_effect=lambda url, fn: requests.append((url, fn))):
            self.assertTrue(cache.icon(ICON_URL).isNull())
            self.assertTrue(cache.icon(ICON_URL).isNull())
            self.assertTrue(cache.icon('https://example.org/station-security.png').isNull())
            self.assertEqual(len(requests), 1)
            requests.pop()[1](bytes(encoded.data()))
            self.assertFalse(cache.icon(ICON_URL).isNull())
            bad_url = 'https://assets.tarkov.dev/station-missing.png'
            self.assertTrue(cache.icon(bad_url).isNull())
            requests.pop()[1](b'not an image')
            self.assertTrue(cache.icon(bad_url).isNull())
            self.assertEqual(requests, [])

        files = list((self.root / 'icons').glob('*.png'))
        self.assertEqual(len(files), 1)
        self.assertEqual(QImage(str(files[0])).width(), 64)
        offline = HideoutStationIcons(self.root / 'icons')
        self.assertFalse(offline.icon(ICON_URL).isNull())
        self.assertTrue(offline.icon(bad_url).isNull())

    def test_catalog_keeps_icon_url_and_recovers_an_invalid_cached_station_name(self):
        snapshot = self.root / 'item_hideout_requirements_regular.json'
        payload = json.loads(snapshot.read_text(encoding='utf-8'))
        self.assertEqual(payload['version'], CACHE_VERSION)
        station = next(row for row in payload['stations'] if row['station_id'] == SECURITY)
        self.assertEqual(station['icon_url'], ICON_URL)
        station['station_name'] = 17
        snapshot.write_text(json.dumps(payload), encoding='utf-8')
        self.page.catalog = ItemHideoutRequirements(None, self.root)
        self.refresh()
        self.select(SECURITY)
        self.assertEqual(self.page.detail_title.text(), f'Station {SECURITY}')

    def test_items_distinguishes_an_older_snapshot_from_a_failed_refresh(self):
        source = SimpleNamespace(status=lambda mode: "stale", error=lambda mode: "", for_item=lambda *args: [])
        page = SimpleNamespace(hideout_requirements=source)
        note = "".join(ItemsPage._hideout_html(page, ITEM, "regular"))
        self.assertIn("older Hideout snapshot", note)
        self.assertNotIn("refresh failed", note)
        source.error = lambda mode: "Offline"
        note = "".join(ItemsPage._hideout_html(page, ITEM, "regular"))
        self.assertIn("refresh failed: Offline", note)

    def test_grid_demand_loads_visibility_window_and_exposes_more_after_scroll(self):
        self.page.resize(620, 410)
        self.page.show()
        self.page.splitter.setSizes([155, 440])
        self.app.processEvents()
        grid = self.page.grid
        first = {card.station_id for card in grid.visible_cards()}
        self.assertGreater(len(first), 0)
        self.assertLess(len(first), len(grid.cards))
        grid.verticalScrollBar().setValue(grid.verticalScrollBar().maximum())
        self.app.processEvents()
        last = {card.station_id for card in grid.visible_cards()}
        self.assertTrue(last - first)

    def test_offline_catalog_preserves_material_with_invalid_display_name(self):
        path = self.root / 'item_hideout_requirements_regular.json'
        payload = json.loads(path.read_text(encoding='utf-8'))
        station = next(row for row in payload['stations'] if row['station_id'] == WORKBENCH)
        station['levels'][0]['items'][0]['name'] = 17
        path.write_text(json.dumps(payload), encoding='utf-8')
        self.progress.set_hideout_level('regular', WORKBENCH, 0)
        self.page.catalog = ItemHideoutRequirements(None, self.root)
        self.refresh()
        self.select(WORKBENCH)
        details = self.page.details.text()
        card, = self.page.material_cards
        self.assertEqual(card.item_name.text(), 'Unknown item')
        self.assertNotIn(ITEM, details + card.item_name.text() + card.toolTip())
        self.assertEqual(card.requirements.text(), 'Qty: 3 · FIR: Required')
        detail = self.page.catalog.for_item('regular', ITEM)
        workbench = next(row for row in detail if row['station_id'] == WORKBENCH)
        self.assertEqual(workbench['count'], 3)
        self.assertTrue(workbench['found_in_raid'])

    def test_cold_offline_catalog_shows_unavailable_state_with_no_station_controls(self):
        attempted = []

        class OfflineApi:
            def get_json(self, url, callback):
                attempted.append(url)
                callback(None, 'Offline')

        catalog_service = ItemHideoutRequirements(OfflineApi(), self.root / 'empty')
        page = MyPMCHideoutPage(self.progress, catalog_service, lambda item_ids: {})
        self.addCleanup(page.close)
        page.show_profile('pve', {}, 1)
        self.assertEqual(catalog_service.status('pve'), 'error')
        self.assertEqual(len(attempted), 2)
        self.assertTrue(all('/pve/hideout' in url for url in attempted))
        self.assertIn('No offline Hideout snapshot', page.snapshot.text())
        self.assertIn('Offline', page.snapshot.text())
        self.assertFalse(page.grid.cards)
        self.assertFalse(page.complete_button.isEnabled())
        self.assertTrue(page.initialize_button.isHidden())
        self.assertTrue(page.reload_button.isEnabled())
        self.assertEqual(self.progress.get_hideout_levels('pve'), {})
