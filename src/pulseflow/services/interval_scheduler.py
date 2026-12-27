"""Bounded fixed and randomized interval scheduling."""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import StrEnum


class IntervalMode(StrEnum):
    """Supported delay selection modes."""

    FIXED = "fixed"
    RANDOM = "random"


@dataclass(frozen=True, slots=True)
class IntervalSchedule:
    """Immutable interval policy for one live session."""

    mode: IntervalMode = IntervalMode.FIXED
    minimum_seconds: int = 20
    maximum_seconds: int = 20

    MINIMUM_ALLOWED_SECONDS = 10
    MAXIMUM_ALLOWED_SECONDS = 120

    def __post_init__(self) -> None:
        if not isinstance(self.mode, IntervalMode):
            raise ValueError("Interval mode must be fixed or random")
        if not (
            self.MINIMUM_ALLOWED_SECONDS
            <= self.minimum_seconds
            <= self.MAXIMUM_ALLOWED_SECONDS
        ):
            raise ValueError("Minimum interval must be between 10 and 120 seconds")
        if not (
            self.MINIMUM_ALLOWED_SECONDS
            <= self.maximum_seconds
            <= self.MAXIMUM_ALLOWED_SECONDS
        ):
            raise ValueError("Maximum interval must be between 10 and 120 seconds")
        if self.minimum_seconds > self.maximum_seconds:
            raise ValueError("Minimum interval cannot exceed maximum interval")
        if self.mode is IntervalMode.FIXED and self.minimum_seconds != self.maximum_seconds:
            raise ValueError("Fixed mode requires equal minimum and maximum intervals")


class IntervalScheduler:
    """Select the next bounded delay without owning timers or session state."""

    def __init__(self, schedule: IntervalSchedule, *, rng: random.Random | None = None) -> None:
        self._schedule = schedule
        self._rng = rng or random.SystemRandom()

    def next_delay_seconds(self) -> int:
        """Return the fixed delay or an inclusive random delay in the configured range."""
        if self._schedule.mode is IntervalMode.FIXED:
            return self._schedule.minimum_seconds
        return self._rng.randint(
            self._schedule.minimum_seconds,
            self._schedule.maximum_seconds,
        )
