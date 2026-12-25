from __future__ import annotations

import pytest

from pulseflow.adapters.simulator import LocalSimulatorAdapter
from pulseflow.domain.simulation import ChatEvent, SimulatorStatus
from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.repositories.scenario_repository import ScenarioRepository
from pulseflow.services.scenario_engine import ScenarioEngine
from pulseflow.services.simulation_runner import SimulationRunner
from pulseflow.services.target_manager import TargetManager


def emit_one(adapter, message: str) -> None:
    adapter.start()
    adapter.emit_simulated_event(
        ChatEvent(
            target_id=adapter.identify().target_id,
            event_number=1,
            sender="Test user",
            message=message,
        )
    )


def test_manager_creates_independent_targets_and_lists_snapshots() -> None:
    manager = TargetManager(LocalSimulatorAdapter)

    first = manager.create_target("Target one")
    second = manager.create_target("Target two")
    targets = manager.list_targets()

    assert first.identify().target_id != second.identify().target_id
    assert len(targets) == 2
    assert [target.display_name for target in targets] == ["Target one", "Target two"]
    assert all(target.status is SimulatorStatus.READY for target in targets)
    assert all(target.event_count == 0 for target in targets)
    assert all(target.identity_verified for target in targets)


def test_manager_keeps_target_event_histories_isolated() -> None:
    manager = TargetManager(LocalSimulatorAdapter)
    first = manager.create_target("First")
    second = manager.create_target("Second")

    emit_one(manager.get_target(first.identify().target_id), "First-only message")
    emit_one(manager.get_target(second.identify().target_id), "Second-only message")

    assert [event.message for event in first.events] == ["First-only message"]
    assert [event.message for event in second.events] == ["Second-only message"]
    snapshots = manager.list_targets()
    assert [target.event_count for target in snapshots] == [1, 1]
    assert all(target.status is SimulatorStatus.RUNNING for target in snapshots)


def test_manager_fails_closed_when_registered_identity_changes() -> None:
    manager = TargetManager(LocalSimulatorAdapter)
    target = manager.create_target("Stable target")
    target_id = target.identify().target_id

    target._identity = type(target.identify())(
        target_id=target_id,
        instance_id="changed-instance",
        environment_fingerprint="changed-fingerprint",
    )

    assert manager.verify_target(target_id) is False
    with pytest.raises(RuntimeError, match="identity verification failed"):
        manager.get_target(target_id)
    assert manager.list_targets()[0].identity_verified is False


def test_manager_refuses_to_remove_running_target_but_removes_stopped_target() -> None:
    manager = TargetManager(LocalSimulatorAdapter)
    target = manager.create_target("Temporary")
    target_id = target.identify().target_id
    target.start()

    with pytest.raises(RuntimeError, match="running target"):
        manager.remove_target(target_id)

    target.stop()
    removed = manager.remove_target(target_id)

    assert removed.status is SimulatorStatus.STOPPED
    assert removed.identity_verified is True
    assert manager.list_targets() == ()
    with pytest.raises(KeyError, match="Target not found"):
        manager.get_target(target_id)


def test_manager_rejects_blank_names_and_unknown_target_ids() -> None:
    manager = TargetManager(LocalSimulatorAdapter)

    with pytest.raises(ValueError, match="display name"):
        manager.create_target("  ")
    with pytest.raises(ValueError, match="Target ID"):
        manager.get_target(" ")
    with pytest.raises(KeyError, match="Target not found"):
        manager.get_target("missing")



def test_manager_runs_independent_scenarios_on_separate_targets(tmp_path) -> None:
    database = Database(tmp_path / "multi-target.db")
    library = LibraryRepository(database)
    category_id = library.create_category("Shared messages")
    library.add_message(category_id, "First simulation message")
    library.add_message(category_id, "Second simulation message")
    scenarios = ScenarioRepository(database)
    first_scenario = scenarios.create_scenario("First scenario", category_id)
    second_scenario = scenarios.create_scenario("Second scenario", category_id)
    engine = ScenarioEngine(scenarios, library)
    manager = TargetManager(LocalSimulatorAdapter)
    first_target = manager.create_target("First target")
    second_target = manager.create_target("Second target")
    first_runner = SimulationRunner(engine, first_target, first_scenario)
    second_runner = SimulationRunner(engine, second_target, second_scenario)

    first_runner.start()
    second_runner.start()
    first_event = first_runner.emit_next()[0]
    second_event = second_runner.emit_next()[0]

    assert first_event.event_number == second_event.event_number == 1
    assert first_event.target_id == first_target.identify().target_id
    assert second_event.target_id == second_target.identify().target_id
    assert first_target.events == (first_event,)
    assert second_target.events == (second_event,)
    assert first_target.events[0].event_id != second_target.events[0].event_id
    assert [target.event_count for target in manager.list_targets()] == [1, 1]
