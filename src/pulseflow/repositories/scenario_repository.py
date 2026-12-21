"""Persistence operations for scenarios and event-count milestones."""

from __future__ import annotations

import sqlite3
import unicodedata

from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository


class ScenarioRepository:
    """Stores scenario configuration independently from execution state."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.library = LibraryRepository(database)

    def create_scenario(
        self, name: str, category_id: int, selection_mode: str = "sequential", seed: int = 0
    ) -> int:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Scenario name cannot be empty")
        if selection_mode not in {"sequential", "seeded_random"}:
            raise ValueError("Selection mode must be 'sequential' or 'seeded_random'")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError("Seed must be an integer")
        try:
            with self.database.transaction() as db:
                self.library._require_category(db, category_id)
                cursor = db.execute(
                    "INSERT INTO scenarios(name, name_key, category_id, selection_mode, seed) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (clean, clean.casefold(), category_id, selection_mode, seed),
                )
                return int(cursor.lastrowid)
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
            return dict(row)

    def list_scenarios(self) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id, name, category_id, selection_mode, seed "
                    "FROM scenarios ORDER BY name COLLATE NOCASE"
                ).fetchall()
            ]

    def update_scenario(
        self,
        scenario_id: int,
        name: str,
        category_id: int,
        selection_mode: str,
        seed: int,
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
                self.library._require_category(db, category_id)
                cursor = db.execute(
                    "UPDATE scenarios SET name = ?, name_key = ?, category_id = ?, "
                    "selection_mode = ?, seed = ? WHERE id = ?",
                    (clean, clean.casefold(), category_id, selection_mode, seed, scenario_id),
                )
                if cursor.rowcount == 0:
                    raise KeyError("Scenario not found")
        except sqlite3.IntegrityError as exc:
            raise ValueError("A scenario with this name already exists") from exc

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
                    "SELECT id, scenario_id, name, message, trigger_at, repeat_every, enabled, priority "
                    "FROM milestones WHERE scenario_id = ? "
                    "ORDER BY priority DESC, trigger_at, id",
                    (scenario_id,),
                ).fetchall()
            ]

    def delete_milestone(self, milestone_id: int) -> None:
        with self.database.transaction() as db:
            cursor = db.execute("DELETE FROM milestones WHERE id = ?", (milestone_id,))
            if cursor.rowcount == 0:
                raise KeyError("Milestone not found")
