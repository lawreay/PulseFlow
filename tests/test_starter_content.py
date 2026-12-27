from __future__ import annotations

from pulseflow.app.container import build_application_services
from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository


def test_fresh_install_receives_starter_categories_and_messages(tmp_path) -> None:
    services = build_application_services(tmp_path)

    categories = services.library.list_categories()
    names = {str(item["name"]) for item in categories}

    assert names == {
        "General Chat",
        "Questions",
        "Positive Reactions",
        "Short Replies",
        "Support and Help",
    }
    assert all(int(item["message_count"]) == 5 for item in categories)


def test_existing_library_is_not_mixed_with_starter_content(tmp_path) -> None:
    database = Database(tmp_path / "pulseflow.sqlite3")
    repository = LibraryRepository(database)
    category_id = repository.create_category("My private category")
    repository.add_message(category_id, "My existing message")

    services = build_application_services(tmp_path)

    categories = services.library.list_categories()
    assert len(categories) == 1
    assert categories[0]["name"] == "My private category"
    assert services.library.list_messages(category_id)[0]["content"] == "My existing message"


def test_deleted_starter_content_does_not_reappear_on_next_launch(tmp_path) -> None:
    services = build_application_services(tmp_path)
    for category in services.library.list_categories():
        services.library.delete_category(int(category["id"]))

    restarted = build_application_services(tmp_path)

    assert restarted.library.list_categories() == []
