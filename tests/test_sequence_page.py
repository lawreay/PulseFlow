from __future__ import annotations

import pytest

from pulseflow.app.container import build_application_services
from pulseflow.services.sequence_engine import SequenceStep
from pulseflow.ui.sequence_page import SequencePage


def test_sequence_page_creates_and_manages_named_sequences(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = SequencePage(services)

    sequence_id = page.add_sequence("Welcome flow")

    assert page.selected_sequence_id == sequence_id
    assert page.sequence_list.count() == 1

    page.rename_selected_sequence("Opening flow")
    assert services.sequences.list_sequences()[0]["name"] == "Opening flow"

    assert page.delete_selected_sequence(confirm=False) is True
    assert services.sequences.list_sequences() == []
    page.close()


def test_sequence_page_adds_updates_reorders_and_removes_steps(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    first_category = services.library.create_category("First category")
    second_category = services.library.create_category("Second category")
    page = SequencePage(services)
    sequence_id = page.add_sequence("Ordered flow")

    page.add_step(first_category, repeat_count=2)
    page.add_step(second_category, after_sent_count=2)

    assert page.step_list.count() == 2
    assert services.sequences.get_steps(sequence_id) == [
        SequenceStep(category_id=first_category, repeat_count=2),
        SequenceStep(category_id=second_category, after_sent_count=2),
    ]

    page.update_selected_step(second_category, repeat_count=3)
    page.move_selected_step(-1)

    assert services.sequences.get_steps(sequence_id) == [
        SequenceStep(category_id=second_category, repeat_count=3),
        SequenceStep(category_id=first_category, repeat_count=2),
    ]

    page.remove_selected_step()
    assert services.sequences.get_steps(sequence_id) == [
        SequenceStep(category_id=first_category, repeat_count=2)
    ]
    page.close()


def test_sequence_page_rejects_unreachable_conditional_steps(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Conditional")
    page = SequencePage(services)
    sequence_id = page.add_sequence("Conditional flow")

    with pytest.raises(ValueError, match="available regular sends"):
        page.add_step(category_id, after_sent_count=3)

    assert services.sequences.get_steps(sequence_id) == []
    page.close()


def test_sequence_page_refreshes_after_category_deletion(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Temporary category")
    page = SequencePage(services)
    sequence_id = page.add_sequence("Cleanup flow")
    page.add_step(category_id)

    services.library.delete_category(category_id)
    page.refresh_categories()

    assert page.category_combo.findData(category_id) == -1
    assert services.sequences.get_steps(sequence_id) == []
    assert page.step_list.count() == 0
    page.close()


def test_sequence_page_exposes_accessible_editor_controls(tmp_path, qapp) -> None:
    page = SequencePage(build_application_services(tmp_path))

    assert page.sequence_list.accessibleName() == "Saved message sequences"
    assert page.step_list.accessibleName() == "Ordered sequence steps"
    assert page.category_combo.accessibleName() == "Category for sequence step"
    assert page.repeat_spin.accessibleName() == "Number of consecutive repeats"
    assert page.conditional_check.accessibleName() == "Enable conditional sequence step"
    assert page.add_step_button.accessibleName() == "Add category step to sequence"

    page.close()



def test_sequence_editor_locks_mutations_during_a_live_session(tmp_path, qapp) -> None:
    page = SequencePage(build_application_services(tmp_path))
    page.set_locked(True)

    assert page.add_sequence_button.isEnabled() is False
    assert page.add_step_button.isEnabled() is False
    assert page.category_combo.isEnabled() is False
    assert page.repeat_spin.isEnabled() is False

    with pytest.raises(RuntimeError, match="locked"):
        page.add_sequence("Blocked while sending")

    page.set_locked(False)
    assert page.add_sequence_button.isEnabled() is True
    page.close()
