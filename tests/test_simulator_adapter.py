from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from pulseflow.adapters.simulator import LocalSimulatorAdapter
from pulseflow.domain.ports import TargetAdapter
from pulseflow.domain.simulation import ChatEvent, SimulatedEventKind, SimulatorStatus


def make_event(adapter: LocalSimulatorAdapter, number: int = 1, index: int = 1) -> ChatEvent:
    return ChatEvent(
        target_id=adapter.identify().target_id,
        event_number=number,
        event_index=index,
        sender="Test user",
        message="This is a simulated message",
    )


def test_simulator_has_unique_identity_and_starts_ready() -> None:
    first = LocalSimulatorAdapter()
    second = LocalSimulatorAdapter()

    assert first.current_state() is SimulatorStatus.READY
    assert isinstance(first, TargetAdapter)
    assert first.identify() != second.identify()
    assert first.identify().environment_fingerprint == second.identify().environment_fingerprint
    assert first.verify(first.identify())
    assert not first.verify(second.identify())
    other_config = LocalSimulatorAdapter("Other config")
    assert (
        first.identify().environment_fingerprint != other_config.identify().environment_fingerprint
    )


def test_simulator_requires_explicit_start_before_emitting() -> None:
    adapter = LocalSimulatorAdapter()

    with pytest.raises(RuntimeError, match="not running"):
        adapter.emit_simulated_event(make_event(adapter))

    adapter.start()
    event = adapter.emit_simulated_event(make_event(adapter))

    assert event.simulated is True
    assert adapter.events == (event,)
    assert adapter.current_state() is SimulatorStatus.RUNNING


def test_event_is_bound_to_exact_target_and_numbers_increase() -> None:
    first = LocalSimulatorAdapter()
    second = LocalSimulatorAdapter()
    first.start()

    with pytest.raises(ValueError, match="identity"):
        first.emit_simulated_event(make_event(second))

    first.emit_simulated_event(make_event(first, 2))
    with pytest.raises(ValueError, match="monotonically"):
        first.emit_simulated_event(make_event(first, 1))


def test_simulator_allows_multiple_events_for_one_simulated_count_in_order() -> None:
    adapter = LocalSimulatorAdapter()
    adapter.start()

    first = adapter.emit_simulated_event(make_event(adapter, 1, 1))
    second = adapter.emit_simulated_event(make_event(adapter, 1, 2))
    third = adapter.emit_simulated_event(make_event(adapter, 2, 1))

    assert adapter.events == (first, second, third)
    with pytest.raises(ValueError, match="monotonically"):
        adapter.emit_simulated_event(make_event(adapter, 1, 3))
    with pytest.raises(ValueError, match="monotonically"):
        adapter.emit_simulated_event(make_event(adapter, 2, 1))


def test_stop_preserves_history_and_prevents_more_events() -> None:
    adapter = LocalSimulatorAdapter()
    adapter.start()
    event = adapter.emit_simulated_event(make_event(adapter))

    adapter.stop()

    assert adapter.current_state() is SimulatorStatus.STOPPED
    assert adapter.events == (event,)
    with pytest.raises(RuntimeError, match="not running"):
        adapter.emit_simulated_event(make_event(adapter, 2))
    with pytest.raises(RuntimeError, match="stopped"):
        adapter.start()


def test_event_is_immutable_and_always_marked_simulated() -> None:
    adapter = LocalSimulatorAdapter()
    event = ChatEvent(
        target_id=adapter.identify().target_id,
        event_number=1,
        sender="System",
        message="Milestone reached",
        kind=SimulatedEventKind.MILESTONE,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    assert event.simulated is True
    assert event.kind is SimulatedEventKind.MILESTONE
    with pytest.raises(FrozenInstanceError):
        event.message = "Not allowed"


def test_chat_event_rejects_invalid_values() -> None:
    target_id = LocalSimulatorAdapter().identify().target_id
    with pytest.raises(ValueError, match="positive integer"):
        ChatEvent(target_id, 0, "User", "Message")
    with pytest.raises(ValueError, match="positive integer"):
        ChatEvent(target_id, "1", "User", "Message")
    with pytest.raises(ValueError, match="positive integer"):
        ChatEvent(target_id, 1, "User", "Message", event_index=0)
    with pytest.raises(ValueError, match="Sender"):
        ChatEvent(target_id, 1, " ", "Message")
    with pytest.raises(ValueError, match="Message"):
        ChatEvent(target_id, 1, "User", " ")
    with pytest.raises(ValueError, match="timezone-aware"):
        ChatEvent(target_id, 1, "User", "Message", occurred_at=datetime(2026, 1, 1))
