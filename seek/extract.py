"""Bounded, dependency-free extraction of supported text formats."""

from __future__ import annotations

import csv
import io
import json
from html.parser import HTMLParser
from pathlib import Path

from .config import MAX_INGEST_BYTES
from .errors import ValidationError

SUPPORTED_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".html", ".htm", ".log", ".xml"}


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript"}:
            self.skip_depth += 1
        elif tag.lower() in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "section"} and not self.skip_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        elif tag.lower() in {"p", "div", "li", "tr", "section"} and not self.skip_depth:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)


def normalize_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = "\n".join(line.rstrip() for line in value.split("\n"))
    return value.strip()


def extract_text(path: str | Path, *, max_bytes: int = MAX_INGEST_BYTES) -> tuple[str, str]:
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValidationError(f"Unsupported file type '{suffix or '(none)'}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}.")
    try:
        size = source.stat().st_size
    except OSError as exc:
        raise ValidationError(f"Unable to read source file: {exc}") from exc
    if size > max_bytes:
        raise ValidationError(f"File exceeds the {max_bytes}-byte ingestion limit.")
    try:
        raw = source.read_bytes()
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Only UTF-8 text files are supported.") from exc
    except OSError as exc:
        raise ValidationError(f"Unable to read source file: {exc}") from exc

    if suffix in {".html", ".htm", ".xml"}:
        parser = _TextHTMLParser()
        parser.feed(decoded)
        parser.close()
        decoded = " ".join(" ".join(parser.parts).split())
    elif suffix == ".json":
        try:
            parsed = json.loads(decoded)
            decoded = json.dumps(parsed, ensure_ascii=False, indent=2)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Invalid JSON source: {exc.msg} at line {exc.lineno}.") from exc
    elif suffix == ".csv":
        try:
            rows = list(csv.reader(io.StringIO(decoded)))
            decoded = "\n".join(" | ".join(cell.strip() for cell in row) for row in rows)
        except csv.Error as exc:
            raise ValidationError(f"Invalid CSV source: {exc}") from exc

    content = normalize_text(decoded)
    if not content:
        raise ValidationError("Source file contains no extractable text.")
    return content, "text/plain; charset=utf-8"
