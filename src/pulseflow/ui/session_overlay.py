"""Always-on-top live-session status overlay."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)


class SessionOverlay(QWidget):
    """A compact, non-focus-stealing control surface for an active session."""

    emergency_stop_requested = Signal()
    delay_changed = Signal(int)

    def __init__(self) -> None:
        flags = Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setWindowTitle("PulseFlow live session")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
        self.setMinimumWidth(340)
        self.setStyleSheet(
            """
            QWidget { background: #18233f; color: #eff5ff; font-family: "Segoe UI"; }
            QFrame#session-overlay, QFrame#session-bubble {
                background: #18233f; border: 1px solid #32456d; border-radius: 14px;
            }
            QLabel#overlay-title { color: #ffffff; font-size: 15px; font-weight: 750; }
            QLabel { color: #c3d0e6; }
            QSpinBox {
                min-height: 18px; background: #243456; color: #ffffff; border: 1px solid #49618e;
                border-radius: 7px; padding: 6px 8px;
            }
            QSpinBox:focus { border: 2px solid #75e6da; padding: 5px 7px; }
            QSlider::groove:horizontal { height: 6px; background: #3b4e73; border-radius: 3px; }
            QSlider::handle:horizontal {
                width: 16px; margin: -5px 0; background: #75e6da; border-radius: 8px;
            }
            QPushButton {
                min-height: 18px; padding: 7px 10px; border-radius: 7px; font-weight: 700;
            }
            QPushButton#quiet-button {
                background: #253657; color: #dce7f7; border: 1px solid #40577d;
            }
            QPushButton#quiet-button:hover { background: #31466f; }
            QPushButton#danger-button {
                background: #d9445f; color: white; border: 1px solid #d9445f;
            }
            QPushButton#danger-button:hover { background: #bf344e; }
            """
        )

        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._panel = self._build_panel()
        self._bubble = self._build_bubble()
        self._stack.addWidget(self._panel)
        self._stack.addWidget(self._bubble)
        self.set_expanded(True)

    def _build_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("session-overlay")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("PulseFlow is sending")
        title.setObjectName("overlay-title")
        header.addWidget(title)
        header.addStretch(1)
        collapse_button = QPushButton("Bubble")
        collapse_button.setObjectName("quiet-button")
        collapse_button.setAccessibleName("Collapse session status to bubble")
        collapse_button.clicked.connect(lambda: self.set_expanded(False))
        header.addWidget(collapse_button)
        layout.addLayout(header)

        self.progress_label = QLabel("0 / 0 messages sent")
        self.progress_label.setAccessibleName("Session progress")
        layout.addWidget(self.progress_label)

        self.target_label = QLabel("Target window: —")
        self.target_label.setAccessibleName("Current target window")
        self.target_label.setWordWrap(True)
        layout.addWidget(self.target_label)

        self.message_label = QLabel("Sent message: waiting")
        self.message_label.setAccessibleName("Most recently sent message")
        self.message_label.setWordWrap(True)
        self.message_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.message_label)

        speed_row = QHBoxLayout()
        speed_label = QLabel("Send every")
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(1, 120)
        self.delay_spin.setSuffix(" sec")
        self.delay_spin.setAccessibleName("Live send delay in seconds")
        self.delay_spin.valueChanged.connect(self.delay_changed.emit)
        speed_row.addWidget(speed_label)
        speed_row.addWidget(self.delay_spin)
        speed_row.addStretch(1)
        layout.addLayout(speed_row)

        opacity_row = QHBoxLayout()
        opacity_label = QLabel("Transparency")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(35, 100)
        self.opacity_slider.setValue(92)
        self.opacity_slider.setAccessibleName("Session popup transparency")
        self.opacity_slider.valueChanged.connect(self._set_opacity)
        opacity_row.addWidget(opacity_label)
        opacity_row.addWidget(self.opacity_slider, 1)
        layout.addLayout(opacity_row)

        self.stop_button = QPushButton("Emergency stop")
        self.stop_button.setObjectName("danger-button")
        self.stop_button.setAccessibleName("Emergency stop live session")
        self.stop_button.clicked.connect(self.emergency_stop_requested.emit)
        layout.addWidget(self.stop_button)
        return panel

    def _build_bubble(self) -> QWidget:
        bubble = QFrame()
        bubble.setObjectName("session-bubble")
        layout = QHBoxLayout(bubble)
        layout.setContentsMargins(10, 8, 10, 8)
        status = QLabel("PulseFlow live")
        status.setObjectName("overlay-title")
        layout.addWidget(status)
        expand_button = QPushButton("Expand")
        expand_button.setObjectName("quiet-button")
        expand_button.setAccessibleName("Expand session status popup")
        expand_button.clicked.connect(lambda: self.set_expanded(True))
        layout.addWidget(expand_button)
        stop_button = QPushButton("Stop")
        stop_button.setObjectName("danger-button")
        stop_button.setAccessibleName("Emergency stop live session")
        stop_button.clicked.connect(self.emergency_stop_requested.emit)
        layout.addWidget(stop_button)
        return bubble

    def _set_opacity(self, value: int) -> None:
        self.setWindowOpacity(value / 100)

    def set_expanded(self, expanded: bool) -> None:
        self._stack.setCurrentWidget(self._panel if expanded else self._bubble)
        self.adjustSize()

    def set_progress(self, sent: int, total: int) -> None:
        self.progress_label.setText(f"{sent} / {total} messages sent")

    def set_target(self, number: int, total: int, title: str) -> None:
        self.target_label.setText(f"Target window {number} of {total}: {title}")

    def set_message(self, message: str | None) -> None:
        text = "Sent message: waiting" if message is None else f"Sent: {message}"
        self.message_label.setText(text)

    def set_delay(self, seconds: int) -> None:
        self.delay_spin.blockSignals(True)
        self.delay_spin.setValue(seconds)
        self.delay_spin.blockSignals(False)

    def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        """Closing the visible control is an explicit safety stop, not a hidden run."""
        self.emergency_stop_requested.emit()
        event.ignore()
