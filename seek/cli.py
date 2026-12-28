"""Command-line interface for SEEK."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .config import database_path
from .errors import SeekError
from .extract import extract_text
from .http import serve
from .store import EvidenceStore


def _store(db: str | None) -> EvidenceStore:
    return EvidenceStore(Path(db).expanduser() if db else database_path())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="seek", description="Local-first evidence retrieval and investigation workspace.")
    parser.add_argument("--db", help="SQLite database path (overrides SEEK_DB_PATH).")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="Initialize the evidence database.")
    ingest = commands.add_parser("ingest", help="Ingest a supported text file.")
    ingest.add_argument("path")
    ingest.add_argument("--title")
    ingest.add_argument("--tag", action="append", default=[])
    search = commands.add_parser("search", help="Search indexed evidence.")
    search.add_argument("query", nargs="+")
    search.add_argument("--limit", type=int, default=20)
    case = commands.add_parser("case-create", help="Create an investigation.")
    case.add_argument("title")
    case.add_argument("--description", default="")
    link = commands.add_parser("case-link", help="Link evidence to an investigation.")
    link.add_argument("investigation_id", type=int)
    link.add_argument("evidence_id", type=int)
    note = commands.add_parser("case-note", help="Append a note to an investigation.")
    note.add_argument("investigation_id", type=int)
    note.add_argument("body")
    commands.add_parser("verify", help="Verify evidence, note, and audit hashes.")
    backup = commands.add_parser("backup", help="Create a consistent SQLite backup.")
    backup.add_argument("destination")
    server = commands.add_parser("serve", help="Start the local browser workspace.")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8765)
    server.add_argument("--allow-remote", action="store_true", help="Explicitly allow non-loopback binding. Use only behind a trusted access-control layer.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        store = _store(args.db)
        if args.command == "init":
            print(json.dumps({"database": str(store.path), "fts5": store.fts_available, "summary": store.summary()}, indent=2))
        elif args.command == "ingest":
            content, media_type = extract_text(args.path)
            result = store.ingest_text(content, title=args.title or Path(args.path).name,
                                       source_name=str(Path(args.path).name), media_type=media_type, tags=args.tag)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.command == "search":
            print(json.dumps(store.search(" ".join(args.query), limit=args.limit), ensure_ascii=False, indent=2))
        elif args.command == "case-create":
            print(json.dumps(store.create_investigation(args.title, args.description), ensure_ascii=False, indent=2))
        elif args.command == "case-link":
            print(json.dumps(store.link_evidence(args.investigation_id, args.evidence_id), indent=2))
        elif args.command == "case-note":
            print(json.dumps(store.add_note(args.investigation_id, args.body), ensure_ascii=False, indent=2))
        elif args.command == "verify":
            result = store.verify_integrity()
            print(json.dumps(result, indent=2))
            return 0 if result["valid"] else 2
        elif args.command == "backup":
            print(json.dumps({"backup": str(store.backup(args.destination))}, indent=2))
        elif args.command == "serve":
            serve(store, host=args.host, port=args.port, allow_remote=args.allow_remote)
        return 0
    except (SeekError, OSError, ValueError) as exc:
        print(f"seek: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
