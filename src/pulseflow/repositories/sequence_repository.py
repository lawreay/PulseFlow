"""Persistence for reusable category sequences."""

from __future__ import annotations

import sqlite3
import unicodedata
from collections.abc import Sequence

from pulseflow.persistence.database import Database
from pulseflow.services.sequence_engine import SequenceEngine, SequenceStep


def _sequence_key(value: str) -> str:
    return unicodedata.normalize("NFC", value.strip()).casefold()


class SequenceRepository:
    """Store named sequences and their ordered category steps."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def list_sequences(self) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            rows = db.execute(
                "SELECT s.id, s.name, COUNT(st.id) AS step_count "
                "FROM sequences s LEFT JOIN sequence_steps st ON st.sequence_id = s.id "
                "GROUP BY s.id ORDER BY s.name COLLATE NOCASE"
            ).fetchall()
            return [dict(row) for row in rows]

    def create_sequence(self, name: str) -> int:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Sequence name cannot be empty")
        try:
            with self.database.transaction() as db:
                cursor = db.execute(
                    "INSERT INTO sequences(name, name_key) VALUES (?, ?)",
                    (clean, _sequence_key(clean)),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("A sequence with this name already exists") from exc

    def rename_sequence(self, sequence_id: int, name: str) -> None:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Sequence name cannot be empty")
        try:
            with self.database.transaction() as db:
                cursor = db.execute(
                    "UPDATE sequences SET name = ?, name_key = ? WHERE id = ?",
                    (clean, _sequence_key(clean), sequence_id),
                )
                if cursor.rowcount == 0:
                    raise KeyError("Sequence not found")
        except sqlite3.IntegrityError as exc:
            raise ValueError("A sequence with this name already exists") from exc

    def delete_sequence(self, sequence_id: int) -> None:
        with self.database.transaction() as db:
            cursor = db.execute("DELETE FROM sequences WHERE id = ?", (sequence_id,))
            if cursor.rowcount == 0:
                raise KeyError("Sequence not found")

    def list_steps(self, sequence_id: int) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            self._require_sequence(db, sequence_id)
            rows = db.execute(
                "SELECT st.id, st.sequence_id, st.category_id, c.name AS category_name, "
                "st.position, st.repeat_count, st.after_sent_count "
                "FROM sequence_steps st "
                "JOIN categories c ON c.id = st.category_id "
                "WHERE st.sequence_id = ? ORDER BY st.position",
                (sequence_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_steps(self, sequence_id: int) -> list[SequenceStep]:
        with self.database.transaction() as db:
            self._require_sequence(db, sequence_id)
            rows = db.execute(
                "SELECT category_id, repeat_count, after_sent_count "
                "FROM sequence_steps WHERE sequence_id = ? ORDER BY position",
                (sequence_id,),
            ).fetchall()
            return [
                SequenceStep(
                    category_id=int(row["category_id"]),
                    repeat_count=int(row["repeat_count"]),
                    after_sent_count=(
                        int(row["after_sent_count"])
                        if row["after_sent_count"] is not None
                        else None
                    ),
                )
                for row in rows
            ]

    def replace_steps(self, sequence_id: int, steps: Sequence[SequenceStep]) -> None:
        """Replace all steps atomically; an empty list clears the sequence."""
        if steps:
            SequenceEngine(steps)

        with self.database.transaction() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_sequence(db, sequence_id)
            for step in steps:
                if (
                    db.execute(
                        "SELECT 1 FROM categories WHERE id = ?",
                        (step.category_id,),
                    ).fetchone()
                    is None
                ):
                    raise KeyError("Category not found")

            db.execute("DELETE FROM sequence_steps WHERE sequence_id = ?", (sequence_id,))
            db.executemany(
                "INSERT INTO sequence_steps("
                "sequence_id, category_id, position, repeat_count, after_sent_count"
                ") VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        sequence_id,
                        step.category_id,
                        position,
                        step.repeat_count,
                        step.after_sent_count,
                    )
                    for position, step in enumerate(steps)
                ],
            )

    @staticmethod
    def _require_sequence(db: sqlite3.Connection, sequence_id: int) -> None:
        if db.execute("SELECT 1 FROM sequences WHERE id = ?", (sequence_id,)).fetchone() is None:
            raise KeyError("Sequence not found")
