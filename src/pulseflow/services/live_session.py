"""Small controller for category-based random live sessions."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from pulseflow.services.random_message_selector import RandomMessageSelector


class MessageSource(Protocol):
    def list_messages(self, category_id: int) -> list[dict[str, object]]:
        """Return messages belonging to one category."""


class LiveSessionController:
    """Select and send one random message per caller-driven timer tick."""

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

    def start(self, category_id: int) -> None:
        """Validate the selected category and initialise a fresh session."""
        if category_id < 1:
            raise ValueError("A valid category must be selected")
        if not self._message_source.list_messages(category_id):
            raise ValueError("The selected category has no messages")
        self._category_id = category_id
        self._sent_count = 0
        self._selector.reset()
        self._active = True

    def send_next(self) -> str | None:
        """Send one selected message; return None when inactive or exhausted."""
        if not self._active or self._category_id is None:
            return None
        if self._sent_count >= self._max_messages:
            self.stop()
            return None

        messages = self._message_source.list_messages(self._category_id)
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
        self._sent_count += 1
        if self._sent_count >= self._max_messages:
            self.stop()
        return content

    def stop(self) -> None:
        """Stop the session immediately."""
        self._active = False
