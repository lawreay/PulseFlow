from __future__ import annotations

import pytest

from pulseflow.app.container import build_application_services
from pulseflow.ui.library_page import LibraryPage


def test_library_page_manages_categories_and_messages(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = LibraryPage(services)
    starter_category_count = len(services.library.list_categories())

    category_id = page.add_category("Announcements")
    assert page.selected_category_id == category_id
    assert page.category_list.count() == starter_category_count + 1

    page.rename_selected_category("Campus notices")
    renamed = next(
        item for item in services.library.list_categories() if item["id"] == category_id
    )
    assert renamed["name"] == "Campus notices"

    message_id = page.add_message("Welcome to campus")
    assert page.selected_message_id == message_id
    page.update_selected_message("Welcome to Lakeview Campus")
    assert services.library.list_messages(category_id)[0]["content"] == "Welcome to Lakeview Campus"

    assert page.clean_selected_category(confirm=False) == 1
    cleaned = next(
        item for item in services.library.list_categories() if item["id"] == category_id
    )
    assert cleaned["message_count"] == 0

    page.add_message("Remove this")
    assert page.delete_selected_message(confirm=False) is True
    assert page.delete_selected_category(confirm=False) is True
    assert page.category_list.count() == starter_category_count
    page.close()


def test_library_page_imports_and_exports_txt_and_csv(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = LibraryPage(services)
    category_id = page.add_category("Imported messages")

    source = tmp_path / "input.txt"
    source.write_text("One\none\n\nTwo\n", encoding="utf-8")
    report = page.import_file(source)

    assert (report.rows_read, report.added, report.duplicates_skipped, report.blank_rows) == (
        4,
        2,
        1,
        1,
    )
    assert page.message_list.count() == 2

    exported = tmp_path / "messages.csv"
    page.export_file(exported)
    second_category_id = page.add_category("CSV round trip")
    page.import_file(exported)
    assert [item["content"] for item in services.library.list_messages(second_category_id)] == [
        "One",
        "Two",
    ]
    assert any(item["id"] == category_id for item in services.library.list_categories())
    page.close()


def test_library_page_keeps_multiline_messages_in_csv(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = LibraryPage(services)
    page.add_category("Multiline")
    page.add_message("First line\nSecond line")
    assert page.message_list.currentItem().sizeHint().height() > 42

    with pytest.raises(ValueError, match="use CSV instead"):
        page.export_file(tmp_path / "messages.txt")

    csv_path = tmp_path / "messages.csv"
    page.export_file(csv_path)
    assert "First line\nSecond line" in csv_path.read_text(encoding="utf-8")
    page.close()


def test_library_page_locks_mutations_while_a_simulation_is_active(tmp_path, qapp) -> None:
    services = build_application_services(tmp_path)
    page = LibraryPage(services)
    category_id = page.add_category("Locked")
    page.set_locked(True)

    assert page.add_category_button.isEnabled() is False
    assert page.add_message_button.isEnabled() is False
    assert page.import_button.isEnabled() is False
    assert page.export_button.isEnabled() is True
    with pytest.raises(RuntimeError, match="locked"):
        page.add_message("Cannot change active scenario data")

    page.set_locked(False)
    assert page.add_message_button.isEnabled() is True
    assert page.add_message("Editable again")
    assert services.library.list_messages(category_id)
    page.close()
