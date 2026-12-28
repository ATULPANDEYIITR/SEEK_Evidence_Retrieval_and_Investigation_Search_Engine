"""SQLite connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 300),
    source_name TEXT NOT NULL CHECK(length(source_name) <= 500),
    media_type TEXT NOT NULL,
    content TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE CHECK(length(sha256) = 64),
    tags_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidence_created_at ON evidence(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_evidence_sha256 ON evidence(sha256);

CREATE TABLE IF NOT EXISTS investigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 200),
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'on_hold', 'closed')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_investigations_updated_at ON investigations(updated_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS investigation_evidence (
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE RESTRICT,
    evidence_id INTEGER NOT NULL REFERENCES evidence(id) ON DELETE RESTRICT,
    linked_at TEXT NOT NULL,
    PRIMARY KEY(investigation_id, evidence_id)
);
CREATE INDEX IF NOT EXISTS idx_case_evidence_evidence ON investigation_evidence(evidence_id);

CREATE TABLE IF NOT EXISTS case_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    investigation_id INTEGER NOT NULL REFERENCES investigations(id) ON DELETE RESTRICT,
    body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 20000),
    author TEXT NOT NULL DEFAULT 'local-operator',
    sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_case_notes_case_created ON case_notes(investigation_id, created_at, id);

CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY,
    occurred_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL UNIQUE CHECK(length(event_hash) = 64)
);
CREATE INDEX IF NOT EXISTS idx_audit_occurred_at ON audit_events(occurred_at DESC, id DESC);

CREATE TRIGGER IF NOT EXISTS evidence_no_update
BEFORE UPDATE ON evidence BEGIN
    SELECT RAISE(ABORT, 'evidence records are immutable');
END;
CREATE TRIGGER IF NOT EXISTS evidence_no_delete
BEFORE DELETE ON evidence BEGIN
    SELECT RAISE(ABORT, 'evidence records are retained');
END;
CREATE TRIGGER IF NOT EXISTS case_notes_no_update
BEFORE UPDATE ON case_notes BEGIN
    SELECT RAISE(ABORT, 'case notes are append-only');
END;
CREATE TRIGGER IF NOT EXISTS case_notes_no_delete
BEFORE DELETE ON case_notes BEGIN
    SELECT RAISE(ABORT, 'case notes are retained');
END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_update
BEFORE UPDATE ON audit_events BEGIN
    SELECT RAISE(ABORT, 'audit events are append-only');
END;
CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
BEFORE DELETE ON audit_events BEGIN
    SELECT RAISE(ABORT, 'audit events are retained');
END;
"""


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a configured SQLite connection. A caller owns its lifecycle."""
    db_path = str(path)
    if db_path != ":memory:":
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=10.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    if db_path != ":memory:":
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def initialize(path: str | Path) -> bool:
    """Create/upgrade the schema and FTS5 index; return FTS availability."""
    connection = connect(path)
    fts_available = False
    try:
        connection.executescript(SCHEMA)
        try:
            connection.executescript("""
            CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts
            USING fts5(title, content, tags, tokenize='unicode61');
            CREATE TRIGGER IF NOT EXISTS evidence_fts_insert AFTER INSERT ON evidence BEGIN
                INSERT INTO evidence_fts(rowid, title, content, tags)
                VALUES (new.id, new.title, new.content, new.tags_json);
            END;
            """)
            # Backfill rows if the index was introduced after evidence already existed.
            connection.execute("""
                INSERT INTO evidence_fts(rowid, title, content, tags)
                SELECT e.id, e.title, e.content, e.tags_json FROM evidence e
                WHERE NOT EXISTS (SELECT 1 FROM evidence_fts f WHERE f.rowid=e.id)
            """)
            fts_available = True
        except sqlite3.OperationalError:
            fts_available = False
        current = connection.execute("PRAGMA user_version").fetchone()[0]
        if current > SCHEMA_VERSION:
            raise RuntimeError(f"Database schema {current} is newer than this application supports ({SCHEMA_VERSION}).")
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.commit()
    finally:
        connection.close()
    return fts_available
