"""PulseFlow desktop shell for controlled category and sequence sessions."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStyle,
    QTabWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pulseflow import __version__
from pulseflow.adapters.desktop_input import CapturedTarget, WindowsDesktopInput
from pulseflow.app.container import ApplicationServices
from pulseflow.services.interval_scheduler import (
    IntervalMode,
    IntervalSchedule,
    IntervalScheduler,
)
from pulseflow.services.live_session import LiveSessionController
from pulseflow.ui.library_page import LibraryPage
from pulseflow.ui.sequence_page import SequencePage
from pulseflow.ui.session_overlay import SessionOverlay


class MainWindow(QMainWindow):
    """A three-workspace app for live sessions, message libraries, and sequences."""

    MINIMUM_INTERVAL_SECONDS = 1
    MAXIMUM_SESSION_MESSAGES = 30
    COMPACT_WIDTH = 860
    COMPACT_HEIGHT = 700
    DROPDOWN_VIEW_STYLESHEET = """
        QListView {
            background: #ffffff;
            color: #182033;
            border: 1px solid #aebbd0;
            border-radius: 6px;
            outline: 0;
            padding: 4px;
        }
        QListView::item {
            min-height: 28px;
            padding: 4px 8px;
            background: #ffffff;
            color: #182033;
            border-radius: 5px;
        }
        QListView::item:hover { background: #eff2fb; color: #182033; }
        QListView::item:selected { background: #4f46e5; color: #ffffff; }
        QScrollBar:vertical { width: 8px; background: #ffffff; margin: 4px 2px; }
        QScrollBar::handle:vertical { min-height: 24px; background: #b7c2d4; border-radius: 4px; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    """

    def __init__(self, services: ApplicationServices) -> None:
        super().__init__()
        self.services = services
        self.desktop_input = WindowsDesktopInput()
        self.targets: list[CapturedTarget] = []
        self._target_rotation_index = 0
        self.session: LiveSessionController | None = None
        self.interval_scheduler: IntervalScheduler | None = None
        icon_path = Path(__file__).resolve().parent.parent / "assets" / "snowflake.svg"
        self.app_icon = QIcon(str(icon_path))
        self.setWindowIcon(self.app_icon)
        app = QApplication.instance()
        if app is not None:
            app.setWindowIcon(self.app_icon)

        self.session_overlay = SessionOverlay()
        self.session_overlay.emergency_stop_requested.connect(self.stop_session)
        self.session_overlay.delay_changed.connect(self._set_live_delay)
        self.setWindowTitle("PulseFlow")
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
        self._build_ui()
        self.setFixedSize(self.COMPACT_WIDTH, self.COMPACT_HEIGHT)

        self.capture_timer = QTimer(self)
        self.capture_timer.setInterval(100)
        self.capture_timer.timeout.connect(self._poll_target_capture)
        self.capture_timeout_timer = QTimer(self)
        self.capture_timeout_timer.setSingleShot(True)
        self.capture_timeout_timer.setInterval(20_000)
        self.capture_timeout_timer.timeout.connect(self._cancel_target_capture)

        self.session_timer = QTimer(self)
        self.session_timer.setSingleShot(True)
        self.session_timer.timeout.connect(self._send_next_message)

        self.refresh_categories()
        self.refresh_sequences()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("app-root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header_surface = QFrame()
        header_surface.setObjectName("app-header")
        header = QHBoxLayout(header_surface)
        header.setContentsMargins(14, 12, 14, 12)
        header.setSpacing(10)
        brand_mark = QLabel("PF")
        brand_mark.setObjectName("brand-mark")
        brand_mark.setAccessibleName("PulseFlow snowflake logo")
        brand_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_mark.setPixmap(self.app_icon.pixmap(38, 38))
        header.addWidget(brand_mark)
        brand = QLabel("PulseFlow")
        brand.setObjectName("brand")
        subtitle = QLabel("CONTROLLED MESSAGE SENDER  ·  LOCAL & DELIBERATE")
        subtitle.setObjectName("brand-subtitle")
        title_group = QVBoxLayout()
        title_group.setSpacing(2)
        title_group.addWidget(brand)
        title_group.addWidget(subtitle)
        header.addLayout(title_group)
        header.addStretch(1)
        self.session_status = QLabel("Session stopped")
        self.session_status.setObjectName("session-status")
        self.session_status.setAccessibleName("Session status")
        header.addWidget(self.session_status)
        self.info_menu_button = QToolButton()
        self.info_menu_button.setObjectName("header-menu")
        self.info_menu_button.setText("•••")
        self.info_menu_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.info_menu_button.setAccessibleName("PulseFlow information and policies")
        self.info_menu_button.setToolTip("About, privacy, and developer information")
        self.info_menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        info_menu = QMenu(self.info_menu_button)
        info_menu.addAction("About PulseFlow", self._show_about)
        info_menu.addAction("Privacy & policy", self._show_privacy_policy)
        info_menu.addAction("About the developer", self._show_developer)
        self.info_menu_button.setMenu(info_menu)
        header.addWidget(self.info_menu_button)
        layout.addWidget(header_surface)

        self.tabs = QTabWidget()
        self.tabs.setAccessibleName("PulseFlow sections")
        self.live_page = QWidget()
        live_layout = QVBoxLayout(self.live_page)
        live_layout.setContentsMargins(2, 8, 2, 2)
        live_layout.setSpacing(8)

        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(18, 16, 18, 16)
        panel_layout.setSpacing(9)

        eyebrow = QLabel("LIVE SESSION")
        eyebrow.setObjectName("eyebrow")
        panel_layout.addWidget(eyebrow)
        heading = QLabel("Send with confidence")
        heading.setObjectName("page-title")
        description = QLabel(
            "Set a source, add the inputs you own, and let PulseFlow keep each send on track."
        )
        description.setObjectName("muted")
        panel_layout.addWidget(heading)
        panel_layout.addWidget(description)

        source_label = QLabel("Message source")
        source_label.setObjectName("field-label")
        self.source_mode_combo = QComboBox()
        self.source_mode_combo.addItem("Random category", "category")
        self.source_mode_combo.addItem("Saved sequence", "sequence")
        self._configure_dropdown(self.source_mode_combo)
        self.source_mode_combo.setAccessibleName("Message source mode")
        source_label.setBuddy(self.source_mode_combo)
        self.source_mode_combo.currentIndexChanged.connect(self._on_source_mode_changed)
        panel_layout.addWidget(source_label)
        panel_layout.addWidget(self.source_mode_combo)

        self.category_label = QLabel("Message category")
        self.category_label.setObjectName("field-label")
        self.category_combo = QComboBox()
        self._configure_dropdown(self.category_combo)
        self.category_combo.setAccessibleName("Message category")
        self.category_label.setBuddy(self.category_combo)
        self.category_combo.setMinimumHeight(38)
        panel_layout.addWidget(self.category_label)
        panel_layout.addWidget(self.category_combo)

        self.sequence_label = QLabel("Saved sequence")
        self.sequence_label.setObjectName("field-label")
        self.sequence_combo = QComboBox()
        self._configure_dropdown(self.sequence_combo)
        self.sequence_combo.setAccessibleName("Saved message sequence")
        self.sequence_label.setBuddy(self.sequence_combo)
        self.sequence_combo.setMinimumHeight(38)
        panel_layout.addWidget(self.sequence_label)
        panel_layout.addWidget(self.sequence_combo)
        self.sequence_hint_label = QLabel(
            "No saved sequences yet. Create one in the Sequences workspace."
        )
        self.sequence_hint_label.setObjectName("muted")
        self.sequence_hint_label.setWordWrap(True)
        panel_layout.addWidget(self.sequence_hint_label)

        target_header = QHBoxLayout()
        target_label = QLabel("Target inputs · sequential rotation")
        target_label.setObjectName("field-label")
        target_header.addWidget(target_label)
        target_header.addStretch(1)
        self.capture_target_button = QPushButton("+ Add target")
        self.capture_target_button.setObjectName("quiet-button")
        self.capture_target_button.setAccessibleName("Add target comment input box")
        target_label.setBuddy(self.capture_target_button)
        self.capture_target_button.clicked.connect(self._begin_target_capture)
        self.capture_target_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogNewFolder)
        )
        target_header.addWidget(self.capture_target_button)
        panel_layout.addLayout(target_header)

        self.target_description = QLabel(
            "No targets selected. Add one or more input boxes. Targets are used in capture order."
        )
        self.target_description.setWordWrap(True)
        self.target_description.setAccessibleName("Captured target inputs")
        self.target_description.setObjectName("muted")
        self.target_description.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        panel_layout.addWidget(self.target_description)

        target_list_row = QHBoxLayout()
        self.target_list = QListWidget()
        self.target_list.setAccessibleName("Captured target input list")
        self.target_list.setAccessibleDescription(
            "Messages rotate through these targets sequentially, one target at a time."
        )
        self.target_list.setMaximumHeight(96)
        self.target_list.currentRowChanged.connect(self._refresh_target_controls)
        self.remove_target_button = QPushButton("Remove selected")
        self.remove_target_button.setObjectName("danger-outline-button")
        self.remove_target_button.setAccessibleName("Remove selected target input")
        self.remove_target_button.clicked.connect(self._remove_selected_target)
        self.remove_target_button.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
        )
        target_list_row.addWidget(self.target_list, 1)
        target_list_row.addWidget(self.remove_target_button)
        panel_layout.addLayout(target_list_row)

        settings = QHBoxLayout()

        interval_mode_group = QVBoxLayout()
        interval_mode_label = QLabel("Interval mode")
        interval_mode_label.setObjectName("field-label")
        self.interval_mode_combo = QComboBox()
        self.interval_mode_combo.addItem("Fixed", IntervalMode.FIXED.value)
        self.interval_mode_combo.addItem("Random range", IntervalMode.RANDOM.value)
        self._configure_dropdown(self.interval_mode_combo)
        self.interval_mode_combo.setAccessibleName("Message interval mode")
        interval_mode_label.setBuddy(self.interval_mode_combo)
        self.interval_mode_combo.currentIndexChanged.connect(self._on_interval_mode_changed)
        interval_mode_group.addWidget(interval_mode_label)
        interval_mode_group.addWidget(self.interval_mode_combo)

        self.fixed_delay_widget = QWidget()
        delay_group = QVBoxLayout(self.fixed_delay_widget)
        delay_group.setContentsMargins(0, 0, 0, 0)
        delay_label = QLabel("Fixed delay")
        delay_label.setObjectName("field-label")
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(self.MINIMUM_INTERVAL_SECONDS, 120)
        self.delay_spin.setValue(20)
        self.delay_spin.setSuffix(" seconds")
        self.delay_spin.setAccessibleName("Fixed delay between messages in seconds")
        delay_label.setBuddy(self.delay_spin)
        delay_group.addWidget(delay_label)
        delay_group.addWidget(self.delay_spin)

        self.random_interval_widget = QWidget()
        random_layout = QVBoxLayout(self.random_interval_widget)
        random_layout.setContentsMargins(0, 0, 0, 0)
        random_label = QLabel("Random delay range")
        random_label.setObjectName("field-label")
        random_row = QHBoxLayout()
        self.minimum_delay_spin = QSpinBox()
        self.minimum_delay_spin.setRange(self.MINIMUM_INTERVAL_SECONDS, 120)
        self.minimum_delay_spin.setValue(10)
        self.minimum_delay_spin.setSuffix(" sec min")
        self.minimum_delay_spin.setAccessibleName("Minimum randomized interval in seconds")
        self.maximum_delay_spin = QSpinBox()
        self.maximum_delay_spin.setRange(self.MINIMUM_INTERVAL_SECONDS, 120)
        self.maximum_delay_spin.setValue(30)
        self.maximum_delay_spin.setSuffix(" sec max")
        self.maximum_delay_spin.setAccessibleName("Maximum randomized interval in seconds")
        self.minimum_delay_spin.valueChanged.connect(self._on_minimum_delay_changed)
        self.maximum_delay_spin.valueChanged.connect(self._on_maximum_delay_changed)
        random_row.addWidget(self.minimum_delay_spin)
        random_row.addWidget(self.maximum_delay_spin)
        random_label.setBuddy(self.minimum_delay_spin)
        random_layout.addWidget(random_label)
        random_layout.addLayout(random_row)

        limit_group = QVBoxLayout()
        limit_label = QLabel("Maximum messages per session")
        limit_label.setObjectName("field-label")
        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, self.MAXIMUM_SESSION_MESSAGES)
        self.limit_spin.setValue(10)
        self.limit_spin.setAccessibleName("Maximum messages per session")
        limit_label.setBuddy(self.limit_spin)
        limit_group.addWidget(limit_label)
        limit_group.addWidget(self.limit_spin)
        settings.addLayout(interval_mode_group)
        settings.addSpacing(16)
        settings.addWidget(self.fixed_delay_widget)
        settings.addWidget(self.random_interval_widget)
        settings.addSpacing(16)
        settings.addLayout(limit_group)
        settings.addStretch(1)
        panel_layout.addLayout(settings)

        actions = QHBoxLayout()
        self.start_button = QPushButton("Start session  →")
        self.start_button.setObjectName("primary-button")
        self.start_button.setAccessibleName("Start message session")
        self.start_button.clicked.connect(self.start_session)
        self.start_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("danger-button")
        self.stop_button.setAccessibleName("Stop live message session")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_session)
        self.stop_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaStop))
        actions.addWidget(self.start_button)
        actions.addWidget(self.stop_button)
        actions.addStretch(1)
        panel_layout.addLayout(actions)

        self.activity_label = QLabel("0 messages sent")
        self.activity_label.setObjectName("muted")
        self.activity_label.setAccessibleName("Messages sent in current session")
        panel_layout.addWidget(self.activity_label)
        live_layout.addWidget(panel)

        self.library_page = LibraryPage(self.services)
        self.sequence_page = SequencePage(self.services)
        self.sequence_page.sequences_changed.connect(self.refresh_sequences)
        self.library_page.library_changed.connect(self._on_library_changed)
        self.tabs.addTab(self.live_page, "Live Session")
        self.tabs.addTab(self.library_page, "Message Library")
        self.tabs.addTab(self.sequence_page, "Sequences")
        self.tabs.setTabIcon(0, self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.tabs.setTabIcon(1, self.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon))
        self.tabs.setTabIcon(
            2, self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView)
        )
        layout.addWidget(self.tabs, 1)
        self._on_source_mode_changed()

        self.setCentralWidget(root)
        self.setStyleSheet(
            """
            QMainWindow, QWidget#app-root {
                background: #f6f7fb; color: #182033; font-family: "Segoe UI";
            }
            QFrame#app-header {
                background: #18233f;
                border: 1px solid #243456;
                border-radius: 16px;
            }
            QLabel#brand-mark {
                min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px;
                background: transparent; border: 0;
            }
            QLabel#brand { color: #ffffff; font-size: 22px; font-weight: 750; }
            QLabel#brand-subtitle {
                color: #a9b8d4; font-size: 10px; font-weight: 650; letter-spacing: 1px;
            }
            QLabel#page-title { color: #18233f; font-size: 24px; font-weight: 750; }
            QLabel#panel-title { color: #18233f; font-size: 17px; font-weight: 700; }
            QLabel#eyebrow {
                color: #4f46e5; font-size: 10px; font-weight: 750; letter-spacing: 1.4px;
            }
            QLabel#muted { color: #65718a; }
            QLabel#field-label { color: #34415b; font-size: 12px; font-weight: 700; }
            QLabel#session-status {
                background: #e8eefb; color: #38517d; border: 1px solid #d7e1f4;
                border-radius: 12px; padding: 7px 11px; font-weight: 700;
            }
            QToolButton#header-menu {
                min-width: 30px; min-height: 30px; background: #26375a; border: 1px solid #40557d;
                border-radius: 9px;
            }
            QToolButton#header-menu:hover { background: #334970; }
            QMenu { background: #ffffff; color: #182033; border: 1px solid #d8dfeb; padding: 5px; }
            QMenu::item { padding: 8px 24px 8px 12px; border-radius: 6px; }
            QMenu::item:selected { background: #e8e7ff; color: #302e75; }
            QFrame#panel {
                background: #ffffff; border: 1px solid #e3e8f1; border-radius: 14px;
            }
            QFrame#editor-panel {
                background: #f5f7ff; border: 1px solid #dfe5f4; border-radius: 10px;
            }
            QComboBox, QSpinBox {
                min-height: 20px; background: #fbfcff; border: 1px solid #d8dfeb;
                color: #182033; padding: 7px 10px; border-radius: 8px;
                selection-background-color: #4f46e5;
            }
            QComboBox:hover, QSpinBox:hover { border-color: #9aa8c2; background: #ffffff; }
            QComboBox:focus, QSpinBox:focus { border: 2px solid #6366f1; padding: 6px 9px; }
            QComboBox::drop-down { border: 0; width: 28px; }
            QComboBox QAbstractItemView {
                background: #ffffff; border: 1px solid #d8dfeb; selection-background-color: #e8e7ff;
                selection-color: #302e75; outline: 0;
            }
            QListWidget {
                background: #fbfcff; color: #182033;
                border: 1px solid #e0e6f0; border-radius: 10px;
                padding: 5px; outline: 0;
                selection-background-color: #dceaf8; selection-color: #17324d;
            }
            QListWidget::item {
                color: #182033; border-radius: 7px; padding: 7px 9px; margin: 2px;
            }
            QListWidget::item:hover { background: #edf3f9; color: #182033; }
            QListWidget::item:selected {
                background: #dceaf8; color: #17324d; font-weight: 650;
            }
            QListWidget::item:selected:hover { background: #d3e4f4; color: #17324d; }
            QPushButton {
                min-height: 20px; padding: 8px 14px; border-radius: 8px; font-weight: 700;
                background: #eef1f7; color: #33415c; border: 1px solid transparent;
            }
            QPushButton:hover { background: #e1e7f2; color: #17213a; }
            QPushButton:pressed { background: #d5ddeb; }
            QPushButton#primary-button {
                background: #4f46e5; color: white; border: 1px solid #4f46e5;
            }
            QPushButton#primary-button:hover { background: #4338ca; border-color: #4338ca; }
            QPushButton#quiet-button {
                background: #ffffff; color: #46536c; border: 1px solid #d8dfeb;
            }
            QPushButton#quiet-button:hover { background: #f3f5fb; border-color: #aebbd0; }
            QPushButton#danger-button {
                background: #d9445f; color: white; border: 1px solid #d9445f;
            }
            QPushButton#danger-button:hover { background: #bf344e; border-color: #bf344e; }
            QPushButton#danger-outline-button {
                background: #fff7f8; color: #c53751; border: 1px solid #f0bdc8;
            }
            QPushButton#danger-outline-button:hover { background: #fdebed; border-color: #db7185; }
            QPushButton:disabled { color: #9aa5b7; background: #f0f2f6; border-color: #e4e7ee; }
            QTabWidget::pane {
                top: -1px; border: 1px solid #e2e7f0; background: #ffffff; border-radius: 12px;
            }
            QTabBar::tab {
                min-width: 110px; padding: 8px 12px; margin-right: 3px; background: #e9edf5;
                color: #68748b; border: 1px solid transparent; border-top-left-radius: 9px;
                border-top-right-radius: 9px;
                font-weight: 650;
            }
            QTabBar::tab:hover { background: #e0e6f1; color: #31405c; }
            QTabBar::tab:selected {
                background: #ffffff; color: #4f46e5; border-color: #e2e7f0;
                border-bottom-color: #ffffff;
            }
            QCheckBox { spacing: 7px; color: #42516b; }
            QCheckBox::indicator {
                width: 16px; height: 16px; border: 1px solid #bdc8d9; border-radius: 5px;
                background: #ffffff;
            }
            QCheckBox::indicator:checked { background: #4f46e5; border-color: #4f46e5; }
            QSlider::groove:horizontal { height: 6px; background: #dce3ef; border-radius: 3px; }
            QSlider::handle:horizontal {
                width: 16px; margin: -5px 0; background: #4f46e5; border-radius: 8px;
            }
            QScrollBar:vertical { width: 10px; background: transparent; margin: 4px; }
            QScrollBar::handle:vertical {
                min-height: 28px; background: #c4ccda; border-radius: 5px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QMessageBox { background: #ffffff; }
            *:focus { outline: 2px solid #7c7ff4; outline-offset: 1px; }
            """
        )

    def refresh_categories(self, selected_category_id: int | None = None) -> None:
        """Refresh the session category list while preserving its selection."""
        selected_id = (
            selected_category_id
            if selected_category_id is not None
            else self.category_combo.currentData()
        )
        self.category_combo.clear()
        for category in self.services.library.list_categories():
            category_id = int(category["id"])
            self.category_combo.addItem(str(category["name"]), category_id)
        if selected_id is not None:
            index = self.category_combo.findData(selected_id)
            if index >= 0:
                self.category_combo.setCurrentIndex(index)
        self._update_dropdown_visible_items(self.category_combo)

    def _configure_dropdown(self, combo: QComboBox) -> None:
        """Keep popup options readable instead of inheriting platform dark list styles."""
        combo.view().setStyleSheet(self.DROPDOWN_VIEW_STYLESHEET)
        combo.model().rowsInserted.connect(
            lambda *_args, target=combo: self._update_dropdown_visible_items(target)
        )
        combo.model().rowsRemoved.connect(
            lambda *_args, target=combo: self._update_dropdown_visible_items(target)
        )
        self._update_dropdown_visible_items(combo)

    @staticmethod
    def _update_dropdown_visible_items(combo: QComboBox) -> None:
        """Avoid a platform popup frame reserving empty dark rows below choices."""
        combo.setMaxVisibleItems(max(1, min(combo.count(), 8)))

    def refresh_sequences(self, selected_sequence_id: int | None = None) -> None:
        """Refresh the saved-sequence selector while preserving its selection."""
        selected_id = (
            selected_sequence_id
            if selected_sequence_id is not None
            else self.sequence_combo.currentData()
        )
        self.sequence_combo.clear()
        for sequence in self.services.sequences.list_sequences():
            if int(sequence["step_count"]) == 0:
                continue
            self.sequence_combo.addItem(str(sequence["name"]), int(sequence["id"]))
        if selected_id is not None:
            index = self.sequence_combo.findData(selected_id)
            if index >= 0:
                self.sequence_combo.setCurrentIndex(index)
        self._update_dropdown_visible_items(self.sequence_combo)
        self.sequence_hint_label.setVisible(
            self.source_mode_combo.currentData() == "sequence" and self.sequence_combo.count() == 0
        )

    def _on_source_mode_changed(self, *_args: object) -> None:
        use_sequence = self.source_mode_combo.currentData() == "sequence"
        self.category_label.setVisible(not use_sequence)
        self.category_combo.setVisible(not use_sequence)
        self.sequence_label.setVisible(use_sequence)
        self.sequence_combo.setVisible(use_sequence)
        if hasattr(self, "sequence_hint_label"):
            self.sequence_hint_label.setVisible(use_sequence and self.sequence_combo.count() == 0)

    def _on_interval_mode_changed(self, *_args: object) -> None:
        random_mode = self.interval_mode_combo.currentData() == IntervalMode.RANDOM.value
        self.fixed_delay_widget.setVisible(not random_mode)
        self.random_interval_widget.setVisible(random_mode)

    def _on_minimum_delay_changed(self, value: int) -> None:
        self.maximum_delay_spin.setMinimum(value)

    def _on_maximum_delay_changed(self, value: int) -> None:
        self.minimum_delay_spin.setMaximum(value)

    def _build_interval_schedule(self) -> IntervalSchedule:
        if self.interval_mode_combo.currentData() == IntervalMode.RANDOM.value:
            return IntervalSchedule(
                mode=IntervalMode.RANDOM,
                minimum_seconds=self.minimum_delay_spin.value(),
                maximum_seconds=self.maximum_delay_spin.value(),
            )
        delay = self.delay_spin.value()
        return IntervalSchedule(
            mode=IntervalMode.FIXED,
            minimum_seconds=delay,
            maximum_seconds=delay,
        )

    def _on_library_changed(self, categories_changed: bool) -> None:
        selected_id = self.library_page.selected_category_id if categories_changed else None
        self.refresh_categories(selected_id)
        self.sequence_page.refresh_categories()
        self.sequence_page.refresh_sequences()
        self.refresh_sequences()

    def _begin_target_capture(self) -> None:
        if self.session is not None and self.session.active:
            return
        if self.session_timer.isActive():
            return
        try:
            self.desktop_input.begin_capture()
        except Exception as exc:
            QApplication.beep()
            QMessageBox.warning(self, "Target capture unavailable", str(exc))
            return
        self.target_description.setText(
            "Waiting for your next click. PulseFlow is minimised; click inside the input box "
            "you want to add. Existing targets will be kept."
        )
        self.capture_target_button.setEnabled(False)
        self.target_list.setEnabled(False)
        self.remove_target_button.setEnabled(False)
        self.showMinimized()
        self.capture_timer.start()
        self.capture_timeout_timer.start()

    def _cancel_target_capture(self) -> None:
        self.capture_timer.stop()
        self.desktop_input.cancel_capture()
        self.capture_target_button.setEnabled(True)
        self.target_list.setEnabled(True)
        self._update_target_description("Target capture timed out. Existing targets were kept.")
        self._refresh_target_controls()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _poll_target_capture(self) -> None:
        target = self.desktop_input.poll_captured_target()
        if target is None:
            return
        self.capture_timer.stop()
        self.capture_timeout_timer.stop()
        self.capture_target_button.setEnabled(True)
        self.target_list.setEnabled(True)
        if any(
            existing.window_handle == target.window_handle
            and existing.x == target.x
            and existing.y == target.y
            for existing in self.targets
        ):
            self._show_error("That exact input target is already in the list.")
        else:
            self.targets.append(target)
            self._refresh_target_list(len(self.targets) - 1)
        self._update_target_description()
        self._refresh_target_controls()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _refresh_target_list(self, selected_index: int | None = None) -> None:
        self.target_list.clear()
        for index, target in enumerate(self.targets, start=1):
            item = QListWidgetItem(
                f"{index}. {target.window_title}  ·  input at {target.x}, {target.y}"
            )
            self.target_list.addItem(item)
        if selected_index is not None and 0 <= selected_index < self.target_list.count():
            self.target_list.setCurrentRow(selected_index)
        elif self.target_list.count():
            self.target_list.setCurrentRow(0)
        self._refresh_target_controls()

    def _update_target_description(self, prefix: str | None = None) -> None:
        if not self.targets:
            description = "No targets selected. Add one or more input boxes."
        elif len(self.targets) == 1:
            description = "1 target captured. Messages will be sent to this input."
        else:
            description = (
                f"{len(self.targets)} targets captured. Messages rotate through them "
                "sequentially, one message at a time."
            )
        if prefix:
            description = f"{prefix} {description}"
        self.target_description.setText(description)

    def _refresh_target_controls(self, *_args: object) -> None:
        editable = self.session is None or not self.session.active
        self.remove_target_button.setEnabled(editable and self.target_list.currentRow() >= 0)
        self.target_list.setEnabled(editable)

    def _remove_selected_target(self) -> None:
        if self.session is not None and self.session.active:
            return
        row = self.target_list.currentRow()
        if row < 0:
            return
        self.targets.pop(row)
        self._target_rotation_index = 0
        self._refresh_target_list(min(row, len(self.targets) - 1) if self.targets else None)
        self._update_target_description()

    def _send_to_next_target(self, text: str) -> None:
        if not self.targets:
            raise RuntimeError("No target inputs are configured")
        target = self.targets[self._target_rotation_index]
        self.session_overlay.set_target(
            self._target_rotation_index + 1, len(self.targets), target.window_title
        )
        # The overlay is intentionally topmost, so hide it during the actual
        # click to ensure it cannot cover a captured input beneath it.
        overlay_visible = self.session_overlay.isVisible()
        if overlay_visible:
            self.session_overlay.hide()
            QApplication.processEvents()
        try:
            self.desktop_input.send_text(target, text)
        finally:
            if overlay_visible and self.session is not None and self.session.active:
                self.session_overlay.show()
                self.session_overlay.raise_()
        self._target_rotation_index = (self._target_rotation_index + 1) % len(self.targets)

    def start_session(self) -> None:
        if (
            self.source_mode_combo.currentData() == "category"
            and self.category_combo.currentData() is None
        ):
            self._show_error("Create or select a category containing messages first.")
            return
        if (
            self.source_mode_combo.currentData() == "sequence"
            and self.sequence_combo.currentData() is None
        ):
            self._show_error("Create a sequence with at least one step first.")
            return
        if not self.targets:
            self._show_error("Add at least one target input box first.")
            return

        try:
            self.interval_scheduler = IntervalScheduler(self._build_interval_schedule())
            self._target_rotation_index = 0
            self.session = LiveSessionController(
                self.services.library,
                self._send_to_next_target,
                max_messages=self.limit_spin.value(),
            )
            if self.source_mode_combo.currentData() == "sequence":
                sequence_id = self.sequence_combo.currentData()
                if sequence_id is None:
                    raise ValueError("Create a sequence with at least one step first.")
                self.session.start_sequence(self.services.sequences.get_steps(int(sequence_id)))
            else:
                category_id = self.category_combo.currentData()
                if category_id is None:
                    raise ValueError("Create or select a category containing messages first.")
                self.session.start(int(category_id))
        except Exception as exc:
            self._show_error(str(exc))
            self.stop_session()
            return

        if self.session is not None and self.session.active:
            self._set_session_running_ui()
            self._show_session_overlay()
            self._send_next_message()

    def _set_session_running_ui(self) -> None:
        self.session_status.setText("Session active")
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.capture_target_button.setEnabled(False)
        self.target_list.setEnabled(False)
        self.remove_target_button.setEnabled(False)
        self.source_mode_combo.setEnabled(False)
        self.category_combo.setEnabled(False)
        self.sequence_combo.setEnabled(False)
        self.interval_mode_combo.setEnabled(False)
        self.delay_spin.setEnabled(False)
        self.minimum_delay_spin.setEnabled(False)
        self.maximum_delay_spin.setEnabled(False)
        self.limit_spin.setEnabled(False)
        self.library_page.set_locked(True)
        self.sequence_page.set_locked(True)

    def _show_session_overlay(self) -> None:
        if self.session is None:
            return
        self.session_overlay.set_expanded(True)
        self.session_overlay.set_progress(self.session.sent_count, self.limit_spin.value())
        self.session_overlay.set_message(None)
        self.session_overlay.set_delay(self._build_interval_schedule().minimum_seconds)
        self.showMinimized()
        self.session_overlay.show()
        self.session_overlay.raise_()

    def _set_live_delay(self, seconds: int) -> None:
        """Use an overlay speed change for all remaining sends in this session."""
        if self.session is None or not self.session.active:
            return
        self.interval_mode_combo.setCurrentIndex(
            self.interval_mode_combo.findData(IntervalMode.FIXED.value)
        )
        self.delay_spin.setValue(seconds)
        self.interval_scheduler = IntervalScheduler(
            IntervalSchedule(
                mode=IntervalMode.FIXED,
                minimum_seconds=seconds,
                maximum_seconds=seconds,
            )
        )
        self.session_overlay.set_delay(seconds)
        if self.session_timer.isActive():
            self.session_timer.start(seconds * 1000)

    def _send_next_message(self) -> None:
        if self.session is None or not self.session.active:
            self.stop_session()
            return
        try:
            sent = self.session.send_next()
        except Exception as exc:
            self._show_error(str(exc))
            self.stop_session()
            return
        self.activity_label.setText(f"{self.session.sent_count} messages sent")
        self.session_overlay.set_progress(self.session.sent_count, self.limit_spin.value())
        self.session_overlay.set_message(sent)
        if sent is None or not self.session.active:
            sequence_complete = self.session.sequence_complete
            reached_limit = self.session.sent_count >= self.limit_spin.value()
            self.stop_session()
            if sequence_complete:
                self.session_status.setText("Sequence complete")
            elif reached_limit:
                self.session_status.setText("Session limit reached")
            return
        if self.interval_scheduler is not None:
            next_delay = self.interval_scheduler.next_delay_seconds()
            self.session_overlay.set_delay(next_delay)
            self.session_timer.start(next_delay * 1000)

    def stop_session(self) -> None:
        self.session_timer.stop()
        if self.session is not None:
            self.session.stop()
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.capture_target_button.setEnabled(True)
        self.target_list.setEnabled(True)
        self._refresh_target_controls()
        self.source_mode_combo.setEnabled(True)
        self.category_combo.setEnabled(True)
        self.sequence_combo.setEnabled(True)
        self.interval_mode_combo.setEnabled(True)
        self.delay_spin.setEnabled(True)
        self.minimum_delay_spin.setEnabled(True)
        self.maximum_delay_spin.setEnabled(True)
        self.limit_spin.setEnabled(True)
        self.interval_scheduler = None
        self.session_overlay.hide()
        self.library_page.set_locked(False)
        self.sequence_page.set_locked(False)
        if self.session_status.text() != "Session limit reached":
            self.session_status.setText("Session stopped")
        if not self.isVisible() or self.isMinimized():
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _show_information_dialog(self, title: str, heading: str, body: str) -> None:
        """Show compact local product information without leaving the app."""
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        dialog.setFixedWidth(460)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        title_label = QLabel(heading)
        title_label.setObjectName("dialog-title")
        layout.addWidget(title_label)
        content = QTextBrowser()
        content.setOpenExternalLinks(True)
        content.setFrameShape(QTextBrowser.Shape.NoFrame)
        content.setHtml(body)
        content.setMinimumHeight(150)
        layout.addWidget(content)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()

    def _show_about(self) -> None:
        self._show_information_dialog(
            "About PulseFlow",
            "PulseFlow",
            f"<p><b>Version {__version__} · First release</b></p>"
            "<p>A local-first Windows desktop tool for deliberate, reusable message workflows.</p>"
            "<p>Build message libraries, create reusable sequences, and send to desktop input "
            "fields that you explicitly select.</p>"
            "<p>Messages, settings, and captured target details are stored locally "
            "on your device.</p>",
        )

    def _show_privacy_policy(self) -> None:
        self._show_information_dialog(
            "Privacy & policy",
            "Privacy & policy",
            "<p><b>No data collection or telemetry.</b> PulseFlow does not send personal "
            "information, usage analytics, browsing history, passwords, cookies, access tokens, "
            "or incoming messages to the developer or to PulseFlow servers.</p>"
            "<p><b>Local storage.</b> Your message library, settings, captured target details, "
            "and diagnostic logs are stored on your device. PulseFlow has no account system, "
            "cloud synchronisation, or background telemetry.</p>"
            "<p>When you start a session, the messages you choose are entered into the desktop "
            "destination you selected. That is the purpose of the app, not "
            "background collection.</p>"
            "<p>Use the app only with accounts and destinations you own or are "
            "authorised to operate.</p>",
        )

    def _show_developer(self) -> None:
        self._show_information_dialog(
            "About the developer",
            "Built by Lawrence Phuka Chikapa",
            "<p><b>Lawrence Phuka Chikapa</b> is a Malawi-based IT professional and software "
            "developer focused on building practical digital tools, desktop applications, "
            "and systems that solve real operational problems.</p>"
            "<p>His work brings together software development, IT operations, product design, "
            "and hands-on technical support.</p>"
            "<p><b>Country:</b> Malawi</p>"
            '<p><b>Website:</b> <a href="https://lawreay.github.io/portfolio/">'
            "lawreay.github.io/portfolio</a></p>"
            '<p><b>GitHub:</b> <a href="https://github.com/lawreay">github.com/lawreay</a></p>',
        )

    def _show_error(self, message: str) -> None:
        QApplication.beep()
        QMessageBox.warning(self, "PulseFlow", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.capture_timer.stop()
        self.capture_timeout_timer.stop()
        self.desktop_input.cancel_capture()
        self.session_overlay.hide()
        self.stop_session()
        super().closeEvent(event)
