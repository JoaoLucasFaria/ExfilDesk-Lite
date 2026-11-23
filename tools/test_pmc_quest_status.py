"""Quest state persistence and progression regressions using temporary databases."""
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_visibility import availability_label, lane_for
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED
from app.services.progress_manager import ProgressManager


def dependency(quest, *states):
    return {"task": quest, "status": list(states)}


def task(qid, *requirements):
    return {"id": qid, "name": qid, "taskRequirements": list(requirements)}


class QuestStatusPersistenceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "progress.db"

    def create_legacy_profile(self):
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.executescript("""
                CREATE TABLE quest_progress (
                    mode TEXT NOT NULL, quest_id TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0, pinned INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (mode, quest_id)
                );
                CREATE TABLE objective_progress (
                    mode TEXT NOT NULL, quest_id TEXT NOT NULL, objective_id TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress >= 0),
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (mode, quest_id, objective_id)
                );
                INSERT INTO quest_progress VALUES
                    ('regular', 'quest', 1, 1, '2026-01-02 03:04:05'),
                    ('pve', 'quest', 0, 1, '2026-01-03 04:05:06'),
                    ('pve', 'pve-completed', 1, 0, '2026-01-05 00:00:00');
                INSERT INTO objective_progress (mode, quest_id, objective_id, progress)
                    VALUES ('regular', 'quest', 'objective', 7);
            """)

    def test_legacy_migration_preserves_rows_and_has_one_status_column(self):
        self.create_legacy_profile()
        progress = ProgressManager(self.database)
        self.assertEqual(progress.get_state("regular", "quest"),
                         {"status": COMPLETED, "completed": True, "pinned": True})
        self.assertEqual(progress.get_state("pve", "quest"),
                         {"status": NOT_STARTED, "completed": False, "pinned": True})
        self.assertEqual(progress.get_completed_quest_ids("pve"), {"pve-completed"})
        self.assertEqual(progress.get_objective_progress("regular", "quest", "objective"), 7)
        with closing(sqlite3.connect(self.database)) as connection, connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(quest_progress)")}
            self.assertNotIn("completed", columns)
            self.assertIn("status", columns)
            timestamp = connection.execute(
                "SELECT updated_at FROM quest_progress WHERE mode='regular' AND quest_id='quest'"
            ).fetchone()[0]
            self.assertEqual(timestamp, "2026-01-02 03:04:05")
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("UPDATE quest_progress SET status = 'bogus'")
        self.assertEqual(ProgressManager(self.database).get_quest_statuses("regular"),
                         {"quest": COMPLETED})

    def test_migration_rolls_back_if_legacy_column_is_still_in_use(self):
        self.create_legacy_profile()
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute("CREATE INDEX custom_completion_index ON quest_progress(completed)")
        with self.assertRaises(sqlite3.OperationalError):
            ProgressManager(self.database)
        with closing(sqlite3.connect(self.database)) as connection, connection:
            self.assertEqual(connection.execute(
                "SELECT completed, pinned FROM quest_progress WHERE mode='regular'"
            ).fetchone(), (1, 1))
            columns = {row[1] for row in connection.execute("PRAGMA table_info(quest_progress)")}
            self.assertNotIn("status", columns)

    def test_status_transitions_survive_reopen_and_keep_modes_separate(self):
        progress = ProgressManager(self.database)
        progress.set_pinned("regular", "quest", True)
        progress.set_objective_progress("regular", "quest", "objective", 3)
        progress.set_quest_status("pve", "quest", ACTIVE)
        self.assertEqual(progress.get_state("regular", "quest")["status"], NOT_STARTED)
        for status in (ACTIVE, COMPLETED, ACTIVE, FAILED, NOT_STARTED):
            with self.subTest(status=status):
                progress.set_quest_status("regular", "quest", status)
                progress = ProgressManager(self.database)
                self.assertEqual(progress.get_state("regular", "quest")["status"], status)
                self.assertEqual(progress.get_completed_quest_ids("regular"),
                                 {"quest"} if status == COMPLETED else set())
                self.assertEqual(progress.get_quest_statuses("pve"), {"quest": ACTIVE})
        self.assertEqual(progress.get_quest_statuses("regular"), {})
        self.assertEqual(progress.get_pinned_quests("regular"), ["quest"])
        self.assertEqual(progress.get_objective_progress("regular", "quest", "objective"), 3)

    def test_legacy_completion_api_uses_the_same_status(self):
        progress = ProgressManager(self.database)
        progress.set_quest_status("regular", "quest", FAILED)
        progress.set_completed("regular", "quest", False)
        self.assertEqual(progress.get_state("regular", "quest")["status"], FAILED)
        progress.set_completed("regular", "quest", True)
        self.assertEqual(progress.get_state("regular", "quest")["status"], COMPLETED)
        progress.set_completed("regular", "quest", False)
        self.assertEqual(progress.get_state("regular", "quest")["status"], NOT_STARTED)


class QuestStatusAvailabilityTests(unittest.TestCase):
    def evaluate(self, tasks, statuses, *, extra=None, ll=None):
        return evaluate_quests(tasks, None, 50, "USEC", extra,
                               trader_levels=ll, mode="regular", tour_stage=8,
                               quest_statuses=statuses)

    def test_dependency_accepts_only_documented_statuses(self):
        tasks = [task("parent")] + [
            task("need-active", dependency("parent", "active")),
            task("need-failed", dependency("parent", "failed")),
            task("need-complete", dependency("parent", "complete")),
            task("need-either", dependency("parent", "active", "complete")),
            task("untracked", dependency("parent", "available-for-finish")),
        ]
        expected = {
            NOT_STARTED: set(), ACTIVE: {"need-active", "need-either"},
            COMPLETED: {"need-complete", "need-either"}, FAILED: {"need-failed"},
        }
        for status, available in expected.items():
            with self.subTest(status=status):
                results = self.evaluate(tasks, {"parent": status})
                self.assertEqual({qid for qid in results if qid.startswith("need-")
                                  and lane_for(results[qid]) == "Available"}, available)
                self.assertEqual(results["untracked"].state, "needs_review")

    def test_or_paths_and_failure_only_gate_use_recorded_status(self):
        tasks = [
            task("parent"), task("other"),
            task("target", dependency("parent", "failed"), dependency("other", "active")),
        ]
        extra = {row["id"]: {} for row in tasks}
        extra["target"] = {"requiresAnyOf": ["parent", "other"]}
        result = self.evaluate(tasks, {"other": ACTIVE}, extra=extra)["target"]
        self.assertEqual(result.satisfied_alternatives, ("other",))
        self.assertEqual(lane_for(result), "Available")
        extra["target"]["onlyAfterFailure"] = True
        self.assertEqual(lane_for(self.evaluate(tasks, {"other": ACTIVE}, extra=extra)["target"]), "Upcoming")
        self.assertEqual(lane_for(self.evaluate(tasks, {"parent": FAILED}, extra=extra)["target"]), "Available")
        self.assertEqual(lane_for(self.evaluate(tasks, {}, extra=extra)["target"]), "Upcoming")
        extra["target"] = {"onlyAfterFailure": True}
        without_failure_edge = [*tasks[:-1], task("target")]
        self.assertEqual(
            self.evaluate(without_failure_edge, {"parent": FAILED}, extra=extra)["target"].state,
            "needs_review",
        )

    def test_quest_failure_condition_warns_without_mutating_recorded_status(self):
        rival = task("rival", dependency("branch", "active"))
        rival["failConditions"] = [
            {"type": "taskStatus", **dependency("branch", "complete")},
            {"type": "extract"},
        ]
        tasks = [task("branch"), rival]
        statuses = {"branch": COMPLETED, "rival": ACTIVE}
        result = self.evaluate(tasks, statuses)["rival"]
        self.assertEqual(result.state, ACTIVE)
        self.assertIn("exclusive branch", " ".join(result.reasons))
        self.assertEqual(statuses, {"branch": COMPLETED, "rival": ACTIVE})
        self.assertEqual(self.evaluate(tasks, {"branch": COMPLETED})["rival"].state, "needs_review")
        self.assertEqual(lane_for(self.evaluate(tasks, {"branch": ACTIVE})["rival"]), "Available")

    def test_counter_and_manual_availability_use_only_their_own_input(self):
        opener = "5d24b81486f77439c92d6ba8"  # Acquaintance
        gated = task("gated")
        gated["trader"] = "Jaeger"
        gated["otherRequirements"] = [{
            "type": "globalVariable", "variableId": "6a43a01ccc83aceedd35f09c",
            "compareMethod": ">=", "value": 1,
        }]
        for status in (NOT_STARTED, ACTIVE, FAILED, COMPLETED, NOT_STARTED):
            with self.subTest(status=status):
                entries = self.evaluate([task(opener), gated], {opener: status}, ll={"Jaeger": 1})
                self.assertEqual(lane_for(entries["gated"]), "Available" if status == COMPLETED else "Upcoming")
                if status != NOT_STARTED:
                    self.assertEqual(lane_for(entries[opener], {opener}), status.title())
                    self.assertEqual(availability_label(entries[opener], forced_unavailable={opener}),
                                     status.title())

    def test_status_snapshot_is_authoritative_for_completion(self):
        rows = [task("parent"), task("target", dependency("parent", "complete"))]
        result = evaluate_quests(rows, {"parent"}, 50, "USEC", quest_statuses={"parent": ACTIVE})
        self.assertEqual(result["parent"].state, ACTIVE)
        self.assertEqual(result["target"].state, "upcoming")
