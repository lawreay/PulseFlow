"""Durable, target-scoped storage for simulated chat events."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from pulseflow.domain.simulation import ChatEvent, SimulatedEventKind
from pulseflow.persistence.database import Database


class EventHistoryRepository:
    """Persist immutable simulated events independently for each target."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def record_event(self, event: ChatEvent) -> None:
        """Append one event; duplicate IDs or target ordering are rejected."""
        if not isinstance(event, ChatEvent):
            raise ValueError("Event history accepts ChatEvent instances only")
        with self.database.transaction() as db:
            try:
                db.execute(
                    "INSERT INTO simulation_events "
                    "(event_id, target_id, event_number, event_index, sender, message, "
                    "kind, occurred_at, simulated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        event.event_id,
                        event.target_id,
                        event.event_number,
                        event.event_index,
                        event.sender,
                        event.message,
                        event.kind.value,
                        event.occurred_at.isoformat(),
                        int(event.simulated),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(
                    "Event ID or target event order has already been recorded"
                ) from exc

    def list_for_target(self, target_id: str) -> tuple[ChatEvent, ...]:
        """Return a target's complete history in simulated event/index order."""
        clean_target_id = self._validate_target_id(target_id)
        with self.database.transaction() as db:
            rows = db.execute(
                "SELECT event_id, target_id, event_number, event_index, sender, "
                "message, kind, occurred_at FROM simulation_events "
                "WHERE target_id = ? ORDER BY event_number, event_index",
                (clean_target_id,),
            ).fetchall()
            return tuple(
                ChatEvent(
                    event_id=row["event_id"],
                    target_id=row["target_id"],
                    event_number=int(row["event_number"]),
                    event_index=int(row["event_index"]),
                    sender=row["sender"],
                    message=row["message"],
                    kind=SimulatedEventKind(row["kind"]),
                    occurred_at=datetime.fromisoformat(row["occurred_at"]),
                )
                for row in rows
            )

    def count_for_target(self, target_id: str) -> int:
        """Return the number of durable events recorded for one target."""
        clean_target_id = self._validate_target_id(target_id)
        with self.database.transaction() as db:
            row = db.execute(
                "SELECT COUNT(*) FROM simulation_events WHERE target_id = ?",
                (clean_target_id,),
            ).fetchone()
            return int(row[0])

    @staticmethod
    def _validate_target_id(target_id: str) -> str:
        if not isinstance(target_id, str) or not target_id.strip():
            raise ValueError("Target ID cannot be empty")
        return target_id
