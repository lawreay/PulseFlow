from __future__ import annotations

import random

import pytest

from pulseflow.services.random_message_selector import RandomMessageSelector


def test_selector_chooses_only_from_the_selected_category() -> None:
    selector = RandomMessageSelector(rng=random.Random(7))
    messages = [{"id": 1, "content": "A"}, {"id": 2, "content": "B"}]

    selected = selector.next_message(messages)

    assert selected in messages


def test_selector_avoids_immediate_repeats_when_alternatives_exist() -> None:
    selector = RandomMessageSelector(rng=random.Random(2))
    messages = [{"id": 1, "content": "A"}, {"id": 2, "content": "B"}]

    first = selector.next_message(messages)
    second = selector.next_message(messages)

    assert first["id"] != second["id"]


def test_selector_allows_single_message_category() -> None:
    selector = RandomMessageSelector(rng=random.Random(1))
    only_message = {"id": 9, "content": "Only"}

    assert selector.next_message([only_message]) == only_message
    assert selector.next_message([only_message]) == only_message


def test_selector_rejects_empty_category() -> None:
    selector = RandomMessageSelector()

    with pytest.raises(ValueError, match="no messages"):
        selector.next_message([])
