# Operations Guide

## Data location

By default, SEEK stores its database at `~/.seek/seek.sqlite3`. Configure `SEEK_HOME` to change the data directory or `SEEK_DB_PATH` to select an explicit file path. `SEEK_DB_PATH` takes precedence over the home directory setting.

Set environment variables before running the CLI. Do not put credentials or evidence content in `.env` files or terminal history.

## Startup

```bash
seek init
seek serve --host 127.0.0.1 --port 8765
```

Use a port other than 8765 when it is already occupied. Do not expose this server to a network. `--allow-remote` only disables the loopback bind restriction; it does not add authentication or TLS.

## Evidence ingestion

The CLI accepts UTF-8 `.txt`, `.md`, `.markdown`, `.csv`, `.json`, `.html`, `.htm`, `.log` and `.xml` files up to 10 MiB. HTML script/style content is omitted. JSON is parsed and pretty-printed; CSV is converted into readable row text. The source filename and media type are retained. Original source bytes are not retained by this release.

## Backup and restore

Create a consistent database backup with:

```bash
seek backup ./backups/seek-backup.sqlite3
```

To restore, stop SEEK, preserve the active database and its WAL files, then replace the database using a verified backup. Start SEEK and run `seek verify`. Practice restore procedures before relying on them operationally. Backup encryption is not built in.

## Integrity checks

```bash
seek verify
```

A valid report means current record hashes and the local audit chain match stored values. It does not prove who created evidence, when a source existed independently, or that the host administrator could not alter the database.

## Export verification

A ZIP package has a manifest with SHA-256 checksums. The `EvidenceStore.verify_export()` service method can verify a package without extracting files. Keep exports in access-controlled storage; they contain copied evidence text.

## Troubleshooting

- `database is locked`: stop duplicate processes using the same database and retry; SQLite busy timeout is 10 seconds.
- `FTS5 unavailable`: search automatically uses a parameterized SQLite `LIKE` fallback.
- `Host is not permitted`: use the loopback URL printed by SEEK and do not access the service through an untrusted reverse proxy.
- `Cross-origin requests are not permitted`: access the browser from the exact local origin and port printed by the server.
- `Unsupported file type`: convert the source to a supported UTF-8 text format through an approved process; do not rename a binary file to `.txt`.
