"""Tests for local application logging configuration."""

from __future__ import annotations

import logging
import sys

from pulseflow.app.logging_config import configure_logging, install_exception_logging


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
        handler for handler in logger.handlers if getattr(handler, "_pulseflow_managed", False)
    ]

    assert len(managed_handlers) == 1


def test_uncaught_exceptions_are_logged_and_still_reach_previous_hook(
    tmp_path, monkeypatch
) -> None:
    log_path = configure_logging(tmp_path)
    previous_calls = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: previous_calls.append(args))
    install_exception_logging()

    error = ValueError("diagnostic failure")
    sys.excepthook(ValueError, error, None)

    for handler in logging.getLogger("pulseflow").handlers:
        handler.flush()

    assert "Uncaught application exception" in log_path.read_text(encoding="utf-8")
    assert len(previous_calls) == 1
    assert previous_calls[0][1] is error


def test_logging_failure_falls_back_to_stderr_without_raising(tmp_path, capsys) -> None:
    logger = logging.getLogger("pulseflow")
    (tmp_path / "logs").write_text("not a directory", encoding="utf-8")

    log_path = configure_logging(tmp_path)
    logger.info("Application still starts")

    assert log_path == tmp_path / "logs" / "pulseflow.log"
    assert any(isinstance(handler, logging.StreamHandler) for handler in logger.handlers)
    assert "File logging unavailable; using stderr" in capsys.readouterr().err


def test_logging_falls_back_when_log_path_cannot_be_opened(tmp_path, capsys) -> None:
    logger = logging.getLogger("pulseflow")
    log_directory = tmp_path / "logs"
    log_directory.mkdir()
    (log_directory / "pulseflow.log").mkdir()

    log_path = configure_logging(tmp_path)
    logger.info("Application still starts")

    assert log_path == log_directory / "pulseflow.log"
    assert any(isinstance(handler, logging.StreamHandler) for handler in logger.handlers)
    assert "File logging unavailable; using stderr" in capsys.readouterr().err
