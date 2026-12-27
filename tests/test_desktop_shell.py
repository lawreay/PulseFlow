from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QMessageBox

from pulseflow.app.container import build_application_services
from pulseflow.domain.simulation import SimulatorStatus
from pulseflow.services.scenario_engine import ScenarioEngine
from pulseflow.ui.main_window import MainWindow


def wait_until(predicate, timeout_ms: int = 3000) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000
    while time.monotonic() < deadline:
        if predicate():
            return True
        QTest.qWait(20)
    return predicate()


def test_desktop_shell_loads_scenarios_and_manages_targets(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Smoke tests")
    services.library.add_message(category_id, "Hello from PulseFlow")
    scenario_id = services.scenarios.create_scenario("Smoke scenario", category_id)
    window = MainWindow(services)

    assert window.scenario_combo.count() == 1
    assert window.selected_scenario_id == scenario_id
    assert window.target_list.count() == 0
    assert window.workspace_tabs.count() == 4
    assert window.workspace_tabs.tabText(1) == "Message library"
    assert window.workspace_tabs.tabText(2) == "Scenarios"
    assert window.workspace_tabs.tabText(3) == "Milestones"

    target_id = window.add_target("QA target")

    assert window.target_list.count() == 1
    assert window.selected_target_id == target_id
    assert window.target_title.text() == "QA target"
    assert window.verification_value.text() == "Verified"
    assert services.targets.get_target(target_id).current_state() is SimulatorStatus.READY

    assert window.remove_selected_target(confirm=False) is True
    assert window.target_list.count() == 0
    assert services.targets.list_targets() == ()
    window.close()


def test_desktop_shell_refuses_to_remove_an_active_target(
    tmp_path,
    qapp,
    monkeypatch,
) -> None:
    services = build_application_services(tmp_path)
    window = MainWindow(services)
    target_id = window.add_target("Active target")
    target = services.targets.get_target(target_id)
    target.start()
    window.refresh()
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Ok,
    )

    assert window.remove_selected_target(confirm=False) is False
    assert window.target_list.count() == 1
    assert services.targets.get_target(target_id).current_state() is SimulatorStatus.RUNNING

    target.stop()
    window.close()


def test_application_services_use_the_injected_data_directory(tmp_path) -> None:
    services = build_application_services(tmp_path)

    assert services.data_directory == tmp_path
    assert (tmp_path / "pulseflow.sqlite3").exists()
    assert services.targets.list_targets() == ()


def test_dashboard_runs_pauses_resumes_and_persists_events(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Live simulation")
    services.library.add_message(category_id, "A live simulated message")
    services.scenarios.create_scenario("Live scenario", category_id)
    window = MainWindow(services)
    window.WORKER_INTERVAL_MS = 20
    # Keep this lifecycle test independent of the event-limit pause behavior.
    window.max_events_spin.setValue(100_000)
    target_id = window.add_target("Live target")

    try:
        window.start_button.click()
        assert wait_until(
            lambda: (
                services.event_history.count_for_target(target_id) > 0
                and window.pause_button.isEnabled()
            )
        ), (
            f"worker did not emit: state={window._safety_states.get(target_id)}, "
            f"events={services.event_history.count_for_target(target_id)}"
        )
        assert window.library_page.add_message_button.isEnabled() is False
        assert window.scenario_page.save_scenario_button.isEnabled() is False

        window.pause_button.click()
        assert wait_until(lambda: window._safety_states.get(target_id, ("", ""))[0] == "paused"), (
            f"pause did not complete: state={window._safety_states.get(target_id)}, "
            f"events={services.event_history.count_for_target(target_id)}"
        )
        assert window.resume_button.isEnabled(), (
            f"resume unavailable: state={window._safety_states.get(target_id)}, "
            f"events={services.event_history.count_for_target(target_id)}"
        )

        window.resume_button.click()
        assert wait_until(lambda: window._safety_states.get(target_id, ("", ""))[0] == "running"), (
            f"resume did not complete: state={window._safety_states.get(target_id)}, "
            f"events={services.event_history.count_for_target(target_id)}"
        )

        window.stop_button.click()
        assert wait_until(
            lambda: (
                services.targets.get_target(target_id).current_state() is SimulatorStatus.STOPPED
                and target_id not in window._workers
            )
        ), (
            f"stop did not complete: state={window._safety_states.get(target_id)}, "
            f"workers={tuple(window._workers)}"
        )
        assert window.library_page.add_message_button.isEnabled() is True
        assert window.scenario_page.save_scenario_button.isEnabled() is True
    finally:
        # A failing assertion must not leave a child QThread running and mask
        # the original test failure with Qt's process-level thread warning.
        window.close()


def test_dashboard_emergency_stop_latches_and_resets_after_worker_cleanup(
    tmp_path,
    qapp,
) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Emergency")
    services.library.add_message(category_id, "Emergency stop test")
    services.scenarios.create_scenario("Emergency scenario", category_id)
    window = MainWindow(services)
    window.WORKER_INTERVAL_MS = 20
    target_id = window.add_target("Emergency target")

    window.start_button.click()
    assert wait_until(lambda: services.event_history.count_for_target(target_id) > 0)
    window.emergency_stop_button.click()

    assert services.safety.emergency_stopped is True
    assert wait_until(
        lambda: (
            services.targets.get_target(target_id).current_state() is SimulatorStatus.STOPPED
            and target_id not in window._workers
        )
    )
    assert window.reset_emergency_button.isEnabled()

    window.reset_emergency_button.click()
    assert services.safety.emergency_stopped is False
    window.close()


def test_dashboard_can_retry_failed_emergency_stop(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Emergency retry")
    services.library.add_message(category_id, "Retry emergency stop")
    services.scenarios.create_scenario("Retry scenario", category_id)
    window = MainWindow(services)
    window.WORKER_INTERVAL_MS = 20
    target_id = window.add_target("Retry target")
    target = services.targets.get_target(target_id)
    original_stop = target.stop

    window.start_button.click()
    assert wait_until(lambda: services.event_history.count_for_target(target_id) > 0)

    def fail_stop() -> None:
        raise RuntimeError("simulated stop failure")

    target.stop = fail_stop
    window.emergency_stop_button.click()
    assert wait_until(lambda: target_id not in window._workers)
    assert target_id in services.safety.target_ids
    assert services.safety.emergency_stopped is True

    target.stop = original_stop
    window.emergency_stop_button.click()
    assert target.current_state() is SimulatorStatus.STOPPED
    assert target_id not in services.safety.target_ids

    window.reset_emergency_button.click()
    assert services.safety.emergency_stopped is False
    window.close()


def test_dashboard_disables_start_when_scenario_has_no_messages(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Empty category")
    services.scenarios.create_scenario("Empty scenario", category_id)
    window = MainWindow(services)
    window.add_target("Empty target")

    assert window.start_button.isEnabled() is False
    assert window.scenario_empty.isHidden() is False
    assert "no messages" in window.scenario_empty.text().lower()
    window.close()


def test_library_deletion_refreshes_milestone_scenario_selection(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Scenario messages")
    services.library.add_message(category_id, "Scenario message")
    scenario_id = services.scenarios.create_scenario("Linked scenario", category_id)
    services.scenarios.add_milestone(scenario_id, "Welcome", 1, None, "Welcome message", True, 0)
    window = MainWindow(services)
    window.milestone_page.scenario_combo.setCurrentIndex(0)
    assert window.milestone_page.milestone_list.count() == 1

    services.library.delete_category(category_id)
    window._on_library_changed(categories_changed=True)

    assert window.milestone_page.scenario_combo.count() == 0
    assert window.milestone_page.milestone_list.count() == 0
    window.close()


def test_message_library_edit_preserves_milestone_draft(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Draft preservation")
    services.library.add_message(category_id, "Initial message")
    scenario_id = services.scenarios.create_scenario("Draft scenario", category_id)
    window = MainWindow(services)
    page = window.milestone_page
    page.new_milestone()
    page.name_edit.setText("Unsaved milestone")
    page.message_edit.setPlainText("Draft message")

    window.library_page.add_message("Another library message")
    window._on_scenarios_changed(scenario_id)
    assert page.name_edit.text() == "Unsaved milestone"
    assert page.message_edit.toPlainText() == "Draft message"

    window._on_library_changed(categories_changed=True)

    assert page.name_edit.text() == "Unsaved milestone"
    assert page.message_edit.toPlainText() == "Draft message"
    assert page.selected_scenario_id == scenario_id
    window.close()


def test_milestone_firing_status_refreshes_after_simulation_event(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Milestone firing")
    services.library.add_message(category_id, "Scenario message")
    scenario_id = services.scenarios.create_scenario("Firing scenario", category_id)
    milestone_id = services.scenarios.add_milestone(
        scenario_id, "First event", 1, None, "Milestone message", True, 0
    )
    window = MainWindow(services)
    page = window.milestone_page

    assert "Fired" not in page.milestone_list.item(0).text()
    engine = ScenarioEngine(services.scenarios, services.library)
    assert engine.claim_milestone(milestone_id, 1)

    window._on_events_emitted("test-target", ())

    assert "Fired" in page.milestone_list.item(0).text()
    window.close()

def test_desktop_controls_have_accessible_names_labels_and_focus_indicators(
    tmp_path,
    qapp,
) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Accessibility")
    services.library.add_message(category_id, "Accessible scenario message")
    services.scenarios.create_scenario("Accessible scenario", category_id)
    window = MainWindow(services)

    assert window.scenario_combo.accessibleName() == "Available simulation scenarios"
    scenario_label = next(
        label
        for label in window.findChildren(QLabel)
        if label.text() == "Available scenarios"
    )
    assert scenario_label.buddy() is window.scenario_combo
    event_limit_label = next(
        label for label in window.findChildren(QLabel) if label.text() == "Event limit"
    )
    assert event_limit_label.buddy() is window.max_events_spin

    assert window.start_button.accessibleName() == "Start simulation"
    assert window.pause_button.accessibleName() == "Pause simulation"
    assert window.resume_button.accessibleName() == "Resume simulation"
    assert window.stop_button.accessibleName() == "Stop simulation"
    assert window.reset_emergency_button.accessibleName() == "Reset emergency stop"

    library = window.library_page
    category_title = next(
        label for label in library.findChildren(QLabel) if label.text() == "Categories"
    )
    message_title = next(
        label for label in library.findChildren(QLabel) if label.text() == "Messages"
    )
    assert category_title.buddy() is library.category_list
    assert message_title.buddy() is library.message_list
    assert library.add_category_button.accessibleName() == "Add message category"
    assert library.delete_message_button.accessibleName() == "Delete selected message"
    assert library.import_button.accessibleName() == "Import messages from TXT or CSV"
    assert library.export_button.accessibleName() == "Export selected category as TXT or CSV"

    scenario_page = window.scenario_page
    category_label = next(
        label
        for label in scenario_page.findChildren(QLabel)
        if label.text() == "Category to add"
    )
    assert category_label.buddy() is scenario_page.category_combo
    ordered_categories_title = next(
        label
        for label in scenario_page.findChildren(QLabel)
        if label.text() == "Ordered message categories"
    )
    assert ordered_categories_title.buddy() is scenario_page.category_list

    milestone_page = window.milestone_page
    milestone_scenario_label = next(
        label
        for label in milestone_page.findChildren(QLabel)
        if label.text() == "Scenario"
    )
    milestone_list_label = next(
        label
        for label in milestone_page.findChildren(QLabel)
        if label.text() == "Milestone rules"
    )
    assert milestone_scenario_label.buddy() is milestone_page.scenario_combo
    assert milestone_list_label.buddy() is milestone_page.milestone_list
    assert milestone_page.new_button.accessibleName() == "Create new milestone"

    for widget in (
        window.scenario_combo,
        window.max_events_spin,
        window.start_button,
        library.category_list,
        scenario_page.name_edit,
        scenario_page.category_list,
        milestone_page.message_edit,
        milestone_page.enabled_check,
        window.workspace_tabs.tabBar(),
    ):
        assert widget.focusPolicy() != Qt.FocusPolicy.NoFocus

    stylesheet = window.styleSheet()
    for selector in (
        "QLineEdit:focus",
        "QPlainTextEdit:focus",
        "QCheckBox:focus",
        "QTabBar::tab:focus",
    ):
        assert selector in stylesheet
    assert "color: #667085;" in stylesheet
    assert "background: #f2f4f7;" in stylesheet

    window.close()
