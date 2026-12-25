from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox

from pulseflow.app.container import build_application_services
from pulseflow.domain.simulation import SimulatorStatus
from pulseflow.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    application = QApplication.instance() or QApplication([])
    yield application


def test_desktop_shell_loads_scenarios_and_manages_targets(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    category_id = services.library.create_category("Smoke tests")
    services.library.add_message(category_id, "Hello from PulseFlow")
    scenario_id = services.scenarios.create_scenario("Smoke scenario", category_id)
    window = MainWindow(services)

    assert window.scenario_combo.count() == 1
    assert window.selected_scenario_id == scenario_id
    assert window.target_list.count() == 0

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
