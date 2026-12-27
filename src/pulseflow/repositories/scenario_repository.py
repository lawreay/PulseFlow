"""Persistence operations for scenarios and event-count milestones."""

from __future__ import annotations

import sqlite3
import unicodedata

from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository


class ScenarioRepository:
    """Stores scenario configuration and durable milestone execution state."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.library = LibraryRepository(database)

    @staticmethod
    def _category_sequence(category_id: int, category_ids: list[int] | None) -> list[int]:
        values = [category_id, *(category_ids or [])]
        if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
            raise ValueError("Category IDs must be integers")
        return list(dict.fromkeys(values))

    def create_scenario(
        self,
        name: str,
        category_id: int,
        selection_mode: str = "sequential",
        seed: int = 0,
        category_ids: list[int] | None = None,
    ) -> int:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Scenario name cannot be empty")
        if selection_mode not in {"sequential", "seeded_random"}:
            raise ValueError("Selection mode must be 'sequential' or 'seeded_random'")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("Seed must be an integer")
        selected_ids = self._category_sequence(category_id, category_ids)
        try:
            with self.database.transaction() as db:
                for selected_id in selected_ids:
                    self.library._require_category(db, selected_id)
                cursor = db.execute(
                    "INSERT INTO scenarios(name, name_key, category_id, selection_mode, seed) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (clean, clean.casefold(), category_id, selection_mode, seed),
                )
                scenario_id = int(cursor.lastrowid)
                db.executemany(
                    "INSERT INTO scenario_categories(scenario_id, category_id, position) "
                    "VALUES (?, ?, ?)",
                    [(scenario_id, value, index) for index, value in enumerate(selected_ids)],
                )
                return scenario_id
        except sqlite3.IntegrityError as exc:
            raise ValueError("A scenario with this name already exists") from exc

    def get_scenario(self, scenario_id: int) -> dict[str, object]:
        with self.database.transaction() as db:
            row = db.execute(
                "SELECT id, name, category_id, selection_mode, seed FROM scenarios WHERE id = ?",
                (scenario_id,),
            ).fetchone()
            if row is None:
                raise KeyError("Scenario not found")
            result = dict(row)
            result["category_ids"] = [
                int(item["category_id"])
                for item in db.execute(
                    "SELECT category_id FROM scenario_categories "
                    "WHERE scenario_id = ? ORDER BY position",
                    (scenario_id,),
                ).fetchall()
            ]
            return result

    def list_scenarios(self) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            rows = db.execute(
                "SELECT id, name, category_id, selection_mode, seed "
                "FROM scenarios ORDER BY name COLLATE NOCASE"
            ).fetchall()
            result = []
            for row in rows:
                scenario = dict(row)
                scenario["category_ids"] = [
                    int(item["category_id"])
                    for item in db.execute(
                        "SELECT category_id FROM scenario_categories "
                        "WHERE scenario_id = ? ORDER BY position",
                        (scenario["id"],),
                    ).fetchall()
                ]
                result.append(scenario)
            return result

    def update_scenario(
        self,
        scenario_id: int,
        name: str,
        category_id: int,
        selection_mode: str,
        seed: int,
        category_ids: list[int] | None = None,
    ) -> None:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Scenario name cannot be empty")
        if selection_mode not in {"sequential", "seeded_random"}:
            raise ValueError("Unsupported selection mode")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("Seed must be an integer")
        try:
            with self.database.transaction() as db:
                existing = db.execute(
                    "SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)
                ).fetchone()
                if existing is None:
                    raise KeyError("Scenario not found")
                if category_ids is None:
                    current_ids = [
                        int(row["category_id"])
                        for row in db.execute(
                            "SELECT category_id FROM scenario_categories "
                            "WHERE scenario_id = ? ORDER BY position",
                            (scenario_id,),
                        ).fetchall()
                    ]
                    selected_ids = list(dict.fromkeys([category_id, *current_ids]))
                else:
                    selected_ids = self._category_sequence(category_id, category_ids)
                for selected_id in selected_ids:
                    self.library._require_category(db, selected_id)
                db.execute(
                    "UPDATE scenarios SET name = ?, name_key = ?, category_id = ?, "
                    "selection_mode = ?, seed = ? WHERE id = ?",
                    (clean, clean.casefold(), category_id, selection_mode, seed, scenario_id),
                )
                db.execute("DELETE FROM scenario_categories WHERE scenario_id = ?", (scenario_id,))
                db.executemany(
                    "INSERT INTO scenario_categories(scenario_id, category_id, position) "
                    "VALUES (?, ?, ?)",
                    [(scenario_id, value, index) for index, value in enumerate(selected_ids)],
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("A scenario with this name already exists") from exc

    def set_scenario_categories(self, scenario_id: int, category_ids: list[int]) -> None:
        if not category_ids:
            raise ValueError("A scenario must have at least one category")
        selected_ids = self._category_sequence(category_ids[0], category_ids[1:])
        with self.database.transaction() as db:
            scenario = db.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
            if scenario is None:
                raise KeyError("Scenario not found")
            for category_id in selected_ids:
                self.library._require_category(db, category_id)
            db.execute("DELETE FROM scenario_categories WHERE scenario_id = ?", (scenario_id,))
            db.executemany(
                "INSERT INTO scenario_categories(scenario_id, category_id, position) "
                "VALUES (?, ?, ?)",
                [(scenario_id, value, index) for index, value in enumerate(selected_ids)],
            )
            db.execute(
                "UPDATE scenarios SET category_id = ? WHERE id = ?",
                (selected_ids[0], scenario_id),
            )

    def list_category_ids(self, scenario_id: int) -> list[int]:
        with self.database.transaction() as db:
            if (
                db.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
                is None
            ):
                raise KeyError("Scenario not found")
            return [
                int(row["category_id"])
                for row in db.execute(
                    "SELECT category_id FROM scenario_categories "
                    "WHERE scenario_id = ? ORDER BY position",
                    (scenario_id,),
                ).fetchall()
            ]

    def delete_scenario(self, scenario_id: int) -> None:
        with self.database.transaction() as db:
            cursor = db.execute("DELETE FROM scenarios WHERE id = ?", (scenario_id,))
            if cursor.rowcount == 0:
                raise KeyError("Scenario not found")

    def add_milestone(
        self,
        scenario_id: int,
        name: str,
        trigger_at: int,
        repeat_every: int | None = None,
        message: str | None = None,
        enabled: bool = True,
        priority: int = 0,
    ) -> int:
        clean = unicodedata.normalize("NFC", name.strip())
        content = unicodedata.normalize("NFC", (message if message is not None else name).strip())
        if not clean:
            raise ValueError("Milestone name cannot be empty")
        if not content:
            raise ValueError("Milestone message cannot be empty")
        if isinstance(trigger_at, bool) or not isinstance(trigger_at, int) or trigger_at <= 0:
            raise ValueError("Milestone trigger must be a positive integer")
        if repeat_every is not None and (
            isinstance(repeat_every, bool) or not isinstance(repeat_every, int) or repeat_every <= 0
        ):
            raise ValueError("Repeat interval must be a positive integer")
        if not isinstance(enabled, bool):
            raise ValueError("Milestone enabled state must be a boolean")
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise ValueError("Milestone priority must be an integer")
        with self.database.transaction() as db:
            scenario = db.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
            if scenario is None:
                raise KeyError("Scenario not found")
            cursor = db.execute(
                "INSERT INTO milestones(scenario_id, name, message, trigger_at, repeat_every, "
                "enabled, priority) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (scenario_id, clean, content, trigger_at, repeat_every, int(enabled), priority),
            )
            return int(cursor.lastrowid)

    def list_milestones(self, scenario_id: int) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            scenario = db.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
            if scenario is None:
                raise KeyError("Scenario not found")
            return [
                dict(row)
                for row in db.execute(
                    "SELECT m.id, m.scenario_id, m.name, m.message, m.trigger_at, "
                    "m.repeat_every, m.enabled, m.priority, EXISTS(SELECT 1 "
                    "FROM milestone_firings f WHERE f.milestone_id = m.id) AS fired "
                    "FROM milestones m WHERE m.scenario_id = ? "
                    "ORDER BY m.priority DESC, m.trigger_at, m.id",
                    (scenario_id,),
                ).fetchall()
            ]

    def update_milestone(
        self,
        milestone_id: int,
        name: str,
        trigger_at: int,
        repeat_every: int | None = None,
        message: str | None = None,
        enabled: bool = True,
        priority: int = 0,
    ) -> None:
        """Update milestone configuration and reset its one-time firing history."""
        if isinstance(milestone_id, bool) or not isinstance(milestone_id, int) or milestone_id <= 0:
            raise ValueError("Milestone ID must be a positive integer")
        clean = unicodedata.normalize("NFC", name.strip())
        content = unicodedata.normalize("NFC", (message if message is not None else name).strip())
        if not clean:
            raise ValueError("Milestone name cannot be empty")
        if not content:
            raise ValueError("Milestone message cannot be empty")
        if isinstance(trigger_at, bool) or not isinstance(trigger_at, int) or trigger_at <= 0:
            raise ValueError("Milestone trigger must be a positive integer")
        if repeat_every is not None and (
            isinstance(repeat_every, bool) or not isinstance(repeat_every, int) or repeat_every <= 0
        ):
            raise ValueError("Repeat interval must be a positive integer")
        if not isinstance(enabled, bool):
            raise ValueError("Milestone enabled state must be a boolean")
        if isinstance(priority, bool) or not isinstance(priority, int):
            raise ValueError("Milestone priority must be an integer")
        with self.database.transaction() as db:
            cursor = db.execute(
                "UPDATE milestones SET name = ?, message = ?, trigger_at = ?, "
                "repeat_every = ?, enabled = ?, priority = ? WHERE id = ?",
                (clean, content, trigger_at, repeat_every, int(enabled), priority, milestone_id),
            )
            if cursor.rowcount == 0:
                raise KeyError("Milestone not found")
            # Editing a one-time milestone makes the revised configuration eligible again.
            db.execute("DELETE FROM milestone_firings WHERE milestone_id = ?", (milestone_id,))

    def due_milestones_for_event(
        self, scenario_id: int, event_number: int
    ) -> list[dict[str, object]]:
        """List due milestones without claiming one-time milestones prematurely."""
        with self.database.transaction() as db:
            scenario = db.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
            if scenario is None:
                raise KeyError("Scenario not found")
            rows = db.execute(
                "SELECT m.id, m.scenario_id, m.name, m.message, m.trigger_at, "
                "m.repeat_every, m.enabled, m.priority FROM milestones m "
                "WHERE m.scenario_id = ? AND m.enabled = 1 AND ("
                "(m.repeat_every IS NULL AND m.trigger_at = ? AND NOT EXISTS ("
                "SELECT 1 FROM milestone_firings f WHERE f.milestone_id = m.id)) "
                "OR (m.repeat_every IS NOT NULL AND m.trigger_at <= ? "
                "AND (? - m.trigger_at) % m.repeat_every = 0)) "
                "ORDER BY m.priority DESC, m.trigger_at, m.id",
                (scenario_id, event_number, event_number, event_number),
            ).fetchall()
            return [dict(row) for row in rows]

    def claim_milestone(
        self,
        milestone_id: int,
        event_number: int,
        expected_milestone: dict[str, object] | None = None,
    ) -> bool:
        """Claim a due one-time milestone only if its queued configuration is current."""
        if isinstance(milestone_id, bool) or not isinstance(milestone_id, int) or milestone_id <= 0:
            raise ValueError("Milestone ID must be a positive integer")
        if isinstance(event_number, bool) or not isinstance(event_number, int) or event_number <= 0:
            raise ValueError("Event number must be a positive integer")
        with self.database.transaction() as db:
            db.execute("BEGIN IMMEDIATE")
            milestone = db.execute(
                "SELECT name, message, trigger_at, repeat_every, enabled, priority "
                "FROM milestones WHERE id = ?",
                (milestone_id,),
            ).fetchone()
            if milestone is None:
                raise KeyError("Milestone not found")
            if (
                not milestone["enabled"]
                or milestone["repeat_every"] is not None
                or int(milestone["trigger_at"]) != event_number
            ):
                return False
            if expected_milestone is not None and any(
                milestone[key] != expected_milestone[key]
                for key in ("name", "message", "trigger_at", "repeat_every", "enabled", "priority")
            ):
                return False
            cursor = db.execute(
                "INSERT OR IGNORE INTO milestone_firings(milestone_id, event_number) VALUES (?, ?)",
                (milestone_id, event_number),
            )
            return cursor.rowcount == 1

    def milestones_for_event(self, scenario_id: int, event_number: int) -> list[dict[str, object]]:
        """Return due milestones and atomically claim one-time milestones."""
        with self.database.transaction() as db:
            db.execute("BEGIN IMMEDIATE")
            if (
                db.execute("SELECT 1 FROM scenarios WHERE id = ?", (scenario_id,)).fetchone()
                is None
            ):
                raise KeyError("Scenario not found")
            rows = db.execute(
                "SELECT id, scenario_id, name, message, trigger_at, repeat_every, "
                "enabled, priority FROM milestones WHERE scenario_id = ? AND enabled = 1 "
                "ORDER BY priority DESC, trigger_at, id",
                (scenario_id,),
            ).fetchall()
            due: list[dict[str, object]] = []
            for row in rows:
                milestone = dict(row)
                trigger = int(milestone["trigger_at"])
                repeat = milestone["repeat_every"]
                if event_number < trigger:
                    continue
                if repeat is None:
                    if event_number != trigger:
                        continue
                    cursor = db.execute(
                        "INSERT OR IGNORE INTO milestone_firings(milestone_id, event_number) "
                        "VALUES (?, ?)",
                        (milestone["id"], event_number),
                    )
                    if cursor.rowcount != 1:
                        continue
                elif (event_number - trigger) % int(repeat) != 0:
                    continue
                due.append(milestone)
            return due

    def delete_milestone(self, milestone_id: int) -> None:
        with self.database.transaction() as db:
            cursor = db.execute("DELETE FROM milestones WHERE id = ?", (milestone_id,))
            if cursor.rowcount == 0:
                raise KeyError("Milestone not found")
