"""Small controller for bounded category-based and sequence live sessions."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Protocol

from pulseflow.services.random_message_selector import RandomMessageSelector
from pulseflow.services.sequence_engine import SequenceEngine, SequenceStep


class MessageSource(Protocol):
    def list_messages(self, category_id: int) -> list[dict[str, object]]:
        """Return messages belonging to one category."""


class LiveSessionController:
    """Select and send one message per caller-driven timer tick."""

    MAX_MESSAGES_PER_SESSION = 30

    def __init__(
        self,
        message_source: MessageSource,
        send_text: Callable[[str], None],
        *,
        selector: RandomMessageSelector | None = None,
        max_messages: int = 30,
    ) -> None:
        if not 1 <= max_messages <= self.MAX_MESSAGES_PER_SESSION:
            raise ValueError("Session message limit must be between 1 and 30")
        self._message_source = message_source
        self._send_text = send_text
        self._selector = selector or RandomMessageSelector()
        self._max_messages = max_messages
        self._category_id: int | None = None
        self._sequence_engine: SequenceEngine | None = None
        self._sent_count = 0
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    @property
    def sent_count(self) -> int:
        return self._sent_count

    @property
    def remaining(self) -> int:
        return self._max_messages - self._sent_count

    @property
    def sequence_complete(self) -> bool:
        return self._sequence_engine is not None and self._sequence_engine.complete

    def start(self, category_id: int) -> None:
        """Start a random session from one category."""
        if category_id < 1:
            raise ValueError("A valid category must be selected")
        if not self._message_source.list_messages(category_id):
            raise ValueError("The selected category has no messages")
        self._category_id = category_id
        self._sequence_engine = None
        self._reset_session()

    def start_sequence(self, steps: Sequence[SequenceStep]) -> None:
        """Start a sequence after validating its steps and referenced categories."""
        engine = SequenceEngine(steps)
        category_ids = {step.category_id for step in steps}
        for category_id in category_ids:
            if not self._message_source.list_messages(category_id):
                raise ValueError(f"Sequence category {category_id} has no messages")
        self._category_id = None
        self._sequence_engine = engine
        self._reset_session()

    def _reset_session(self) -> None:
        self._sent_count = 0
        self._selector.reset()
        self._active = True

    def send_next(self) -> str | None:
        """Send one message and commit sequence progress only after success."""
        if not self._active:
            return None
        if self._sent_count >= self._max_messages:
            self.stop()
            return None

        category_id = self._next_category_id()
        if category_id is None:
            self.stop()
            return None

        messages = self._message_source.list_messages(category_id)
        if not messages:
            self.stop()
            raise ValueError("The selected category no longer has messages")

        message = self._selector.next_message(messages)
        content = str(message["content"])
        try:
            self._send_text(content)
        except Exception:
            self.stop()
            raise

        if self._sequence_engine is not None:
            self._sequence_engine.mark_sent()
        self._sent_count += 1
        if (
            self._sent_count >= self._max_messages
            or self.sequence_complete
        ):
            self.stop()
        return content

    def _next_category_id(self) -> int | None:
        if self._sequence_engine is not None:
            return self._sequence_engine.next_category_id(self._sent_count)
        return self._category_id

    def stop(self) -> None:
        """Stop the session immediately."""
        self._active = False
