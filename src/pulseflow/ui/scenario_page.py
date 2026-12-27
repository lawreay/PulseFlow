"""Desktop scenario editor for ordered categories and message selection policy."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pulseflow.app.container import ApplicationServices


class ScenarioPage(QWidget):
    """Create and edit saved scenarios without mixing rules into the UI layer."""

    scenarios_changed = Signal(object)

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self._scenario_id: int | None = None
        self._locked = False
        self._build_ui()
        self.refresh()

    @property
    def selected_scenario_id(self) -> int | None:
        item = self.scenario_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    @property
    def selected_category_ids(self) -> list[int]:
        return [
            int(self.category_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.category_list.count())
        ]

    def refresh(self, selected_scenario_id: int | None = None) -> None:
        previous_id = (
            selected_scenario_id if selected_scenario_id is not None else self.selected_scenario_id
        )
        self._refresh_category_options()
        self.scenario_list.clear()
        selected_item: QListWidgetItem | None = None
        for scenario in self.services.scenarios.list_scenarios():
            category_ids = scenario["category_ids"]
            mode = str(scenario["selection_mode"]).replace("_", " ").title()
            item = QListWidgetItem(
                f"{scenario['name']}  ·  {len(category_ids)} categories  ·  {mode}"
            )
            item.setData(Qt.ItemDataRole.UserRole, int(scenario["id"]))
            item.setSizeHint(QSize(0, 48))
            self.scenario_list.addItem(item)
            if int(scenario["id"]) == previous_id:
                selected_item = item
        if selected_item is not None:
            self.scenario_list.setCurrentItem(selected_item)
        elif self.scenario_list.count():
            self.scenario_list.setCurrentRow(0)
        else:
            self.new_scenario()
        self._refresh_controls()

    def refresh_categories(self) -> None:
        """Refresh category choices without discarding an unsaved scenario draft."""
        draft_name = self.name_edit.text()
        draft_mode = self.selection_mode_combo.currentData()
        draft_seed = self.seed_spin.value()
        draft_category_ids = self.selected_category_ids
        selected_row = self.category_list.currentRow()
        scenario_id = self._scenario_id

        self._refresh_category_options()
        categories = {
            int(row["id"]): str(row["name"]) for row in self.services.library.list_categories()
        }
        self.category_list.blockSignals(True)
        self.category_list.clear()
        for category_id in draft_category_ids:
            if category_id not in categories:
                continue
            item = QListWidgetItem(categories[category_id])
            item.setData(Qt.ItemDataRole.UserRole, category_id)
            item.setSizeHint(QSize(0, 40))
            self.category_list.addItem(item)
        if self.category_list.count():
            self.category_list.setCurrentRow(
                min(max(selected_row, 0), self.category_list.count() - 1)
            )
        self.category_list.blockSignals(False)

        if scenario_id is not None:
            try:
                scenario = self.services.scenarios.get_scenario(scenario_id)
            except KeyError:
                self._scenario_id = None
                self.scenario_list.blockSignals(True)
                for index in range(self.scenario_list.count() - 1, -1, -1):
                    item = self.scenario_list.item(index)
                    if item.data(Qt.ItemDataRole.UserRole) == scenario_id:
                        self.scenario_list.takeItem(index)
                        break
                self.scenario_list.setCurrentRow(-1)
                self.scenario_list.blockSignals(False)
                self.status_label.setText(
                    "The saved scenario was removed. Save this draft as a new scenario."
                )
            else:
                for index in range(self.scenario_list.count()):
                    item = self.scenario_list.item(index)
                    if item.data(Qt.ItemDataRole.UserRole) == scenario_id:
                        mode = str(scenario["selection_mode"]).replace("_", " ").title()
                        item.setText(
                            f"{scenario['name']}  ·  {len(scenario['category_ids'])} "
                            f"categories  ·  {mode}"
                        )
                        break

        self.name_edit.setText(draft_name)
        mode_index = self.selection_mode_combo.findData(draft_mode)
        self.selection_mode_combo.setCurrentIndex(max(0, mode_index))
        self.seed_spin.setValue(draft_seed)
        self._refresh_controls()

    def new_scenario(self) -> None:
        """Clear the editor to create a new scenario."""

        self.scenario_list.setCurrentRow(-1)
        self._clear_form()
        self.name_edit.setFocus()
        self._refresh_controls()

    def add_category_to_scenario(self, category_id: int | None = None) -> bool:
        self._require_unlocked()
        selected_id = category_id if category_id is not None else self.category_combo.currentData()
        if selected_id is None:
            raise ValueError("Choose a category to add")
        selected_id = int(selected_id)
        if selected_id in self.selected_category_ids:
            return False
        category = next(
            (
                row
                for row in self.services.library.list_categories()
                if int(row["id"]) == selected_id
            ),
            None,
        )
        if category is None:
            raise KeyError("Category not found")
        item = QListWidgetItem(str(category["name"]))
        item.setData(Qt.ItemDataRole.UserRole, selected_id)
        item.setSizeHint(QSize(0, 40))
        self.category_list.addItem(item)
        self.category_list.setCurrentItem(item)
        self._refresh_controls()
        return True

    def remove_selected_category(self) -> bool:
        self._require_unlocked()
        row = self.category_list.currentRow()
        if row < 0:
            return False
        self.category_list.takeItem(row)
        if self.category_list.count():
            self.category_list.setCurrentRow(min(row, self.category_list.count() - 1))
        self._refresh_controls()
        return True

    def move_selected_category(self, direction: int) -> bool:
        self._require_unlocked()
        if direction not in {-1, 1}:
            raise ValueError("Category move direction must be -1 or 1")
        row = self.category_list.currentRow()
        target_row = row + direction
        if row < 0 or not 0 <= target_row < self.category_list.count():
            return False
        item = self.category_list.takeItem(row)
        self.category_list.insertItem(target_row, item)
        self.category_list.setCurrentRow(target_row)
        self._refresh_controls()
        return True

    def save_current_scenario(
        self,
        name: str | None = None,
        selection_mode: str | None = None,
        seed: int | None = None,
    ) -> int:
        self._require_unlocked()
        clean_name = (name if name is not None else self.name_edit.text()).strip()
        mode = selection_mode or self.selection_mode_combo.currentData()
        seed_value = self.seed_spin.value() if seed is None else seed
        category_ids = self.selected_category_ids
        if not clean_name:
            raise ValueError("Scenario name cannot be empty")
        if not category_ids:
            raise ValueError("Add at least one category to the scenario")
        if not any(
            self.services.library.list_messages(category_id) for category_id in category_ids
        ):
            raise ValueError("At least one selected category must contain a message")
        if mode not in {"sequential", "seeded_random"}:
            raise ValueError("Select a valid message selection mode")
        if isinstance(seed_value, bool) or not isinstance(seed_value, int):
            raise ValueError("Scenario seed must be an integer")

        if self._scenario_id is None:
            scenario_id = self.services.scenarios.create_scenario(
                clean_name,
                category_ids[0],
                str(mode),
                seed_value,
                category_ids,
            )
        else:
            scenario_id = self._scenario_id
            self.services.scenarios.update_scenario(
                scenario_id,
                clean_name,
                category_ids[0],
                str(mode),
                seed_value,
                category_ids,
            )
        self._scenario_id = scenario_id
        self.refresh(selected_scenario_id=scenario_id)
        self.scenarios_changed.emit(scenario_id)
        self.status_label.setText("Scenario saved.")
        return scenario_id

    def delete_selected_scenario(self, confirm: bool = False) -> bool:
        self._require_unlocked()
        scenario_id = self.selected_scenario_id
        if scenario_id is None:
            return False
        if confirm:
            answer = QMessageBox.question(
                self,
                "Delete scenario",
                "Delete this scenario and all of its milestone rules?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return False
        self.services.scenarios.delete_scenario(scenario_id)
        self._scenario_id = None
        self.refresh()
        self.scenarios_changed.emit(None)
        self.status_label.setText("Scenario deleted.")
        return True

    def set_locked(self, locked: bool) -> None:
        """Prevent configuration edits while a simulation worker is active."""
        self._locked = bool(locked)
        self._refresh_controls()

    def _refresh_category_options(self) -> None:
        previous_id = self.category_combo.currentData()
        self.category_combo.clear()
        for category in self.services.library.list_categories():
            self.category_combo.addItem(str(category["name"]), int(category["id"]))
        if previous_id is not None:
            index = self.category_combo.findData(previous_id)
            if index >= 0:
                self.category_combo.setCurrentIndex(index)

    def _load_selected_scenario(self, *_args: object) -> None:
        item = self.scenario_list.currentItem()
        if item is None:
            self._clear_form()
            self._refresh_controls()
            return
        scenario_id = int(item.data(Qt.ItemDataRole.UserRole))
        scenario = self.services.scenarios.get_scenario(scenario_id)
        self._scenario_id = scenario_id
        self.name_edit.setText(str(scenario["name"]))
        mode_index = self.selection_mode_combo.findData(scenario["selection_mode"])
        self.selection_mode_combo.setCurrentIndex(max(0, mode_index))
        self.seed_spin.setValue(int(scenario["seed"]))
        self.category_list.clear()
        categories = {
            int(row["id"]): str(row["name"]) for row in self.services.library.list_categories()
        }
        for category_id in scenario["category_ids"]:
            if int(category_id) not in categories:
                continue
            category_item = QListWidgetItem(categories[int(category_id)])
            category_item.setData(Qt.ItemDataRole.UserRole, int(category_id))
            category_item.setSizeHint(QSize(0, 40))
            self.category_list.addItem(category_item)
        self.status_label.setText("")
        self._refresh_controls()

    def _clear_form(self) -> None:
        self._scenario_id = None
        self.name_edit.clear()
        self.selection_mode_combo.setCurrentIndex(0)
        self.seed_spin.setValue(0)
        self.category_list.clear()
        self.status_label.setText("New scenario")

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        scenario_panel = QFrame()
        scenario_panel.setObjectName("panel")
        scenario_panel.setMinimumWidth(300)
        scenario_layout = QVBoxLayout(scenario_panel)
        scenario_layout.setContentsMargins(18, 18, 18, 18)
        scenario_layout.setSpacing(10)

        scenario_header = QHBoxLayout()
        scenario_title = QLabel("Scenarios")
        scenario_title.setObjectName("panel-title")
        self.scenario_count_label = QLabel("0")
        self.scenario_count_label.setObjectName("muted")
        scenario_header.addWidget(scenario_title)
        scenario_header.addStretch(1)
        scenario_header.addWidget(self.scenario_count_label)
        scenario_layout.addLayout(scenario_header)

        self.scenario_list = QListWidget()
        self.scenario_list.setAccessibleName("Saved simulation scenarios")
        self.scenario_list.setAccessibleDescription("Choose a saved scenario to edit or delete it.")
        scenario_title.setBuddy(self.scenario_list)
        self.scenario_list.currentItemChanged.connect(self._load_selected_scenario)
        scenario_layout.addWidget(self.scenario_list, 1)

        scenario_actions = QHBoxLayout()
        self.new_scenario_button = QPushButton("New scenario")
        self.new_scenario_button.setAccessibleName("Create new scenario")
        self.new_scenario_button.setObjectName("primary-button")
        self.new_scenario_button.clicked.connect(self.new_scenario)
        self.delete_scenario_button = QPushButton("Delete")
        self.delete_scenario_button.setAccessibleName("Delete selected scenario")
        self.delete_scenario_button.setObjectName("danger-outline-button")
        self.delete_scenario_button.clicked.connect(
            lambda: self._run_ui_action(lambda: self.delete_selected_scenario(confirm=True))
        )
        scenario_actions.addWidget(self.new_scenario_button)
        scenario_actions.addWidget(self.delete_scenario_button)
        scenario_layout.addLayout(scenario_actions)

        editor_panel = QFrame()
        editor_panel.setObjectName("panel")
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(20, 18, 20, 18)
        editor_layout.setSpacing(12)

        editor_title = QLabel("Scenario configuration")
        editor_title.setObjectName("panel-title")
        editor_layout.addWidget(editor_title)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(10)
        self.name_edit = QLineEdit()
        self.name_edit.setAccessibleName("Scenario name")
        self.name_edit.textChanged.connect(self._refresh_controls)
        self.selection_mode_combo = QComboBox()
        self.selection_mode_combo.setAccessibleName("Scenario message selection mode")
        self.selection_mode_combo.addItem("Sequential", "sequential")
        self.selection_mode_combo.addItem("Seeded random", "seeded_random")
        self.selection_mode_combo.currentIndexChanged.connect(self._refresh_controls)
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(-2147483648, 2147483647)
        self.seed_spin.setAccessibleName("Scenario random seed")
        form.addRow("Name", self.name_edit)
        form.addRow("Message selection", self.selection_mode_combo)
        form.addRow("Random seed", self.seed_spin)
        editor_layout.addLayout(form)

        category_title = QLabel("Ordered message categories")
        category_title.setObjectName("panel-title")
        category_help = QLabel(
            "Messages are selected from these categories in order. "
            "Move categories to change the sequential message sequence."
        )
        category_help.setObjectName("muted")
        category_help.setWordWrap(True)
        editor_layout.addWidget(category_title)
        editor_layout.addWidget(category_help)

        category_row = QHBoxLayout()
        category_label = QLabel("Category to add")
        self.category_combo = QComboBox()
        self.category_combo.setAccessibleName("Available message categories")
        category_label.setBuddy(self.category_combo)
        category_row.addWidget(category_label)
        self.category_combo.currentIndexChanged.connect(self._refresh_controls)
        self.add_category_button = QPushButton("Add category")
        self.add_category_button.setAccessibleName("Add selected category to scenario")
        self.add_category_button.setObjectName("quiet-button")
        self.add_category_button.clicked.connect(
            lambda: self._run_ui_action(self.add_category_to_scenario)
        )
        category_row.addWidget(self.category_combo, 1)
        category_row.addWidget(self.add_category_button)
        editor_layout.addLayout(category_row)

        self.category_list = QListWidget()
        self.category_list.setAccessibleName("Ordered categories in selected scenario")
        self.category_list.setAccessibleDescription(
            "Use Move up and Move down to change the order of categories."
        )
        category_title.setBuddy(self.category_list)
        self.category_list.currentRowChanged.connect(self._refresh_controls)
        self.category_list.setMinimumHeight(180)
        editor_layout.addWidget(self.category_list, 1)

        category_actions = QHBoxLayout()
        self.move_category_up_button = QPushButton("Move up")
        self.move_category_up_button.setAccessibleName("Move selected category up")
        self.move_category_up_button.setObjectName("quiet-button")
        self.move_category_up_button.clicked.connect(
            lambda: self._run_ui_action(lambda: self.move_selected_category(-1))
        )
        self.move_category_down_button = QPushButton("Move down")
        self.move_category_down_button.setAccessibleName("Move selected category down")
        self.move_category_down_button.setObjectName("quiet-button")
        self.move_category_down_button.clicked.connect(
            lambda: self._run_ui_action(lambda: self.move_selected_category(1))
        )
        self.remove_category_button = QPushButton("Remove category")
        self.remove_category_button.setAccessibleName("Remove selected category from scenario")
        self.remove_category_button.setObjectName("quiet-button")
        self.remove_category_button.clicked.connect(
            lambda: self._run_ui_action(self.remove_selected_category)
        )
        category_actions.addWidget(self.move_category_up_button)
        category_actions.addWidget(self.move_category_down_button)
        category_actions.addWidget(self.remove_category_button)
        category_actions.addStretch(1)
        editor_layout.addLayout(category_actions)

        footer = QHBoxLayout()
        self.status_label = QLabel("New scenario")
        self.status_label.setAccessibleName("Scenario editor status")
        self.status_label.setObjectName("muted")
        self.save_scenario_button = QPushButton("Save scenario")
        self.save_scenario_button.setObjectName("primary-button")
        self.save_scenario_button.clicked.connect(
            lambda: self._run_ui_action(self.save_current_scenario)
        )
        footer.addWidget(self.status_label)
        footer.addStretch(1)
        footer.addWidget(self.save_scenario_button)
        editor_layout.addLayout(footer)

        layout.addWidget(scenario_panel, 1)
        layout.addWidget(editor_panel, 2)

    def _refresh_controls(self, *_args: object) -> None:
        has_scenario = self.selected_scenario_id is not None
        has_category = self.category_combo.currentData() is not None
        selected_row = self.category_list.currentRow()
        category_count = self.category_list.count()
        has_messages = any(
            self.services.library.list_messages(category_id)
            for category_id in self.selected_category_ids
        )
        editable = not self._locked
        self.scenario_count_label.setText(str(self.scenario_list.count()))
        self.name_edit.setEnabled(editable)
        self.selection_mode_combo.setEnabled(editable)
        self.category_combo.setEnabled(editable)
        self.category_list.setEnabled(editable)
        self.seed_spin.setEnabled(
            editable and self.selection_mode_combo.currentData() == "seeded_random"
        )
        self.new_scenario_button.setEnabled(editable)
        self.delete_scenario_button.setEnabled(editable and has_scenario)
        category_already_selected = self.category_combo.currentData() in self.selected_category_ids
        self.add_category_button.setEnabled(
            editable and has_category and not category_already_selected
        )
        self.remove_category_button.setEnabled(editable and selected_row >= 0)
        self.move_category_up_button.setEnabled(editable and selected_row > 0)
        self.move_category_down_button.setEnabled(
            editable and 0 <= selected_row < category_count - 1
        )
        self.save_scenario_button.setEnabled(
            editable and bool(self.name_edit.text().strip()) and category_count > 0 and has_messages
        )

    def _require_unlocked(self) -> None:
        if self._locked:
            raise RuntimeError("Scenario configuration is locked while a simulation is active")

    def _run_ui_action(self, action) -> None:
        try:
            action()
        except (KeyError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Scenario editor", str(exc))
