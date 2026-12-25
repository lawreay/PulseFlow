from __future__ import annotations

import sqlite3

import pytest

from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.repositories.scenario_repository import ScenarioRepository
from pulseflow.services.scenario_engine import EventCounter, ScenarioEngine


@pytest.fixture
def setup(tmp_path):
    database = Database(tmp_path / "scenario.db")
    library = LibraryRepository(database)
    category_id = library.create_category("Messages")
    scenario_repository = ScenarioRepository(database)
    return library, scenario_repository, category_id


def test_scenario_crud_and_category_selection(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Demo", category_id)
    assert scenarios.get_scenario(scenario_id)["category_id"] == category_id
    assert scenarios.list_category_ids(scenario_id) == [category_id]
    scenarios.update_scenario(scenario_id, "Updated", category_id, "sequential", 10)
    assert scenarios.list_scenarios()[0]["name"] == "Updated"
    scenarios.delete_scenario(scenario_id)
    assert scenarios.list_scenarios() == []


def test_scenario_names_are_case_insensitive_and_invalid_categories_rejected(setup):
    _, scenarios, category_id = setup
    scenarios.create_scenario("Demo", category_id)
    with pytest.raises(ValueError, match="already exists"):
        scenarios.create_scenario("demo", category_id)
    with pytest.raises(KeyError):
        scenarios.create_scenario("Invalid", 999)


def test_scenario_can_bind_multiple_categories_and_preserve_order(setup):
    library, scenarios, first_category = setup
    second_category = library.create_category("Reactions")
    third_category = library.create_category("Questions")
    first_message = library.add_message(first_category, "First category")
    second_message = library.add_message(second_category, "Second category")
    third_message = library.add_message(third_category, "Third category")
    scenario_id = scenarios.create_scenario(
        "Multi-category",
        first_category,
        category_ids=[second_category, third_category, second_category],
    )
    assert scenarios.list_category_ids(scenario_id) == [
        first_category,
        second_category,
        third_category,
    ]
    engine = ScenarioEngine(scenarios, library)
    assert [engine.select_message(scenario_id, n)["id"] for n in (1, 2, 3)] == [
        first_message,
        second_message,
        third_message,
    ]
    scenarios.set_scenario_categories(scenario_id, [third_category, first_category])
    assert scenarios.list_category_ids(scenario_id) == [third_category, first_category]
    assert engine.select_message(scenario_id, 1)["id"] == third_message


def test_sequential_message_selection_wraps(setup):
    library, scenarios, category_id = setup
    first = library.add_message(category_id, "First")
    library.add_message(category_id, "Second")
    scenario_id = scenarios.create_scenario("Sequential", category_id)
    engine = ScenarioEngine(scenarios, library)
    assert engine.select_message(scenario_id, 1)["id"] == first
    assert engine.select_message(scenario_id, 3)["content"] == "First"


def test_seeded_selection_is_repeatable_and_seed_sensitive(setup):
    library, scenarios, category_id = setup
    for message in ("One", "Two", "Three", "Four", "Five"):
        library.add_message(category_id, message)
    first = scenarios.create_scenario("Seed A", category_id, "seeded_random", 17)
    second = scenarios.create_scenario("Seed B", category_id, "seeded_random", 17)
    third = scenarios.create_scenario("Seed C", category_id, "seeded_random", 99)
    engine = ScenarioEngine(scenarios, library)
    sequence_a = [engine.select_message(first, n)["id"] for n in range(1, 30)]
    sequence_b = [engine.select_message(second, n)["id"] for n in range(1, 30)]
    sequence_c = [engine.select_message(third, n)["id"] for n in range(1, 30)]
    assert sequence_a == sequence_b
    assert sequence_a != sequence_c


def test_empty_category_has_no_selectable_message(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Empty", category_id)
    engine = ScenarioEngine(scenarios, LibraryRepository(scenarios.database))
    with pytest.raises(ValueError, match="no messages"):
        engine.select_message(scenario_id, 1)


def test_one_time_and_repeating_milestones(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Milestones", category_id)
    scenarios.add_milestone(scenario_id, "Warm up", 3)
    scenarios.add_milestone(scenario_id, "Checkpoint", 5, 4)
    engine = ScenarioEngine(scenarios, LibraryRepository(scenarios.database))
    assert engine.milestones_for_event(scenario_id, 2) == []
    assert [m["name"] for m in engine.milestones_for_event(scenario_id, 3)] == ["Warm up"]
    assert engine.milestones_for_event(scenario_id, 3) == []
    assert [m["name"] for m in engine.milestones_for_event(scenario_id, 5)] == ["Checkpoint"]
    assert engine.milestones_for_event(scenario_id, 8) == []
    assert [m["name"] for m in engine.milestones_for_event(scenario_id, 9)] == ["Checkpoint"]
    assert [m["name"] for m in engine.milestones_for_event(scenario_id, 13)] == ["Checkpoint"]
    assert engine.milestones_for_event(scenario_id, 14) == []


def test_one_time_milestone_claim_survives_database_reopen(tmp_path):
    path = tmp_path / "durable-claim.db"
    database = Database(path)
    library = LibraryRepository(database)
    category_id = library.create_category("Messages")
    scenarios = ScenarioRepository(database)
    scenario_id = scenarios.create_scenario("Durable", category_id)
    scenarios.add_milestone(scenario_id, "Only once", 2)
    engine = ScenarioEngine(scenarios, library)
    assert [item["name"] for item in engine.milestones_for_event(scenario_id, 2)] == ["Only once"]

    reopened_database = Database(path)
    reopened_scenarios = ScenarioRepository(reopened_database)
    reopened_engine = ScenarioEngine(reopened_scenarios, LibraryRepository(reopened_database))
    assert reopened_engine.milestones_for_event(scenario_id, 2) == []


def test_milestone_message_enabled_and_priority(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Priority", category_id)
    scenarios.add_milestone(scenario_id, "Low", 3, message="Low priority message", priority=1)
    scenarios.add_milestone(
        scenario_id, "Disabled", 3, message="Must not fire", enabled=False, priority=99
    )
    scenarios.add_milestone(scenario_id, "High", 3, message="High priority message", priority=10)
    engine = ScenarioEngine(scenarios, LibraryRepository(scenarios.database))
    due = engine.milestones_for_event(scenario_id, 3)
    assert [item["name"] for item in due] == ["High", "Low"]
    assert [item["message"] for item in due] == ["High priority message", "Low priority message"]
    assert all(item["enabled"] for item in due)


def test_milestone_validation_and_cascade_delete(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Milestones", category_id)
    with pytest.raises(ValueError):
        scenarios.add_milestone(scenario_id, "", 1)
    with pytest.raises(ValueError):
        scenarios.add_milestone(scenario_id, "Invalid", 0)
    with pytest.raises(ValueError):
        scenarios.add_milestone(scenario_id, "Invalid", 1, 0)
    with pytest.raises(ValueError):
        scenarios.add_milestone(scenario_id, "Invalid", 1, enabled=1)
    with pytest.raises(ValueError):
        scenarios.add_milestone(scenario_id, "Invalid", 1, priority=True)
    with pytest.raises(ValueError):
        scenarios.add_milestone(scenario_id, "Invalid", 1, message="  ")
    scenarios.add_milestone(scenario_id, "One-time", 2)
    scenarios.delete_scenario(scenario_id)
    assert scenarios.list_scenarios() == []


def test_event_counter_is_monotonic_and_validated():
    counter = EventCounter()
    assert counter.advance() == 1
    assert counter.advance(4) == 5
    assert counter.value == 5
    with pytest.raises(ValueError):
        counter.advance(0)
    with pytest.raises(ValueError):
        EventCounter(-1)


def test_migrations_four_and_five_backfill_categories_and_add_event_history(tmp_path):
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY);
        INSERT INTO schema_migrations(version) VALUES (1), (2), (3);
        CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
        INSERT INTO categories(id, name) VALUES (1, 'Legacy category');
        CREATE TABLE scenarios (
            id INTEGER PRIMARY KEY,
            category_id INTEGER NOT NULL
        );
        INSERT INTO scenarios(id, category_id) VALUES (1, 1);
        CREATE TABLE milestones (
            id INTEGER PRIMARY KEY,
            scenario_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            trigger_at INTEGER NOT NULL,
            repeat_every INTEGER,
            message TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            priority INTEGER NOT NULL DEFAULT 0
        );
        INSERT INTO milestones(id, scenario_id, name, trigger_at, message)
        VALUES (1, 1, 'Legacy milestone', 7, 'Legacy milestone');
        """
    )
    connection.close()

    database = Database(path)
    scenarios = ScenarioRepository(database)
    milestones = scenarios.list_milestones(1)
    assert milestones[0]["message"] == "Legacy milestone"
    assert milestones[0]["enabled"] == 1
    assert milestones[0]["priority"] == 0
    assert scenarios.list_category_ids(1) == [1]
    with database.transaction() as db:
        assert db.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == 5
        table = db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
            ("simulation_events",),
        ).fetchone()
        assert table["name"] == "simulation_events"


def test_milestone_edit_resets_one_time_claim_and_updates_configuration(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Editable milestone", category_id)
    milestone_id = scenarios.add_milestone(
        scenario_id,
        "Initial",
        3,
        message="Initial message",
        priority=1,
    )
    assert [item["name"] for item in scenarios.milestones_for_event(scenario_id, 3)] == ["Initial"]
    assert scenarios.list_milestones(scenario_id)[0]["fired"] == 1

    scenarios.update_milestone(
        milestone_id,
        "Revised",
        5,
        repeat_every=2,
        message="Revised message",
        enabled=False,
        priority=9,
    )
    updated = scenarios.list_milestones(scenario_id)[0]
    assert updated["name"] == "Revised"
    assert updated["message"] == "Revised message"
    assert updated["trigger_at"] == 5
    assert updated["repeat_every"] == 2
    assert updated["enabled"] == 0
    assert updated["priority"] == 9
    assert updated["fired"] == 0

    scenarios.update_milestone(milestone_id, "Enabled again", 7, enabled=True)
    assert scenarios.list_milestones(scenario_id)[0]["fired"] == 0
    assert scenarios.due_milestones_for_event(scenario_id, 7)[0]["name"] == "Enabled again"


def test_milestone_edit_validates_configuration_and_missing_ids(setup):
    _, scenarios, category_id = setup
    scenario_id = scenarios.create_scenario("Milestone validation", category_id)
    milestone_id = scenarios.add_milestone(scenario_id, "Valid", 1)

    with pytest.raises(ValueError):
        scenarios.update_milestone(milestone_id, "", 2)
    with pytest.raises(ValueError):
        scenarios.update_milestone(milestone_id, "Invalid", 0)
    with pytest.raises(ValueError):
        scenarios.update_milestone(milestone_id, "Invalid", 2, repeat_every=0)
    with pytest.raises(ValueError):
        scenarios.update_milestone(milestone_id, "Invalid", 2, enabled=1)
    with pytest.raises(ValueError):
        scenarios.update_milestone(milestone_id, "Invalid", 2, priority=True)
    with pytest.raises(KeyError):
        scenarios.update_milestone(999, "Missing", 2)
    with pytest.raises(ValueError):
        scenarios.update_milestone(True, "Invalid ID", 2)
