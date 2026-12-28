# Privacy and Data Handling

## Local processing

SEEK runs locally and uses a SQLite database on the host. It does not include telemetry, hosted analytics, remote indexing, cloud sync or external connectors. The application itself makes no outbound network calls.

## What is stored

Evidence content is stored as normalized UTF-8 text. Metadata includes title, source filename/reference, media type, tags, caller-supplied metadata and ingestion time. Case records, notes, SHA-256 fingerprints and audit events are stored in the same database.

The browser UI does not transmit form content to a third-party origin. The local server accepts API requests from its own origin and emits a restrictive Content Security Policy.

## Data minimization and handling

- Do not ingest personal or classified information unless the host, storage path, access controls, backup location and retention policy are approved for that data.
- Restrict OS permissions on the database directory and exported packages.
- Encrypt device storage and backups using organization-approved controls.
- Avoid screenshots, terminal transcripts and issue reports that reveal evidence content.
- Define retention, legal hold, redaction and deletion policies before operational use.

## Limitations

The current release does not encrypt database content at application level, offer user authentication, redact exports or securely erase records. Deleting a file or database row at the filesystem level is not guaranteed secure erasure. The local audit chain is not an independent immutable record.
