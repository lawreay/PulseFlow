from __future__ import annotations

import pytest

from pulseflow.app.container import build_application_services
from pulseflow.ui.milestone_page import MilestonePage


def _scenario(services, name: str) -> int:
    category_id = services.library.create_category(f"{name} messages")
    services.library.add_message(category_id, "Scenario message")
    return services.scenarios.create_scenario(name, category_id)


def test_milestone_page_creates_updates_and_deletes_rules(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    scenario_id = _scenario(services, "Milestone scenario")
    page = MilestonePage(services)
    page.refresh(preferred_scenario_id=scenario_id)

    page.name_edit.setText("Welcome")
    page.message_edit.setPlainText("Welcome to the test")
    page.trigger_spin.setValue(5)
    page.repeat_spin.setValue(0)
    page.priority_spin.setValue(4)
    milestone_id = page.save_milestone()

    assert milestone_id is not None
    milestone = services.scenarios.list_milestones(scenario_id)[0]
    assert milestone["name"] == "Welcome"
    assert milestone["message"] == "Welcome to the test"
    assert milestone["trigger_at"] == 5
    assert milestone["repeat_every"] is None
    assert milestone["priority"] == 4
    assert bool(milestone["enabled"]) is True

    page.name_edit.setText("Updated welcome")
    page.message_edit.setPlainText("Updated message")
    page.repeat_spin.setValue(3)
    page.enabled_check.setChecked(False)
    page.save_milestone()

    updated = services.scenarios.list_milestones(scenario_id)[0]
    assert updated["name"] == "Updated welcome"
    assert updated["message"] == "Updated message"
    assert updated["repeat_every"] == 3
    assert bool(updated["enabled"]) is False

    assert page.delete_selected_milestone(confirm=False) is True
    assert services.scenarios.list_milestones(scenario_id) == []
    page.close()


def test_milestone_page_requires_scenario_and_locks_edits(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = MilestonePage(services)

    with pytest.raises(ValueError, match="Create a scenario"):
        page.save_milestone()

    scenario_id = _scenario(services, "Locked scenario")
    page.refresh(preferred_scenario_id=scenario_id)
    page.name_edit.setText("Locked rule")
    page.message_edit.setPlainText("Locked message")
    page.set_locked(True)

    assert page.save_button.isEnabled() is False
    with pytest.raises(RuntimeError, match="locked"):
        page.save_milestone()

    page.set_locked(False)
    assert page.save_button.isEnabled() is True
    assert page.save_milestone() is not None
    page.close()


def test_new_milestone_clears_current_selection_and_reselects_existing_rule(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    scenario_id = _scenario(services, "Selection scenario")
    first_id = services.scenarios.add_milestone(
        scenario_id, "First", 10, None, "First message", True, 0
    )
    services.scenarios.add_milestone(scenario_id, "Second", 20, None, "Second message", True, 0)
    page = MilestonePage(services)

    page.milestone_list.setCurrentRow(0)
    assert page._milestone_id == first_id
    page.new_milestone()
    assert page._milestone_id is None
    page.milestone_list.setCurrentRow(0)
    assert page._milestone_id == first_id
    assert page.name_edit.text() == "First"
    page.close()


def test_loading_and_saving_preserves_large_valid_values(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    scenario_id = _scenario(services, "Large values scenario")
    milestone_id = services.scenarios.add_milestone(
        scenario_id,
        "Large rule",
        200_000_000,
        300_000_000,
        "Original message",
        True,
        2001,
    )
    page = MilestonePage(services)
    page.milestone_list.setCurrentRow(0)

    assert page.trigger_spin.value() == 200_000_000
    assert page.repeat_spin.value() == 300_000_000
    assert page.priority_spin.value() == 2001

    page.message_edit.setPlainText("Updated message")
    page.save_milestone()
    saved = services.scenarios.list_milestones(scenario_id)[0]
    assert saved["id"] == milestone_id
    assert saved["trigger_at"] == 200_000_000
    assert saved["repeat_every"] == 300_000_000
    assert saved["priority"] == 2001
    assert saved["message"] == "Updated message"
    page.close()



def test_editing_preserves_values_beyond_qspinbox_integer_range(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    scenario_id = _scenario(services, "64-bit values scenario")
    milestone_id = services.scenarios.add_milestone(
        scenario_id,
        "Large rule",
        3_000_000_000,
        4_000_000_000,
        "Original message",
        True,
        5_000_000_000,
    )
    page = MilestonePage(services)
    page.milestone_list.setCurrentRow(0)

    assert page.trigger_spin.value() == 2_147_483_647
    assert page.repeat_spin.value() == 2_147_483_647
    assert page.priority_spin.value() == 2_147_483_647

    page.message_edit.setPlainText("Edited without changing numeric values")
    page.save_milestone()

    saved = services.scenarios.list_milestones(scenario_id)[0]
    assert saved["id"] == milestone_id
    assert saved["trigger_at"] == 3_000_000_000
    assert saved["repeat_every"] == 4_000_000_000
    assert saved["priority"] == 5_000_000_000
    page.close()
