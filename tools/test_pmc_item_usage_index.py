"""Indexed PMC usage shares live Needed Items rules and report versions."""

from dataclasses import replace
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from app.models.pmc_needed_items import NeededItemsProfile
from app.models.quest_status import ACTIVE, COMPLETED
from app.services.pmc_item_usage_index import NeededItemsInputs, PmcItemUsageIndex, usage_horizon
from tools.test_pmc_needed_items import DEPENDENCY, ITEM, OTHER_ITEM, STATION, objective, planner, quest, tier


class PmcItemUsageIndexTests(TestCase):
    def inputs(self, profile):
        tasks = [
            quest("Available", objective("give", 3, fir=True)),
            quest("Active", objective("deliver", 5)),
            quest("Future", objective("later"), minPlayerLevel=40),
            quest("Done", objective("done")),
            quest("Uncertain", objective("verify"), requiredPrestige=1),
            quest("Similar", objective("different", items=(OTHER_ITEM,))),
        ]
        return NeededItemsInputs(profile, tasks, list(planner(tier(1, 6, dependencies=({"station": DEPENDENCY, "level": 1},)),
                        tier(2, 9, fir=True)).stations.values()), {}, {task["id"]: {} for task in tasks})

    def test_report_classifies_known_sources_and_excludes_completed_requirements(self):
        profile = NeededItemsProfile("regular", quest_statuses={"Active": ACTIVE, "Done": COMPLETED},
                                     objective_progress={"Active": {"deliver": 1}},
                                     station_levels={STATION: 0, DEPENDENCY: 0})
        report = self.inputs(profile).build()
        rows = report.by_item[ITEM]
        self.assertEqual({row.source.name: usage_horizon(row) for row in rows if row.source.source_type == "quest"},
                         {"Available": "Current", "Active": "Current", "Future": "Future", "Uncertain": "Verify"})
        hideout_rows = [row for row in rows if row.source.source_type == "hideout"]
        self.assertEqual([(row.source.upgrade_level, usage_horizon(row), row.required, row.found_in_raid)
                          for row in hideout_rows], [(1, "Current", 6, False), (2, "Future", 9, True)])
        self.assertTrue(hideout_rows[0].source.blockers)
        self.assertEqual(report.by_item[OTHER_ITEM][0].source.name, "Similar")
        self.assertNotIn("d" * 24, report.by_item)
        self.assertIn((3, True), [(row.required, row.found_in_raid) for row in rows])
        done = self.inputs(replace(profile, station_levels={STATION: 2, DEPENDENCY: 1})).build()
        self.assertFalse(any(row.source.source_type == "hideout" for row in done.by_item[ITEM]))

    def test_reuses_versions_and_rejects_superseded_futures_across_modes(self):
        index = PmcItemUsageIndex()
        held = Event()
        started = Event()
        profile = NeededItemsProfile("regular", station_levels={STATION: 0, DEPENDENCY: 0})
        original = NeededItemsInputs.build

        def build(inputs):
            if inputs.profile == profile:
                started.set()
                if not held.wait(5):
                    raise TimeoutError("Fixture did not release worker")
            return original(inputs)

        with patch.object(NeededItemsInputs, "build", autospec=True, side_effect=build) as builds:
            first = index.request(self.inputs(profile))
            try:
                self.assertTrue(started.wait(3))
                self.assertIs(index.request(self.inputs(profile)), first)
                pve = index.request(self.inputs(replace(profile, mode="pve")))
                self.assertEqual(pve.result(3).mode, "pve")
                updated_profile = replace(profile, quest_statuses={"Available": COMPLETED})
                updated = index.request(self.inputs(updated_profile))
                self.assertFalse(index.is_current("regular", first))
                self.assertTrue(index.is_current("pve", pve))
                self.assertNotIn("Available", [row.source.name for row in updated.result(3).by_item[ITEM]])
                self.assertIs(index.request(self.inputs(updated_profile)), updated)
                self.assertEqual(builds.call_count, 3)
            finally:
                held.set()
                first.result(5)
