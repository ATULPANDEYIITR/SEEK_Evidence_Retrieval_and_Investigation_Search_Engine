"""Persistence and domain workflows for SEEK."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

from . import __version__
from .audit import canonical_json, record_event, utc_now, verify_chain
from .config import MAX_PAGE_SIZE
from .db import connect, initialize
from .errors import NotFoundError, ValidationError
from .extract import normalize_text


def _json(value: str, fallback: Any) -> Any:
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return fallback


def _snippet(content: str, query: str, width: int = 240) -> str:
    tokens = re.findall(r"[^\W_]+", query, flags=re.UNICODE)
    lowered = content.casefold()
    positions = [lowered.find(token.casefold()) for token in tokens]
    positions = [position for position in positions if position >= 0]
    start = max(0, (min(positions) if positions else 0) - width // 4)
    end = min(len(content), start + width)
    fragment = content[start:end].strip()
    if start:
        fragment = "…" + fragment
    if end < len(content):
        fragment += "…"
    return fragment


class EvidenceStore:
    """SQLite-backed evidence, investigation, note, and audit repository."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.fts_available = initialize(self.path)

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = connect(self.path)
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Serialize write workflows before read-modify-write checks begin."""
        connection = connect(self.path)
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _bounded_text(value: Any, label: str, maximum: int, *, required: bool = True) -> str:
        if not isinstance(value, str):
            raise ValidationError(f"{label} must be text.")
        value = value.strip()
        if required and not value:
            raise ValidationError(f"{label} is required.")
        if len(value) > maximum:
            raise ValidationError(f"{label} exceeds {maximum} characters.")
        return value

    @staticmethod
    def _tags(tags: Any) -> list[str]:
        if tags is None:
            return []
        if not isinstance(tags, list) or len(tags) > 30:
            raise ValidationError("Tags must be a list containing at most 30 entries.")
        cleaned: list[str] = []
        for tag in tags:
            if not isinstance(tag, str):
                raise ValidationError("Each tag must be text.")
            value = tag.strip()
            if not value or len(value) > 40:
                raise ValidationError("Tags must contain 1 to 40 characters.")
            if value.casefold() not in {existing.casefold() for existing in cleaned}:
                cleaned.append(value)
        return cleaned

    def ingest_text(
        self,
        content: str,
        *,
        title: str = "Untitled evidence",
        source_name: str = "manual-entry",
        media_type: str = "text/plain; charset=utf-8",
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        content = normalize_text(self._bounded_text(content, "Content", 10 * 1024 * 1024))
        if len(content.encode("utf-8")) > 10 * 1024 * 1024:
            raise ValidationError("Content exceeds the 10 MiB UTF-8 ingestion limit.")
        if not content:
            raise ValidationError("Content must contain non-whitespace text.")
        title = self._bounded_text(title, "Title", 300)
        source_name = self._bounded_text(source_name, "Source name", 500, required=False)
        media_type = self._bounded_text(media_type, "Media type", 120)
        clean_tags = self._tags(tags)
        if metadata is not None and not isinstance(metadata, dict):
            raise ValidationError("Metadata must be a JSON object.")
        metadata = metadata or {}
        if len(canonical_json(metadata)) > 20000:
            raise ValidationError("Metadata exceeds 20,000 serialized characters.")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        now = utc_now()
        with self._transaction() as connection:
            existing = connection.execute("SELECT * FROM evidence WHERE sha256=?", (digest,)).fetchone()
            if existing:
                return {"created": False, "evidence": self._evidence_row(existing)}
            cursor = connection.execute("""
                INSERT INTO evidence (title, source_name, media_type, content, sha256, tags_json, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (title, source_name, media_type, content, digest, canonical_json(clean_tags), canonical_json(metadata), now))
            evidence_id = cursor.lastrowid
            record_event(connection, action="evidence.ingested", entity_type="evidence", entity_id=evidence_id,
                         payload={"sha256": digest, "source_name": source_name, "media_type": media_type})
            row = connection.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
            return {"created": True, "evidence": self._evidence_row(row)}

    @staticmethod
    def _evidence_row(row: sqlite3.Row, *, include_content: bool = False) -> dict[str, Any]:
        value = {
            "id": row["id"], "title": row["title"], "source_name": row["source_name"],
            "media_type": row["media_type"], "sha256": row["sha256"],
            "tags": _json(row["tags_json"], []), "metadata": _json(row["metadata_json"], {}),
            "created_at": row["created_at"],
        }
        if include_content:
            value["content"] = row["content"]
        return value

    def get_evidence(self, evidence_id: int) -> dict[str, Any]:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM evidence WHERE id=?", (evidence_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Evidence {evidence_id} was not found.")
            return self._evidence_row(row, include_content=True)

    def list_evidence(self, *, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        limit = self._page_size(limit)
        offset = self._offset(offset)
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM evidence ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
            total = connection.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
            return {"items": [self._evidence_row(row) for row in rows], "total": total, "limit": limit, "offset": offset}

    @staticmethod
    def _page_size(value: int) -> int:
        try:
            value = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Limit must be an integer.") from exc
        if not 1 <= value <= MAX_PAGE_SIZE:
            raise ValidationError(f"Limit must be between 1 and {MAX_PAGE_SIZE}.")
        return value

    @staticmethod
    def _offset(value: int) -> int:
        try:
            value = int(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Offset must be an integer.") from exc
        if not 0 <= value <= 1_000_000:
            raise ValidationError("Offset must be between 0 and 1,000,000.")
        return value

    def search(self, query: str, *, limit: int = 20, offset: int = 0) -> dict[str, Any]:
        query = self._bounded_text(query, "Search query", 200)
        limit = self._page_size(limit)
        offset = self._offset(offset)
        tokens = re.findall(r"[^\W_]+", query, flags=re.UNICODE)[:12]
        if not tokens:
            raise ValidationError("Search query must contain at least one searchable word.")
        with self._connection() as connection:
            rows: list[sqlite3.Row]
            total: int
            if self.fts_available:
                expression = " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens)
                try:
                    total = connection.execute("SELECT COUNT(*) FROM evidence_fts WHERE evidence_fts MATCH ?", (expression,)).fetchone()[0]
                    rows = connection.execute("""
                        SELECT e.*, bm25(evidence_fts) AS search_rank
                        FROM evidence_fts JOIN evidence e ON e.id=evidence_fts.rowid
                        WHERE evidence_fts MATCH ?
                        ORDER BY search_rank ASC, e.created_at DESC, e.id DESC
                        LIMIT ? OFFSET ?
                    """, (expression, limit, offset)).fetchall()
                except sqlite3.OperationalError:
                    rows, total = self._fallback_search(connection, tokens, limit, offset)
            else:
                rows, total = self._fallback_search(connection, tokens, limit, offset)
            results = []
            for row in rows:
                item = self._evidence_row(row)
                item["snippet"] = _snippet(row["content"], query)
                item["rank"] = float(row["search_rank"]) if "search_rank" in row.keys() else None
                results.append(item)
            return {"query": query, "items": results, "total": total, "limit": limit, "offset": offset,
                    "engine": "sqlite-fts5" if self.fts_available else "sqlite-like"}

    @staticmethod
    def _fallback_search(connection: sqlite3.Connection, tokens: list[str], limit: int, offset: int) -> tuple[list[sqlite3.Row], int]:
        clauses = []
        parameters: list[str] = []
        for token in tokens:
            clauses.append("(lower(title) LIKE ? OR lower(content) LIKE ? OR lower(tags_json) LIKE ?)")
            pattern = f"%{token.casefold()}%"
            parameters.extend([pattern, pattern, pattern])
        where = " AND ".join(clauses)
        total = connection.execute(f"SELECT COUNT(*) FROM evidence WHERE {where}", parameters).fetchone()[0]
        rows = connection.execute(f"SELECT * FROM evidence WHERE {where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                                  [*parameters, limit, offset]).fetchall()
        return rows, total

    def create_investigation(self, title: str, description: str = "") -> dict[str, Any]:
        title = self._bounded_text(title, "Investigation title", 200)
        description = self._bounded_text(description, "Description", 5000, required=False)
        now = utc_now()
        case_key = "SEEK-" + uuid4().hex[:12].upper()
        with self._transaction() as connection:
            cursor = connection.execute("""
                INSERT INTO investigations (case_key, title, description, status, created_at, updated_at)
                VALUES (?, ?, ?, 'open', ?, ?)
            """, (case_key, title, description, now, now))
            investigation_id = cursor.lastrowid
            record_event(connection, action="investigation.created", entity_type="investigation", entity_id=investigation_id,
                         payload={"case_key": case_key, "title": title})
            return self._investigation_row(connection.execute("SELECT * FROM investigations WHERE id=?", (investigation_id,)).fetchone())

    @staticmethod
    def _investigation_row(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in ("id", "case_key", "title", "description", "status", "created_at", "updated_at")}

    def list_investigations(self, *, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        limit, offset = self._page_size(limit), self._offset(offset)
        with self._connection() as connection:
            rows = connection.execute("""
                SELECT i.*, COUNT(ie.evidence_id) AS evidence_count
                FROM investigations i LEFT JOIN investigation_evidence ie ON ie.investigation_id=i.id
                GROUP BY i.id ORDER BY i.updated_at DESC, i.id DESC LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
            total = connection.execute("SELECT COUNT(*) FROM investigations").fetchone()[0]
            items = [self._investigation_row(row) | {"evidence_count": row["evidence_count"]} for row in rows]
            return {"items": items, "total": total, "limit": limit, "offset": offset}

    def get_investigation(self, investigation_id: int) -> dict[str, Any]:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Investigation {investigation_id} was not found.")
            evidence_rows = connection.execute("""
                SELECT e.* FROM evidence e JOIN investigation_evidence ie ON ie.evidence_id=e.id
                WHERE ie.investigation_id=? ORDER BY ie.linked_at DESC, e.id DESC
            """, (investigation_id,)).fetchall()
            note_rows = connection.execute("SELECT * FROM case_notes WHERE investigation_id=? ORDER BY created_at, id", (investigation_id,)).fetchall()
            return self._investigation_row(row) | {
                "evidence": [self._evidence_row(item) for item in evidence_rows],
                "notes": [self._note_row(item) for item in note_rows],
            }

    @staticmethod
    def _note_row(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in ("id", "investigation_id", "body", "author", "sha256", "created_at")}

    def update_investigation(self, investigation_id: int, *, title: str | None = None,
                             description: str | None = None, status: str | None = None) -> dict[str, Any]:
        allowed_status = {"open", "on_hold", "closed"}
        with self._transaction() as connection:
            row = connection.execute("SELECT * FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Investigation {investigation_id} was not found.")
            new_title = self._bounded_text(title, "Investigation title", 200) if title is not None else row["title"]
            new_description = self._bounded_text(description, "Description", 5000, required=False) if description is not None else row["description"]
            new_status = status if status is not None else row["status"]
            if new_status not in allowed_status:
                raise ValidationError("Status must be open, on_hold, or closed.")
            updated = utc_now()
            connection.execute("UPDATE investigations SET title=?, description=?, status=?, updated_at=? WHERE id=?",
                               (new_title, new_description, new_status, updated, investigation_id))
            record_event(connection, action="investigation.updated", entity_type="investigation", entity_id=investigation_id,
                         payload={"title": new_title, "status": new_status})
            return self._investigation_row(connection.execute("SELECT * FROM investigations WHERE id=?", (investigation_id,)).fetchone())

    def link_evidence(self, investigation_id: int, evidence_id: int) -> dict[str, Any]:
        with self._transaction() as connection:
            investigation = connection.execute("SELECT id FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            evidence = connection.execute("SELECT id FROM evidence WHERE id=?", (evidence_id,)).fetchone()
            if not investigation:
                raise NotFoundError(f"Investigation {investigation_id} was not found.")
            if not evidence:
                raise NotFoundError(f"Evidence {evidence_id} was not found.")
            cursor = connection.execute("INSERT OR IGNORE INTO investigation_evidence VALUES (?, ?, ?)",
                                        (investigation_id, evidence_id, utc_now()))
            created = cursor.rowcount > 0
            if created:
                connection.execute("UPDATE investigations SET updated_at=? WHERE id=?", (utc_now(), investigation_id))
                record_event(connection, action="investigation.evidence_linked", entity_type="investigation", entity_id=investigation_id,
                             payload={"evidence_id": evidence_id})
            return {"linked": True, "created": created, "investigation_id": investigation_id, "evidence_id": evidence_id}

    def add_note(self, investigation_id: int, body: str, *, author: str = "local-operator") -> dict[str, Any]:
        body = self._bounded_text(body, "Note", 20000)
        author = self._bounded_text(author, "Author", 120)
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        with self._transaction() as connection:
            if not connection.execute("SELECT 1 FROM investigations WHERE id=?", (investigation_id,)).fetchone():
                raise NotFoundError(f"Investigation {investigation_id} was not found.")
            cursor = connection.execute("INSERT INTO case_notes (investigation_id, body, author, sha256, created_at) VALUES (?, ?, ?, ?, ?)",
                                        (investigation_id, body, author, digest, utc_now()))
            note_id = cursor.lastrowid
            connection.execute("UPDATE investigations SET updated_at=? WHERE id=?", (utc_now(), investigation_id))
            record_event(connection, action="investigation.note_added", entity_type="investigation", entity_id=investigation_id,
                         payload={"note_id": note_id, "sha256": digest})
            return self._note_row(connection.execute("SELECT * FROM case_notes WHERE id=?", (note_id,)).fetchone())

    def timeline(self, investigation_id: int) -> list[dict[str, Any]]:
        with self._connection() as connection:
            if not connection.execute("SELECT 1 FROM investigations WHERE id=?", (investigation_id,)).fetchone():
                raise NotFoundError(f"Investigation {investigation_id} was not found.")
            events = connection.execute("""
                SELECT id, occurred_at, actor, action, entity_type, entity_id, payload_json
                FROM audit_events WHERE entity_type='investigation' AND entity_id=? ORDER BY occurred_at, id
            """, (str(investigation_id),)).fetchall()
            return [{"id": row["id"], "occurred_at": row["occurred_at"], "actor": row["actor"],
                     "action": row["action"], "entity_type": row["entity_type"],
                     "entity_id": row["entity_id"], "payload": _json(row["payload_json"], {})} for row in events]

    def list_audit_events(self, *, limit: int = 50, offset: int = 0) -> dict[str, Any]:
        limit, offset = self._page_size(limit), self._offset(offset)
        with self._connection() as connection:
            rows = connection.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
            total = connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
            items = []
            for row in rows:
                item = dict(row)
                item["payload"] = _json(item.pop("payload_json"), {})
                items.append(item)
            return {"items": items, "total": total, "limit": limit, "offset": offset}

    def verify_integrity(self) -> dict[str, Any]:
        with self._connection() as connection:
            evidence_rows = connection.execute("SELECT id, content, sha256 FROM evidence ORDER BY id").fetchall()
            note_rows = connection.execute("SELECT id, body, sha256 FROM case_notes ORDER BY id").fetchall()
            failures: list[str] = []
            for row in evidence_rows:
                actual = hashlib.sha256(row["content"].encode("utf-8")).hexdigest()
                if actual != row["sha256"]:
                    failures.append(f"evidence {row['id']} content hash mismatch")
            for row in note_rows:
                actual = hashlib.sha256(row["body"].encode("utf-8")).hexdigest()
                if actual != row["sha256"]:
                    failures.append(f"case note {row['id']} content hash mismatch")
            audit = verify_chain(connection)
            failures.extend(audit["failures"])
            return {"valid": not failures, "evidence_checked": len(evidence_rows),
                    "notes_checked": len(note_rows), "audit_events_checked": audit["events_checked"],
                    "audit_head_hash": audit["head_hash"], "failures": failures}

    def backup(self, destination: str | Path) -> Path:
        target = Path(destination).expanduser().resolve()
        if target == self.path:
            raise ValidationError("Backup destination must differ from the active database.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValidationError("Backup destination already exists; choose a new path.")
        source = connect(self.path)
        destination_connection = sqlite3.connect(str(target))
        try:
            source.backup(destination_connection)
            destination_connection.commit()
        finally:
            destination_connection.close()
            source.close()
        return target

    def export_investigation(self, investigation_id: int, destination: str | Path) -> Path:
        target = Path(destination).expanduser().resolve()
        if target.exists():
            raise ValidationError("Export destination already exists; choose a new path.")
        case = self.get_investigation(investigation_id)
        files: dict[str, bytes] = {}
        case_copy = {key: value for key, value in case.items() if key not in {"evidence", "notes"}}
        files["investigation.json"] = (canonical_json(case_copy) + "\n").encode("utf-8")
        files["notes.json"] = (json.dumps(case["notes"], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        for item in case["evidence"]:
            complete = self.get_evidence(item["id"])
            files[f"evidence/{item['id']}.txt"] = complete["content"].encode("utf-8")
        manifest = {
            "format": "seek-investigation-export-v1", "application_version": __version__,
            "created_at": utc_now(), "investigation_id": investigation_id,
            "files": {name: hashlib.sha256(content).hexdigest() for name, content in sorted(files.items())},
        }
        files["manifest.json"] = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for name, content in sorted(files.items()):
                archive.writestr(name, content)
        return target

    @staticmethod
    def verify_export(archive_path: str | Path) -> dict[str, Any]:
        failures: list[str] = []
        try:
            with zipfile.ZipFile(archive_path, "r") as archive:
                infos = archive.infolist()
                names = [info.filename for info in infos]
                if len(names) != len(set(names)):
                    return {"valid": False, "files_checked": 0, "failures": ["archive contains duplicate member names"]}
                if len(names) > 10000 or sum(info.file_size for info in infos) > 100 * 1024 * 1024:
                    return {"valid": False, "files_checked": 0, "failures": ["archive exceeds verification limits"]}
                if any(name.startswith(("/", "\\")) or ".." in Path(name.replace("\\", "/")).parts for name in names):
                    failures.append("archive contains an unsafe member path")
                try:
                    manifest = json.loads(archive.read("manifest.json"))
                except (KeyError, json.JSONDecodeError, UnicodeDecodeError, zipfile.BadZipFile):
                    return {"valid": False, "files_checked": 0, "failures": ["manifest.json is missing or invalid"]}
                if not isinstance(manifest, dict):
                    return {"valid": False, "files_checked": 0, "failures": ["manifest.json must contain a JSON object"]}
                if manifest.get("format") != "seek-investigation-export-v1":
                    failures.append("unsupported export manifest format")
                declared = manifest.get("files")
                if not isinstance(declared, dict):
                    failures.append("manifest file list is invalid")
                    declared = {}
                if len(declared) > 10000:
                    return {"valid": False, "files_checked": 0, "failures": ["manifest declares too many files"]}
                for name, expected in declared.items():
                    if not isinstance(name, str) or name.startswith(("/", "\\")) or ".." in Path(name.replace("\\", "/")).parts:
                        failures.append("manifest contains an unsafe file path")
                        continue
                    if name not in names:
                        failures.append(f"missing export member: {name}")
                        continue
                    if (not isinstance(expected, str) or len(expected) != 64
                            or any(character not in "0123456789abcdef" for character in expected.lower())):
                        failures.append(f"manifest checksum is invalid: {name}")
                        continue
                    actual = hashlib.sha256(archive.read(name)).hexdigest()
                    if actual != expected:
                        failures.append(f"checksum mismatch: {name}")
                for name in names:
                    if name != "manifest.json" and name not in declared:
                        failures.append(f"undeclared export member: {name}")
                return {"valid": not failures, "files_checked": len(declared), "failures": failures}
        except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as exc:
            return {"valid": False, "files_checked": 0, "failures": [f"export package could not be verified: {exc.__class__.__name__}"]}

    def summary(self) -> dict[str, Any]:
        with self._connection() as connection:
            evidence_count = connection.execute("SELECT COUNT(*) FROM evidence").fetchone()[0]
            investigations = connection.execute("SELECT COUNT(*) FROM investigations").fetchone()[0]
            open_cases = connection.execute("SELECT COUNT(*) FROM investigations WHERE status='open'").fetchone()[0]
            audit_count = connection.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
            return {"evidence_count": evidence_count, "investigation_count": investigations,
                    "open_investigations": open_cases, "audit_event_count": audit_count,
                    "search_engine": "sqlite-fts5" if self.fts_available else "sqlite-like",
                    "application_version": __version__}
