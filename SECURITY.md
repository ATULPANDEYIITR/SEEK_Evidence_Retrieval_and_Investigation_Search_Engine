# Security Policy

## Supported use

SEEK v2.0 is designed for a single operator on a trusted local machine. It is not designed as an internet-facing or shared multi-user service.

## Reporting a vulnerability

Please do not publish sensitive evidence, database files, credentials or exploit details in a public issue. Contact the repository owner through a private channel and provide a minimal reproducible description, impact and affected revision.

## Current security controls

- HTTP binds to loopback by default. A non-loopback bind requires an explicit `--allow-remote` flag.
- Request body, text ingestion, search, title, tag and pagination limits are enforced.
- API requests validate Host and Origin, return restrictive browser security headers, and do not enable CORS.
- The UI inserts untrusted evidence as text nodes rather than HTML.
- SQLite foreign keys are enabled; evidence, case notes and audit events are protected by append-only triggers.
- Evidence and note content hashes plus a hash-linked audit sequence can be checked with `seek verify`.

## Important limitations

- There is no user authentication, role-based access control, remote API token or multi-user isolation.
- `--allow-remote` is unsafe without an external trusted access-control boundary, TLS termination, network filtering and a deployment threat model.
- A machine administrator or database-file owner can alter the database, drop triggers or replace backups. Local hashes are not equivalent to digital signatures, independent timestamping or immutable custody.
- Uploaded/imported files are not malware-scanned. Only text-based formats are supported by the built-in parser.
- Backups and exports contain evidence content and must be handled as sensitive data.

## Security review checklist before network deployment

1. Add authenticated identities, least-privilege roles and session/CSRF controls.
2. Add TLS and trusted reverse-proxy configuration with strict forwarded-header handling.
3. Add request rate limiting, structured security events and abuse monitoring.
4. Define encryption-at-rest, key management, backup encryption and key rotation.
5. Threat-model tenant isolation, retention, redaction and audit anchoring.
6. Run dependency, static analysis, penetration and recovery testing.
