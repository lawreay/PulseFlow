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
    source = FakeMessageSource(
        [{"id": 1, "content": "First"}, {"id": 2, "content": "Second"}]
    )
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
