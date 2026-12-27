from __future__ import annotations

import pytest

from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.repositories.sequence_repository import SequenceRepository
from pulseflow.services.sequence_engine import SequenceStep


def _repositories(tmp_path):
    database = Database(tmp_path / "pulseflow.sqlite3")
    return database, LibraryRepository(database), SequenceRepository(database)


def test_sequence_repository_creates_lists_renames_and_deletes_sequences(tmp_path) -> None:
    _, _, sequences = _repositories(tmp_path)

    sequence_id = sequences.create_sequence("Welcome flow")

    assert sequences.list_sequences() == [
        {"id": sequence_id, "name": "Welcome flow", "step_count": 0}
    ]

    sequences.rename_sequence(sequence_id, "Opening flow")
    assert sequences.list_sequences()[0]["name"] == "Opening flow"

    with pytest.raises(ValueError, match="already exists"):
        sequences.create_sequence("opening FLOW")

    sequences.delete_sequence(sequence_id)
    assert sequences.list_sequences() == []


def test_sequence_repository_persists_order_repeats_and_conditions(tmp_path) -> None:
    database, library, sequences = _repositories(tmp_path)
    first_category = library.create_category("First")
    second_category = library.create_category("Second")
    sequence_id = sequences.create_sequence("Two-stage flow")
    steps = [
        SequenceStep(category_id=first_category, repeat_count=2),
        SequenceStep(category_id=second_category, after_sent_count=2),
    ]

    sequences.replace_steps(sequence_id, steps)
    reopened = SequenceRepository(Database(database.path))

    assert reopened.get_steps(sequence_id) == steps
    assert [row["category_id"] for row in reopened.list_steps(sequence_id)] == [
        first_category,
        second_category,
    ]
    assert [row["position"] for row in reopened.list_steps(sequence_id)] == [0, 1]


def test_replace_steps_rolls_back_when_a_category_is_missing(tmp_path) -> None:
    _, library, sequences = _repositories(tmp_path)
    category_id = library.create_category("Existing")
    sequence_id = sequences.create_sequence("Stable flow")
    original = [SequenceStep(category_id=category_id)]
    sequences.replace_steps(sequence_id, original)

    with pytest.raises(KeyError, match="Category not found"):
        sequences.replace_steps(sequence_id, [SequenceStep(category_id=9999)])

    assert sequences.get_steps(sequence_id) == original


def test_replace_steps_rejects_invalid_or_oversized_plans(tmp_path) -> None:
    _, library, sequences = _repositories(tmp_path)
    category_id = library.create_category("Repeated")
    sequence_id = sequences.create_sequence("Bounded flow")

    with pytest.raises(ValueError, match="more than 30"):
        sequences.replace_steps(
            sequence_id,
            [
                SequenceStep(category_id=category_id, repeat_count=30),
                SequenceStep(category_id=category_id),
            ],
        )

    assert sequences.get_steps(sequence_id) == []


def test_replace_steps_can_clear_a_sequence(tmp_path) -> None:
    _, library, sequences = _repositories(tmp_path)
    category_id = library.create_category("Temporary")
    sequence_id = sequences.create_sequence("Temporary flow")
    sequences.replace_steps(sequence_id, [SequenceStep(category_id=category_id)])

    sequences.replace_steps(sequence_id, [])

    assert sequences.get_steps(sequence_id) == []
    assert sequences.list_sequences()[0]["step_count"] == 0


def test_sequence_and_category_deletes_cascade_to_steps(tmp_path) -> None:
    _, library, sequences = _repositories(tmp_path)
    first_category = library.create_category("First")
    second_category = library.create_category("Second")
    sequence_id = sequences.create_sequence("Cascade flow")
    sequences.replace_steps(
        sequence_id,
        [
            SequenceStep(category_id=first_category),
            SequenceStep(category_id=second_category),
        ],
    )

    library.delete_category(first_category)

    assert [step.category_id for step in sequences.get_steps(sequence_id)] == [
        second_category
    ]

    sequences.delete_sequence(sequence_id)
    assert sequences.list_sequences() == []


def test_sequence_repository_rejects_unknown_sequence_ids(tmp_path) -> None:
    _, _, sequences = _repositories(tmp_path)

    with pytest.raises(KeyError, match="Sequence not found"):
        sequences.get_steps(9999)

    with pytest.raises(KeyError, match="Sequence not found"):
        sequences.replace_steps(9999, [])



def test_application_services_expose_sequence_repository(tmp_path) -> None:
    from pulseflow.app.container import build_application_services

    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Configured")
    sequence_id = services.sequences.create_sequence("Configured flow")

    services.sequences.replace_steps(sequence_id, [SequenceStep(category_id=category_id)])

    assert services.sequences.get_steps(sequence_id) == [
        SequenceStep(category_id=category_id)
    ]
