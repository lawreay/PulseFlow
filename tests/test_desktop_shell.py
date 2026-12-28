from __future__ import annotations

import ctypes
import sys
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from pulseflow.adapters.desktop_input import CapturedTarget
from pulseflow.app.container import build_application_services
from pulseflow.main import set_windows_taskbar_identity
from pulseflow.services.interval_scheduler import IntervalMode, IntervalSchedule, IntervalScheduler
from pulseflow.ui.main_window import MainWindow


def test_desktop_shell_contains_live_library_and_sequence_workspaces(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    window = MainWindow(services)

    assert window.tabs.count() == 3
    assert window.tabs.tabText(0) == "Live Session"
    assert window.tabs.tabText(1) == "Message Library"
    assert window.tabs.tabText(2) == "Sequences"
    assert window.windowIcon().isNull() is False
    brand_mark = window.findChild(QLabel, "brand-mark")
    assert brand_mark is not None
    assert brand_mark.pixmap() is not None
    assert brand_mark.pixmap().isNull() is False
    list_styles = window.styleSheet()
    assert "QListWidget::item:selected" in list_styles
    assert "color: #17324d" in list_styles
    assert "selection-color: #17324d" in list_styles
    assert window.category_combo.count() == 5
    assert window.targets == []
    assert window.stop_button.isEnabled() is False
    assert window.delay_spin.minimum() == 1
    assert window.limit_spin.maximum() == 30
    assert window.width() == MainWindow.COMPACT_WIDTH
    assert window.height() == MainWindow.COMPACT_HEIGHT
    assert window.maximumSize() == window.minimumSize()
    assert "QListView::item:selected" in window.source_mode_combo.view().styleSheet()
    assert "background: #ffffff" in window.source_mode_combo.view().styleSheet()
    assert window.source_mode_combo.maxVisibleItems() == 2
    assert window.category_combo.maxVisibleItems() == window.category_combo.count()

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
    assert window.info_menu_button.accessibleName() == "PulseFlow information and policies"
    assert [action.text() for action in window.info_menu_button.menu().actions()] == [
        "About PulseFlow",
        "Privacy & policy",
        "About the developer",
    ]
    assert window.session_overlay.stop_button.accessibleName() == "Emergency stop live session"
    assert window.session_overlay.delay_spin.minimum() == 1
    assert "*:focus" in window.styleSheet()

    window.close()


def test_session_overlay_reports_progress_and_can_collapse(tmp_path, qapp) -> None:
    window = MainWindow(build_application_services(tmp_path))
    overlay = window.session_overlay

    overlay.set_progress(3, 10)
    overlay.set_target(2, 4, "Target browser")
    overlay.set_message("Hello there")
    overlay.opacity_slider.setValue(60)
    overlay.set_expanded(False)

    assert overlay.progress_label.text() == "3 / 10 messages sent"
    assert overlay.target_label.text() == "Target window 2 of 4: Target browser"
    assert overlay.message_label.text() == "Sent: Hello there"
    assert overlay.windowOpacity() == pytest.approx(0.6)
    assert overlay._stack.currentWidget() is overlay._bubble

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


def test_live_speed_adjuster_restarts_active_timer_with_fixed_delay(tmp_path, qapp) -> None:
    window = MainWindow(build_application_services(tmp_path))
    window.session = type("ActiveSession", (), {"active": True})()
    window.interval_scheduler = IntervalScheduler(
        IntervalSchedule(mode=IntervalMode.RANDOM, minimum_seconds=5, maximum_seconds=9)
    )
    window.session_timer.start(9_000)

    window._set_live_delay(1)

    assert window.interval_mode_combo.currentData() == IntervalMode.FIXED.value
    assert window.delay_spin.value() == 1
    assert window.interval_scheduler is not None
    assert window.interval_scheduler.next_delay_seconds() == 1
    assert window.session_timer.remainingTime() <= 1_000
    window.session = None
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


def test_windows_taskbar_uses_stable_pulseflow_app_identity(monkeypatch) -> None:
    calls: list[str] = []
    shell32 = SimpleNamespace(
        SetCurrentProcessExplicitAppUserModelID=lambda app_id: calls.append(app_id)
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(shell32=shell32), raising=False)

    set_windows_taskbar_identity()

    assert calls == ["Lawreay.PulseFlow"]


def test_non_windows_platform_skips_windows_taskbar_identity(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")

    set_windows_taskbar_identity()


def test_about_privacy_and_developer_dialogs_show_first_release_and_local_data_policy(
    tmp_path, qapp, monkeypatch
) -> None:
    window = MainWindow(build_application_services(tmp_path))
    shown: list[tuple[str, str, str]] = []
    monkeypatch.setattr(window, "_show_information_dialog", lambda *args: shown.append(args))

    window._show_about()
    window._show_privacy_policy()
    window._show_developer()

    assert "Version 1.0.0" in shown[0][2]
    assert "First release" in shown[0][2]
    assert "does not send personal" in shown[1][2]
    assert "diagnostic logs" in shown[1][2]
    assert "Lawrence Phuka Chikapa" in shown[2][2]
    assert "Malawi" in shown[2][2]
    assert "https://lawreay.github.io/portfolio/" in shown[2][2]
    assert "https://github.com/lawreay" in shown[2][2]
    window.close()
