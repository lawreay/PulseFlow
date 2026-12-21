"""Category and message persistence operations."""

from __future__ import annotations

import sqlite3
import unicodedata

from pulseflow.persistence.database import Database


def _category_key(value: str) -> str:
    return unicodedata.normalize("NFC", value.strip()).casefold()


def _message_values(value: str) -> tuple[str, str]:
    content = unicodedata.normalize("NFC", value.strip())
    return content, content.casefold()


class LibraryRepository:
    """Provides transactional CRUD for categories and their messages."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def list_categories(self) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            rows = db.execute(
                "SELECT c.id, c.name, COUNT(m.id) AS message_count "
                "FROM categories c LEFT JOIN messages m ON m.category_id = c.id "
                "GROUP BY c.id ORDER BY c.name COLLATE NOCASE"
            ).fetchall()
            return [dict(row) for row in rows]

    def create_category(self, name: str) -> int:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Category name cannot be empty")
        try:
            with self.database.transaction() as db:
                cursor = db.execute(
                    "INSERT INTO categories(name, name_key) VALUES (?, ?)",
                    (clean, _category_key(clean)),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("A category with this name already exists") from exc

    def rename_category(self, category_id: int, name: str) -> None:
        clean = unicodedata.normalize("NFC", name.strip())
        if not clean:
            raise ValueError("Category name cannot be empty")
        try:
            with self.database.transaction() as db:
                cursor = db.execute(
                    "UPDATE categories SET name = ?, name_key = ? WHERE id = ?",
                    (clean, _category_key(clean), category_id),
                )
                if cursor.rowcount == 0:
                    raise KeyError("Category not found")
        except sqlite3.IntegrityError as exc:
            raise ValueError("A category with this name already exists") from exc

    def delete_category(self, category_id: int) -> None:
        with self.database.transaction() as db:
            cursor = db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            if cursor.rowcount == 0:
                raise KeyError("Category not found")

    def clean_category(self, category_id: int) -> int:
        with self.database.transaction() as db:
            self._require_category(db, category_id)
            cursor = db.execute("DELETE FROM messages WHERE category_id = ?", (category_id,))
            return cursor.rowcount

    def list_messages(self, category_id: int) -> list[dict[str, object]]:
        with self.database.transaction() as db:
            self._require_category(db, category_id)
            rows = db.execute(
                "SELECT id, category_id, content, created_at FROM messages "
                "WHERE category_id = ? ORDER BY id",
                (category_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_message(self, category_id: int, content: str) -> int:
        clean, key = _message_values(content)
        if not clean:
            raise ValueError("Message cannot be empty")
        try:
            with self.database.transaction() as db:
                self._require_category(db, category_id)
                cursor = db.execute(
                    "INSERT INTO messages(category_id, content, content_key) VALUES (?, ?, ?)",
                    (category_id, clean, key),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("This message already exists in the category") from exc

    def update_message(self, message_id: int, content: str) -> None:
        clean, key = _message_values(content)
        if not clean:
            raise ValueError("Message cannot be empty")
        try:
            with self.database.transaction() as db:
                cursor = db.execute(
                    "UPDATE messages SET content = ?, content_key = ? WHERE id = ?",
                    (clean, key, message_id),
                )
                if cursor.rowcount == 0:
                    raise KeyError("Message not found")
        except sqlite3.IntegrityError as exc:
            raise ValueError("This message already exists in the category") from exc

    def delete_message(self, message_id: int) -> None:
        with self.database.transaction() as db:
            cursor = db.execute("DELETE FROM messages WHERE id = ?", (message_id,))
            if cursor.rowcount == 0:
                raise KeyError("Message not found")

    @staticmethod
    def _require_category(db: sqlite3.Connection, category_id: int) -> None:
        if db.execute(
            "SELECT 1 FROM categories WHERE id = ?", (category_id,)
        ).fetchone() is None:
            raise KeyError("Category not found")
