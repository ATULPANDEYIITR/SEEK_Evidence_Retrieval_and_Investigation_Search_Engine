# SEEK — Evidence Retrieval and Investigation Search Engine

SEEK is a local-first evidence workspace for collecting text evidence, retrieving relevant material, organizing records into investigations, and maintaining a verifiable activity history. It is designed for a single local operator and does not send evidence to external services.

> **Operational boundary:** SEEK is an evidence-organization and retrieval aid. Hashes and local audit records help detect accidental or unauthorized changes, but they do not constitute a certified chain of custody, legal admissibility determination, or external immutable ledger.

## Capabilities

- Ingest UTF-8 text, Markdown, CSV, JSON, HTML, XML and log files from the CLI; paste text through the browser workspace.
- Deduplicate normalized content by SHA-256 while retaining title, source reference, media type, tags and metadata.
- Search using SQLite FTS5 ranking when available, with a bounded SQLite `LIKE` fallback.
- Create investigations, link evidence, append notes and review a chronological event timeline.
- Verify evidence and note fingerprints plus the hash-linked audit event sequence.
- Export an investigation as a ZIP package with a manifest and per-file SHA-256 checksums; verify an export without extracting it.
- Create consistent SQLite backups using the online backup API.
- Use a same-origin JSON API and responsive browser workspace.
- Run the C++17 diagnostics companion and automated Python/C++ checks.

## Requirements

- Python 3.11 or newer.
- SQLite supplied by Python. SQLite FTS5 is preferred but not mandatory.
- CMake 3.20+ and a C++17 compiler for the diagnostics companion.
- No mandatory third-party Python runtime dependencies.

## Install and run

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install .
seek init
seek serve
```

Open `http://127.0.0.1:8765` in a browser. The server binds to loopback by default. Stop it with `Ctrl+C`.

For a source checkout without installing the console script, use `python -m seek init` and `python -m seek serve`.

## CLI examples

```bash
seek ingest ./evidence/statement.txt --title "Witness statement" --tag witness --tag 2026
seek search "vehicle registration"
seek case-create "Vehicle inquiry" --description "Review statements and inspection records"
seek case-link 1 1
seek case-note 1 "Request independent review of the timestamp."
seek verify
seek backup ./backups/seek-backup.sqlite3
```

`seek --db ./data/seek.sqlite3 init` selects an explicit database path. Otherwise SEEK uses `SEEK_DB_PATH`, then `SEEK_HOME`, and finally `~/.seek/seek.sqlite3`.

## API overview

The browser workspace uses these same-origin endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Service health and version |
| GET | `/api/v1/summary` | Workspace counts and search engine |
| GET / POST | `/api/v1/evidence` | List or add evidence |
| GET | `/api/v1/evidence/{id}` | Retrieve an evidence record |
| GET | `/api/v1/search?q=...` | Ranked evidence retrieval |
| GET / POST | `/api/v1/investigations` | List or create investigations |
| GET / PATCH | `/api/v1/investigations/{id}` | Read or update case metadata |
| POST | `/api/v1/investigations/{id}/evidence` | Link evidence to a case |
| POST | `/api/v1/investigations/{id}/notes` | Append an investigation note |
| GET | `/api/v1/investigations/{id}/timeline` | Read case activity |
| GET | `/api/v1/investigations/{id}/export` | Download a checksummed ZIP package |
| GET | `/api/v1/audit` | Read audit events |
| GET | `/api/v1/verify` | Verify local integrity state |

See [docs/API.md](docs/API.md) for request and response examples.

## Security and privacy defaults

- Localhost-only binding by default; remote binding requires an explicit CLI opt-in and a separately configured trusted access-control layer.
- No user accounts, external authentication provider, telemetry, analytics beacon or outbound connector is included.
- Request bodies and ingestion files are bounded; API inputs are validated.
- Untrusted evidence is rendered using DOM text nodes, not injected as HTML.
- Evidence, notes and audit events have database-level append-only protections.
- The browser API rejects unexpected Host and cross-origin requests and emits restrictive security headers.

Read [SECURITY.md](SECURITY.md), [docs/PRIVACY.md](docs/PRIVACY.md) and [docs/OPERATIONS.md](docs/OPERATIONS.md) before handling sensitive records. SEEK is not a multi-user or internet-facing deployment without additional security engineering.

## Tests and native build

```bash
python -m compileall -q seek tests main.py
python -m unittest discover -s tests -v
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
./build/seek-diagnostics --version
```

GitHub Actions runs the Python suite on Python 3.11, 3.12 and 3.13, and builds/tests the C++17 companion.

## Repository layout

```text
seek/                 Application package: configuration, database, domain services, API, CLI
seek/web/             Local browser workspace assets
tests/                Unit, extraction and HTTP integration tests
docs/                 Architecture, API, privacy and operations guides
.github/workflows/    CI automation
main.py               Backward-compatible Python entry point
main.cpp              C++17 diagnostics companion
CMakeLists.txt        Native build and CTest configuration
```

## Current limitations

- File ingestion is text-oriented; binary PDF, DOCX, image and audio extraction is not implemented in this release.
- Authentication, multi-user permissions, remote collaboration and cloud storage are intentionally not included.
- Local SQLite files and local audit hashes are not tamper-proof against an operator with full database and filesystem control.
- Search ranking depends on SQLite FTS5 availability; the fallback is functional but less precise.
- No external deployment target is configured or required.

See [CHANGELOG.md](CHANGELOG.md) for release notes and [PLAN.md](PLAN.md) for planned work.
