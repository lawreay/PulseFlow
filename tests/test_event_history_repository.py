from __future__ import annotations

from datetime import UTC, datetime

import pytest

from pulseflow.adapters.simulator import LocalSimulatorAdapter
from pulseflow.domain.simulation import ChatEvent, SimulatedEventKind
from pulseflow.persistence.database import Database
from pulseflow.repositories.event_history_repository import EventHistoryRepository
from pulseflow.services.target_manager import TargetManager


def make_event(target_id: str, number: int, index: int = 1) -> ChatEvent:
    return ChatEvent(
        target_id=target_id,
        event_number=number,
        event_index=index,
        sender="Simulated user",
        message=f"Event {number}.{index}",
        kind=SimulatedEventKind.MESSAGE if index == 1 else SimulatedEventKind.MILESTONE,
        occurred_at=datetime(2026, 12, 25, 12, 0, tzinfo=UTC),
    )


def test_event_history_round_trips_and_preserves_order(tmp_path) -> None:
    database = Database(tmp_path / "history.db")
    history = EventHistoryRepository(database)
    first = make_event("target-a", 1, 1)
    second = make_event("target-a", 1, 2)
    third = make_event("target-a", 2, 1)

    for event in (first, second, third):
        history.record_event(event)

    restored = history.list_for_target("target-a")
    assert restored == (first, second, third)
    assert all(event.simulated for event in restored)
    assert history.count_for_target("target-a") == 3


def test_event_history_is_isolated_by_target(tmp_path) -> None:
    history = EventHistoryRepository(Database(tmp_path / "history.db"))
    first = make_event("target-a", 1)
    second = make_event("target-b", 1)

    history.record_event(first)
    history.record_event(second)

    assert history.list_for_target("target-a") == (first,)
    assert history.list_for_target("target-b") == (second,)
    assert history.count_for_target("missing-target") == 0


def test_event_history_survives_database_reopen_and_target_removal(tmp_path) -> None:
    path = tmp_path / "durable-history.db"
    history = EventHistoryRepository(Database(path))
    manager = TargetManager(LocalSimulatorAdapter)
    target = manager.create_target("Temporary target")
    target_id = target.identify().target_id
    target.start()
    event = make_event(target_id, 1)
    target.emit_simulated_event(event)
    history.record_event(event)
    target.stop()
    manager.remove_target(target_id)

    reopened = EventHistoryRepository(Database(path))

    assert reopened.list_for_target(target_id) == (event,)


def test_event_history_rejects_duplicate_event_id_and_target_order(tmp_path) -> None:
    history = EventHistoryRepository(Database(tmp_path / "history.db"))
    event = make_event("target-a", 1)
    history.record_event(event)

    with pytest.raises(ValueError, match="already been recorded"):
        history.record_event(event)
    with pytest.raises(ValueError, match="already been recorded"):
        history.record_event(make_event("target-a", 1))


def test_event_history_validates_target_id_and_event_type(tmp_path) -> None:
    history = EventHistoryRepository(Database(tmp_path / "history.db"))

    with pytest.raises(ValueError, match="Target ID"):
        history.list_for_target(" ")
    with pytest.raises(ValueError, match="ChatEvent"):
        history.record_event("not an event")



def test_event_history_supports_bounded_pagination(tmp_path) -> None:
    history = EventHistoryRepository(Database(tmp_path / "history.db"))
    for number in range(1, 5):
        history.record_event(make_event("target-a", number))

    assert [event.event_number for event in history.list_for_target("target-a", limit=2)] == [
        1,
        2,
    ]
    assert [event.event_number for event in history.list_for_target("target-a", limit=2, offset=2)] == [
        3,
        4,
    ]
    assert history.count_for_target("target-a") == 4
    with pytest.raises(ValueError, match="page limit"):
        history.list_for_target("target-a", limit=0)
    with pytest.raises(ValueError, match="page offset"):
        history.list_for_target("target-a", offset=-1)
