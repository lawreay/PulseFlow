from __future__ import annotations

import pytest

from pulseflow.adapters.simulator import LocalSimulatorAdapter
from pulseflow.domain.simulation import (
    ChatEvent,
    SafetyReason,
    SafetyState,
    SimulatedEventKind,
    SimulatorStatus,
)
from pulseflow.persistence.database import Database
from pulseflow.repositories.event_history_repository import EventHistoryRepository
from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.repositories.scenario_repository import ScenarioRepository
from pulseflow.safety import SafetyCoordinator
from pulseflow.services.scenario_engine import EventCounter, ScenarioEngine
from pulseflow.services.simulation_runner import SimulationRunner


@pytest.fixture
def setup(tmp_path):
    database = Database(tmp_path / "runner.db")
    library = LibraryRepository(database)
    category_id = library.create_category("Messages")
    library.add_message(category_id, "Scenario message one")
    library.add_message(category_id, "Scenario message two")
    scenarios = ScenarioRepository(database)
    scenario_id = scenarios.create_scenario("Runner scenario", category_id)
    engine = ScenarioEngine(scenarios, library)
    return library, scenarios, scenario_id, engine


def test_runner_emits_scenario_messages_in_order(setup):
    _, _, scenario_id, engine = setup
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)

    runner.start()
    first = runner.emit_next()
    second = runner.emit_next()

    assert [event.message for event in first] == ["Scenario message one"]
    assert [event.message for event in second] == ["Scenario message two"]
    assert [event.event_number for event in (*first, *second)] == [1, 2]
    assert all(event.kind is SimulatedEventKind.MESSAGE for event in (*first, *second))
    assert all(event.simulated for event in target.events)


def test_due_milestones_are_emitted_before_scenario_message_in_priority_order(setup):
    _, scenarios, scenario_id, engine = setup
    scenarios.add_milestone(scenario_id, "Low", 1, message="Low priority", priority=1)
    scenarios.add_milestone(
        scenario_id, "Disabled", 1, message="Disabled", enabled=False, priority=99
    )
    scenarios.add_milestone(scenario_id, "High", 1, message="High priority", priority=10)
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)

    runner.start()
    events = runner.emit_next()

    assert [event.message for event in events] == [
        "High priority",
        "Low priority",
        "Scenario message one",
    ]
    assert [event.kind for event in events] == [
        SimulatedEventKind.MILESTONE,
        SimulatedEventKind.MILESTONE,
        SimulatedEventKind.MESSAGE,
    ]
    assert [event.event_index for event in events] == [1, 2, 3]
    assert {event.event_number for event in events} == {1}


def test_one_time_and_repeating_milestones_flow_through_runner(setup):
    _, scenarios, scenario_id, engine = setup
    scenarios.add_milestone(scenario_id, "Once", 1, message="Only once")
    scenarios.add_milestone(scenario_id, "Repeat", 1, repeat_every=2, message="Every two")
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)

    runner.start()
    first = runner.emit_next()
    second = runner.emit_next()
    third = runner.emit_next()

    assert [event.message for event in first] == [
        "Only once",
        "Every two",
        "Scenario message one",
    ]
    assert [event.message for event in second] == ["Scenario message two"]
    assert [event.message for event in third] == ["Every two", "Scenario message one"]


def test_runner_pauses_on_identity_mismatch_and_resumes_after_reverification(setup):
    _, _, scenario_id, engine = setup
    target = LocalSimulatorAdapter()
    original_identity = target.identify()
    runner = SimulationRunner(engine, target, scenario_id)
    runner.start()
    target._identity = LocalSimulatorAdapter("Different environment").identify()

    assert runner.emit_next() == ()
    assert runner.safety.state is SafetyState.PAUSED
    assert runner.safety.reason is SafetyReason.IDENTITY_MISMATCH
    assert target.events == ()

    target._identity = original_identity
    assert runner.resume() is True
    events = runner.emit_next()
    assert [event.message for event in events] == ["Scenario message one"]
    assert runner.counter.value == 1


def test_runner_requires_explicit_start_and_stop_is_terminal(setup):
    _, _, scenario_id, engine = setup
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)

    with pytest.raises(RuntimeError, match="not running"):
        runner.emit_next()
    runner.start()
    runner.stop()

    assert target.current_state() is SimulatorStatus.STOPPED
    with pytest.raises(RuntimeError, match="not running"):
        runner.emit_next()
    with pytest.raises(RuntimeError, match="stopped"):
        runner.start()


def test_runner_does_not_claim_milestone_when_scenario_has_no_messages(setup):
    _, scenarios, scenario_id, engine = setup
    category_id = scenarios.list_category_ids(scenario_id)[0]
    library = LibraryRepository(scenarios.database)
    library.clean_category(category_id)
    scenarios.add_milestone(scenario_id, "Must remain due", 1)
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)
    runner.start()

    with pytest.raises(ValueError, match="no messages"):
        runner.emit_next()
    assert scenarios.milestones_for_event(scenario_id, 1)[0]["name"] == "Must remain due"
    assert target.events == ()


def test_runner_uses_injected_counter_and_rejects_invalid_configuration(setup):
    _, _, scenario_id, engine = setup
    target = LocalSimulatorAdapter()
    counter = EventCounter(initial=4)
    runner = SimulationRunner(engine, target, scenario_id, sender=" QA ", counter=counter)

    assert runner.sender == "QA"
    assert runner.counter is counter
    with pytest.raises(ValueError, match="Scenario ID"):
        SimulationRunner(engine, target, 0)
    with pytest.raises(ValueError, match="Sender"):
        SimulationRunner(engine, target, scenario_id, sender=" ")
    runner.start()
    events = runner.emit_next()
    assert events[0].event_number == 5


def test_runner_checks_target_identity_before_each_event(setup):
    _, scenarios, scenario_id, engine = setup
    scenarios.add_milestone(scenario_id, "First", 1, message="First milestone")
    scenarios.add_milestone(scenario_id, "Second", 1, message="Second milestone")
    target = LocalSimulatorAdapter()
    original_identity = target.identify()
    original_emit = target.emit_simulated_event
    calls = 0

    def change_identity_after_first(event):
        nonlocal calls
        calls += 1
        result = original_emit(event)
        if calls == 1:
            target._identity = LocalSimulatorAdapter("Changed").identify()
        return result

    target.emit_simulated_event = change_identity_after_first
    runner = SimulationRunner(engine, target, scenario_id)
    runner.start()

    partial = runner.emit_next()
    assert [event.message for event in partial] == ["First milestone"]
    assert runner.safety.state is SafetyState.PAUSED
    assert runner.safety.reason is SafetyReason.IDENTITY_MISMATCH
    assert runner.counter.value == 0
    remaining = scenarios.due_milestones_for_event(scenario_id, 1)
    assert [milestone["name"] for milestone in remaining] == ["Second"]

    target._identity = original_identity
    assert runner.resume() is True
    remainder = runner.emit_next()
    assert [event.message for event in remainder] == [
        "Second milestone",
        "Scenario message one",
    ]
    assert [event.event_index for event in target.events] == [1, 2, 3]
    assert runner.counter.value == 1


def test_runner_persists_milestone_and_scenario_events(setup):
    _, scenarios, scenario_id, engine = setup
    scenarios.add_milestone(scenario_id, "Checkpoint", 1, message="Milestone event")
    target = LocalSimulatorAdapter()
    history = EventHistoryRepository(scenarios.database)
    runner = SimulationRunner(engine, target, scenario_id, event_history=history)

    runner.start()
    emitted = runner.emit_next()

    assert history.list_for_target(target.identify().target_id) == emitted
    assert history.count_for_target(target.identify().target_id) == 2


def test_runner_stops_after_event_history_write_failure(setup):
    _, _, scenario_id, engine = setup
    target = LocalSimulatorAdapter()
    history = EventHistoryRepository(Database(":memory:"))
    existing = ChatEvent(
        target_id=target.identify().target_id,
        event_number=1,
        event_index=1,
        sender="Existing",
        message="Already recorded",
    )
    history.record_event(existing)
    runner = SimulationRunner(engine, target, scenario_id, event_history=history)
    runner.start()

    with pytest.raises(ValueError, match="already been recorded"):
        runner.emit_next()
    assert len(target.events) == 1
    assert runner.counter.value == 0
    with pytest.raises(RuntimeError, match="terminal after a failed tick"):
        runner.emit_next()


def test_event_limit_pauses_before_the_next_pending_event(setup):
    _, scenarios, scenario_id, engine = setup
    scenarios.add_milestone(scenario_id, "First", 1, message="First milestone")
    scenarios.add_milestone(scenario_id, "Second", 1, message="Second milestone")
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id, max_events=1)
    runner.start()

    emitted = runner.emit_next()

    assert [event.message for event in emitted] == ["First milestone"]
    assert runner.safety.state is SafetyState.PAUSED
    assert runner.safety.reason is SafetyReason.EVENT_LIMIT_REACHED
    assert runner.safety.event_count == 1
    assert runner.counter.value == 0
    assert runner.resume() is False
    assert runner.emit_next() == ()


def test_runner_emergency_stop_blocks_further_events(setup):
    _, _, scenario_id, engine = setup
    target = LocalSimulatorAdapter()
    coordinator = SafetyCoordinator()
    runner = SimulationRunner(engine, target, scenario_id, coordinator=coordinator)
    runner.start()
    target_id = target.identify().target_id
    original_stop = target.stop

    def fail_stop() -> None:
        raise RuntimeError("simulated adapter stop failure")

    target.stop = fail_stop
    assert coordinator.emergency_stop() == (target_id,)

    assert coordinator.emergency_stopped is True
    assert target.current_state() is SimulatorStatus.RUNNING
    assert runner.safety.state is SafetyState.STOPPED
    assert runner.emit_next() == ()

    target.stop = original_stop
    runner.stop()
    coordinator.reset_emergency_stop()
    assert coordinator.emergency_stopped is False


def test_runner_skips_stale_queued_milestone_after_edit_and_uses_new_configuration(setup):
    _, scenarios, scenario_id, engine = setup
    milestone_id = scenarios.add_milestone(
        scenario_id,
        "Original",
        1,
        message="Original queued message",
    )
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)
    runner.start()
    runner._prepare_pending_tick()

    scenarios.update_milestone(
        milestone_id,
        "Revised",
        2,
        message="Revised message",
    )

    first_tick = runner.emit_next()
    assert [event.message for event in first_tick] == ["Scenario message one"]
    assert all(event.message != "Original queued message" for event in target.events)
    assert scenarios.list_milestones(scenario_id)[0]["fired"] == 0

    second_tick = runner.emit_next()
    assert [event.message for event in second_tick] == [
        "Revised message",
        "Scenario message two",
    ]
    assert scenarios.list_milestones(scenario_id)[0]["fired"] == 1


def test_runner_requeues_same_tick_milestone_after_configuration_edit(setup):
    _, scenarios, scenario_id, engine = setup
    milestone_id = scenarios.add_milestone(
        scenario_id,
        "Original",
        1,
        message="Original queued message",
    )
    target = LocalSimulatorAdapter()
    runner = SimulationRunner(engine, target, scenario_id)
    runner.start()
    runner._prepare_pending_tick()

    scenarios.update_milestone(
        milestone_id,
        "Revised",
        1,
        message="Revised same-tick message",
        priority=5,
    )

    emitted = runner.emit_next()

    expected_messages = ["Revised same-tick message", "Scenario message one"]
    assert [event.message for event in emitted] == expected_messages
    assert [event.event_index for event in emitted] == [1, 2]
    assert scenarios.list_milestones(scenario_id)[0]["fired"] == 1
