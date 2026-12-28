# SEEK Product and Engineering Roadmap

## Product direction

SEEK is a local-first evidence workspace for collecting text evidence, searching it quickly, organizing it into investigations, and retaining a transparent audit trail. The Python application and SQLite database are the product core. The C++17 companion is limited to native diagnostics and build validation.

## v2.0 implementation scope

- [x] Python 3.11+ modular application with CLI.
- [x] Local SQLite database initialization and schema versioning.
- [x] UTF-8 ingestion for TXT, Markdown, CSV, JSON, HTML, XML and logs.
- [x] SHA-256 content deduplication, source metadata and tags.
- [x] Ranked full-text search using FTS5 and a fallback.
- [x] Investigation creation, updates, evidence links, notes and timelines.
- [x] Hash-linked audit events and integrity verification.
- [x] Case export packages with manifest and file checksums.
- [x] SQLite online backups.
- [x] Bounded same-origin HTTP API, localhost default binding and responsive UI.
- [x] Unit, extraction and HTTP integration tests.
- [x] C++17 diagnostics companion and GitHub Actions CI.
- [x] Setup, API, architecture, privacy and operations docs.

## Prioritized follow-on opportunities

1. Pluggable PDF/DOCX parsers with explicit dependency and file-size controls.
2. OCR pipeline with provenance and extraction confidence labels.
3. Original-file byte preservation alongside normalized searchable text.
4. Evidence versioning and signed operator actions.
5. External timestamping or immutable storage integration.
6. More advanced search filters, facets and saved queries.
7. Configurable ranking and relevance evaluation corpus.
8. Evidence relationship graph and entity resolution.
9. Duplicate/similarity detection beyond exact hashes.
10. Structured provenance fields and source reliability assessments.
11. Case access roles and per-user authentication for trusted network deployments.
12. Encryption-at-rest key management and secure key rotation.
13. Data retention, legal hold and controlled deletion workflows.
14. Redaction and export disclosure controls.
15. Bulk import with resumable jobs and quarantine handling.
16. Malware scanning integration for untrusted file uploads.
17. Audit log export, rotation and remote anchoring.
18. Database migrations with rollback and schema compatibility tests.
19. Load tests, query plans and larger corpus benchmarking.
20. Browser accessibility and automated end-to-end UI testing.
21. OpenAPI schema generation and contract testing.
22. Container deployment profile with secret handling and persistent volumes.
23. Observability metrics and structured application logs.
24. Backup restore drills and disaster recovery runbooks.
25. Optional API tokens and rate limiting for controlled integrations.

## Definition of done for v2.0

- The application starts locally with one command and binds to loopback by default.
- Evidence ingestion is bounded, validated, deduplicated and searchable.
- Casework and audit operations are integrated with the database.
- API and UI inputs are bounded and untrusted evidence is rendered as text.
- Automated tests cover core and HTTP workflows.
- CI builds the native companion and executes the Python test suite.
- Documentation describes the actual implemented behavior and remaining limitations.

## Explicit non-goals

This release is not a hosted multi-tenant system, does not include external data connectors, and does not claim legal certification or cryptographically immutable evidence custody. Those require separate threat modeling and independent review.
