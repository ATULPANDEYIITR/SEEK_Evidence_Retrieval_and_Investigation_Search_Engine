"""Hash-linked audit event creation and verification."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
import sqlite3
from typing import Any

ZERO_HASH = "0" * 64


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def calculate_event_hash(event: dict[str, Any]) -> str:
    payload = "\n".join(str(event[key]) for key in (
        "id", "occurred_at", "actor", "action", "entity_type", "entity_id",
        "payload_json", "previous_hash"
    ))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_event(
    connection: sqlite3.Connection,
    *,
    action: str,
    entity_type: str,
    entity_id: int | str,
    payload: dict[str, Any] | None = None,
    actor: str = "local-operator",
) -> int:
    """Append an event inside the caller's existing write transaction."""
    last = connection.execute("SELECT id, event_hash FROM audit_events ORDER BY id DESC LIMIT 1").fetchone()
    event_id = (int(last["id"]) + 1) if last else 1
    previous_hash = last["event_hash"] if last else ZERO_HASH
    event = {
        "id": event_id,
        "occurred_at": utc_now(),
        "actor": actor[:120],
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id),
        "payload_json": canonical_json(payload or {}),
        "previous_hash": previous_hash,
    }
    event_hash = calculate_event_hash(event)
    connection.execute("""
        INSERT INTO audit_events
        (id, occurred_at, actor, action, entity_type, entity_id, payload_json, previous_hash, event_hash)
        VALUES (:id, :occurred_at, :actor, :action, :entity_type, :entity_id, :payload_json, :previous_hash, :event_hash)
    """, {**event, "event_hash": event_hash})
    return event_id


def verify_chain(connection: sqlite3.Connection) -> dict[str, Any]:
    rows = connection.execute("SELECT * FROM audit_events ORDER BY id").fetchall()
    previous = ZERO_HASH
    failures: list[str] = []
    for row in rows:
        event = dict(row)
        if event["previous_hash"] != previous:
            failures.append(f"audit event {event['id']} has an invalid previous hash")
        expected = calculate_event_hash(event)
        if event["event_hash"] != expected:
            failures.append(f"audit event {event['id']} hash mismatch")
        previous = event["event_hash"]
    return {"valid": not failures, "events_checked": len(rows), "failures": failures, "head_hash": previous}
