"""One-time starter library content for new PulseFlow installations."""

from __future__ import annotations

import unicodedata

from pulseflow.persistence.database import Database

_STARTER_SETTING = "starter_library_v1"
_STARTER_CATEGORIES = {
    "General Chat": (
        "Hello everyone!",
        "Welcome to the chat.",
        "How is everyone doing today?",
        "Thanks for joining us.",
        "Good to see you here.",
    ),
    "Questions": (
        "What do you think about this?",
        "Can you explain that a little more?",
        "Does anyone have an example?",
        "When does this start?",
        "Where can I find more information?",
    ),
    "Positive Reactions": (
        "That's helpful, thank you.",
        "I agree with that point.",
        "This is useful information.",
        "Great explanation!",
        "Thanks for sharing.",
    ),
    "Short Replies": (
        "Yes.",
        "No.",
        "Noted.",
        "Understood.",
        "Thank you.",
    ),
    "Support and Help": (
        "I'm having trouble with this.",
        "Could someone help me understand?",
        "I found a possible solution.",
        "Please share the steps.",
        "The issue is resolved now.",
    ),
}


def ensure_starter_content(database: Database) -> bool:
    """Seed starter categories/messages once, only for an empty library.

    Existing user libraries are never mixed with sample content. A persistent
    marker also prevents deleted starter content from reappearing on later launches.
    """
    with database.transaction() as connection:
        # Acquire the SQLite write reservation before checking the marker/library.
        # This serializes simultaneous first launches across separate processes.
        connection.execute("BEGIN IMMEDIATE")
        seeded = connection.execute(
            "SELECT 1 FROM app_settings WHERE setting_key = ?",
            (_STARTER_SETTING,),
        ).fetchone()
        if seeded is not None:
            return False

        has_categories = connection.execute("SELECT 1 FROM categories LIMIT 1").fetchone()
        inserted = has_categories is None

        if inserted:
            for category_name, messages in _STARTER_CATEGORIES.items():
                normalized_name = unicodedata.normalize("NFC", category_name.strip())
                cursor = connection.execute(
                    "INSERT INTO categories(name, name_key) VALUES (?, ?)",
                    (normalized_name, normalized_name.casefold()),
                )
                category_id = int(cursor.lastrowid)
                for message in messages:
                    content = unicodedata.normalize("NFC", message.strip())
                    connection.execute(
                        "INSERT INTO messages(category_id, content, content_key) VALUES (?, ?, ?)",
                        (category_id, content, content.casefold()),
                    )

        connection.execute(
            "INSERT INTO app_settings(setting_key, setting_value) VALUES (?, ?)",
            (_STARTER_SETTING, "1"),
        )
        return inserted
