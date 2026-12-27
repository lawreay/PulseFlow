"""Tests for local application logging configuration."""

from __future__ import annotations

import logging

from pulseflow.app.logging_config import configure_logging


def test_configure_logging_writes_utf8_messages(tmp_path) -> None:
    log_path = configure_logging(tmp_path)
    logger = logging.getLogger("pulseflow")

    logger.info("Application ready — diagnostics enabled")

    for handler in logger.handlers:
        handler.flush()

    assert log_path == tmp_path / "logs" / "pulseflow.log"
    assert "INFO pulseflow: Application ready — diagnostics enabled" in (
        log_path.read_text(encoding="utf-8")
    )


def test_configure_logging_does_not_duplicate_managed_handlers(tmp_path) -> None:
    logger = logging.getLogger("pulseflow")
    configure_logging(tmp_path)
    configure_logging(tmp_path)

    managed_handlers = [
        handler for handler in logger.handlers
        if getattr(handler, "_pulseflow_managed", False)
    ]

    assert len(managed_handlers) == 1
