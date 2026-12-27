"""SQLite connection management and versioned schema migrations."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

_SCHEMA_VERSION = 7
_LEGACY_SIMULATION_MIGRATIONS = frozenset({2, 3, 4, 5})
_MIGRATIONS = {
    1: (
        """CREATE TABLE categories (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            name_key TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE messages (
            id INTEGER PRIMARY KEY,
            category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            content_key TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(category_id, content_key)
        )""",
        "CREATE INDEX idx_messages_category ON messages(category_id, id)",
    ),
    2: (
        """CREATE TABLE scenarios (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            name_key TEXT NOT NULL UNIQUE,
            category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            selection_mode TEXT NOT NULL CHECK(selection_mode IN ('sequential', 'seeded_random')),
            seed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE milestones (
            id INTEGER PRIMARY KEY,
            scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            trigger_at INTEGER NOT NULL CHECK(trigger_at > 0),
            repeat_every INTEGER CHECK(repeat_every IS NULL OR repeat_every > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        "CREATE INDEX idx_milestones_scenario ON milestones(scenario_id, trigger_at, id)",
    ),
    3: (
        "ALTER TABLE milestones ADD COLUMN message TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE milestones ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1 "
        "CHECK(enabled IN (0, 1))",
        "ALTER TABLE milestones ADD COLUMN priority INTEGER NOT NULL DEFAULT 0",
        "UPDATE milestones SET message = name WHERE message = ''",
        "CREATE INDEX idx_milestones_priority ON milestones("
        "scenario_id, enabled, priority DESC, trigger_at, id)",
    ),
    4: (
        """CREATE TABLE scenario_categories (
            scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
            category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            position INTEGER NOT NULL CHECK(position >= 0),
            PRIMARY KEY(scenario_id, category_id),
            UNIQUE(scenario_id, position)
        )""",
        """INSERT INTO scenario_categories(scenario_id, category_id, position)
            SELECT id, category_id, 0 FROM scenarios""",
        """CREATE TABLE milestone_firings (
            milestone_id INTEGER PRIMARY KEY REFERENCES milestones(id) ON DELETE CASCADE,
            event_number INTEGER NOT NULL CHECK(event_number > 0),
            fired_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
    ),
    5: (
        """CREATE TABLE simulation_events (
            event_id TEXT PRIMARY KEY,
            target_id TEXT NOT NULL,
            event_number INTEGER NOT NULL CHECK(event_number > 0),
            event_index INTEGER NOT NULL CHECK(event_index > 0),
            sender TEXT NOT NULL,
            message TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('message', 'milestone')),
            occurred_at TEXT NOT NULL,
            simulated INTEGER NOT NULL CHECK(simulated = 1),
            recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(target_id, event_number, event_index)
        )""",
    ),
    6: (
        """CREATE TABLE app_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL
        )""",
    ),
    7: (
        """CREATE TABLE sequences (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            name_key TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE sequence_steps (
            id INTEGER PRIMARY KEY,
            sequence_id INTEGER NOT NULL REFERENCES sequences(id) ON DELETE CASCADE,
            category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
            position INTEGER NOT NULL CHECK(position >= 0),
            repeat_count INTEGER NOT NULL CHECK(repeat_count BETWEEN 1 AND 30),
            after_sent_count INTEGER CHECK(after_sent_count IS NULL OR after_sent_count > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(sequence_id, position)
        )""",
        "CREATE INDEX idx_sequence_steps_sequence ON sequence_steps(sequence_id, position)",
    ),
}


class Database:
    """Owns SQLite connections and applies migrations on initialization."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._memory_uri: str | None = None
        self._memory_anchor: sqlite3.Connection | None = None
        if self.path == ":memory:":
            self._memory_uri = f"file:pulseflow-{uuid4().hex}?mode=memory&cache=shared"
            self._memory_anchor = sqlite3.connect(self._memory_uri, uri=True, timeout=10.0)
        else:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        if self._memory_uri is not None:
            connection = sqlite3.connect(self._memory_uri, uri=True, timeout=10.0)
        else:
            connection = sqlite3.connect(self.path, timeout=10.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.transaction() as connection:
            connection.execute("BEGIN")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )
            current = connection.execute(
                "SELECT COALESCE(MAX(version), 0) FROM schema_migrations"
            ).fetchone()[0]
            fresh_install = current == 0
            if current > _SCHEMA_VERSION:
                raise RuntimeError("Database schema is newer than this PulseFlow version")
            for version in range(current + 1, _SCHEMA_VERSION + 1):
                statements = _MIGRATIONS[version]
                if fresh_install and version in _LEGACY_SIMULATION_MIGRATIONS:
                    statements = ()
                for statement in statements:
                    connection.execute(statement)
                connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
