from __future__ import annotations

import pytest

from pulseflow.app.container import build_application_services
from pulseflow.ui.milestone_page import MilestonePage


def test_milestone_page_creates_updates_and_deletes_rules(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Milestone tests")
    services.library.add_message(category_id, "Scenario message")
    scenario_id = services.scenarios.create_scenario("Milestone scenario", category_id)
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
    assert milestone["enabled"] is True

    page.name_edit.setText("Updated welcome")
    page.message_edit.setText("Updated message")
    page.repeat_spin.setValue(3)
    page.enabled_check.setChecked(False)
    page.save_milestone()

    updated = services.scenarios.list_milestones(scenario_id)[0]
    assert updated["name"] == "Updated welcome"
    assert updated["message"] == "Updated message"
    assert updated["repeat_every"] == 3
    assert updated["enabled"] is False

    assert page.delete_selected_milestone(confirm=False) is True
    assert services.scenarios.list_milestones(scenario_id) == []
    page.close()


def test_milestone_page_requires_scenario_and_locks_edits(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = MilestonePage(services)

    with pytest.raises(ValueError, match="Create a scenario"):
        page.save_milestone()

    category_id = services.library.create_category("Locked milestones")
    services.library.add_message(category_id, "Scenario message")
    scenario_id = services.scenarios.create_scenario("Locked scenario", category_id)
    page.refresh(preferred_scenario_id=scenario_id)
    page.name_edit.setText("Locked rule")
    page.message_edit.setText("Locked message")
    page.set_locked(True)

    assert page.save_button.isEnabled() is False
    with pytest.raises(RuntimeError, match="locked"):
        page.save_milestone()

    page.set_locked(False)
    assert page.save_button.isEnabled() is True
    assert page.save_milestone() is not None
    page.close()
