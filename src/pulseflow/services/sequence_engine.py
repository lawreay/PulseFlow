"""Deterministic category sequence planning for bounded live sessions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SequenceStep:
    """One category in a sequence, optionally triggered after prior sends."""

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
    """Advance through ordered steps and defer conditional insertions until due.

    An unmet conditional step is temporarily skipped so later regular steps can
    continue. It is reconsidered before each send and takes its configured
    position as soon as its successful-send threshold is reached. Progress is
    committed only after the caller confirms a successful send.
    """

    MAX_MESSAGES_PER_SESSION = 30

    def __init__(self, steps: Sequence[SequenceStep]) -> None:
        if not steps:
            raise ValueError("A sequence must contain at least one step")

        planned_sends = sum(step.repeat_count for step in steps)
        if planned_sends > self.MAX_MESSAGES_PER_SESSION:
            raise ValueError("A sequence cannot contain more than 30 planned sends")

        unconditional_capacity = sum(
            step.repeat_count for step in steps if step.after_sent_count is None
        )
        for step in steps:
            if (
                step.after_sent_count is not None
                and step.after_sent_count > unconditional_capacity
            ):
                raise ValueError(
                    "Conditional send count exceeds the available regular sends"
                )

        self._steps = tuple(steps)
        self._completed_repeats = [0] * len(self._steps)
        self._pending_index: int | None = None

    @property
    def complete(self) -> bool:
        """Return whether every configured step has been completed."""
        return all(
            completed >= step.repeat_count
            for completed, step in zip(self._completed_repeats, self._steps, strict=True)
        )

    @property
    def current_step_index(self) -> int:
        """Return the first incomplete step index, or len(steps) when complete."""
        for index, (completed, step) in enumerate(
            zip(self._completed_repeats, self._steps, strict=True)
        ):
            if completed < step.repeat_count:
                return index
        return len(self._steps)

    def next_category_id(self, sent_count: int) -> int | None:
        """Return the next eligible category, or None when no step is currently due."""
        if sent_count < 0:
            raise ValueError("Sent count cannot be negative")
        if self._pending_index is not None:
            return self._steps[self._pending_index].category_id

        for index, step in enumerate(self._steps):
            if self._completed_repeats[index] >= step.repeat_count:
                continue
            if step.after_sent_count is not None and sent_count < step.after_sent_count:
                continue
            self._pending_index = index
            return step.category_id
        return None

    def mark_sent(self) -> None:
        """Commit one successful send and complete a step when its repeats are done."""
        if self._pending_index is None:
            raise RuntimeError("No eligible sequence message is awaiting confirmation")

        self._completed_repeats[self._pending_index] += 1
        self._pending_index = None

    def reset(self) -> None:
        """Restart the sequence for a new session."""
        self._completed_repeats = [0] * len(self._steps)
        self._pending_index = None
