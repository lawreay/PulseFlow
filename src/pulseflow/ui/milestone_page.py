"""Milestone rule management for saved simulation scenarios."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pulseflow.app.container import ApplicationServices


class MilestonePage(QWidget):
    """Create and maintain event-count milestone rules for saved scenarios."""

    _MAX_UI_INTEGER = 2_147_483_647
    _MIN_UI_INTEGER = -2_147_483_648

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self._milestone_id: int | None = None
        self._loaded_numeric_values: tuple[int, int | None, int] | None = None
        self._locked = False
        self._build_ui()
        self.refresh()

    @property
    def selected_scenario_id(self) -> int | None:
        value = self.scenario_combo.currentData()
        return int(value) if value is not None else None

    def refresh(self, preferred_scenario_id: int | None = None) -> None:
        previous_id = self.selected_scenario_id
        preserve_editor = previous_id is not None and (
            preferred_scenario_id is None or preferred_scenario_id == previous_id
        )
        editor_state = self._capture_editor_state() if preserve_editor else None
        selected_id = preferred_scenario_id if preferred_scenario_id is not None else previous_id
        self.scenario_combo.blockSignals(True)
        self.scenario_combo.clear()
        for scenario in self.services.scenarios.list_scenarios():
            self.scenario_combo.addItem(str(scenario["name"]), int(scenario["id"]))
        if selected_id is not None:
            index = self.scenario_combo.findData(selected_id)
            if index >= 0:
                self.scenario_combo.setCurrentIndex(index)
        self.scenario_combo.blockSignals(False)
        self._load_milestones()
        if editor_state is not None and self.selected_scenario_id == previous_id:
            self._restore_editor_state(editor_state)

    def _capture_editor_state(self) -> dict[str, object]:
        return {
            "milestone_id": self._milestone_id,
            "numeric_values": self._loaded_numeric_values,
            "name": self.name_edit.text(),
            "message": self.message_edit.toPlainText(),
            "trigger": self.trigger_spin.value(),
            "repeat": self.repeat_spin.value(),
            "enabled": self.enabled_check.isChecked(),
            "priority": self.priority_spin.value(),
            "status": self.status_label.text(),
        }

    def _restore_editor_state(self, state: dict[str, object]) -> None:
        milestone_id = state["milestone_id"]
        self.milestone_list.blockSignals(True)
        if milestone_id is not None:
            for index in range(self.milestone_list.count()):
                item = self.milestone_list.item(index)
                if item.data(Qt.ItemDataRole.UserRole) == milestone_id:
                    self.milestone_list.setCurrentItem(item)
                    break
            else:
                self.milestone_list.blockSignals(False)
                return
        self.milestone_list.blockSignals(False)
        self._milestone_id = milestone_id
        self._loaded_numeric_values = state["numeric_values"]
        self.name_edit.setText(str(state["name"]))
        self.message_edit.setPlainText(str(state["message"]))
        self.trigger_spin.setValue(int(state["trigger"]))
        self.repeat_spin.setValue(int(state["repeat"]))
        self.enabled_check.setChecked(bool(state["enabled"]))
        self.priority_spin.setValue(int(state["priority"]))
        self.status_label.setText(str(state["status"]))
        self._refresh_controls()

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self._refresh_controls()

    def new_milestone(self) -> None:
        self._require_unlocked()
        self._clear_form()

    def _clear_form(self) -> None:
        self.milestone_list.blockSignals(True)
        self.milestone_list.setCurrentRow(-1)
        self.milestone_list.clearSelection()
        self.milestone_list.blockSignals(False)
        self._milestone_id = None
        self._loaded_numeric_values = None
        self.name_edit.clear()
        self.message_edit.clear()
        self.trigger_spin.setValue(1)
        self.repeat_spin.setValue(0)
        self.enabled_check.setChecked(True)
        self.priority_spin.setValue(0)
        self.status_label.setText("New milestone")
        self._refresh_controls()

    def save_milestone(self) -> int | None:
        self._require_unlocked()
        scenario_id = self.selected_scenario_id
        if scenario_id is None:
            raise ValueError("Create a scenario before adding milestones")
        name = self.name_edit.text().strip()
        message = self.message_edit.toPlainText().strip()
        if not name:
            raise ValueError("Milestone name cannot be empty")
        if not message:
            raise ValueError("Milestone message cannot be empty")
        trigger_at = self._value_or_original(
            self.trigger_spin.value(),
            self._loaded_numeric_values[0] if self._loaded_numeric_values else None,
            1,
            self._MAX_UI_INTEGER,
        )
        repeat_every = self._value_or_original(
            self.repeat_spin.value(),
            self._loaded_numeric_values[1] if self._loaded_numeric_values else None,
            0,
            self._MAX_UI_INTEGER,
        )
        priority = self._value_or_original(
            self.priority_spin.value(),
            self._loaded_numeric_values[2] if self._loaded_numeric_values else None,
            self._MIN_UI_INTEGER,
            self._MAX_UI_INTEGER,
        )
        values = (
            name,
            trigger_at,
            repeat_every,
            message,
            self.enabled_check.isChecked(),
            priority,
        )
        if self._milestone_id is None:
            milestone_id = self.services.scenarios.add_milestone(scenario_id, *values)
        else:
            milestone_id = self._milestone_id
            self.services.scenarios.update_milestone(milestone_id, *values)
        self.refresh(preferred_scenario_id=scenario_id)
        self._select_milestone(milestone_id)
        self.status_label.setText("Milestone saved.")
        return milestone_id

    @staticmethod
    def _value_or_original(
        displayed_value: int,
        original_value: int | None,
        minimum: int,
        maximum: int,
    ) -> int | None:
        if original_value is None:
            return None if displayed_value == 0 and minimum == 0 else displayed_value
        original_display = min(max(original_value, minimum), maximum)
        return original_value if displayed_value == original_display else displayed_value

    def delete_selected_milestone(self, confirm: bool = False) -> bool:
        self._require_unlocked()
        if self._milestone_id is None:
            return False
        if confirm:
            answer = QMessageBox.question(
                self,
                "Delete milestone",
                "Delete this milestone rule? Its firing history will also be removed.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return False
        self.services.scenarios.delete_milestone(self._milestone_id)
        self._load_milestones()
        self.status_label.setText("Milestone deleted.")
        return True

    def _load_milestones(self, *_args: object) -> None:
        scenario_id = self.selected_scenario_id
        self.milestone_list.clear()
        self._milestone_id = None
        if scenario_id is not None:
            for milestone in self.services.scenarios.list_milestones(scenario_id):
                repeat = milestone["repeat_every"]
                cadence = (
                    "One-time"
                    if repeat is None
                    else f"Every {int(repeat)} events after {int(milestone['trigger_at'])}"
                )
                state = "Enabled" if milestone["enabled"] else "Disabled"
                fired = " · Fired" if milestone["fired"] else ""
                item = QListWidgetItem(
                    f"{milestone['name']}\nEvent {milestone['trigger_at']} · {cadence} · "
                    f"{state}{fired}"
                )
                item.setData(Qt.ItemDataRole.UserRole, int(milestone["id"]))
                self.milestone_list.addItem(item)
        self._clear_form()
        self._refresh_controls()

    def _select_milestone(self, milestone_id: int) -> None:
        for index in range(self.milestone_list.count()):
            item = self.milestone_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == milestone_id:
                self.milestone_list.setCurrentItem(item)
                self._load_selected_milestone(item)
                return

    def _load_selected_milestone(self, item: QListWidgetItem | None, *_args: object) -> None:
        if item is None:
            self._clear_form()
            self._refresh_controls()
            return
        milestone_id = int(item.data(Qt.ItemDataRole.UserRole))
        milestone = next(
            row
            for row in self.services.scenarios.list_milestones(self.selected_scenario_id)
            if int(row["id"]) == milestone_id
        )
        original_trigger = int(milestone["trigger_at"])
        original_repeat = (
            int(milestone["repeat_every"]) if milestone["repeat_every"] is not None else None
        )
        original_priority = int(milestone["priority"])
        self._loaded_numeric_values = (
            original_trigger,
            original_repeat,
            original_priority,
        )
        self._milestone_id = milestone_id
        self.name_edit.setText(str(milestone["name"]))
        self.message_edit.setPlainText(str(milestone["message"]))
        # QSpinBox is backed by a signed 32-bit integer on Windows. Keep the
        # original 64-bit values in _loaded_numeric_values and clamp only the
        # displayed values; save_milestone preserves untouched originals.
        self.trigger_spin.setValue(min(max(original_trigger, 1), self._MAX_UI_INTEGER))
        self.repeat_spin.setValue(min(max(original_repeat or 0, 0), self._MAX_UI_INTEGER))
        self.enabled_check.setChecked(bool(milestone["enabled"]))
        self.priority_spin.setValue(
            min(max(original_priority, self._MIN_UI_INTEGER), self._MAX_UI_INTEGER)
        )
        self.status_label.setText("Milestone configuration")
        self._refresh_controls()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        list_panel = QFrame()
        list_panel.setObjectName("panel")
        list_layout = QVBoxLayout(list_panel)
        list_layout.setContentsMargins(18, 18, 18, 18)
        list_layout.setSpacing(10)
        scenario_label = QLabel("Scenario")
        self.scenario_combo = QComboBox()
        self.scenario_combo.setAccessibleName("Scenario for milestone rules")
        scenario_label.setBuddy(self.scenario_combo)
        list_layout.addWidget(scenario_label)
        self.scenario_combo.currentIndexChanged.connect(self._load_milestones)
        list_layout.addWidget(self.scenario_combo)
        milestone_list_label = QLabel("Milestone rules")
        self.milestone_list = QListWidget()
        self.milestone_list.setAccessibleName("Milestone rules")
        self.milestone_list.setAccessibleDescription(
            "Choose a rule to edit it, or use New to create another milestone."
        )
        milestone_list_label.setBuddy(self.milestone_list)
        list_layout.addWidget(milestone_list_label)
        self.milestone_list.currentItemChanged.connect(self._load_selected_milestone)
        list_layout.addWidget(self.milestone_list, 1)
        list_actions = QHBoxLayout()
        self.new_button = QPushButton("New")
        self.new_button.setAccessibleName("Create new milestone")
        self.new_button.setObjectName("primary-button")
        self.new_button.clicked.connect(self.new_milestone)
        self.delete_button = QPushButton("Delete")
        self.delete_button.setAccessibleName("Delete selected milestone")
        self.delete_button.setObjectName("quiet-button")
        self.delete_button.clicked.connect(
            lambda: self._run_ui_action(lambda: self.delete_selected_milestone(confirm=True))
        )
        list_actions.addWidget(self.new_button)
        list_actions.addWidget(self.delete_button)
        list_layout.addLayout(list_actions)

        editor = QFrame()
        editor.setObjectName("panel")
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(20, 18, 20, 18)
        editor_layout.setSpacing(12)
        editor_layout.addWidget(QLabel("Milestone configuration"))
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)
        self.name_edit = QLineEdit()
        self.name_edit.setAccessibleName("Milestone name")
        self.name_edit.textChanged.connect(self._refresh_controls)
        self.message_edit = QPlainTextEdit()
        self.message_edit.setAccessibleName("Milestone message")
        self.message_edit.setPlaceholderText("Message emitted when this milestone is due")
        self.message_edit.setMinimumHeight(110)
        self.message_edit.textChanged.connect(self._refresh_controls)
        self.trigger_spin = QSpinBox()
        self.trigger_spin.setRange(1, self._MAX_UI_INTEGER)
        self.trigger_spin.setAccessibleName("Milestone trigger event")
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(0, self._MAX_UI_INTEGER)
        self.repeat_spin.setSpecialValueText("One-time")
        self.repeat_spin.setAccessibleName("Milestone repeat interval, zero for one-time")
        self.priority_spin = QSpinBox()
        self.priority_spin.setRange(self._MIN_UI_INTEGER, self._MAX_UI_INTEGER)
        self.priority_spin.setAccessibleName("Milestone priority")
        form.addRow("Name", self.name_edit)
        form.addRow("Message", self.message_edit)
        form.addRow("Trigger at event", self.trigger_spin)
        form.addRow("Repeat every", self.repeat_spin)
        form.addRow("Priority", self.priority_spin)
        editor_layout.addLayout(form)
        self.enabled_check = QCheckBox("Milestone enabled")
        self.enabled_check.setChecked(True)
        editor_layout.addWidget(self.enabled_check)
        editor_layout.addStretch(1)
        footer = QHBoxLayout()
        self.status_label = QLabel("New milestone")
        self.status_label.setAccessibleName("Milestone editor status")
        self.status_label.setObjectName("muted")
        self.save_button = QPushButton("Save milestone")
        self.save_button.setObjectName("primary-button")
        self.save_button.clicked.connect(lambda: self._run_ui_action(self.save_milestone))
        footer.addWidget(self.status_label)
        footer.addStretch(1)
        footer.addWidget(self.save_button)
        editor_layout.addLayout(footer)

        layout.addWidget(list_panel, 1)
        layout.addWidget(editor, 2)

    def _refresh_controls(self) -> None:
        editable = not self._locked
        has_scenario = self.selected_scenario_id is not None
        has_milestone = self._milestone_id is not None
        self.scenario_combo.setEnabled(self.scenario_combo.count() > 0)
        self.new_button.setEnabled(editable and has_scenario)
        self.delete_button.setEnabled(editable and has_milestone)
        for widget in (
            self.name_edit,
            self.message_edit,
            self.trigger_spin,
            self.repeat_spin,
            self.priority_spin,
            self.enabled_check,
        ):
            widget.setEnabled(editable and has_scenario)
        self.save_button.setEnabled(
            editable
            and has_scenario
            and bool(self.name_edit.text().strip())
            and bool(self.message_edit.toPlainText().strip())
        )

    def _require_unlocked(self) -> None:
        if self._locked:
            raise RuntimeError("Milestone configuration is locked while a simulation is active")

    def _run_ui_action(self, action) -> None:
        try:
            action()
        except (KeyError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Milestone manager", str(exc))
