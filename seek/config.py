"""Environment-backed configuration with local-first defaults."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "SEEK Evidence Workspace"
APP_VERSION = "2.0.0"
MAX_INGEST_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = 1024 * 1024
MAX_SEARCH_LENGTH = 200
MAX_PAGE_SIZE = 100


def data_directory() -> Path:
    configured = os.environ.get("SEEK_HOME")
    if configured:
        return Path(configured).expanduser().resolve()
    return (Path.home() / ".seek").resolve()


def database_path() -> Path:
    configured = os.environ.get("SEEK_DB_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    return data_directory() / "seek.sqlite3"
