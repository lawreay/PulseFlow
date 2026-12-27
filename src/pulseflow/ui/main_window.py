"""PySide6 local simulation workspace and target controls."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, QThread, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pulseflow.app.container import ApplicationServices
from pulseflow.domain.simulation import ManagedTarget, SafetyReason, SafetyState, SimulatorStatus
from pulseflow.services.scenario_engine import ScenarioEngine
from pulseflow.services.simulation_runner import SimulationRunner
from pulseflow.ui.library_page import LibraryPage
from pulseflow.ui.milestone_page import MilestonePage
from pulseflow.ui.scenario_page import ScenarioPage
from pulseflow.ui.simulation_worker import SimulationWorker


@dataclass(slots=True)
class _WorkerHandle:
    thread: QThread
    worker: SimulationWorker


class MainWindow(QMainWindow):
    """Local-only workspace with target management and live simulation controls."""

    WORKER_INTERVAL_MS = 1000
    HISTORY_PAGE_SIZE = 200

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self._snapshots: dict[str, ManagedTarget] = {}
        self._workers: dict[str, _WorkerHandle] = {}
        self._thread_targets: dict[QThread, str] = {}
        self._safety_states: dict[str, tuple[str, str]] = {}
        self.setWindowTitle("PulseFlow")
        self.setMinimumSize(1040, 720)
        self.resize(1240, 820)
        self.setStyleSheet(self._style_sheet())
        self._build_ui()
        self.refresh()

    @property
    def selected_target_id(self) -> str | None:
        item = self.target_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return str(value) if value else None

    @property
    def selected_scenario_id(self) -> int | None:
        value = self.scenario_combo.currentData()
        return int(value) if value is not None else None

    def add_target(self, display_name: str) -> str:
        """Create a target and select it in the target list."""
        target = self.services.targets.create_target(display_name)
        target_id = target.identify().target_id
        self.refresh()
        for index in range(self.target_list.count()):
            item = self.target_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == target_id:
                self.target_list.setCurrentItem(item)
                break
        return target_id

    def remove_selected_target(self, confirm: bool = True) -> bool:
        """Remove the selected idle target; active targets are rejected by the service."""
        target_id = self.selected_target_id
        if target_id is None or target_id in self._workers:
            return False
        snapshot = self._snapshots[target_id]
        if confirm:
            answer = QMessageBox.question(
                self,
                "Remove target",
                f"Remove '{snapshot.display_name}' from this session?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return False
        try:
            self.services.targets.remove_target(target_id)
        except RuntimeError as exc:
            QMessageBox.warning(self, "Target is active", str(exc))
            return False
        self._safety_states.pop(target_id, None)
        self.refresh()
        return True

    def refresh(self) -> None:
        """Refresh targets and scenarios while preserving current selections."""
        selected_id = self.selected_target_id
        snapshots = self.services.targets.list_targets()
        self._snapshots = {item.identity.target_id: item for item in snapshots}
        self.target_list.clear()
        selected_item: QListWidgetItem | None = None
        for snapshot in snapshots:
            target_id = snapshot.identity.target_id
            state = self._safety_states.get(target_id, (snapshot.status.value, ""))[0]
            label = f"{snapshot.display_name}\n{state.upper()}  ·  {snapshot.event_count} events"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, target_id)
            item.setSizeHint(QSize(0, 58))
            self.target_list.addItem(item)
            if target_id == selected_id:
                selected_item = item
        if selected_item is not None:
            self.target_list.setCurrentItem(selected_item)
        elif self.target_list.count():
            self.target_list.setCurrentRow(0)
        self._refresh_scenarios()
        self._show_selected_target()

    def start_selected_simulation(self) -> None:
        """Create and start one worker thread for the selected target."""
        target_id = self.selected_target_id
        scenario_id = self.selected_scenario_id
        if target_id is None or scenario_id is None:
            self.statusBar().showMessage("Select both a target and a saved scenario.", 5000)
            return
        if target_id in self._workers:
            return
        if self.services.safety.emergency_stopped:
            self.statusBar().showMessage("Reset the emergency stop before starting a run.", 7000)
            return
        snapshot = self._snapshots.get(target_id)
        if snapshot is None or snapshot.status is not SimulatorStatus.READY:
            self.statusBar().showMessage("A new READY target is required for each run.", 7000)
            return

        runner: SimulationRunner | None = None
        try:
            target = self.services.targets.get_target(target_id)
            engine = ScenarioEngine(self.services.scenarios, self.services.library)
            runner = SimulationRunner(
                engine,
                target,
                scenario_id,
                event_history=self.services.event_history,
                max_events=self.max_events_spin.value(),
                coordinator=self.services.safety,
            )
            thread = QThread(self)
            worker = SimulationWorker(target_id, runner, self.WORKER_INTERVAL_MS)
            worker.moveToThread(thread)
            thread.started.connect(worker.start)
            worker.events_emitted.connect(self._on_events_emitted)
            worker.state_changed.connect(self._on_worker_state_changed)
            worker.error_occurred.connect(self._on_worker_error)
            worker.finished.connect(thread.quit)
            worker.finished.connect(worker.deleteLater)
            thread.finished.connect(self._on_thread_finished)
            thread.finished.connect(thread.deleteLater)
            self._workers[target_id] = _WorkerHandle(thread, worker)
            self._thread_targets[thread] = target_id
            self._safety_states[target_id] = (SafetyState.READY.value, "")
            thread.start()
        except Exception as exc:
            if runner is not None:
                try:
                    runner.stop()
                except Exception:
                    pass
            QMessageBox.warning(self, "Could not start simulation", str(exc))
        self.refresh()

    def pause_selected_simulation(self) -> None:
        handle = self._selected_worker()
        if handle is not None:
            handle.worker.pause_requested.emit()

    def resume_selected_simulation(self) -> None:
        handle = self._selected_worker()
        if handle is not None:
            handle.worker.resume_requested.emit()

    def stop_selected_simulation(self) -> None:
        handle = self._selected_worker()
        if handle is not None:
            handle.worker.stop_requested.emit()

    def trigger_emergency_stop(self) -> None:
        """Latch global stop synchronously, then ask worker threads to clean up."""
        failures = self.services.safety.emergency_stop()
        for handle in tuple(self._workers.values()):
            handle.worker.stop_requested.emit()
        self._cleanup_stopped_registrations()
        for target_id in failures:
            self._safety_states[target_id] = (SafetyState.ERROR.value, "adapter_stop_failed")
        message = (
            f"Emergency stop latched. {len(failures)} adapter(s) did not confirm stop."
            if failures
            else "Emergency stop latched. All registered targets were stopped."
        )
        self.statusBar().showMessage(message, 10000)
        self.refresh()

    def reset_emergency_stop(self) -> None:
        try:
            self.services.safety.reset_emergency_stop()
        except RuntimeError as exc:
            self.statusBar().showMessage(str(exc), 10000)
        else:
            self.statusBar().showMessage("Emergency stop reset.", 5000)
        self._refresh_controls()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._workers or self.services.safety.target_ids:
            self.services.safety.emergency_stop()
            handles = tuple(self._workers.values())
            for handle in handles:
                handle.worker.stop_requested.emit()
            for handle in handles:
                if not handle.thread.wait(5000):
                    QMessageBox.warning(
                        self,
                        "Simulation still stopping",
                        "A simulation worker did not stop in time. "
                        "Close the application after it finishes.",
                    )
                    event.ignore()
                    return
            self._workers.clear()
            self._thread_targets.clear()
            self._cleanup_stopped_registrations()
        super().closeEvent(event)

    def _build_ui(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(270)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(22, 24, 18, 20)
        sidebar_layout.setSpacing(12)

        brand = QLabel("PulseFlow")
        brand.setObjectName("brand")
        subtitle = QLabel("LOCAL SIMULATION")
        subtitle.setObjectName("eyebrow")
        sidebar_layout.addWidget(brand)
        sidebar_layout.addWidget(subtitle)
        sidebar_layout.addSpacing(28)

        targets_header = QHBoxLayout()
        targets_label = QLabel("TARGETS")
        targets_label.setObjectName("section-label")
        self.add_target_button = QPushButton("Add target")
        self.add_target_button.setObjectName("primary-button")
        self.add_target_button.setAccessibleName("Add local simulator target")
        self.add_target_button.clicked.connect(self._prompt_add_target)
        targets_header.addWidget(targets_label)
        targets_header.addStretch(1)
        targets_header.addWidget(self.add_target_button)
        sidebar_layout.addLayout(targets_header)

        self.target_list = QListWidget()
        self.target_list.setObjectName("target-list")
        self.target_list.setAccessibleName("Local simulator targets")
        self.target_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.target_list.currentItemChanged.connect(self._show_selected_target)
        sidebar_layout.addWidget(self.target_list, 1)

        self.remove_target_button = QPushButton("Remove selected target")
        self.remove_target_button.setObjectName("quiet-button")
        self.remove_target_button.setAccessibleName("Remove selected target")
        self.remove_target_button.clicked.connect(self.remove_selected_target)
        sidebar_layout.addWidget(self.remove_target_button)

        main_area = QWidget()
        main_area_layout = QVBoxLayout(main_area)
        main_area_layout.setContentsMargins(28, 22, 28, 24)
        main_area_layout.setSpacing(14)

        header = QHBoxLayout()
        heading_group = QVBoxLayout()
        title = QLabel("PulseFlow")
        title.setObjectName("page-title")
        description = QLabel("Local simulation and reusable message management.")
        description.setObjectName("muted")
        heading_group.addWidget(title)
        heading_group.addWidget(description)
        header.addLayout(heading_group)
        header.addStretch(1)
        local_label = QLabel("LOCAL ONLY")
        local_label.setObjectName("local-label")
        header.addWidget(local_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self.emergency_stop_button = QPushButton("Emergency stop")
        self.emergency_stop_button.setObjectName("danger-button")
        self.emergency_stop_button.setAccessibleName("Emergency stop all active targets")
        self.emergency_stop_button.clicked.connect(self.trigger_emergency_stop)
        header.addWidget(self.emergency_stop_button)
        self.reset_emergency_button = QPushButton("Reset stop")
        self.reset_emergency_button.setAccessibleName("Reset emergency stop")
        self.reset_emergency_button.setObjectName("quiet-button")
        self.reset_emergency_button.clicked.connect(self.reset_emergency_stop)
        header.addWidget(self.reset_emergency_button)
        main_area_layout.addLayout(header)

        self.workspace_tabs = QTabWidget()
        self.workspace_tabs.setAccessibleName("PulseFlow workspace sections")
        self.workspace_tabs.tabBar().setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        simulation_page = QWidget()
        workspace_layout = QVBoxLayout(simulation_page)
        workspace_layout.setContentsMargins(0, 4, 0, 0)
        workspace_layout.setSpacing(12)

        details_panel = QFrame()
        details_panel.setObjectName("panel")
        details_layout = QVBoxLayout(details_panel)
        details_layout.setContentsMargins(20, 16, 20, 16)
        details_layout.setSpacing(8)

        self.target_title = QLabel("No target selected")
        self.target_title.setAccessibleName("Selected target name")
        self.target_title.setObjectName("panel-title")
        self.target_status = QLabel("Create a local target to begin.")
        self.target_status.setAccessibleName("Selected target status")
        self.target_status.setObjectName("muted")
        details_layout.addWidget(self.target_title)
        details_layout.addWidget(self.target_status)

        identity_row = QHBoxLayout()
        identity_label = QLabel("Target identity")
        identity_label.setObjectName("field-label")
        self.identity_value = QLabel("—")
        self.identity_value.setObjectName("value")
        self.identity_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        identity_row.addWidget(identity_label)
        identity_row.addStretch(1)
        identity_row.addWidget(self.identity_value)
        details_layout.addLayout(identity_row)

        environment_row = QHBoxLayout()
        environment_label = QLabel("Environment fingerprint")
        environment_label.setObjectName("field-label")
        self.environment_value = QLabel("—")
        self.environment_value.setObjectName("value")
        self.environment_value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        environment_row.addWidget(environment_label)
        environment_row.addStretch(1)
        environment_row.addWidget(self.environment_value)
        details_layout.addLayout(environment_row)

        verification_row = QHBoxLayout()
        verification_label = QLabel("Identity verification")
        verification_label.setObjectName("field-label")
        self.verification_value = QLabel("—")
        self.verification_value.setObjectName("value")
        verification_row.addWidget(verification_label)
        verification_row.addStretch(1)
        verification_row.addWidget(self.verification_value)
        details_layout.addLayout(verification_row)
        workspace_layout.addWidget(details_panel)

        scenario_panel = QFrame()
        scenario_panel.setObjectName("panel")
        scenario_layout = QVBoxLayout(scenario_panel)
        scenario_layout.setContentsMargins(20, 16, 20, 16)
        scenario_layout.setSpacing(8)
        scenario_title = QLabel("Scenario")
        scenario_title.setObjectName("panel-title")
        scenario_help = QLabel("Choose the saved scenario for the selected local target.")
        scenario_help.setObjectName("muted")
        scenario_help.setWordWrap(True)
        scenario_layout.addWidget(scenario_title)
        scenario_layout.addWidget(scenario_help)
        scenario_label = QLabel("Available scenarios")
        scenario_label.setObjectName("field-label")
        self.scenario_combo = QComboBox()
        self.scenario_combo.setAccessibleName("Available simulation scenarios")
        scenario_label.setBuddy(self.scenario_combo)
        self.scenario_combo.setMinimumHeight(36)
        self.scenario_combo.currentIndexChanged.connect(self._refresh_controls)
        scenario_layout.addWidget(scenario_label)
        scenario_layout.addWidget(self.scenario_combo)
        self.scenario_empty = QLabel("No saved scenarios are available yet.")
        self.scenario_empty.setAccessibleName("Scenario availability")
        self.scenario_empty.setObjectName("muted")
        scenario_layout.addWidget(self.scenario_empty)
        workspace_layout.addWidget(scenario_panel)

        controls_panel = QFrame()
        controls_panel.setObjectName("panel")
        controls_layout = QVBoxLayout(controls_panel)
        controls_layout.setContentsMargins(20, 14, 20, 14)
        controls_layout.setSpacing(10)
        controls_header = QHBoxLayout()
        controls_title = QLabel("Simulation controls")
        controls_title.setObjectName("panel-title")
        controls_header.addWidget(controls_title)
        controls_header.addStretch(1)
        max_events_label = QLabel("Event limit")
        max_events_label.setObjectName("field-label")
        self.max_events_spin = QSpinBox()
        self.max_events_spin.setRange(1, 100000)
        self.max_events_spin.setValue(100)
        self.max_events_spin.setAccessibleName("Maximum simulated events")
        self.max_events_spin.setFixedWidth(100)
        max_events_label.setBuddy(self.max_events_spin)
        controls_header.addWidget(max_events_label)
        controls_header.addWidget(self.max_events_spin)
        controls_layout.addLayout(controls_header)

        button_row = QHBoxLayout()
        self.start_button = QPushButton("Start")
        self.start_button.setAccessibleName("Start simulation")
        self.start_button.setObjectName("primary-button")
        self.start_button.clicked.connect(self.start_selected_simulation)
        self.pause_button = QPushButton("Pause")
        self.pause_button.setAccessibleName("Pause simulation")
        self.pause_button.setObjectName("quiet-button")
        self.pause_button.clicked.connect(self.pause_selected_simulation)
        self.resume_button = QPushButton("Resume simulation")
        self.resume_button.setAccessibleName("Resume simulation")
        self.resume_button.setObjectName("quiet-button")
        self.resume_button.clicked.connect(self.resume_selected_simulation)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setAccessibleName("Stop simulation")
        self.stop_button.setObjectName("quiet-button")
        self.stop_button.clicked.connect(self.stop_selected_simulation)
        for button in (
            self.start_button,
            self.pause_button,
            self.resume_button,
            self.stop_button,
        ):
            button.setMinimumWidth(90)
            button_row.addWidget(button)
        button_row.addStretch(1)
        controls_layout.addLayout(button_row)
        workspace_layout.addWidget(controls_panel)

        history_panel = QFrame()
        history_panel.setObjectName("panel")
        history_layout = QVBoxLayout(history_panel)
        history_layout.setContentsMargins(20, 14, 20, 14)
        history_layout.setSpacing(8)
        history_header = QHBoxLayout()
        history_title = QLabel("Event history")
        history_title.setObjectName("panel-title")
        self.event_count_label = QLabel("0 events")
        self.event_count_label.setAccessibleName("Event history count")
        self.event_count_label.setObjectName("muted")
        history_header.addWidget(history_title)
        history_header.addStretch(1)
        history_header.addWidget(self.event_count_label)
        history_layout.addLayout(history_header)
        self.event_list = QListWidget()
        self.event_list.setObjectName("event-list")
        self.event_list.setAccessibleName("Persisted simulation event history")
        self.event_list.setWordWrap(True)
        self.event_list.setMinimumHeight(100)
        self.event_list.setMaximumHeight(150)
        history_layout.addWidget(self.event_list)
        workspace_layout.addWidget(history_panel, 1)

        self.library_page = LibraryPage(self.services)
        self.library_page.library_changed.connect(self._on_library_changed)
        self.scenario_page = ScenarioPage(self.services)
        self.scenario_page.scenarios_changed.connect(self._on_scenarios_changed)
        self.milestone_page = MilestonePage(self.services)
        self.workspace_tabs.addTab(simulation_page, "Simulation")
        self.workspace_tabs.addTab(self.library_page, "Message library")
        self.workspace_tabs.addTab(self.scenario_page, "Scenarios")
        self.workspace_tabs.addTab(self.milestone_page, "Milestones")
        main_area_layout.addWidget(self.workspace_tabs, 1)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(main_area, 1)
        self.setCentralWidget(root)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def _prompt_add_target(self) -> None:
        name, accepted = QInputDialog.getText(
            self,
            "Add local target",
            "Target name:",
        )
        if accepted and name.strip():
            try:
                self.add_target(name)
            except (TypeError, ValueError, RuntimeError) as exc:
                QMessageBox.warning(self, "Could not add target", str(exc))

    def _on_library_changed(self, categories_changed: bool = False) -> None:
        if categories_changed:
            self.scenario_page.refresh_categories()
            self._refresh_scenarios()
            self.milestone_page.refresh()
        self._refresh_controls()

    def _on_scenarios_changed(self, scenario_id: object = None) -> None:
        preferred_id = scenario_id if isinstance(scenario_id, int) else None
        self._refresh_scenarios(preferred_id=preferred_id)
        self.milestone_page.refresh(preferred_scenario_id=preferred_id)
        self._refresh_controls()

    def _refresh_scenarios(self, preferred_id: int | None = None) -> None:
        previous_id = preferred_id if preferred_id is not None else self.selected_scenario_id
        self.scenario_combo.clear()
        for scenario in self.services.scenarios.list_scenarios():
            self.scenario_combo.addItem(str(scenario["name"]), int(scenario["id"]))
        if previous_id is not None:
            index = self.scenario_combo.findData(previous_id)
            if index >= 0:
                self.scenario_combo.setCurrentIndex(index)
        has_scenarios = self.scenario_combo.count() > 0
        self.scenario_combo.setEnabled(has_scenarios)
        if not has_scenarios:
            self.scenario_empty.setText("No saved scenarios are available yet.")
            self.scenario_empty.setVisible(True)
        elif not self._selected_scenario_has_messages():
            self.scenario_empty.setText(
                "The selected scenario has no messages. Add a message to one of its categories."
            )
            self.scenario_empty.setVisible(True)
        else:
            self.scenario_empty.setVisible(False)

    def _show_selected_target(self, *_args: object) -> None:
        target_id = self.selected_target_id
        snapshot = self._snapshots.get(target_id) if target_id else None
        if snapshot is None:
            self.target_title.setText("No target selected")
            self.target_status.setText("Create a local target to begin.")
            self.identity_value.setText("—")
            self.environment_value.setText("—")
            self.verification_value.setText("—")
            self.remove_target_button.setEnabled(False)
            self._refresh_event_history()
            self._refresh_controls()
            return
        run_state, reason = self._safety_states.get(
            target_id,
            (snapshot.status.value, ""),
        )
        status_text = (
            f"State: {run_state.upper()}    ·    Events in this session: {snapshot.event_count}"
        )
        if reason:
            status_text += f"    ·    Reason: {reason.replace('_', ' ')}"
        self.target_title.setText(snapshot.display_name)
        self.target_status.setText(status_text)
        self.identity_value.setText(snapshot.identity.target_id)
        self.environment_value.setText(snapshot.identity.environment_fingerprint)
        self.verification_value.setText("Verified" if snapshot.identity_verified else "Mismatch")
        self.remove_target_button.setEnabled(
            snapshot.status is not SimulatorStatus.RUNNING and target_id not in self._workers
        )
        self._refresh_event_history()
        self._refresh_controls()

    def _refresh_event_history(self) -> None:
        target_id = self.selected_target_id
        self.event_list.clear()
        if target_id is None:
            self.event_count_label.setText("0 events")
            return
        try:
            total = self.services.event_history.count_for_target(target_id)
            offset = max(0, total - self.HISTORY_PAGE_SIZE)
            events = self.services.event_history.list_for_target(
                target_id,
                limit=self.HISTORY_PAGE_SIZE,
                offset=offset,
            )
        except (OSError, RuntimeError, ValueError, sqlite3.Error):
            self.event_count_label.setText("History unavailable")
            return
        self.event_count_label.setText(f"{total} events")
        for event in events:
            label = (
                f"{event.event_number}.{event.event_index}  "
                f"{event.kind.value.upper()}  {event.sender}\n{event.message}"
            )
            self.event_list.addItem(QListWidgetItem(label))
        if events:
            self.event_list.scrollToBottom()

    def _refresh_controls(self, *_args: object) -> None:
        target_id = self.selected_target_id
        snapshot = self._snapshots.get(target_id) if target_id else None
        active = target_id in self._workers if target_id else False
        state, reason = self._safety_states.get(
            target_id or "",
            (snapshot.status.value if snapshot else "", ""),
        )
        emergency_latched = self.services.safety.emergency_stopped
        ready = snapshot is not None and snapshot.status is SimulatorStatus.READY
        scenario_has_messages = self._selected_scenario_has_messages()
        if self.scenario_combo.count() == 0:
            self.scenario_empty.setText("No saved scenarios are available yet.")
            self.scenario_empty.setVisible(True)
        elif not scenario_has_messages:
            self.scenario_empty.setText(
                "The selected scenario has no messages. Add a message to one of its categories."
            )
            self.scenario_empty.setVisible(True)
        else:
            self.scenario_empty.setVisible(False)
        locked = bool(self._workers)
        self.library_page.set_locked(locked)
        self.scenario_page.set_locked(locked)
        self.milestone_page.set_locked(locked)
        can_start = ready and not active and scenario_has_messages and not emergency_latched
        self.start_button.setEnabled(can_start)
        self.pause_button.setEnabled(active and state == SafetyState.RUNNING.value)
        self.resume_button.setEnabled(
            active
            and state == SafetyState.PAUSED.value
            and reason != SafetyReason.EVENT_LIMIT_REACHED.value
            and snapshot is not None
            and snapshot.status is SimulatorStatus.RUNNING
            and snapshot.identity_verified
            and not emergency_latched
        )
        self.stop_button.setEnabled(active)
        self.emergency_stop_button.setEnabled(bool(self.services.safety.target_ids))
        self.emergency_stop_button.setText(
            "Retry emergency stop" if emergency_latched else "Emergency stop"
        )
        self.reset_emergency_button.setEnabled(emergency_latched)

    def _selected_scenario_has_messages(self) -> bool:
        scenario_id = self.selected_scenario_id
        if scenario_id is None:
            return False
        try:
            scenario = self.services.scenarios.get_scenario(scenario_id)
            return any(
                self.services.library.list_messages(int(category_id))
                for category_id in scenario["category_ids"]
            )
        except (KeyError, RuntimeError, ValueError):
            return False

    def _selected_worker(self) -> _WorkerHandle | None:
        target_id = self.selected_target_id
        return self._workers.get(target_id) if target_id else None

    @Slot(str, object)
    def _on_events_emitted(self, _target_id: str, _events: object) -> None:
        self.refresh()
        self.milestone_page.refresh()

    @Slot(str, str, str)
    def _on_worker_state_changed(self, target_id: str, state: str, reason: str) -> None:
        self._safety_states[target_id] = (state, reason)
        if target_id == self.selected_target_id:
            self._show_selected_target()
        else:
            self.refresh()

    @Slot(str, str)
    def _on_worker_error(self, target_id: str, message: str) -> None:
        self.statusBar().showMessage(f"Target {target_id}: {message}", 12000)

    @Slot()
    def _on_thread_finished(self) -> None:
        thread = self.sender()
        if not isinstance(thread, QThread):
            return
        target_id = self._thread_targets.pop(thread, None)
        if target_id is not None:
            self._workers.pop(target_id, None)
        self._cleanup_stopped_registrations()
        self.refresh()
        self.milestone_page.refresh()

    def _cleanup_stopped_registrations(self) -> None:
        for target_id in self.services.safety.target_ids:
            if target_id in self._workers:
                continue
            try:
                self.services.safety.unregister_target(target_id)
            except (KeyError, RuntimeError):
                continue

    @staticmethod
    def _style_sheet() -> str:
        return """
        QMainWindow, QWidget {
            background: #f4f5f7;
            color: #17202b;
            font-family: "Segoe UI";
            font-size: 10pt;
        }
        QFrame#sidebar {
            background: #ffffff;
            border-right: 1px solid #d9dee5;
        }
        QLabel#brand {
            color: #111827;
            font-size: 22pt;
            font-weight: 700;
        }
        QLabel#eyebrow, QLabel#section-label {
            color: #667085;
            font-size: 8pt;
            font-weight: 700;
            letter-spacing: 1px;
        }
        QLabel#page-title {
            color: #111827;
            font-size: 22pt;
            font-weight: 650;
        }
        QLabel#panel-title {
            color: #182230;
            font-size: 13pt;
            font-weight: 650;
        }
        QLabel#muted {
            color: #667085;
        }
        QLabel#field-label {
            color: #475467;
            font-weight: 600;
        }
        QLabel#value {
            color: #1d2939;
            font-family: Consolas, monospace;
            font-size: 9pt;
        }
        QLabel#local-label {
            color: #344054;
            background: #e9edf2;
            border: 1px solid #d0d5dd;
            border-radius: 4px;
            padding: 6px 9px;
            font-size: 8pt;
            font-weight: 700;
        }
        QFrame#panel {
            background: #ffffff;
            border: 1px solid #d9dee5;
            border-radius: 8px;
        }
        QListWidget#target-list, QListWidget#event-list {
            background: transparent;
            border: none;
            outline: none;
        }
        QListWidget#target-list::item {
            background: transparent;
            border: 1px solid transparent;
            border-radius: 5px;
            color: #344054;
            padding: 8px;
            margin: 2px 0;
        }
        QListWidget#target-list::item:selected {
            background: #edf2f7;
            border: 1px solid #d0d9e4;
            color: #111827;
        }
        QListWidget#event-list::item {
            color: #344054;
            padding: 7px 4px;
            border-bottom: 1px solid #eaecf0;
        }
        QPushButton {
            min-height: 34px;
            border-radius: 5px;
            padding: 0 12px;
            font-weight: 600;
        }
        QPushButton#primary-button {
            background: #1f2937;
            color: #ffffff;
            border: 1px solid #1f2937;
        }
        QPushButton#primary-button:hover {
            background: #344054;
        }
        QPushButton#danger-button {
            background: #b42318;
            color: #ffffff;
            border: 1px solid #b42318;
        }
        QPushButton#danger-button:hover {
            background: #912018;
        }
        QPushButton#quiet-button {
            background: #ffffff;
            color: #344054;
            border: 1px solid #d0d5dd;
        }
        QPushButton#quiet-button:hover {
            background: #f2f4f7;
        }
        QTabWidget::pane {
            border: none;
            background: transparent;
        }
        QTabBar::tab {
            background: #e9edf2;
            color: #475467;
            border: 1px solid #d0d5dd;
            padding: 8px 16px;
            min-width: 90px;
        }
        QTabBar::tab:selected {
            background: #ffffff;
            color: #17202b;
            border-bottom: 2px solid #386b9b;
        }
        QComboBox, QSpinBox {
            background: #ffffff;
            border: 1px solid #cfd5dd;
            border-radius: 5px;
            padding: 6px 10px;
            color: #1d2939;
        }
        QComboBox:focus, QListWidget:focus, QPushButton:focus, QSpinBox:focus,
        QLineEdit:focus, QPlainTextEdit:focus, QCheckBox:focus, QTabBar::tab:focus {
            border: 2px solid #386b9b;
        }
        QLineEdit, QPlainTextEdit {
            background: #ffffff;
            color: #1d2939;
            border: 1px solid #cfd5dd;
            border-radius: 5px;
            padding: 6px 10px;
        }
        QPushButton:disabled, QComboBox:disabled, QSpinBox:disabled,
        QLineEdit:disabled, QPlainTextEdit:disabled, QCheckBox:disabled {
            color: #667085;
            background: #f2f4f7;
        }
        """
