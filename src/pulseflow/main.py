"""Desktop application entry point."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from pulseflow import __version__
from pulseflow.app.container import build_application_services, default_data_directory
from pulseflow.app.logging_config import configure_logging, install_exception_logging
from pulseflow.ui.main_window import MainWindow


def main() -> int:
    """Start the Qt application."""
    data_directory = default_data_directory()
    configure_logging(data_directory)
    install_exception_logging()
    logger = logging.getLogger("pulseflow")
    logger.info("PulseFlow starting")

    app = QApplication(sys.argv)
    app.setApplicationName("PulseFlow")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("PulseFlow")
    app.setStyle("Fusion")
    services = build_application_services(data_directory)
    window = MainWindow(services)
    window.show()
    try:
        return app.exec()
    finally:
        logger.info("PulseFlow stopped")


if __name__ == "__main__":
    raise SystemExit(main())
