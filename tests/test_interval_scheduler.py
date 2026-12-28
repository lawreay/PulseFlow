from __future__ import annotations

import random

import pytest

from pulseflow.services.interval_scheduler import (
    IntervalMode,
    IntervalSchedule,
    IntervalScheduler,
)


def test_fixed_interval_returns_the_configured_delay() -> None:
    scheduler = IntervalScheduler(
        IntervalSchedule(
            mode=IntervalMode.FIXED,
            minimum_seconds=25,
            maximum_seconds=25,
        )
    )

    assert [scheduler.next_delay_seconds() for _ in range(4)] == [25, 25, 25, 25]


def test_one_second_interval_is_supported() -> None:
    scheduler = IntervalScheduler(
        IntervalSchedule(
            mode=IntervalMode.FIXED,
            minimum_seconds=1,
            maximum_seconds=1,
        )
    )

    assert scheduler.next_delay_seconds() == 1


def test_random_interval_stays_within_inclusive_bounds() -> None:
    scheduler = IntervalScheduler(
        IntervalSchedule(
            mode=IntervalMode.RANDOM,
            minimum_seconds=10,
            maximum_seconds=17,
        ),
        rng=random.Random(12),
    )

    delays = [scheduler.next_delay_seconds() for _ in range(100)]

    assert all(10 <= delay <= 17 for delay in delays)
    assert len(set(delays)) > 1


@pytest.mark.parametrize(
    ("minimum", "maximum", "mode", "message"),
    [
        (0, 20, IntervalMode.RANDOM, "between 1 and 120"),
        (1, 121, IntervalMode.RANDOM, "between 1 and 120"),
        (30, 20, IntervalMode.RANDOM, "cannot exceed"),
        (10, 20, IntervalMode.FIXED, "requires equal"),
    ],
)
def test_interval_schedule_rejects_invalid_configuration(minimum, maximum, mode, message) -> None:
    with pytest.raises(ValueError, match=message):
        IntervalSchedule(
            mode=mode,
            minimum_seconds=minimum,
            maximum_seconds=maximum,
        )


def test_random_interval_can_use_the_same_lower_and_upper_bound() -> None:
    scheduler = IntervalScheduler(
        IntervalSchedule(
            mode=IntervalMode.RANDOM,
            minimum_seconds=15,
            maximum_seconds=15,
        )
    )

    assert scheduler.next_delay_seconds() == 15


def test_interval_schedule_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="mode must be fixed or random"):
        IntervalSchedule(mode="burst", minimum_seconds=10, maximum_seconds=10)
