from __future__ import annotations

import random

import pytest

from pulseflow.services.live_session import LiveSessionController
from pulseflow.services.random_message_selector import RandomMessageSelector


class FakeMessageSource:
    def __init__(self, messages: list[dict[str, object]]) -> None:
        self.messages = messages

    def list_messages(self, category_id: int) -> list[dict[str, object]]:
        assert category_id == 3
        return self.messages


def test_live_session_sends_only_messages_from_selected_category() -> None:
    sent: list[str] = []
    source = FakeMessageSource([{"id": 1, "content": "First"}, {"id": 2, "content": "Second"}])
    session = LiveSessionController(
        source,
        sent.append,
        selector=RandomMessageSelector(rng=random.Random(3)),
    )

    session.start(3)
    selected = session.send_next()

    assert selected in {"First", "Second"}
    assert sent == [selected]
    assert session.sent_count == 1


def test_live_session_stops_at_configured_limit() -> None:
    sent: list[str] = []
    source = FakeMessageSource([{"id": 1, "content": "Only"}])
    session = LiveSessionController(source, sent.append, max_messages=2)

    session.start(3)

    assert session.send_next() == "Only"
    assert session.send_next() == "Only"
    assert session.active is False
    assert session.send_next() is None
    assert sent == ["Only", "Only"]


def test_live_session_rejects_empty_category() -> None:
    session = LiveSessionController(FakeMessageSource([]), lambda _text: None)

    with pytest.raises(ValueError, match="no messages"):
        session.start(3)

    assert session.active is False


def test_live_session_can_be_stopped_immediately() -> None:
    sent: list[str] = []
    session = LiveSessionController(
        FakeMessageSource([{"id": 1, "content": "Message"}]), sent.append
    )
    session.start(3)
    session.stop()

    assert session.send_next() is None
    assert sent == []


def test_live_session_rejects_limits_above_product_cap() -> None:
    with pytest.raises(ValueError, match="between 1 and 30"):
        LiveSessionController(
            FakeMessageSource([{"id": 1, "content": "A"}]),
            lambda _text: None,
            max_messages=31,
        )


def test_live_session_stops_when_desktop_sender_fails() -> None:
    def fail_send(_text: str) -> None:
        raise RuntimeError("target window changed")

    session = LiveSessionController(
        FakeMessageSource([{"id": 1, "content": "Message"}]),
        fail_send,
    )
    session.start(3)

    with pytest.raises(RuntimeError, match="target window changed"):
        session.send_next()

    assert session.active is False
    assert session.sent_count == 0



class MultiCategoryMessageSource:
    def __init__(self, categories: dict[int, list[dict[str, object]]]) -> None:
        self.categories = categories

    def list_messages(self, category_id: int) -> list[dict[str, object]]:
        return self.categories.get(category_id, [])


def test_live_session_executes_saved_sequence_in_order() -> None:
    from pulseflow.services.sequence_engine import SequenceStep

    source = MultiCategoryMessageSource(
        {
            3: [{"id": 1, "content": "First category"}],
            4: [{"id": 2, "content": "Second category"}],
        }
    )
    sent: list[str] = []
    session = LiveSessionController(source, sent.append)

    session.start_sequence(
        [
            SequenceStep(category_id=3, repeat_count=2),
            SequenceStep(category_id=4, after_sent_count=2),
        ]
    )

    assert session.send_next() == "First category"
    assert session.send_next() == "First category"
    assert session.send_next() == "Second category"
    assert session.active is False
    assert session.sequence_complete is True
    assert sent == ["First category", "First category", "Second category"]


def test_live_session_defers_conditional_sequence_step_until_due() -> None:
    from pulseflow.services.sequence_engine import SequenceStep

    source = MultiCategoryMessageSource(
        {
            3: [{"id": 1, "content": "Regular"}],
            4: [{"id": 2, "content": "Conditional"}],
        }
    )
    sent: list[str] = []
    session = LiveSessionController(source, sent.append)

    session.start_sequence(
        [
            SequenceStep(category_id=3, repeat_count=2),
            SequenceStep(category_id=4, after_sent_count=3),
            SequenceStep(category_id=3, repeat_count=2),
        ]
    )

    for _ in range(5):
        session.send_next()

    assert sent == ["Regular", "Regular", "Regular", "Conditional", "Regular"]
    assert session.sequence_complete is True


def test_live_session_sequence_respects_session_message_limit() -> None:
    from pulseflow.services.sequence_engine import SequenceStep

    source = MultiCategoryMessageSource({3: [{"id": 1, "content": "Regular"}]})
    sent: list[str] = []
    session = LiveSessionController(source, sent.append, max_messages=2)

    session.start_sequence([SequenceStep(category_id=3, repeat_count=3)])

    assert session.send_next() == "Regular"
    assert session.send_next() == "Regular"
    assert session.active is False
    assert session.sequence_complete is False
    assert sent == ["Regular", "Regular"]


def test_live_session_rejects_sequence_categories_without_messages() -> None:
    from pulseflow.services.sequence_engine import SequenceStep

    session = LiveSessionController(MultiCategoryMessageSource({}), lambda _text: None)

    with pytest.raises(ValueError, match="category 9 has no messages"):
        session.start_sequence([SequenceStep(category_id=9)])

    assert session.active is False


def test_live_session_does_not_commit_sequence_step_when_sender_fails() -> None:
    from pulseflow.services.sequence_engine import SequenceStep

    def fail_send(_text: str) -> None:
        raise RuntimeError("target window changed")

    source = MultiCategoryMessageSource({3: [{"id": 1, "content": "Regular"}]})
    session = LiveSessionController(source, fail_send)
    session.start_sequence([SequenceStep(category_id=3)])

    with pytest.raises(RuntimeError, match="target window changed"):
        session.send_next()

    assert session.active is False
    assert session.sent_count == 0
    assert session.sequence_complete is False
