"""Desktop application entry point."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from pulseflow.app.container import build_application_services
from pulseflow.ui.main_window import MainWindow


def main() -> int:
    """Start the Qt application."""
    app = QApplication(sys.argv)
    app.setApplicationName("PulseFlow")
    app.setOrganizationName("PulseFlow")
    app.setStyle("Fusion")
    services = build_application_services()
    window = MainWindow(services)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
