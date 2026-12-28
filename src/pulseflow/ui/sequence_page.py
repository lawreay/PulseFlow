"""Desktop editor for reusable category sequences."""

from __future__ import annotations

import sqlite3

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from pulseflow.app.container import ApplicationServices
from pulseflow.services.sequence_engine import SequenceStep


class SequencePage(QWidget):
    """Create named sequences and edit their ordered category steps."""

    sequences_changed = Signal()

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self._locked = False
        self._build_ui()
        self.refresh_categories()
        self.refresh_sequences()

    @property
    def selected_sequence_id(self) -> int | None:
        item = self.sequence_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    @property
    def selected_step_index(self) -> int | None:
        row = self.step_list.currentRow()
        return row if row >= 0 else None

    def refresh_categories(self) -> None:
        selected_id = self.category_combo.currentData()
        self.category_combo.clear()
        for category in self.services.library.list_categories():
            self.category_combo.addItem(str(category["name"]), int(category["id"]))
        if selected_id is not None:
            index = self.category_combo.findData(selected_id)
            if index >= 0:
                self.category_combo.setCurrentIndex(index)
        self.refresh_steps()
        self._refresh_controls()

    def refresh_sequences(self, selected_sequence_id: int | None = None) -> None:
        previous_id = (
            selected_sequence_id if selected_sequence_id is not None else self.selected_sequence_id
        )
        self.sequence_list.clear()
        selected_item: QListWidgetItem | None = None
        sequences = self.services.sequences.list_sequences()
        for sequence in sequences:
            item = QListWidgetItem(f"{sequence['name']}  ·  {sequence['step_count']} steps")
            item.setData(Qt.ItemDataRole.UserRole, int(sequence["id"]))
            item.setSizeHint(QSize(0, 42))
            self.sequence_list.addItem(item)
            if int(sequence["id"]) == previous_id:
                selected_item = item
        if selected_item is not None:
            self.sequence_list.setCurrentItem(selected_item)
        elif self.sequence_list.count():
            self.sequence_list.setCurrentRow(0)
        else:
            self.refresh_steps()
        self.sequence_count_label.setText(f"{len(sequences)} sequences")
        self._refresh_controls()

    def refresh_steps(self, selected_step_index: int | None = None) -> None:
        previous_index = (
            selected_step_index if selected_step_index is not None else self.selected_step_index
        )
        self.step_list.clear()
        sequence_id = self.selected_sequence_id
        if sequence_id is None:
            self.step_count_label.setText("No sequence selected")
            self._refresh_controls()
            return

        steps = self.services.sequences.list_steps(sequence_id)
        for step in steps:
            description = f"{step['category_name']}  ·  repeat {step['repeat_count']}×"
            if step["after_sent_count"] is not None:
                description += f"  ·  after {step['after_sent_count']} sends"
            item = QListWidgetItem(description)
            item.setData(Qt.ItemDataRole.UserRole, int(step["position"]))
            item.setSizeHint(QSize(0, 42))
            self.step_list.addItem(item)

        if previous_index is not None and 0 <= previous_index < self.step_list.count():
            self.step_list.setCurrentRow(previous_index)
        self.step_count_label.setText(f"{len(steps)} steps")
        self._refresh_controls()

    def add_sequence(self, name: str) -> int:
        self._require_unlocked()
        sequence_id = self.services.sequences.create_sequence(name)
        self.refresh_sequences(sequence_id)
        self.sequences_changed.emit()
        return sequence_id

    def rename_selected_sequence(self, name: str) -> None:
        self._require_unlocked()
        sequence_id = self._require_sequence()
        self.services.sequences.rename_sequence(sequence_id, name)
        self.refresh_sequences(sequence_id)
        self.sequences_changed.emit()

    def delete_selected_sequence(self, confirm: bool = False) -> bool:
        self._require_unlocked()
        sequence_id = self._require_sequence()
        if confirm:
            answer = QMessageBox.question(
                self,
                "Delete sequence",
                "Delete this sequence and all its configured steps?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return False
        self.services.sequences.delete_sequence(sequence_id)
        self.refresh_sequences()
        self.sequences_changed.emit()
        return True

    def add_step(
        self,
        category_id: int,
        *,
        repeat_count: int = 1,
        after_sent_count: int | None = None,
    ) -> None:
        self._require_unlocked()
        sequence_id = self._require_sequence()
        steps = self.services.sequences.get_steps(sequence_id)
        steps.append(
            SequenceStep(
                category_id=category_id,
                repeat_count=repeat_count,
                after_sent_count=after_sent_count,
            )
        )
        self.services.sequences.replace_steps(sequence_id, steps)
        self.refresh_sequences(sequence_id)
        self.refresh_steps(len(steps) - 1)
        self.sequences_changed.emit()

    def update_selected_step(
        self,
        category_id: int,
        *,
        repeat_count: int = 1,
        after_sent_count: int | None = None,
    ) -> None:
        self._require_unlocked()
        sequence_id = self._require_sequence()
        row = self._require_step()
        steps = self.services.sequences.get_steps(sequence_id)
        steps[row] = SequenceStep(
            category_id=category_id,
            repeat_count=repeat_count,
            after_sent_count=after_sent_count,
        )
        self.services.sequences.replace_steps(sequence_id, steps)
        self.refresh_sequences(sequence_id)
        self.refresh_steps(row)
        self.sequences_changed.emit()

    def remove_selected_step(self) -> None:
        self._require_unlocked()
        sequence_id = self._require_sequence()
        row = self._require_step()
        steps = self.services.sequences.get_steps(sequence_id)
        steps.pop(row)
        self.services.sequences.replace_steps(sequence_id, steps)
        self.refresh_sequences(sequence_id)
        self.refresh_steps(min(row, len(steps) - 1) if steps else None)
        self.sequences_changed.emit()

    def move_selected_step(self, offset: int) -> None:
        self._require_unlocked()
        sequence_id = self._require_sequence()
        row = self._require_step()
        target = row + offset
        steps = self.services.sequences.get_steps(sequence_id)
        if not 0 <= target < len(steps):
            return
        steps[row], steps[target] = steps[target], steps[row]
        self.services.sequences.replace_steps(sequence_id, steps)
        self.refresh_sequences(sequence_id)
        self.refresh_steps(target)
        self.sequences_changed.emit()

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self.category_combo.setEnabled(not self._locked)
        self.repeat_spin.setEnabled(not self._locked)
        self.conditional_check.setEnabled(not self._locked)
        self.conditional_spin.setEnabled(not self._locked and self.conditional_check.isChecked())
        self._refresh_controls()

    def _require_unlocked(self) -> None:
        if self._locked:
            raise RuntimeError("Sequence editor is locked during a live session")

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        sequence_panel = QFrame()
        sequence_panel.setObjectName("panel")
        sequence_panel.setMinimumWidth(280)
        sequence_layout = QVBoxLayout(sequence_panel)
        sequence_layout.setContentsMargins(18, 18, 18, 18)
        sequence_layout.setSpacing(10)

        sequence_header = QHBoxLayout()
        sequence_title = QLabel("Sequences")
        sequence_title.setObjectName("panel-title")
        self.sequence_count_label = QLabel("0 sequences")
        self.sequence_count_label.setObjectName("muted")
        sequence_header.addWidget(sequence_title)
        sequence_header.addStretch(1)
        sequence_header.addWidget(self.sequence_count_label)
        sequence_layout.addLayout(sequence_header)

        self.sequence_list = QListWidget()
        self.sequence_list.setAccessibleName("Saved message sequences")
        self.sequence_list.setAccessibleDescription(
            "Choose a sequence to view and edit its ordered category steps."
        )
        sequence_title.setBuddy(self.sequence_list)
        self.sequence_list.currentItemChanged.connect(self._on_sequence_changed)
        sequence_layout.addWidget(self.sequence_list, 1)

        sequence_buttons = QHBoxLayout()
        self.add_sequence_button = QPushButton("Add")
        self.add_sequence_button.setObjectName("primary-button")
        self.add_sequence_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder)
        )
        self.add_sequence_button.setAccessibleName("Create message sequence")
        self.add_sequence_button.clicked.connect(self._prompt_add_sequence)
        self.rename_sequence_button = QPushButton("Rename")
        self.rename_sequence_button.setObjectName("quiet-button")
        self.rename_sequence_button.setAccessibleName("Rename selected sequence")
        self.rename_sequence_button.clicked.connect(self._prompt_rename_sequence)
        sequence_buttons.addWidget(self.add_sequence_button)
        sequence_buttons.addWidget(self.rename_sequence_button)
        sequence_layout.addLayout(sequence_buttons)

        self.delete_sequence_button = QPushButton("Delete sequence")
        self.delete_sequence_button.setObjectName("danger-outline-button")
        self.delete_sequence_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        )
        self.delete_sequence_button.setAccessibleName("Delete selected sequence")
        self.delete_sequence_button.clicked.connect(self._delete_sequence)
        sequence_layout.addWidget(self.delete_sequence_button)

        step_panel = QFrame()
        step_panel.setObjectName("panel")
        step_layout = QVBoxLayout(step_panel)
        step_layout.setContentsMargins(18, 18, 18, 18)
        step_layout.setSpacing(10)

        step_header = QHBoxLayout()
        step_title = QLabel("Sequence steps")
        step_title.setObjectName("panel-title")
        self.step_count_label = QLabel("No sequence selected")
        self.step_count_label.setObjectName("muted")
        step_header.addWidget(step_title)
        step_header.addStretch(1)
        step_header.addWidget(self.step_count_label)
        step_layout.addLayout(step_header)

        self.step_list = QListWidget()
        self.step_list.setAccessibleName("Ordered sequence steps")
        self.step_list.setAccessibleDescription(
            "Steps are ordered. Conditional steps are inserted "
            "when their send-count trigger is reached."
        )
        step_title.setBuddy(self.step_list)
        self.step_list.currentRowChanged.connect(self._load_selected_step)
        step_layout.addWidget(self.step_list, 1)

        editor = QFrame()
        editor.setObjectName("editor-panel")
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(14, 14, 14, 14)
        editor_layout.setSpacing(8)

        category_label = QLabel("Message category")
        self.category_combo = QComboBox()
        self.category_combo.setAccessibleName("Category for sequence step")
        category_label.setBuddy(self.category_combo)
        editor_layout.addWidget(category_label)
        editor_layout.addWidget(self.category_combo)

        repeat_row = QHBoxLayout()
        repeat_label = QLabel("Consecutive repeats")
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(1, 30)
        self.repeat_spin.setValue(1)
        self.repeat_spin.setAccessibleName("Number of consecutive repeats")
        repeat_label.setBuddy(self.repeat_spin)
        repeat_row.addWidget(repeat_label)
        repeat_row.addWidget(self.repeat_spin)
        repeat_row.addStretch(1)
        editor_layout.addLayout(repeat_row)

        condition_row = QHBoxLayout()
        self.conditional_check = QCheckBox("Insert after successful sends")
        self.conditional_check.setAccessibleName("Enable conditional sequence step")
        self.conditional_spin = QSpinBox()
        self.conditional_spin.setRange(1, 30)
        self.conditional_spin.setValue(5)
        self.conditional_spin.setEnabled(False)
        self.conditional_spin.setAccessibleName("Successful sends before conditional step")
        self.conditional_check.toggled.connect(self.conditional_spin.setEnabled)
        condition_row.addWidget(self.conditional_check)
        condition_row.addWidget(self.conditional_spin)
        condition_row.addStretch(1)
        editor_layout.addLayout(condition_row)

        step_buttons = QHBoxLayout()
        self.add_step_button = QPushButton("Add step")
        self.add_step_button.setObjectName("primary-button")
        self.add_step_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder)
        )
        self.add_step_button.setAccessibleName("Add category step to sequence")
        self.add_step_button.clicked.connect(self._add_step_from_editor)
        self.update_step_button = QPushButton("Save step")
        self.update_step_button.setObjectName("quiet-button")
        self.update_step_button.setAccessibleName("Save changes to selected sequence step")
        self.update_step_button.clicked.connect(self._update_step_from_editor)
        step_buttons.addWidget(self.add_step_button)
        step_buttons.addWidget(self.update_step_button)
        step_buttons.addStretch(1)
        editor_layout.addLayout(step_buttons)
        step_layout.addWidget(editor)

        step_actions = QHBoxLayout()
        self.move_up_button = QPushButton("Move up")
        self.move_up_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
        self.move_up_button.setAccessibleName("Move selected sequence step up")
        self.move_up_button.clicked.connect(lambda: self._move_step(-1))
        self.move_down_button = QPushButton("Move down")
        self.move_down_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown))
        self.move_down_button.setAccessibleName("Move selected sequence step down")
        self.move_down_button.clicked.connect(lambda: self._move_step(1))
        self.remove_step_button = QPushButton("Remove step")
        self.remove_step_button.setObjectName("danger-outline-button")
        self.remove_step_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        )
        self.remove_step_button.setAccessibleName("Remove selected sequence step")
        self.remove_step_button.clicked.connect(self._remove_step)
        step_actions.addWidget(self.move_up_button)
        step_actions.addWidget(self.move_down_button)
        step_actions.addWidget(self.remove_step_button)
        step_actions.addStretch(1)
        step_layout.addLayout(step_actions)

        self.status_label = QLabel("Create a sequence, then add category steps.")
        self.status_label.setObjectName("muted")
        self.status_label.setAccessibleName("Sequence editor status")
        step_layout.addWidget(self.status_label)

        layout.addWidget(sequence_panel, 1)
        layout.addWidget(step_panel, 2)
        self._refresh_controls()

    def _on_sequence_changed(self, *_args: object) -> None:
        self.refresh_steps()
        self._refresh_controls()

    def _load_selected_step(self, row: int) -> None:
        sequence_id = self.selected_sequence_id
        if sequence_id is None or row < 0:
            self._refresh_controls()
            return
        steps = self.services.sequences.get_steps(sequence_id)
        if row >= len(steps):
            self._refresh_controls()
            return
        step = steps[row]
        category_index = self.category_combo.findData(step.category_id)
        if category_index >= 0:
            self.category_combo.setCurrentIndex(category_index)
        self.repeat_spin.setValue(step.repeat_count)
        self.conditional_check.setChecked(step.after_sent_count is not None)
        if step.after_sent_count is not None:
            self.conditional_spin.setValue(step.after_sent_count)
        self._refresh_controls()

    def _refresh_controls(self) -> None:
        has_sequence = self.selected_sequence_id is not None
        has_step = self.selected_step_index is not None
        editable = not self._locked
        has_category = self.category_combo.currentData() is not None
        row = self.selected_step_index
        self.add_sequence_button.setEnabled(editable)
        self.rename_sequence_button.setEnabled(editable and has_sequence)
        self.delete_sequence_button.setEnabled(editable and has_sequence)
        self.add_step_button.setEnabled(editable and has_sequence and has_category)
        self.update_step_button.setEnabled(editable and has_sequence and has_step and has_category)
        self.remove_step_button.setEnabled(editable and has_sequence and has_step)
        self.move_up_button.setEnabled(editable and has_step and row is not None and row > 0)
        self.move_down_button.setEnabled(
            editable and has_step and row is not None and row < self.step_list.count() - 1
        )

    def _require_sequence(self) -> int:
        sequence_id = self.selected_sequence_id
        if sequence_id is None:
            raise ValueError("Select a sequence first")
        return sequence_id

    def _require_step(self) -> int:
        row = self.selected_step_index
        if row is None:
            raise ValueError("Select a sequence step first")
        return row

    def _add_step_from_editor(self) -> None:
        category_id = self.category_combo.currentData()
        if category_id is None:
            self._show_error("Create or select a message category first.")
            return
        self._run_ui_action(
            lambda: self.add_step(
                int(category_id),
                repeat_count=self.repeat_spin.value(),
                after_sent_count=(
                    self.conditional_spin.value() if self.conditional_check.isChecked() else None
                ),
            )
        )

    def _update_step_from_editor(self) -> None:
        category_id = self.category_combo.currentData()
        if category_id is None:
            self._show_error("Create or select a message category first.")
            return
        self._run_ui_action(
            lambda: self.update_selected_step(
                int(category_id),
                repeat_count=self.repeat_spin.value(),
                after_sent_count=(
                    self.conditional_spin.value() if self.conditional_check.isChecked() else None
                ),
            )
        )

    def _move_step(self, offset: int) -> None:
        self._run_ui_action(lambda: self.move_selected_step(offset))

    def _remove_step(self) -> None:
        self._run_ui_action(self.remove_selected_step)

    def _prompt_add_sequence(self) -> None:
        name, accepted = QInputDialog.getText(self, "Add sequence", "Sequence name:")
        if accepted and name.strip():
            self._run_ui_action(lambda: self.add_sequence(name))

    def _prompt_rename_sequence(self) -> None:
        sequence_id = self.selected_sequence_id
        if sequence_id is None:
            return
        current = next(
            (
                str(item["name"])
                for item in self.services.sequences.list_sequences()
                if int(item["id"]) == sequence_id
            ),
            "",
        )
        name, accepted = QInputDialog.getText(
            self,
            "Rename sequence",
            "New sequence name:",
            text=current,
        )
        if accepted and name.strip():
            self._run_ui_action(lambda: self.rename_selected_sequence(name))

    def _delete_sequence(self) -> None:
        self._run_ui_action(lambda: self.delete_selected_sequence(confirm=True))

    def _run_ui_action(self, action) -> None:
        try:
            action()
            self.status_label.setText("Sequence saved.")
        except (ValueError, KeyError, sqlite3.Error) as exc:
            self._show_error(str(exc))

    def _show_error(self, message: str) -> None:
        self.status_label.setText(message)
        QMessageBox.warning(self, "Sequence editor", message)
