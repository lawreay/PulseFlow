from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from pulseflow.adapters.desktop_input import CapturedTarget
from pulseflow.app.container import build_application_services
from pulseflow.services.interval_scheduler import IntervalMode, IntervalSchedule
from pulseflow.ui.main_window import MainWindow


def test_desktop_shell_contains_live_library_and_sequence_workspaces(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    window = MainWindow(services)

    assert window.tabs.count() == 3
    assert window.tabs.tabText(0) == "Live Session"
    assert window.tabs.tabText(1) == "Message Library"
    assert window.tabs.tabText(2) == "Sequences"
    assert window.category_combo.count() == 5
    assert window.targets == []
    assert window.stop_button.isEnabled() is False
    assert window.delay_spin.minimum() == 10
    assert window.limit_spin.maximum() == 30

    window.close()


def test_category_changes_refresh_live_session_selector(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    window = MainWindow(services)
    original_count = window.category_combo.count()

    category_id = window.library_page.add_category("My test category")

    assert window.category_combo.count() == original_count + 1
    assert window.category_combo.currentData() == category_id

    window.close()


def test_application_services_keep_library_in_injected_data_directory(tmp_path) -> None:
    services = build_application_services(tmp_path)

    assert services.data_directory == tmp_path
    assert (tmp_path / "pulseflow.sqlite3").exists()
    assert len(services.library.list_categories()) == 5
    assert hasattr(services, "sequences")
    assert not hasattr(services, "scenarios")
    assert not hasattr(services, "targets")


def test_live_session_controls_have_accessible_names_and_focus_styling(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    window = MainWindow(services)

    assert window.tabs.accessibleName() == "PulseFlow sections"
    assert window.category_combo.accessibleName() == "Message category"
    assert window.capture_target_button.accessibleName() == "Add target comment input box"
    assert window.start_button.accessibleName() == "Start message session"
    assert window.stop_button.accessibleName() == "Stop live message session"
    assert window.delay_spin.accessibleName() == "Fixed delay between messages in seconds"
    assert window.interval_mode_combo.accessibleName() == "Message interval mode"
    assert window.limit_spin.accessibleName() == "Maximum messages per session"
    assert "*:focus" in window.styleSheet()

    window.close()


def test_live_session_switches_between_category_and_saved_sequence_sources(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Sequence source")
    services.library.add_message(category_id, "Ready")
    window = MainWindow(services)

    assert window.source_mode_combo.currentData() == "category"
    assert window.category_combo.isHidden() is False
    assert window.sequence_combo.isHidden() is True

    sequence_id = window.sequence_page.add_sequence("Saved flow")
    window.sequence_page.add_step(category_id)
    assert window.sequence_combo.currentData() == sequence_id

    window.source_mode_combo.setCurrentIndex(window.source_mode_combo.findData("sequence"))
    assert window.category_combo.isHidden() is True
    assert window.sequence_combo.isHidden() is False
    assert window.sequence_hint_label.isHidden() is True

    window.source_mode_combo.setCurrentIndex(window.source_mode_combo.findData("category"))
    assert window.category_combo.isHidden() is False
    assert window.sequence_combo.isHidden() is True

    window.close()


def test_live_session_supports_fixed_and_random_interval_policies(tmp_path, qapp) -> None:
    window = MainWindow(build_application_services(tmp_path))

    assert window.interval_mode_combo.accessibleName() == "Message interval mode"
    assert window._build_interval_schedule() == IntervalSchedule(
        mode=IntervalMode.FIXED,
        minimum_seconds=20,
        maximum_seconds=20,
    )
    assert window.session_timer.isSingleShot() is True

    window.interval_mode_combo.setCurrentIndex(
        window.interval_mode_combo.findData(IntervalMode.RANDOM.value)
    )
    window.minimum_delay_spin.setValue(15)
    window.maximum_delay_spin.setValue(35)

    assert window.fixed_delay_widget.isHidden() is True
    assert window.random_interval_widget.isHidden() is False
    assert window._build_interval_schedule() == IntervalSchedule(
        mode=IntervalMode.RANDOM,
        minimum_seconds=15,
        maximum_seconds=35,
    )

    window.maximum_delay_spin.setValue(12)
    assert window.minimum_delay_spin.value() == 15
    assert window.maximum_delay_spin.value() == 15

    window.close()


def test_live_session_rotates_targets_in_capture_order(tmp_path, qapp) -> None:
    window = MainWindow(build_application_services(tmp_path))
    first = CapturedTarget(10, 20, 100, "First window", (0, 0, 500, 500))
    second = CapturedTarget(30, 40, 200, "Second window", (0, 0, 600, 600))
    sent: list[tuple[CapturedTarget, str]] = []
    window.targets = [first, second]
    window.desktop_input.send_text = lambda target, text: sent.append((target, text))

    window._send_to_next_target("one")
    window._send_to_next_target("two")
    window._send_to_next_target("three")

    assert sent == [(first, "one"), (second, "two"), (first, "three")]
    window.close()


def test_target_rotation_does_not_advance_when_desktop_send_fails(tmp_path, qapp) -> None:
    window = MainWindow(build_application_services(tmp_path))
    first = CapturedTarget(10, 20, 100, "First window", (0, 0, 500, 500))
    second = CapturedTarget(30, 40, 200, "Second window", (0, 0, 600, 600))
    attempted: list[CapturedTarget] = []
    window.targets = [first, second]

    def fail_send(target, _text):
        attempted.append(target)
        raise RuntimeError("target changed")

    window.desktop_input.send_text = fail_send

    with pytest.raises(RuntimeError, match="target changed"):
        window._send_to_next_target("one")

    assert attempted == [first]
    assert window._target_rotation_index == 0
    window.close()


def test_selected_target_can_be_removed_without_clearing_other_targets(tmp_path, qapp) -> None:
    window = MainWindow(build_application_services(tmp_path))
    first = CapturedTarget(10, 20, 100, "First window", (0, 0, 500, 500))
    second = CapturedTarget(30, 40, 200, "Second window", (0, 0, 600, 600))
    window.targets = [first, second]
    window._refresh_target_list(0)

    window._remove_selected_target()

    assert window.targets == [second]
    assert window.target_list.count() == 1
    assert window.remove_target_button.isEnabled() is True
    window.close()



def test_error_dialog_plays_system_beep(tmp_path, qapp, monkeypatch) -> None:
    window = MainWindow(build_application_services(tmp_path))
    beeps: list[bool] = []
    warnings: list[tuple[object, ...]] = []
    monkeypatch.setattr(QApplication, "beep", staticmethod(lambda: beeps.append(True)))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))

    window._show_error("Target activation failed")

    assert beeps == [True]
    assert len(warnings) == 1
    assert warnings[0][2] == "Target activation failed"
    window.close()
