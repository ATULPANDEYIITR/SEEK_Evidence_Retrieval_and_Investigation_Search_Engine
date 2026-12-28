# Changelog

All notable project changes are recorded here.

## [2.0.0] - 2026-12-28

### Added
- Modular Python package with a CLI, SQLite persistence and versioned schema initialization.
- UTF-8 text ingestion for plain text, Markdown, CSV, JSON, HTML, XML and logs.
- SHA-256 deduplication and SQLite FTS5 ranked retrieval with a `LIKE` fallback.
- Investigation records, evidence links, append-only notes and case timelines.
- Hash-linked audit events plus evidence, note and audit integrity verification.
- Investigation ZIP export with a manifest and checksums, plus export verification.
- Consistent SQLite online backups.
- Bounded same-origin HTTP API and responsive local browser workspace.
- Local-only server defaults, request validation and restrictive browser security headers.
- Python unit/API tests, C++17 diagnostics companion, CMake/CTest and GitHub Actions workflow.
- Architecture, API, privacy and operator documentation.

### Security notes
- SEEK remains a single-operator local application. It does not provide multi-user authentication or certified chain-of-custody controls.
