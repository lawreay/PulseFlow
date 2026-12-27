from __future__ import annotations

import pytest

from pulseflow.services.sequence_engine import SequenceEngine, SequenceStep


def test_sequence_engine_advances_in_order_and_repeats_steps() -> None:
    engine = SequenceEngine(
        [
            SequenceStep(category_id=2, repeat_count=2),
            SequenceStep(category_id=5),
            SequenceStep(category_id=8, repeat_count=3),
        ]
    )

    sent_categories = []
    for sent_count in range(6):
        category_id = engine.next_category_id(sent_count)
        assert category_id is not None
        sent_categories.append(category_id)
        engine.mark_sent()

    assert sent_categories == [2, 2, 5, 8, 8, 8]
    assert engine.complete is True
    assert engine.next_category_id(6) is None


def test_conditional_step_waits_until_required_successful_sends() -> None:
    engine = SequenceEngine(
        [
            SequenceStep(category_id=1, repeat_count=2),
            SequenceStep(category_id=9, after_sent_count=2),
        ]
    )

    assert engine.next_category_id(0) == 1
    engine.mark_sent()
    assert engine.next_category_id(1) == 1
    engine.mark_sent()

    assert engine.next_category_id(2) == 9
    engine.mark_sent()
    assert engine.complete is True


def test_sequence_does_not_advance_until_send_is_confirmed() -> None:
    engine = SequenceEngine([SequenceStep(category_id=3, repeat_count=2)])

    assert engine.next_category_id(0) == 3
    assert engine.next_category_id(0) == 3
    engine.mark_sent()
    assert engine.next_category_id(1) == 3
    engine.mark_sent()

    assert engine.complete is True


def test_sequence_requires_confirmation_for_an_eligible_step() -> None:
    engine = SequenceEngine([SequenceStep(category_id=3)])

    with pytest.raises(RuntimeError, match="awaiting confirmation"):
        engine.mark_sent()

    assert engine.next_category_id(0) == 3
    engine.mark_sent()

    with pytest.raises(RuntimeError, match="awaiting confirmation"):
        engine.mark_sent()


def test_sequence_reset_restarts_all_steps() -> None:
    engine = SequenceEngine([SequenceStep(category_id=4, repeat_count=2)])

    assert engine.next_category_id(0) == 4
    engine.mark_sent()
    engine.reset()

    assert engine.current_step_index == 0
    assert engine.next_category_id(0) == 4


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ([], "at least one step"),
        (
            [
                SequenceStep(category_id=1, repeat_count=30),
                SequenceStep(category_id=2),
            ],
            "more than 30",
        ),
    ],
)
def test_sequence_rejects_empty_or_oversized_plans(steps, message) -> None:
    with pytest.raises(ValueError, match=message):
        SequenceEngine(steps)


@pytest.mark.parametrize(
    ("category_id", "repeat_count", "after_sent_count", "message"),
    [
        (0, 1, None, "positive integer"),
        (1, 0, None, "between 1 and 30"),
        (1, 1, 0, "positive integer"),
    ],
)
def test_sequence_step_rejects_invalid_configuration(
    category_id, repeat_count, after_sent_count, message
) -> None:
    with pytest.raises(ValueError, match=message):
        SequenceEngine(
            [
                SequenceStep(
                    category_id=category_id,
                    repeat_count=repeat_count,
                    after_sent_count=after_sent_count,
                )
            ]
        )


def test_sequence_rejects_negative_sent_count() -> None:
    engine = SequenceEngine([SequenceStep(category_id=1)])

    with pytest.raises(ValueError, match="cannot be negative"):
        engine.next_category_id(-1)



def test_sequence_rejects_a_conditional_step_that_can_never_be_reached() -> None:
    with pytest.raises(ValueError, match="cannot exceed sends scheduled before"):
        SequenceEngine(
            [
                SequenceStep(category_id=1, repeat_count=2),
                SequenceStep(category_id=9, after_sent_count=3),
            ]
        )
