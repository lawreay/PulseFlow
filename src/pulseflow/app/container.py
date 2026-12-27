"""Application composition root for the local message library."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from pulseflow.app.starter_content import ensure_starter_content
from pulseflow.persistence.database import Database
from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.repositories.sequence_repository import SequenceRepository
from pulseflow.services.message_library import MessageLibraryService


@dataclass(frozen=True, slots=True)
class ApplicationServices:
    """Shared services required by the message library and live session."""

    data_directory: Path
    database: Database
    library: LibraryRepository
    message_library: MessageLibraryService
    sequences: SequenceRepository


def default_data_directory() -> Path:
    """Return the per-user local application data directory."""
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return root / "PulseFlow"


def build_application_services(
    data_directory: Path | str | None = None,
) -> ApplicationServices:
    """Create the database and message-library services without background work."""
    directory = Path(data_directory) if data_directory is not None else default_data_directory()
    directory.mkdir(parents=True, exist_ok=True)
    database = Database(directory / "pulseflow.sqlite3")
    library = LibraryRepository(database)
    ensure_starter_content(database)
    return ApplicationServices(
        data_directory=directory,
        database=database,
        library=library,
        message_library=MessageLibraryService(database, library),
        sequences=SequenceRepository(database),
    )
