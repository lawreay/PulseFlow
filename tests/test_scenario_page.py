from __future__ import annotations

import pytest

from pulseflow.app.container import build_application_services
from pulseflow.ui.scenario_page import ScenarioPage


def test_scenario_page_creates_and_updates_ordered_category_bindings(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    first_category = services.library.create_category("Announcements")
    second_category = services.library.create_category("Reactions")
    services.library.add_message(first_category, "Hello")
    services.library.add_message(second_category, "Hi")
    page = ScenarioPage(services)

    assert page.add_category_to_scenario(first_category) is True
    assert page.add_category_to_scenario(second_category) is True
    assert page.add_category_to_scenario(second_category) is False
    scenario_id = page.save_current_scenario("Campus conversation", "seeded_random", 23)

    scenario = services.scenarios.get_scenario(scenario_id)
    assert scenario["selection_mode"] == "seeded_random"
    assert scenario["seed"] == 23
    assert scenario["category_ids"] == [first_category, second_category]

    page.category_list.setCurrentRow(1)
    assert page.move_selected_category(-1) is True
    page.name_edit.setText("Reordered conversation")
    page.selection_mode_combo.setCurrentIndex(0)
    page.save_current_scenario()

    updated = services.scenarios.get_scenario(scenario_id)
    assert updated["name"] == "Reordered conversation"
    assert updated["selection_mode"] == "sequential"
    assert updated["category_ids"] == [second_category, first_category]

    assert page.delete_selected_scenario(confirm=False) is True
    assert services.scenarios.list_scenarios() == []
    page.close()


def test_scenario_page_requires_categories_and_prevents_duplicate_bindings(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Only category")
    page = ScenarioPage(services)

    with pytest.raises(ValueError, match="at least one category"):
        page.save_current_scenario("Incomplete")

    page.add_category_to_scenario(category_id)
    assert page.add_category_to_scenario(category_id) is False
    assert page.selected_category_ids == [category_id]
    assert page.save_scenario_button.isEnabled() is False
    with pytest.raises(ValueError, match="must contain a message"):
        page.save_current_scenario("Empty category scenario")
    services.library.add_message(category_id, "Now populated")
    page.name_edit.setText("Populated category scenario")
    page._refresh_controls()
    assert page.save_scenario_button.isEnabled() is True
    page.close()


def test_scenario_page_locks_configuration_while_simulation_is_active(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Protected")
    services.library.add_message(category_id, "Protected message")
    page = ScenarioPage(services)
    page.add_category_to_scenario(category_id)
    page.name_edit.setText("Protected scenario")
    page.set_locked(True)

    assert page.save_scenario_button.isEnabled() is False
    assert page.category_combo.isEnabled() is False
    with pytest.raises(RuntimeError, match="locked"):
        page.save_current_scenario()

    page.set_locked(False)
    assert page.save_scenario_button.isEnabled() is True
    assert page.save_current_scenario() > 0
    page.close()


def test_scenario_page_preserves_unsaved_draft_when_categories_change(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    first_category = services.library.create_category("Draft category")
    page = ScenarioPage(services)
    page.name_edit.setText("Unsaved draft")
    page.selection_mode_combo.setCurrentIndex(1)
    page.seed_spin.setValue(77)
    page.add_category_to_scenario(first_category)

    new_category = services.library.create_category("New category")
    page.refresh_categories()
    assert page.name_edit.text() == "Unsaved draft"
    assert page.selection_mode_combo.currentData() == "seeded_random"
    assert page.seed_spin.value() == 77
    assert page.selected_category_ids == [first_category]
    assert page.category_combo.findData(new_category) >= 0

    services.library.delete_category(first_category)
    page.refresh_categories()
    assert page.name_edit.text() == "Unsaved draft"
    assert page.selected_category_ids == []
    assert page._scenario_id is None
    page.close()
