"""Message import and export services for TXT and CSV files."""

from __future__ import annotations

import csv
import io
import sqlite3
import unicodedata
from pathlib import Path

from pulseflow.domain.models import ImportIssue, ImportReport
from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository


def normalize_message(value: str) -> tuple[str, str]:
    """Return display content and a case-insensitive comparison key."""
    content = unicodedata.normalize("NFC", value.strip())
    return content, content.casefold()


class MessageLibraryService:
    """Coordinates transactional imports and portable text exports."""

    def __init__(
        self, database: Database, repository: LibraryRepository | None = None
    ) -> None:
        self.database = database
        self.repository = repository or LibraryRepository(database)

    def import_text(self, category_id: int, text: str, file_type: str) -> ImportReport:
        kind = file_type.lower().lstrip(".")
        if kind == "txt":
            candidates: list[tuple[int, str | None]] = [
                (number, line) for number, line in enumerate(text.splitlines(), 1)
            ]
        elif kind == "csv":
            candidates = self._csv_candidates(text)
        else:
            raise ValueError("Only TXT and CSV imports are supported")

        rows_read = len(candidates)
        added = duplicates = blanks = invalid = 0
        issues: list[ImportIssue] = []
        with self.database.transaction() as db:
            self.repository._require_category(db, category_id)
            for row_number, raw in candidates:
                if raw is None:
                    invalid += 1
                    issues.append(
                        ImportIssue(row_number, "Message value must be text")
                    )
                    continue
                content, key = normalize_message(raw)
                if not content:
                    blanks += 1
                    continue
                try:
                    db.execute(
                        "INSERT INTO messages(category_id, content, content_key) "
                        "VALUES (?, ?, ?)",
                        (category_id, content, key),
                    )
                    added += 1
                except sqlite3.IntegrityError as exc:
                    if (
                        exc.sqlite_errorcode
                        not in {
                            sqlite3.SQLITE_CONSTRAINT_UNIQUE,
                            sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY,
                        }
                    ):
                        raise
                    duplicates += 1
        return ImportReport(
            rows_read, added, duplicates, blanks, invalid, tuple(issues)
        )

    @staticmethod
    def _csv_candidates(text: str) -> list[tuple[int, str | None]]:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        rows = list(reader)
        if not rows:
            return []
        header = [cell.strip().casefold() for cell in rows[0]]
        message_columns = [
            index for index, value in enumerate(header) if value in {"message", "text"}
        ]
        if message_columns:
            if len(message_columns) != 1:
                raise ValueError("CSV must contain exactly one message or text column")
            column = message_columns[0]
            start = 1
        elif len(rows[0]) == 1:
            column = 0
            start = 0
        else:
            raise ValueError(
                "Ambiguous CSV: add a 'message' or 'text' header column"
            )

        result: list[tuple[int, str | None]] = []
        for index, row in enumerate(rows[start:], start + 1):
            if not row or all(not cell.strip() for cell in row):
                result.append((index, ""))
            elif len(row) <= column:
                result.append((index, None))
            else:
                result.append((index, row[column]))
        return result

    def import_file(self, category_id: int, path: str | Path) -> ImportReport:
        file_path = Path(path)
        text = file_path.read_text(encoding="utf-8-sig")
        return self.import_text(category_id, text, file_path.suffix)

    def export_text(self, category_id: int, file_type: str = "txt") -> str:
        messages = self.repository.list_messages(category_id)
        values = [str(item["content"]) for item in messages]
        kind = file_type.lower().lstrip(".")
        if kind == "txt":
            if any("\n" in value or "\r" in value for value in values):
                raise ValueError(
                    "TXT export cannot preserve messages containing line breaks; use CSV instead"
                )
            return "".join(f"{value}\n" for value in values)
        if kind == "csv":
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            writer.writerow(["message"])
            writer.writerows((value,) for value in values)
            return output.getvalue()
        raise ValueError("Only TXT and CSV exports are supported")

    def export_file(self, category_id: int, path: str | Path) -> None:
        file_path = Path(path)
        content = self.export_text(category_id, file_path.suffix)
        file_path.write_text(content, encoding="utf-8", newline="")
