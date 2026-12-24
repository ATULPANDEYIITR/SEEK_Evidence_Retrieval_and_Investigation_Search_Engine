# SEEK Delivery Plan

## Product direction

SEEK (Evidence Retrieval and Investigation Search Engine) is a local-first evidence workspace for collecting text evidence, searching it quickly, organizing it into investigations, and retaining a transparent audit trail. The first release prioritizes reliable, explainable retrieval and safe local operation over external integrations or cloud services.

## Definition of done

- [ ] A documented Python 3.11+ application starts locally with one command and binds to loopback by default.
- [ ] Evidence can be ingested from supported text-based files and directly from the user interface.
- [ ] Evidence is deduplicated by content hash and retains source metadata, timestamps, and tags.
- [ ] Full-text search returns ranked, bounded results with useful snippets and deterministic behavior.
- [ ] Investigations can be created, listed, and linked to evidence.
- [ ] Evidence and investigation changes produce an append-only audit trail.
- [ ] API input sizes, paths, pagination, and errors are validated; untrusted evidence is rendered as text.
- [ ] Responsive, keyboard-accessible UI supports dashboard, search, evidence, and investigations.
- [ ] Unit and integration tests cover core workflows, validation, storage, and API behavior.
- [ ] CI installs the project, runs tests, and builds the native C++ companion.
- [ ] README, CHANGELOG, PLAN, PROGRESS, and environment example are accurate.
- [ ] A fresh local source snapshot can be installed, tested, and run using only the README.
- [ ] No secrets, new paid services, visibility changes, or license changes are introduced.

## Milestones

### M0 — Preserve and inspect
- Verify repository identity, default branch, and write access.
- Preserve the starting commit before edits.
- Inspect source files, history, issues, pull requests, and workflows.
- Record environment constraints and baseline behavior.

### M1 — Reliable evidence core
- Implement configuration, SQLite schema, migrations-on-start, evidence ingestion, hashing, deduplication, search, investigations, and audit events.
- Provide CLI commands for initialization, ingestion, search, and serving.
- Add unit/integration tests before expanding the interface.

### M2 — Investigation workspace UI
- Add a polished responsive local UI with accessible navigation, dashboard metrics, evidence intake, search results, case management, and detail views.
- Keep client rendering text-safe and API requests same-origin.

### M3 — Security and operational readiness
- Add bounded request handling, validation, safe static-file serving, security headers, predictable errors, and safe defaults.
- Add CI, native C++ smoke utility checks, and environment configuration.

### M4 — Documentation and verification
- Complete setup, usage, API, data model, privacy, deployment, and troubleshooting documentation.
- Run all available checks against a locally reconstructed source snapshot.
- Verify repository contents, commits, and CI status where available.
- Report all environmental blockers; do not claim unavailable checks passed.

## Prioritized risks and decisions

1. **Local-first privacy:** bind to `127.0.0.1` by default; no telemetry, external calls, or hosted dependencies.
2. **Evidence integrity:** keep the original submitted text, store SHA-256, and make duplicate ingestion idempotent.
3. **Retrieval quality:** use SQLite FTS5 BM25 ranking with a safe parameterized fallback where FTS5 is unavailable.
4. **Auditability:** record append-only events for evidence and investigation mutations; do not claim cryptographic chain-of-custody certification.
5. **File handling:** support plain text, Markdown, CSV, JSON, HTML, and DOCX with standard-library extraction; PDF extraction is optional via `pypdf`.
6. **Scope:** no external data connectors, user accounts, cloud hosting, collaborative access, or legal/evidentiary certification in this release.
