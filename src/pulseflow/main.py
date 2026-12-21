"""Desktop application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QLabel, QMainWindow


class MainWindow(QMainWindow):
    """Initial application shell; feature screens are added in later phases."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PulseFlow")
        self.resize(1100, 720)

        label = QLabel(
            "PulseFlow foundation is ready.\n"
            "Message Library and local simulation features are coming in the next phases."
        )
        label.setWordWrap(True)
        label.setStyleSheet("font-size: 18px; padding: 32px;")
        self.setCentralWidget(label)


def main() -> int:
    """Start the Qt application."""
    app = QApplication(sys.argv)
    app.setApplicationName("PulseFlow")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
