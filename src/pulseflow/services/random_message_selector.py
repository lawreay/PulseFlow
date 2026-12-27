"""Random message selection for a single-category live session."""

from __future__ import annotations

import random
from collections.abc import Sequence


class RandomMessageSelector:
    """Choose messages randomly without immediate repeats when possible."""

    def __init__(self, *, rng: random.Random | None = None) -> None:
        self._rng = rng or random.SystemRandom()
        self._previous_id: int | None = None

    def next_message(self, messages: Sequence[dict[str, object]]) -> dict[str, object]:
        """Return one message from the selected category.

        The caller supplies messages from exactly one category. Empty categories
        are rejected, and an immediate repeat is avoided when alternatives exist.
        """
        if not messages:
            raise ValueError("The selected category has no messages")

        candidates = list(messages)
        if len(candidates) > 1 and self._previous_id is not None:
            alternatives = [
                item for item in candidates if int(item["id"]) != self._previous_id
            ]
            if alternatives:
                candidates = alternatives

        selected = self._rng.choice(candidates)
        self._previous_id = int(selected["id"])
        return selected

    def reset(self) -> None:
        """Forget the previous selection when a new session starts."""
        self._previous_id = None
