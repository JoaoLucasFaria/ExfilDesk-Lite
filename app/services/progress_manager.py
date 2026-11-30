"""Local quest progress storage using SQLite."""

import sqlite3
from contextlib import closing
from math import isfinite
from pathlib import Path

from app.models.game_modes import LEGACY_MODES, SQL_PROFILE_MODE, valid_profile_mode
from app.models.pmc_item_inventory import ItemInventory, MAX_ITEM_COUNT
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED, STATUS_LABELS
from app.models.seasonal_questline import local_seasonal_quest, seasonal_quest_id, seasonal_questline
from app.models.story_catalog import read_story_progress, write_story_progress
from app.services.item_recipe_catalog import _valid_id


class ProgressManager:
    """Manage manually recorded quest progress."""

    VALID_MODES = LEGACY_MODES

    def __init__(self, database_path: Path, *, start_onboarding=False) -> None:
        self.story_profile = None
        self.database_path = Path(database_path)

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        fresh_file = False
        if start_onboarding:
            try:
                fresh_file = self.database_path.stat().st_size == 0
            except FileNotFoundError:
                fresh_file = True
        self._initialize_database(fresh_file)

    def _connect(self):
        """Create a connection to the local database."""
        return sqlite3.connect(self.database_path)

    
    def _initialize_database(self, start_onboarding=False) -> None:
        """Initialize all required progress database tables."""
    
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                tables = {name for (name,) in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )}
                fresh = start_onboarding and not tables
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS hideout_legacy_mode (
                        mode TEXT PRIMARY KEY NOT NULL CHECK(mode IN ('regular', 'pve'))
                    )
                """)
                if tables and "hideout_legacy_mode" not in tables:
                    connection.executemany("INSERT INTO hideout_legacy_mode VALUES (?)",
                                           ((mode,) for mode in self.VALID_MODES))
                allowed_statuses = ", ".join(f"'{status}'" for status in STATUS_LABELS)
                status_column = (
                    f"status TEXT NOT NULL DEFAULT '{NOT_STARTED}' "
                    f"CHECK (status IN ({allowed_statuses}))"
                )
                connection.execute(f"""
                    CREATE TABLE IF NOT EXISTS quest_progress (
                        mode TEXT NOT NULL,
                        quest_id TEXT NOT NULL,
                        {status_column},
                        pinned INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (mode, quest_id)
                    )
                """)
                columns = {row[1] for row in connection.execute("PRAGMA table_info(quest_progress)")}
                if "completed" in columns:
                    connection.execute(f"ALTER TABLE quest_progress ADD COLUMN {status_column}")
                    connection.execute(
                        "UPDATE quest_progress SET status = ? WHERE completed <> 0", (COMPLETED,),
                    )
                    connection.execute("ALTER TABLE quest_progress DROP COLUMN completed")

                # Individual objective progress
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS objective_progress (
                        mode TEXT NOT NULL,
                        quest_id TEXT NOT NULL,
                        objective_id TEXT NOT NULL,
                        progress INTEGER NOT NULL DEFAULT 0
                            CHECK(progress >= 0),
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    
                        PRIMARY KEY (
                            mode,
                            quest_id,
                            objective_id
                        )
                    )
                """)
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS hideout_station_progress (
                        mode TEXT NOT NULL,
                        station_id TEXT NOT NULL,
                        level INTEGER NOT NULL CHECK(level >= 0),
                        PRIMARY KEY (mode, station_id)
                    )
                """)
                connection.execute(f"""
                    CREATE TABLE IF NOT EXISTS pmc_item_inventory (
                        mode TEXT NOT NULL CHECK({SQL_PROFILE_MODE}),
                        item_id TEXT NOT NULL,
                        owned INTEGER NOT NULL CHECK(typeof(owned) = 'integer'
                                                     AND owned BETWEEN 0 AND {MAX_ITEM_COUNT}),
                        fir INTEGER CHECK(fir IS NULL OR (typeof(fir) = 'integer' AND fir BETWEEN 0 AND owned)),
                        PRIMARY KEY (mode, item_id)
                    )
                """)
                connection.execute(f"""
                    CREATE TABLE IF NOT EXISTS pmc_tracked_goals (
                        mode TEXT NOT NULL CHECK({SQL_PROFILE_MODE}),
                        goal_id TEXT NOT NULL,
                        PRIMARY KEY (mode, goal_id)
                    )
                """)
                connection.execute(f"""
                    CREATE TABLE IF NOT EXISTS pmc_goal_observations (
                        mode TEXT PRIMARY KEY NOT NULL CHECK({SQL_PROFILE_MODE}),
                        expanded_pockets INTEGER CHECK(expanded_pockets IN (0, 1)),
                        fence_reputation REAL,
                        target_ending TEXT CHECK(target_ending IN ('survivor', 'savior', 'debtor', 'fallen')),
                        achieved_ending TEXT CHECK(achieved_ending IN ('survivor', 'savior', 'debtor', 'fallen'))
                    )
                """)

                connection.execute("""
                    CREATE TABLE IF NOT EXISTS pmc_profile_snapshot (
                        id INTEGER PRIMARY KEY CHECK(id = 1),
                        preferences TEXT NOT NULL
                    )
                """)

                connection.execute("""
                    CREATE TABLE IF NOT EXISTS pmc_onboarding (
                        id INTEGER PRIMARY KEY CHECK(id = 1),
                        active_mode TEXT CHECK(active_mode IN ('regular', 'pve'))
                    )
                """)
                for table in ("pmc_item_inventory", "pmc_tracked_goals", "pmc_goal_observations"):
                    self._allow_seasonal_modes(connection, table)
                if fresh:
                    connection.execute("INSERT INTO pmc_onboarding (id) VALUES (1)")

    @staticmethod
    def _allow_seasonal_modes(connection, table):
        # SQLite cannot alter a CHECK constraint in place. These tables have
        # no foreign keys or secondary indexes in older ExfilDesk profiles.
        schema = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,),
        ).fetchone()[0]
        original = "CHECK(mode IN ('regular', 'pve'))"
        if original not in schema:
            return
        old_table = table + "_before_seasonal"
        connection.execute(f"ALTER TABLE {table} RENAME TO {old_table}")
        connection.execute(schema.replace(original, f"CHECK({SQL_PROFILE_MODE})", 1))
        connection.execute(f"INSERT INTO {table} SELECT * FROM {old_table}")
        connection.execute(f"DROP TABLE {old_table}")

    def _validate(self, mode: str, quest_id: str) -> None:
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")

        if not isinstance(quest_id, str) or not quest_id:
            raise ValueError("Invalid quest ID.")

    def _seasonal_progress(self, mode, quest_id):
        if self.story_profile is None:
            return None
        return local_seasonal_quest(mode, quest_id)

    @staticmethod
    def _story_quest_status(quest, done):
        if quest.completion_key in done:
            return COMPLETED
        if quest.progress_key("failed") in done:
            return FAILED
        if quest.acceptance_key in done:
            return ACTIVE
        return NOT_STARTED

    def _story_quest_statuses(self, mode):
        catalog = seasonal_questline(mode)
        if self.story_profile is None or catalog is None:
            return {}
        done = self._read_story_done(mode)
        return {
            seasonal_quest_id(mode, quest.key): status
            for quest in catalog.quests.values()
            if (status := self._story_quest_status(quest, done)) != NOT_STARTED
        }

    def _read_story_done(self, mode):
        try:
            done, _ = read_story_progress(self.story_profile, mode)
            return done
        except (TypeError, ValueError, RecursionError):
            return set()

    def _write_story_quest(self, mode, done, choices):
        write_story_progress(self.story_profile, mode, done, choices)
        if self.story_profile.status().value:
            raise OSError("Could not save Seasonal quest progress.")

    def get_state(self, mode: str, quest_id: str) -> dict:
        """Return the recorded status and the existing completion/pin view."""
        self._validate(mode, quest_id)
        with closing(self._connect()) as connection:
            row = connection.execute("""
                SELECT status, pinned FROM quest_progress
                WHERE mode = ? AND quest_id = ?
            """, (mode, quest_id)).fetchone()
        status, pinned = row or (NOT_STARTED, 0)
        if quest := self._seasonal_progress(mode, quest_id):
            done = self._read_story_done(mode)
            status = self._story_quest_status(quest, done)
        return {"status": status, "completed": status == COMPLETED, "pinned": bool(pinned)}

    def set_quest_status(self, mode: str, quest_id: str, status: str) -> None:
        """Replace the quest's recorded status, preserving pins and objectives."""
        self._validate(mode, quest_id)
        if not isinstance(status, str) or status not in STATUS_LABELS:
            raise ValueError("Invalid quest status.")
        if quest := self._seasonal_progress(mode, quest_id):
            done, choices = read_story_progress(self.story_profile, mode)
            failed_key = quest.progress_key("failed")
            done.difference_update((quest.completion_key, failed_key))
            if status == COMPLETED:
                done.add(quest.completion_key)
            elif status == ACTIVE:
                done.add(quest.acceptance_key)
            elif status == FAILED:
                done.discard(quest.acceptance_key)
                done.add(failed_key)
            else:
                done.discard(quest.acceptance_key)
            self._write_story_quest(mode, done, choices)
            return
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO quest_progress (mode, quest_id, status)
                    VALUES (?, ?, ?)
                    ON CONFLICT(mode, quest_id)
                    DO UPDATE SET status = excluded.status, updated_at = CURRENT_TIMESTAMP
                """, (mode, quest_id, status))

    def set_completed(self, mode: str, quest_id: str, completed: bool) -> None:
        """Compatibility API used by Quests. Undo applies to completed rows."""
        if completed:
            self.set_quest_status(mode, quest_id, COMPLETED)
            return
        self._validate(mode, quest_id)
        if quest := self._seasonal_progress(mode, quest_id):
            done, choices = read_story_progress(self.story_profile, mode)
            if quest.completion_key in done:
                done.remove(quest.completion_key)
                self._write_story_quest(mode, done, choices)
            return
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    UPDATE quest_progress SET status = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE mode = ? AND quest_id = ? AND status = ?
                """, (NOT_STARTED, mode, quest_id, COMPLETED))

    def complete_pinned_quest(self, mode: str, quest_id: str) -> bool:
        """Complete a quest still on the active pin list, preserving its pin."""
        self._validate(mode, quest_id)
        if self._seasonal_progress(mode, quest_id):
            state = self.get_state(mode, quest_id)
            if state["completed"] or not state["pinned"]:
                return False
            self.set_completed(mode, quest_id, True)
            return True
        with closing(self._connect()) as connection, connection:
            changed = connection.execute("""
                UPDATE quest_progress SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE mode = ? AND quest_id = ? AND pinned = 1 AND status <> ?
            """, (COMPLETED, mode, quest_id, COMPLETED))
            return changed.rowcount == 1

    def set_pinned(self, mode: str, quest_id: str, pinned: bool) -> None:
        """Update the pin independently of the quest status."""
        self._validate(mode, quest_id)
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO quest_progress (mode, quest_id, pinned)
                    VALUES (?, ?, ?)
                    ON CONFLICT(mode, quest_id)
                    DO UPDATE SET pinned = excluded.pinned, updated_at = CURRENT_TIMESTAMP
                """, (mode, quest_id, int(pinned)))

    def get_completed_quest_ids(self, mode: str) -> set[str]:
        """Return completed IDs for legacy views and callers."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT quest_id FROM quest_progress WHERE mode = ? AND status = ?
            """, (mode, COMPLETED)).fetchall()
        return {row[0] for row in rows} | {
            qid for qid, status in self._story_quest_statuses(mode).items() if status == COMPLETED
        }

    def get_quest_statuses(self, mode: str) -> dict[str, str]:
        """Read one mode's status snapshot. Missing IDs are Not Started."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT quest_id, status FROM quest_progress WHERE mode = ? AND status <> ?
            """, (mode, NOT_STARTED)).fetchall()
        return dict(rows) | self._story_quest_statuses(mode)

    def get_pinned_quests(self, mode: str, *, include_completed: bool = True) -> list[str]:
        """Return saved pins, optionally excluding completed quests from active lists."""

        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")

        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT quest_id
                FROM quest_progress
                WHERE mode = ? AND pinned = 1 AND (? OR status <> ?)
                ORDER BY updated_at DESC
            """, (mode, include_completed, COMPLETED)).fetchall()

        story_statuses = {} if include_completed else self._story_quest_statuses(mode)
        return [row[0] for row in rows if story_statuses.get(row[0]) != COMPLETED]

    
    def get_objective_progress(
        self,
        mode: str,
        quest_id: str,
        objective_id: str
    ) -> int:
        """Return the manually saved objective progress."""

        self._validate(mode, quest_id)

        if not objective_id:
            raise ValueError("Invalid objective ID.")

        if quest := self._seasonal_progress(mode, quest_id):
            return self.get_quest_objective_progress(mode, quest_id).get(objective_id, 0)
        with closing(self._connect()) as connection:
            row = connection.execute("""
                SELECT progress
                FROM objective_progress
                WHERE mode = ?
                  AND quest_id = ?
                  AND objective_id = ?
            """, (mode, quest_id, objective_id)).fetchone()

        return int(row[0]) if row else 0


    def set_objective_progress(
        self,
        mode: str,
        quest_id: str,
        objective_id: str,
        progress: int
    ) -> None:
        """Save the progress of a single quest objective."""

        self._validate(mode, quest_id)

        if not isinstance(objective_id, str) or not objective_id:
            raise ValueError("Invalid objective ID.")

        if type(progress) is not int or progress < 0:
            raise ValueError("Progress must be a non-negative integer.")

        if quest := self._seasonal_progress(mode, quest_id):
            if objective_id not in dict(quest.objectives) or progress > 1:
                raise ValueError("Invalid Seasonal objective progress.")
            done, choices = read_story_progress(self.story_profile, mode)
            key = quest.progress_key(objective_id)
            if progress:
                done.add(key)
            else:
                done.discard(key)
            self._write_story_quest(mode, done, choices)
            return
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO objective_progress
                        (mode, quest_id, objective_id, progress)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(mode, quest_id, objective_id)
                    DO UPDATE SET
                        progress = excluded.progress,
                        updated_at = CURRENT_TIMESTAMP
                """, (mode, quest_id, objective_id, progress))

    
    def get_quest_objective_progress(
        self,
        mode: str,
        quest_id: str
    ) -> dict[str, int]:
        """Return all saved objective progress for a quest."""
    
        self._validate(mode, quest_id)
    
        if quest := self._seasonal_progress(mode, quest_id):
            done = self._read_story_done(mode)
            return {step: 1 for step, _ in quest.objectives if quest.progress_key(step) in done}
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT objective_id, progress
                FROM objective_progress
                WHERE mode = ? AND quest_id = ?
            """, (mode, quest_id)).fetchall()
    
        return {
            objective_id: int(progress)
            for objective_id, progress in rows
        }

    def get_all_quest_objective_progress(self, mode: str) -> dict[str, dict[str, int]]:
        """Read recorded objective counts for one mode in a single query."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT quest_id, objective_id, progress FROM objective_progress WHERE mode = ?
            """, (mode,))
            result = {}
            for quest_id, objective_id, value in rows:
                result.setdefault(quest_id, {})[objective_id] = int(value)
        catalog = seasonal_questline(mode)
        if self.story_profile is not None and catalog:
            done = self._read_story_done(mode)
            for quest in catalog.quests.values():
                counts = {step: 1 for step, _ in quest.objectives if quest.progress_key(step) in done}
                if counts:
                    result[seasonal_quest_id(mode, quest.key)] = counts
        return result

    def get_hideout_levels(self, mode: str, *, station_ids=()) -> dict[str, int]:
        """Read saved levels and default known catalog stations in modern profiles to zero."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        with closing(self._connect()) as connection:
            connection.execute("BEGIN")
            levels = dict(connection.execute(
                "SELECT station_id, level FROM hideout_station_progress WHERE mode = ?",
                (mode,),
            ))
            if station_ids and not connection.execute(
                "SELECT 1 FROM hideout_legacy_mode WHERE mode = ?", (mode,),
            ).fetchone():
                for station_id in station_ids:
                    levels.setdefault(station_id, 0)
            return levels

    def set_hideout_level(self, mode: str, station_id: str, level: int | None) -> None:
        """Save a reported level. The caller validates it against the current catalog."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        if not isinstance(station_id, str) or not station_id.strip():
            raise ValueError("Invalid station ID.")
        if level is not None and (type(level) is not int or level < 0):
            raise ValueError("Station level must be a non-negative integer.")
        with closing(self._connect()) as connection, connection:
            if level is None:
                connection.execute(
                    "DELETE FROM hideout_station_progress WHERE mode = ? AND station_id = ?",
                    (mode, station_id),
                )
            else:
                connection.execute("""
                    INSERT INTO hideout_station_progress (mode, station_id, level)
                    VALUES (?, ?, ?)
                    ON CONFLICT(mode, station_id) DO UPDATE SET level = excluded.level
                """, (mode, station_id, level))

    def initialize_hideout_levels(self, mode: str, station_ids: tuple[str, ...]) -> None:
        """Record zero for eligible missing stations without overwriting progress."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        if any(not isinstance(station_id, str) or not station_id.strip() for station_id in station_ids):
            raise ValueError("Invalid station ID.")
        with closing(self._connect()) as connection, connection:
            self._insert_missing_hideout_levels(connection, mode, station_ids)

    @staticmethod
    def _insert_missing_hideout_levels(connection, mode, station_ids):
        connection.executemany("""
            INSERT INTO hideout_station_progress (mode, station_id, level)
            VALUES (?, ?, 0)
            ON CONFLICT(mode, station_id) DO NOTHING
        """, ((mode, station_id) for station_id in station_ids))

    def get_item_inventory(self, mode: str) -> dict[str, ItemInventory]:
        """Read recorded counts in one mode. Missing rows have unknown quantities."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT item_id, owned, fir FROM pmc_item_inventory WHERE mode = ?", (mode,)
            )
            return {item_id: ItemInventory(owned, fir) for item_id, owned, fir in rows}

    def set_item_inventory(self, mode: str, item_id: str, counts: ItemInventory | None) -> None:
        """Set both counters atomically, or remove the record when counts is None."""
        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        if not _valid_id(item_id):
            raise ValueError("Invalid item ID.")
        if counts is not None and not isinstance(counts, ItemInventory):
            raise ValueError("Invalid item counts.")
        with closing(self._connect()) as connection, connection:
            if counts is None:
                connection.execute("DELETE FROM pmc_item_inventory WHERE mode = ? AND item_id = ?",
                                   (mode, item_id.lower()))
            else:
                connection.execute("""
                    INSERT INTO pmc_item_inventory (mode, item_id, owned, fir)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT (mode, item_id) DO UPDATE SET owned = excluded.owned, fir = excluded.fir
                """, (mode, item_id.lower(), counts.owned, counts.fir))

    def get_main_goals_selection(self, mode: str):
        """Read tracked goals and explicit observations from one mode."""
        from app.models.pmc_main_goals import (
            MAIN_GOAL_IDS, CampaignObservations, MainGoalsObservations, MainGoalsSelection,
        )

        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN")
            tracked = frozenset(goal_id for (goal_id,) in connection.execute(
                "SELECT goal_id FROM pmc_tracked_goals WHERE mode = ?", (mode,),
            ) if goal_id in MAIN_GOAL_IDS)
            stored = connection.execute("""
                SELECT expanded_pockets, fence_reputation, target_ending, achieved_ending
                FROM pmc_goal_observations WHERE mode = ?
            """, (mode,)).fetchone()
        pockets, reputation, target, achieved = stored or (None, None, None, None)
        return MainGoalsSelection(tracked, MainGoalsObservations(
            mode, None if pockets is None else bool(pockets), reputation,
            CampaignObservations(target_ending=target, achieved_ending=achieved),
        ))

    def set_main_goal_tracked(self, mode: str, goal_id: str, tracked: bool) -> None:
        from app.models.pmc_main_goals import MAIN_GOAL_IDS

        if not valid_profile_mode(mode) or goal_id not in MAIN_GOAL_IDS or type(tracked) is not bool:
            raise ValueError("Invalid Main Goal selection.")
        with closing(self._connect()) as connection, connection:
            if tracked:
                connection.execute("""
                    INSERT INTO pmc_tracked_goals (mode, goal_id) VALUES (?, ?)
                    ON CONFLICT(mode, goal_id) DO NOTHING
                """, (mode, goal_id))
            else:
                connection.execute("DELETE FROM pmc_tracked_goals WHERE mode = ? AND goal_id = ?", (mode, goal_id))

    def set_main_goal_observation(self, mode: str, field: str, value) -> None:
        """Edit one manual fact, preserving all the other observations."""
        from app.models.pmc_main_goals import ENDING_IDS

        if not valid_profile_mode(mode):
            raise ValueError("Invalid game mode.")
        if field == "expanded_pockets":
            valid = value is None or type(value) is bool
        elif field == "fence_reputation":
            valid = value is None or (type(value) in (int, float) and isfinite(value))
        elif field in ("target_ending", "achieved_ending"):
            valid = value is None or value in ENDING_IDS
        else:
            raise ValueError("Unknown Main Goal observation.")
        if not valid:
            raise ValueError("Invalid Main Goal observation.")
        # The column name is selected above from the fixed schema.
        with closing(self._connect()) as connection, connection:
            if value is None:
                connection.execute(f"UPDATE pmc_goal_observations SET {field} = NULL WHERE mode = ?", (mode,))
            else:
                connection.execute(f"""
                    INSERT INTO pmc_goal_observations (mode, {field}) VALUES (?, ?)
                    ON CONFLICT(mode) DO UPDATE SET {field} = excluded.{field}
                """, (mode, value))
