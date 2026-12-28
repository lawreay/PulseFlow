"""Desktop management page for message categories and entries."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from pulseflow.app.container import ApplicationServices
from pulseflow.domain.models import ImportReport


class LibraryPage(QWidget):
    """Manage message categories and their reusable text entries."""

    library_changed = Signal(bool)

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self._locked = False
        self._build_ui()
        self.refresh()

    @property
    def selected_category_id(self) -> int | None:
        item = self.category_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    @property
    def selected_message_id(self) -> int | None:
        item = self.message_list.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return int(value) if value is not None else None

    def refresh(self, selected_category_id: int | None = None) -> None:
        previous_id = (
            selected_category_id if selected_category_id is not None else self.selected_category_id
        )
        self.category_list.clear()
        selected_item: QListWidgetItem | None = None
        for category in self.services.library.list_categories():
            item = QListWidgetItem(f"{category['name']}  ·  {category['message_count']} messages")
            item.setData(Qt.ItemDataRole.UserRole, int(category["id"]))
            item.setSizeHint(QSize(0, 42))
            self.category_list.addItem(item)
            if int(category["id"]) == previous_id:
                selected_item = item
        if selected_item is not None:
            self.category_list.setCurrentItem(selected_item)
        elif self.category_list.count():
            self.category_list.setCurrentRow(0)
        else:
            self.refresh_messages()
        self._refresh_controls()

    def add_category(self, name: str) -> int:
        self._require_unlocked()
        category_id = self.services.library.create_category(name)
        self.refresh(selected_category_id=category_id)
        self.library_changed.emit(True)
        return category_id

    def rename_selected_category(self, name: str) -> None:
        self._require_unlocked()
        category_id = self._require_category()
        self.services.library.rename_category(category_id, name)
        self.refresh(selected_category_id=category_id)
        self.library_changed.emit(True)

    def clean_selected_category(self, confirm: bool = False) -> int:
        self._require_unlocked()
        category_id = self._require_category()
        if confirm:
            answer = QMessageBox.question(
                self,
                "Clean category",
                "Remove every message from this category? The category itself will remain.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return 0
        removed = self.services.library.clean_category(category_id)
        self.refresh(selected_category_id=category_id)
        self.library_changed.emit(True)
        return removed

    def delete_selected_category(self, confirm: bool = False) -> bool:
        self._require_unlocked()
        category_id = self._require_category()
        if confirm:
            answer = QMessageBox.question(
                self,
                "Delete category",
                "Delete this category and all messages stored in it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return False
        self.services.library.delete_category(category_id)
        self.refresh()
        self.library_changed.emit(True)
        return True

    def add_message(self, content: str) -> int:
        self._require_unlocked()
        category_id = self._require_category()
        message_id = self.services.library.add_message(category_id, content)
        self.refresh_messages(selected_message_id=message_id)
        self._refresh_category_label(category_id)
        self.library_changed.emit(False)
        return message_id

    def update_selected_message(self, content: str) -> None:
        self._require_unlocked()
        message_id = self._require_message()
        category_id = self._require_category()
        self.services.library.update_message(message_id, content)
        self.refresh_messages(selected_message_id=message_id)
        self._refresh_category_label(category_id)
        self.library_changed.emit(False)

    def delete_selected_message(self, confirm: bool = False) -> bool:
        self._require_unlocked()
        message_id = self._require_message()
        category_id = self._require_category()
        if confirm:
            answer = QMessageBox.question(
                self,
                "Remove message",
                "Remove the selected message?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer is not QMessageBox.StandardButton.Yes:
                return False
        self.services.library.delete_message(message_id)
        self.refresh_messages()
        self._refresh_category_label(category_id)
        self.library_changed.emit(False)
        return True

    def import_file(self, path: str | Path) -> ImportReport:
        self._require_unlocked()
        category_id = self._require_category()
        report = self.services.message_library.import_file(category_id, path)
        self.refresh_messages()
        self._refresh_category_label(category_id)
        self.library_changed.emit(False)
        return report

    def export_file(self, path: str | Path) -> None:
        category_id = self._require_category()
        self.services.message_library.export_file(category_id, path)

    def refresh_messages(self, selected_message_id: int | None = None) -> None:
        self.message_list.clear()
        category_id = self.selected_category_id
        if category_id is None:
            self.message_count_label.setText("No category selected")
            self.message_empty.setVisible(True)
            return
        messages = self.services.library.list_messages(category_id)
        selected_item: QListWidgetItem | None = None
        for message in messages:
            content = str(message["content"])
            item = QListWidgetItem(content)
            item.setData(Qt.ItemDataRole.UserRole, int(message["id"]))
            estimated_lines = max(content.count("\n") + 1, (len(content) + 79) // 80)
            item.setSizeHint(QSize(0, min(180, max(42, estimated_lines * 22))))
            self.message_list.addItem(item)
            if int(message["id"]) == selected_message_id:
                selected_item = item
        if selected_item is not None:
            self.message_list.setCurrentItem(selected_item)
        self.message_count_label.setText(f"{len(messages)} messages")
        self.message_empty.setVisible(not messages)
        self._refresh_controls()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        category_panel = QFrame()
        category_panel.setObjectName("panel")
        category_panel.setMinimumWidth(300)
        category_layout = QVBoxLayout(category_panel)
        category_layout.setContentsMargins(18, 18, 18, 18)
        category_layout.setSpacing(10)

        category_header = QHBoxLayout()
        category_title = QLabel("Categories")
        category_title.setObjectName("panel-title")
        category_header.addWidget(category_title)
        category_header.addStretch(1)
        self.category_count_label = QLabel("0")
        self.category_count_label.setObjectName("muted")
        category_header.addWidget(self.category_count_label)
        category_layout.addLayout(category_header)

        self.category_list = QListWidget()
        self.category_list.setAccessibleName("Message categories")
        self.category_list.setAccessibleDescription(
            "Choose a category to view and manage its messages."
        )
        category_title.setBuddy(self.category_list)
        self.category_list.currentItemChanged.connect(self._on_category_changed)
        category_layout.addWidget(self.category_list, 1)

        category_buttons = QHBoxLayout()
        self.add_category_button = QPushButton("Add")
        self.add_category_button.setAccessibleName("Add message category")
        self.add_category_button.setObjectName("primary-button")
        self.add_category_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder)
        )
        self.add_category_button.clicked.connect(self._prompt_add_category)
        self.rename_category_button = QPushButton("Rename")
        self.rename_category_button.setAccessibleName("Rename selected category")
        self.rename_category_button.setObjectName("quiet-button")
        self.rename_category_button.clicked.connect(self._prompt_rename_category)
        category_buttons.addWidget(self.add_category_button)
        category_buttons.addWidget(self.rename_category_button)
        category_layout.addLayout(category_buttons)

        category_actions = QHBoxLayout()
        self.clean_category_button = QPushButton("Clean")
        self.clean_category_button.setAccessibleName("Remove all messages from selected category")
        self.clean_category_button.setObjectName("quiet-button")
        self.clean_category_button.clicked.connect(self._clean_category)
        self.delete_category_button = QPushButton("Delete")
        self.delete_category_button.setAccessibleName("Delete selected category")
        self.delete_category_button.setObjectName("danger-outline-button")
        self.delete_category_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        )
        self.delete_category_button.clicked.connect(self._delete_category)
        category_actions.addWidget(self.clean_category_button)
        category_actions.addWidget(self.delete_category_button)
        category_layout.addLayout(category_actions)

        message_panel = QFrame()
        message_panel.setObjectName("panel")
        message_layout = QVBoxLayout(message_panel)
        message_layout.setContentsMargins(18, 18, 18, 18)
        message_layout.setSpacing(10)

        message_header = QHBoxLayout()
        message_title = QLabel("Messages")
        message_title.setObjectName("panel-title")
        self.message_count_label = QLabel("No category selected")
        self.message_count_label.setAccessibleName("Message count")
        self.message_count_label.setObjectName("muted")
        message_header.addWidget(message_title)
        message_header.addStretch(1)
        message_header.addWidget(self.message_count_label)
        message_layout.addLayout(message_header)

        import_row = QHBoxLayout()
        self.import_button = QPushButton("Import TXT / CSV")
        self.import_button.setAccessibleName("Import messages from TXT or CSV")
        self.import_button.setObjectName("quiet-button")
        self.import_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown))
        self.import_button.clicked.connect(self._prompt_import)
        self.export_button = QPushButton("Export TXT / CSV")
        self.export_button.setAccessibleName("Export selected category as TXT or CSV")
        self.export_button.setObjectName("quiet-button")
        self.export_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
        self.export_button.clicked.connect(self._prompt_export)
        import_row.addWidget(self.import_button)
        import_row.addWidget(self.export_button)
        import_row.addStretch(1)
        message_layout.addLayout(import_row)

        self.message_list = QListWidget()
        self.message_list.setAccessibleName("Messages in selected category")
        self.message_list.setAccessibleDescription("Choose a message to edit or remove it.")
        message_title.setBuddy(self.message_list)
        self.message_list.setWordWrap(True)
        self.message_list.currentItemChanged.connect(self._refresh_controls)
        message_layout.addWidget(self.message_list, 1)

        self.message_empty = QLabel("Select a category or add your first message.")
        self.message_empty.setAccessibleName("Message list guidance")
        self.message_empty.setObjectName("muted")
        message_layout.addWidget(self.message_empty)
        self.status_label = QLabel("")
        self.status_label.setAccessibleName("Message library status")
        self.status_label.setObjectName("muted")
        message_layout.addWidget(self.status_label)

        message_buttons = QHBoxLayout()
        self.add_message_button = QPushButton("Add message")
        self.add_message_button.setAccessibleName("Add message to selected category")
        self.add_message_button.setObjectName("primary-button")
        self.add_message_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder)
        )
        self.add_message_button.clicked.connect(self._prompt_add_message)
        self.edit_message_button = QPushButton("Edit")
        self.edit_message_button.setAccessibleName("Edit selected message")
        self.edit_message_button.setObjectName("quiet-button")
        self.edit_message_button.clicked.connect(self._prompt_edit_message)
        self.delete_message_button = QPushButton("Remove")
        self.delete_message_button.setAccessibleName("Delete selected message")
        self.delete_message_button.setObjectName("danger-outline-button")
        self.delete_message_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        )
        self.delete_message_button.clicked.connect(self._delete_message)
        message_buttons.addWidget(self.add_message_button)
        message_buttons.addWidget(self.edit_message_button)
        message_buttons.addWidget(self.delete_message_button)
        message_buttons.addStretch(1)
        message_layout.addLayout(message_buttons)

        layout.addWidget(category_panel, 1)
        layout.addWidget(message_panel, 2)

    def _on_category_changed(self, *_args: object) -> None:
        self.refresh_messages()
        self._refresh_controls()

    def _refresh_category_label(self, category_id: int) -> None:
        for index in range(self.category_list.count()):
            item = self.category_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == category_id:
                category = next(
                    (
                        row
                        for row in self.services.library.list_categories()
                        if int(row["id"]) == category_id
                    ),
                    None,
                )
                if category is not None:
                    item.setText(f"{category['name']}  ·  {category['message_count']} messages")
                break

    def set_locked(self, locked: bool) -> None:
        self._locked = bool(locked)
        self._refresh_controls()

    def _require_unlocked(self) -> None:
        if self._locked:
            raise RuntimeError("Message library is locked while a simulation is active")

    def _refresh_controls(self, *_args: object) -> None:
        has_category = self.selected_category_id is not None
        has_message = self.selected_message_id is not None
        editable = not self._locked
        self.category_count_label.setText(str(self.category_list.count()))
        self.add_category_button.setEnabled(editable)
        self.rename_category_button.setEnabled(editable and has_category)
        self.clean_category_button.setEnabled(editable and has_category)
        self.delete_category_button.setEnabled(editable and has_category)
        self.add_message_button.setEnabled(editable and has_category)
        self.import_button.setEnabled(editable and has_category)
        self.export_button.setEnabled(has_category)
        self.edit_message_button.setEnabled(editable and has_message)
        self.delete_message_button.setEnabled(editable and has_message)

    def _require_category(self) -> int:
        category_id = self.selected_category_id
        if category_id is None:
            raise ValueError("Select a category first")
        return category_id

    def _require_message(self) -> int:
        message_id = self.selected_message_id
        if message_id is None:
            raise ValueError("Select a message first")
        return message_id

    def _prompt_add_category(self) -> None:
        name, accepted = QInputDialog.getText(self, "Add category", "Category name:")
        if accepted and name.strip():
            self._run_ui_action(lambda: self.add_category(name))

    def _prompt_rename_category(self) -> None:
        category_id = self.selected_category_id
        if category_id is None:
            return
        current = next(
            (
                str(item["name"])
                for item in self.services.library.list_categories()
                if int(item["id"]) == category_id
            ),
            "",
        )
        name, accepted = QInputDialog.getText(
            self,
            "Rename category",
            "New category name:",
            text=current,
        )
        if accepted and name.strip():
            self._run_ui_action(lambda: self.rename_selected_category(name))

    def _clean_category(self) -> None:
        self._run_ui_action(lambda: self.clean_selected_category(confirm=True))

    def _delete_category(self) -> None:
        self._run_ui_action(lambda: self.delete_selected_category(confirm=True))

    def _prompt_add_message(self) -> None:
        content, accepted = QInputDialog.getMultiLineText(
            self,
            "Add message",
            "Message text:",
        )
        if accepted:
            self._run_ui_action(lambda: self.add_message(content))

    def _prompt_edit_message(self) -> None:
        message_id = self.selected_message_id
        if message_id is None:
            return
        current = next(
            (
                str(item["content"])
                for item in self.services.library.list_messages(self._require_category())
                if int(item["id"]) == message_id
            ),
            "",
        )
        content, accepted = QInputDialog.getMultiLineText(
            self,
            "Edit message",
            "Message text:",
            current,
        )
        if accepted:
            self._run_ui_action(lambda: self.update_selected_message(content))

    def _delete_message(self) -> None:
        self._run_ui_action(lambda: self.delete_selected_message(confirm=True))

    def _prompt_import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import messages",
            "",
            "Message files (*.txt *.csv);;Text files (*.txt);;CSV files (*.csv)",
        )
        if not path:
            return
        try:
            report = self.import_file(path)
        except (OSError, ValueError, KeyError, sqlite3.Error, csv.Error) as exc:
            QMessageBox.warning(self, "Import failed", str(exc))
            return
        QMessageBox.information(self, "Import report", self._format_import_report(report))

    def _prompt_export(self) -> None:
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export messages",
            "messages.txt",
            "Text files (*.txt);;CSV files (*.csv)",
        )
        if not path:
            return
        self.status_label.clear()
        output_path = Path(path)
        if not output_path.suffix:
            output_path = output_path.with_suffix(".csv" if "CSV" in selected_filter else ".txt")
        self._run_ui_action(lambda: self._export_status(output_path))
        if self.status_label.text().startswith("Exported"):
            QMessageBox.information(self, "Export complete", self.status_label.text())

    def _run_ui_action(self, action) -> None:
        try:
            action()
        except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, csv.Error) as exc:
            QMessageBox.warning(self, "Message library", str(exc))

    def _format_import_report(self, report: ImportReport) -> str:
        summary = (
            f"Rows read: {report.rows_read}\n"
            f"Added: {report.added}\n"
            f"Duplicates skipped: {report.duplicates_skipped}\n"
            f"Blank rows: {report.blank_rows}\n"
            f"Invalid rows: {report.invalid_rows}"
        )
        if report.issues:
            details = "\n".join(
                f"Row {issue.row_number}: {issue.reason}" for issue in report.issues
            )
            summary = f"{summary}\n\nIssues:\n{details}"
        return summary

    def _export_status(self, path: Path) -> None:
        self.export_file(path)
        self.status_label.setText(f"Exported to {path}")
