"""Deterministic category sequence planning for bounded live sessions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SequenceStep:
    """One category in a sequence, optionally gated by prior successful sends."""

    category_id: int
    repeat_count: int = 1
    after_sent_count: int | None = None

    def __post_init__(self) -> None:
        if self.category_id < 1:
            raise ValueError("Category ID must be a positive integer")
        if not 1 <= self.repeat_count <= 30:
            raise ValueError("Step repeat count must be between 1 and 30")
        if self.after_sent_count is not None and self.after_sent_count < 1:
            raise ValueError("Conditional send count must be a positive integer")


class SequenceEngine:
    """Advance through ordered category steps only after successful sends.

    A conditional step waits until the caller reports enough successful sends
    in the current sequence. Its threshold cannot exceed the number of sends
    scheduled before that step, preventing permanently blocked plans. A blocked
    step does not get skipped, preserving the configured order.

    The complete plan is bounded to the product's 30-send cap.
    """

    MAX_MESSAGES_PER_SESSION = 30

    def __init__(self, steps: Sequence[SequenceStep]) -> None:
        if not steps:
            raise ValueError("A sequence must contain at least one step")
        planned_before_step = 0
        for step in steps:
            if (
                step.after_sent_count is not None
                and step.after_sent_count > planned_before_step
            ):
                raise ValueError(
                    "Conditional send count cannot exceed sends scheduled before its step"
                )
            planned_before_step += step.repeat_count
        if planned_before_step > self.MAX_MESSAGES_PER_SESSION:
            raise ValueError("A sequence cannot contain more than 30 planned sends")
        self._steps = tuple(steps)
        self._step_index = 0
        self._completed_repeats = 0
        self._pending = False

    @property
    def complete(self) -> bool:
        """Return whether every configured step has been completed."""
        return self._step_index >= len(self._steps)

    @property
    def current_step_index(self) -> int:
        """Return the zero-based index of the current step, or len(steps) when done."""
        return self._step_index

    def next_category_id(self, sent_count: int) -> int | None:
        """Return the next eligible category, or None while a condition is unmet."""
        if sent_count < 0:
            raise ValueError("Sent count cannot be negative")
        self._pending = False
        if self.complete:
            return None

        step = self._steps[self._step_index]
        if step.after_sent_count is not None and sent_count < step.after_sent_count:
            return None

        self._pending = True
        return step.category_id

    def mark_sent(self) -> None:
        """Commit one successful send and advance when the step is exhausted."""
        if not self._pending or self.complete:
            raise RuntimeError("No eligible sequence message is awaiting confirmation")

        self._pending = False
        self._completed_repeats += 1
        if self._completed_repeats >= self._steps[self._step_index].repeat_count:
            self._step_index += 1
            self._completed_repeats = 0

    def reset(self) -> None:
        """Restart the sequence for a new session."""
        self._step_index = 0
        self._completed_repeats = 0
        self._pending = False
