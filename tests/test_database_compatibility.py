from __future__ import annotations

import sqlite3

from pulseflow.persistence.database import Database


def _table_names(database: Database) -> set[str]:
    with database.transaction() as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {str(row["name"]) for row in rows}


def test_fresh_database_contains_only_current_product_tables(tmp_path) -> None:
    database = Database(tmp_path / "fresh.sqlite3")

    tables = _table_names(database)

    assert {
        "categories",
        "messages",
        "app_settings",
        "sequences",
        "sequence_steps",
        "schema_migrations",
    } <= tables
    assert not {"scenarios", "milestones", "scenario_categories", "simulation_events"} & tables


def test_upgrade_preserves_legacy_simulator_tables(tmp_path) -> None:
    path = tmp_path / "legacy.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
    )
    connection.executemany(
        "INSERT INTO schema_migrations(version) VALUES (?)",
        [(version,) for version in range(1, 6)],
    )
    connection.execute("CREATE TABLE scenarios (id INTEGER PRIMARY KEY)")
    connection.execute("CREATE TABLE milestones (id INTEGER PRIMARY KEY)")
    connection.execute("CREATE TABLE simulation_events (event_id TEXT PRIMARY KEY)")
    connection.commit()
    connection.close()

    database = Database(path)

    tables = _table_names(database)

    assert {
        "scenarios",
        "milestones",
        "simulation_events",
        "app_settings",
        "sequences",
        "sequence_steps",
    } <= tables
