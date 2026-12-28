# SEEK Architecture

## Context

SEEK v2.0 is a local-first, single-operator evidence workspace. The Python package owns application behavior; SQLite stores evidence, casework and activity; the built-in HTTP server serves the browser workspace and versioned API. There are no external runtime services.

## Components

- `seek.cli`: command parsing and process entry point.
- `seek.config`: environment-backed paths and safety limits.
- `seek.db`: SQLite connection policy, schema version and append-only triggers.
- `seek.extract`: bounded UTF-8 extraction for supported text file types.
- `seek.store`: domain operations, deduplication, retrieval, investigations, exports, backups and integrity checks.
- `seek.audit`: canonical event serialization, SHA-256 hash linking and audit verification.
- `seek.http`: bounded same-origin HTTP interface and static asset serving.
- `seek/web`: browser workspace. User-provided evidence is added with `textContent`/DOM text nodes, not HTML parsing.
- `main.cpp`: independent C++17 diagnostics utility; it does not duplicate Python business logic.

## Data model

`evidence` stores normalized UTF-8 text, source name, media type, tags, metadata, SHA-256 and ingestion time. `investigations` stores case metadata. `investigation_evidence` links cases to evidence. `case_notes` stores append-only notes with a content fingerprint. `audit_events` forms a hash-linked event sequence containing a previous-event hash and event hash.

SQLite FTS5 indexes evidence title, content and tags when the runtime supports it. The application falls back to parameterized `LIKE` matching otherwise. Search input is reduced to bounded Unicode word tokens before constructing an FTS expression.

## Integrity model

Evidence and notes are protected from update/delete by database triggers. Audit rows are protected from update/delete and each new event includes the prior event hash. `seek verify` re-computes evidence and note SHA-256 values and verifies the audit sequence. An operator with direct database-file control can bypass these local controls; use independent signing, timestamping or immutable storage for stronger custody guarantees.

## Request flow

The browser makes same-origin requests to `/api/v1`. The handler validates Host and optional Origin headers, enforces a one-megabyte JSON body limit, validates route parameters through the service layer, and serializes predictable JSON errors. The server binds to `127.0.0.1` by default.

## Extension points

Future parsers should be isolated behind `seek.extract`; any external indexing or storage integration should be an explicit service adapter. Before multi-user deployment, authentication and authorization must be designed at the domain and API layers rather than inferred from the current local-only operating model.
