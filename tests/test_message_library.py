from __future__ import annotations

import sqlite3

import pytest

from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.services.message_library import MessageLibraryService


@pytest.fixture
def library(tmp_path):
    database = Database(tmp_path / "pulseflow.db")
    repository = LibraryRepository(database)
    category_id = repository.create_category("General")
    return database, repository, MessageLibraryService(database, repository), category_id


def test_category_names_are_case_insensitive_and_clean_preserves_category(library):
    _, repository, _, category_id = library
    with pytest.raises(ValueError):
        repository.create_category(" general ")
    repository.add_message(category_id, "Hello")
    assert repository.clean_category(category_id) == 1
    assert repository.list_categories()[0]["message_count"] == 0


def test_message_duplicate_key_preserves_original_content(library):
    _, repository, _, category_id = library
    repository.add_message(category_id, "  Hello 👋  ")
    with pytest.raises(ValueError):
        repository.add_message(category_id, "hello 👋")
    assert repository.list_messages(category_id)[0]["content"] == "Hello 👋"


def test_import_skips_existing_and_batch_duplicates_and_reports_blanks(library):
    _, repository, service, category_id = library
    repository.add_message(category_id, "Already here")
    report = service.import_text(
        category_id, "Already here\nNew line\nnew LINE\n  \n", "txt"
    )
    assert (report.rows_read, report.added, report.duplicates_skipped, report.blank_rows) == (
        4, 1, 2, 1
    )


def test_csv_header_column_and_quoted_commas(library):
    _, repository, service, category_id = library
    report = service.import_text(
        category_id, 'name,message\nignored,"Hello, world"\n', "csv"
    )
    assert report.added == 1
    assert repository.list_messages(category_id)[0]["content"] == "Hello, world"


def test_ambiguous_csv_is_rejected_without_partial_import(library):
    _, repository, service, category_id = library
    with pytest.raises(ValueError):
        service.import_text(category_id, "one,two\na,b\n", "csv")
    assert repository.list_messages(category_id) == []


def test_import_rolls_back_on_database_failure(library):
    database, repository, service, category_id = library
    with database.transaction() as db:
        db.execute(
            "CREATE TRIGGER fail_insert BEFORE INSERT ON messages "
            "WHEN NEW.content = 'explode' BEGIN SELECT RAISE(ABORT, 'forced'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        service.import_text(category_id, "first\nexplode\nlast", "txt")
    assert repository.list_messages(category_id) == []


def test_export_round_trip(library):
    _, repository, service, category_id = library
    repository.add_message(category_id, "Hello, world")
    csv_content = service.export_text(category_id, "csv")
    second_category = repository.create_category("Imported")
    report = service.import_text(second_category, csv_content, "csv")
    assert report.added == 1
    assert repository.list_messages(second_category)[0]["content"] == "Hello, world"


def test_missing_category_raises_key_error(library):
    _, repository, service, _ = library
    with pytest.raises(KeyError):
        service.import_text(999, "message", "txt")


def test_csv_rows_missing_the_message_column_are_reported_invalid(library):
    _, _, service, category_id = library
    report = service.import_text(
        category_id, "other,message\nfirst,valid\nmissing-column\n", "csv"
    )
    assert report.added == 1
    assert report.invalid_rows == 1
    assert report.issues[0].row_number == 3


def test_category_rename_and_delete_cascade(library):
    _, repository, _, category_id = library
    repository.add_message(category_id, "Keep this until deletion")
    repository.rename_category(category_id, "Announcements")
    assert repository.list_categories()[0]["name"] == "Announcements"
    repository.delete_category(category_id)
    assert repository.list_categories() == []
    with pytest.raises(KeyError):
        repository.list_messages(category_id)


def test_message_update_and_delete(library):
    _, repository, _, category_id = library
    message_id = repository.add_message(category_id, "Original")
    repository.update_message(message_id, "Updated")
    assert repository.list_messages(category_id)[0]["content"] == "Updated"
    repository.delete_message(message_id)
    assert repository.list_messages(category_id) == []


def test_txt_export_preserves_multiple_lines(library):
    _, repository, service, category_id = library
    repository.add_message(category_id, "First")
    repository.add_message(category_id, "Second")
    assert service.export_text(category_id, "txt") == "First\nSecond\n"


def test_in_memory_database_keeps_schema_between_transactions():
    database = Database(":memory:")
    repository = LibraryRepository(database)
    category_id = repository.create_category("Temporary")
    repository.add_message(category_id, "Survives connections")
    assert repository.list_messages(category_id)[0]["content"] == "Survives connections"


def test_csv_empty_records_are_counted_as_blanks(library):
    _, repository, service, category_id = library
    report = service.import_text(category_id, "message\\n\\nhello\\n", "csv")
    assert report.added == 1
    assert report.blank_rows == 1
    assert report.invalid_rows == 0
    assert repository.list_messages(category_id)[0]["content"] == "hello"


def test_txt_export_rejects_multiline_messages_without_corrupting_them(library):
    _, repository, service, category_id = library
    repository.add_message(category_id, "First line\\nSecond line")
    with pytest.raises(ValueError, match="use CSV instead"):
        service.export_text(category_id, "txt")
    csv_content = service.export_text(category_id, "csv")
    assert "First line\\nSecond line" in csv_content


def test_failed_migration_rolls_back_schema_changes(tmp_path, monkeypatch):
    import pulseflow.persistence.database as database_module

    monkeypatch.setattr(
        database_module,
        "_MIGRATIONS",
        {1: ("CREATE TABLE partial_table (id INTEGER PRIMARY KEY)", "INVALID SQL")},
    )
    path = tmp_path / "broken.db"
    with pytest.raises(sqlite3.OperationalError):
        Database(path)
    connection = sqlite3.connect(path)
    try:
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        assert tables == []
    finally:
        connection.close()
