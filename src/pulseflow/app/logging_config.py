"""File-based application logging for local diagnostics."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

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
    log_directory.mkdir(parents=True, exist_ok=True)
    log_path = log_directory / "pulseflow.log"

    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    for existing in tuple(logger.handlers):
        if getattr(existing, "_pulseflow_managed", False):
            logger.removeHandler(existing)
            existing.close()

    handler = RotatingFileHandler(
        log_path,
        maxBytes=_MAX_LOG_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
        delay=True,
    )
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
