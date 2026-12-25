"""PySide6 desktop interface for local target and scenario setup."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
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
    QVBoxLayout,
    QWidget,
)

from pulseflow.app.container import ApplicationServices
from pulseflow.domain.simulation import ManagedTarget


class MainWindow(QMainWindow):
    """Local-only workspace shell with target management and scenario selection."""

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self._snapshots: dict[str, ManagedTarget] = {}
        self.setWindowTitle("PulseFlow")
        self.setMinimumSize(1040, 700)
        self.resize(1240, 800)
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
        if target_id is None:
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
        self.refresh()
        return True

    def refresh(self) -> None:
        """Refresh target and scenario data while preserving target selection."""
        selected_id = self.selected_target_id
        snapshots = self.services.targets.list_targets()
        self._snapshots = {item.identity.target_id: item for item in snapshots}
        self.target_list.clear()
        selected_item: QListWidgetItem | None = None
        for snapshot in snapshots:
            status = snapshot.status.value.upper()
            label = f"{snapshot.display_name}\n{status}  ·  {snapshot.event_count} events"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, snapshot.identity.target_id)
            item.setSizeHint(QSize(0, 58))
            self.target_list.addItem(item)
            if snapshot.identity.target_id == selected_id:
                selected_item = item
        if selected_item is not None:
            self.target_list.setCurrentItem(selected_item)
        elif self.target_list.count():
            self.target_list.setCurrentRow(0)
        self._refresh_scenarios()
        self._show_selected_target()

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

        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(32, 28, 32, 32)
        workspace_layout.setSpacing(20)

        header = QHBoxLayout()
        heading_group = QVBoxLayout()
        title = QLabel("Simulation workspace")
        title.setObjectName("page-title")
        description = QLabel("Configure a local target and choose a scenario.")
        description.setObjectName("muted")
        heading_group.addWidget(title)
        heading_group.addWidget(description)
        header.addLayout(heading_group)
        header.addStretch(1)
        local_label = QLabel("LOCAL ONLY")
        local_label.setObjectName("local-label")
        header.addWidget(local_label, 0, Qt.AlignmentFlag.AlignTop)
        workspace_layout.addLayout(header)

        details_panel = QFrame()
        details_panel.setObjectName("panel")
        details_layout = QVBoxLayout(details_panel)
        details_layout.setContentsMargins(24, 22, 24, 24)
        details_layout.setSpacing(14)

        self.target_title = QLabel("No target selected")
        self.target_title.setObjectName("panel-title")
        self.target_status = QLabel("Create a local target to begin.")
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
        self.environment_value.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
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
        scenario_layout.setContentsMargins(24, 22, 24, 24)
        scenario_layout.setSpacing(10)
        scenario_title = QLabel("Scenario")
        scenario_title.setObjectName("panel-title")
        scenario_help = QLabel(
            "Choose the saved scenario that will drive this target. "
            "Run controls and live event history are added in the next dashboard slice."
        )
        scenario_help.setObjectName("muted")
        scenario_help.setWordWrap(True)
        scenario_layout.addWidget(scenario_title)
        scenario_layout.addWidget(scenario_help)
        scenario_label = QLabel("Available scenarios")
        scenario_label.setObjectName("field-label")
        self.scenario_combo = QComboBox()
        self.scenario_combo.setAccessibleName("Available simulation scenarios")
        self.scenario_combo.setMinimumHeight(38)
        scenario_layout.addWidget(scenario_label)
        scenario_layout.addWidget(self.scenario_combo)
        self.scenario_empty = QLabel("No scenarios found. Create one in the scenario repository.")
        self.scenario_empty.setObjectName("muted")
        scenario_layout.addWidget(self.scenario_empty)
        workspace_layout.addWidget(scenario_panel)
        workspace_layout.addStretch(1)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(workspace, 1)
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

    def _refresh_scenarios(self) -> None:
        previous_id = self.selected_scenario_id
        self.scenario_combo.clear()
        for scenario in self.services.scenarios.list_scenarios():
            self.scenario_combo.addItem(str(scenario["name"]), int(scenario["id"]))
        if previous_id is not None:
            index = self.scenario_combo.findData(previous_id)
            if index >= 0:
                self.scenario_combo.setCurrentIndex(index)
        has_scenarios = self.scenario_combo.count() > 0
        self.scenario_combo.setEnabled(has_scenarios)
        self.scenario_empty.setVisible(not has_scenarios)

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
            return
        self.target_title.setText(snapshot.display_name)
        self.target_status.setText(
            f"State: {snapshot.status.value.upper()}    ·    "
            f"Events in this session: {snapshot.event_count}"
        )
        self.identity_value.setText(snapshot.identity.target_id)
        self.environment_value.setText(snapshot.identity.environment_fingerprint)
        self.verification_value.setText(
            "Verified" if snapshot.identity_verified else "Mismatch"
        )
        self.remove_target_button.setEnabled(snapshot.status.value != "running")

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
            font-size: 14pt;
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
        QListWidget#target-list {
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
        QPushButton#quiet-button {
            background: #ffffff;
            color: #344054;
            border: 1px solid #d0d5dd;
        }
        QPushButton#quiet-button:hover {
            background: #f2f4f7;
        }
        QComboBox {
            background: #ffffff;
            border: 1px solid #cfd5dd;
            border-radius: 5px;
            padding: 6px 10px;
            color: #1d2939;
        }
        QComboBox:focus, QListWidget:focus, QPushButton:focus {
            border: 2px solid #386b9b;
        }
        QPushButton:disabled, QComboBox:disabled {
            color: #98a2b3;
            background: #f2f4f7;
        }
        """
