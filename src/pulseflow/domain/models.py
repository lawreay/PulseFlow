"""Immutable result models used by the message library."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ImportIssue:
    row_number: int
    reason: str


@dataclass(frozen=True, slots=True)
class ImportReport:
    rows_read: int
    added: int
    duplicates_skipped: int
    blank_rows: int
    invalid_rows: int
    issues: tuple[ImportIssue, ...] = ()
