# SEEK HTTP API

Base URL: `http://127.0.0.1:8765/api/v1` (default local server). All request and response bodies use UTF-8 JSON unless the endpoint returns an export ZIP. No CORS access is enabled.

## Common behavior

- JSON request bodies must be objects and are limited to 1 MiB.
- Evidence text is limited to 10 MiB at the domain layer; browser JSON requests have the smaller HTTP request limit.
- Search queries are limited to 200 characters and at most 12 searchable tokens.
- List endpoints accept `limit` (1–100) and `offset` (0–1,000,000).
- Errors return `{"error":"message"}` with HTTP 400, 404, 413, 421, 403 or 500 as appropriate.

## Endpoints

### Health and summary

`GET /health` returns `status`, application `version` and database state.

`GET /summary` returns evidence, investigation, open-investigation and audit counts plus the search engine.

### Evidence

`GET /evidence?limit=50&offset=0` lists metadata without full content.

`POST /evidence`

```json
{
  "title": "Witness statement",
  "source_name": "statement-01.txt",
  "media_type": "text/plain; charset=utf-8",
  "tags": ["witness", "field-note"],
  "metadata": {"reference": "REF-001"},
  "content": "The witness described a vehicle near the entrance."
}
```

A newly stored item returns HTTP 201 and `created: true`. Duplicate normalized content returns HTTP 200 and the existing evidence record with `created: false`.

`GET /evidence/{id}` returns one evidence record including its text.

### Search

`GET /search?q=vehicle%20entrance&limit=20&offset=0` returns `query`, `items`, `total`, `limit`, `offset` and `engine`. Result items include metadata, a short snippet and an FTS rank when available.

### Investigations

`GET /investigations?limit=50&offset=0` lists case records and linked-evidence counts.

`POST /investigations` accepts `title` and optional `description`.

`GET /investigations/{id}` returns the investigation, linked evidence metadata and notes.

`PATCH /investigations/{id}` accepts any of `title`, `description` and `status`. Status values are `open`, `on_hold` and `closed`.

`POST /investigations/{id}/evidence` accepts `{"evidence_id": 1}`. Repeated links are idempotent.

`POST /investigations/{id}/notes` accepts `{"body":"Follow-up required.","author":"local-operator"}`. Notes are append-only.

`GET /investigations/{id}/timeline` returns case-related audit events in chronological order.

`GET /investigations/{id}/export` returns a ZIP package with `manifest.json`, `investigation.json`, `notes.json` and one text file for each linked evidence record.

### Audit and verification

`GET /audit?limit=50&offset=0` lists audit events in reverse chronological order.

`GET /verify` recomputes evidence, note and audit hashes. It returns HTTP 200 when valid and 409 when a mismatch is detected.
