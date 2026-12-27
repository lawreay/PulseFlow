"""File-based application logging for local diagnostics."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

_LOGGER_NAME = "pulseflow"
_MAX_LOG_BYTES = 1_048_576
_BACKUP_COUNT = 3


def configure_logging(data_directory: Path | str) -> Path:
    """Configure a small rotating UTF-8 log in the user's application data folder.

    Repeated calls replace the handler managed by PulseFlow instead of duplicating
    log output. The caller remains responsible for logging useful, non-sensitive
    diagnostic messages.
    """
    log_directory = Path(data_directory) / "logs"
    log_path = log_directory / "pulseflow.log"

    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    for existing in tuple(logger.handlers):
        if getattr(existing, "_pulseflow_managed", False):
            logger.removeHandler(existing)
            existing.close()

    try:
        log_directory.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = RotatingFileHandler(
            log_path,
            maxBytes=_MAX_LOG_BYTES,
            backupCount=_BACKUP_COUNT,
            encoding="utf-8",
            delay=True,
        )
    except OSError as error:
        # Diagnostics must never prevent the desktop application from starting.
        handler = logging.StreamHandler(sys.stderr)
        handler.setLevel(logging.INFO)
        handler.setFormatter(
            logging.Formatter("%(levelname)s %(name)s: %(message)s")
        )
        handler._pulseflow_managed = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
        logger.warning("File logging unavailable; using stderr: %s", error)
        return log_path
    handler.setLevel(logging.INFO)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    handler._pulseflow_managed = True  # type: ignore[attr-defined]
    logger.addHandler(handler)
    return log_path


def install_exception_logging() -> None:
    """Write uncaught Python exceptions to the PulseFlow log and preserve stderr output."""
    previous_hook = sys.excepthook
    logger = logging.getLogger(_LOGGER_NAME)

    def handle_exception(
        exception_type: type[BaseException],
        exception: BaseException,
        traceback: TracebackType | None,
    ) -> None:
        if issubclass(exception_type, KeyboardInterrupt):
            previous_hook(exception_type, exception, traceback)
            return
        logger.critical(
            "Uncaught application exception",
            exc_info=(exception_type, exception, traceback),
        )
        previous_hook(exception_type, exception, traceback)

    sys.excepthook = handle_exception
