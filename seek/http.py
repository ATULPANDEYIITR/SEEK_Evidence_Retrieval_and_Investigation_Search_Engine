"""Same-origin, bounded HTTP API and static workspace server."""

from __future__ import annotations

import ipaddress
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .config import MAX_REQUEST_BYTES
from .errors import NotFoundError, SeekError, ValidationError
from .store import EvidenceStore

WEB_ROOT = Path(__file__).resolve().parent / "web"


class SeekHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, store: EvidenceStore, allow_remote: bool = False):
        self.store = store
        self.allow_remote = allow_remote
        super().__init__(address, handler)


def _json_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def make_handler(store: EvidenceStore):
    class Handler(BaseHTTPRequestHandler):
        server_version = "SEEK/2.0"
        sys_version = ""

        def log_message(self, fmt: str, *args) -> None:
            # Keep local evidence content out of routine access logs.
            return

        def _headers(self, content_type: str, length: int) -> None:
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.send_header("Cache-Control", "no-store")

        def _send(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
            self.send_response(status)
            self._headers(content_type, len(body))
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status: int, value: object) -> None:
            self._send(status, _json_bytes(value))

        def _validate_request_origin(self) -> bool:
            host_header = self.headers.get("Host", "")
            try:
                host = urlsplit("//" + host_header).hostname
            except ValueError:
                host = None
            if not host:
                self._send_json(400, {"error": "A valid Host header is required."})
                return False
            allowed = {"localhost", "127.0.0.1", "::1", str(self.server.server_address[0]).strip("[]").casefold()}
            if not self.server.allow_remote and host.casefold() not in allowed:
                self._send_json(421, {"error": "Host is not permitted by the local-only server policy."})
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlsplit(origin)
                origin_host = (parsed.hostname or "").casefold()
                host_name = host.casefold()
                try:
                    actual_port = parsed.port or (443 if parsed.scheme == "https" else 80)
                    host_port = urlsplit("//" + host_header).port or 80
                except ValueError:
                    self._send_json(403, {"error": "Cross-origin requests are not permitted."})
                    return False
                if parsed.scheme not in {"http", "https"} or origin_host != host_name or actual_port != host_port or (not self.server.allow_remote and origin_host not in allowed):
                    self._send_json(403, {"error": "Cross-origin requests are not permitted."})
                    return False
            return True

        def _body(self) -> dict:
            raw_length = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_length)
            except ValueError:
                raise ValidationError("Content-Length must be an integer.")
            if length < 0:
                raise ValidationError("Content-Length cannot be negative.")
            if length > MAX_REQUEST_BYTES:
                raise OverflowError("Request body exceeds the 1 MiB limit.")
            raw = self.rfile.read(length)
            try:
                value = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValidationError("Request body must be valid UTF-8 JSON.") from exc
            if not isinstance(value, dict):
                raise ValidationError("Request body must be a JSON object.")
            return value

        @staticmethod
        def _query_int(query: dict[str, list[str]], name: str, default: int) -> int:
            raw = query.get(name, [str(default)])[0]
            try:
                return int(raw)
            except ValueError as exc:
                raise ValidationError(f"Query parameter '{name}' must be an integer.") from exc

        def do_GET(self) -> None:
            if not self._validate_request_origin():
                return
            parsed = urlsplit(self.path)
            path = parsed.path
            query = parse_qs(parsed.query, keep_blank_values=True)
            try:
                if path == "/api/v1/health":
                    self._send_json(200, {"status": "ok", "version": __version__, "database": "connected"})
                elif path == "/api/v1/summary":
                    self._send_json(200, store.summary())
                elif path == "/api/v1/evidence":
                    result = store.list_evidence(limit=self._query_int(query, "limit", 50), offset=self._query_int(query, "offset", 0))
                    self._send_json(200, result)
                elif path.startswith("/api/v1/evidence/"):
                    evidence_id = self._path_id(path, "/api/v1/evidence/")
                    self._send_json(200, store.get_evidence(evidence_id))
                elif path == "/api/v1/search":
                    result = store.search(query.get("q", [""])[0], limit=self._query_int(query, "limit", 20), offset=self._query_int(query, "offset", 0))
                    self._send_json(200, result)
                elif path == "/api/v1/investigations":
                    result = store.list_investigations(limit=self._query_int(query, "limit", 50), offset=self._query_int(query, "offset", 0))
                    self._send_json(200, result)
                elif path.startswith("/api/v1/investigations/") and path.endswith("/timeline"):
                    case_id = self._path_id(path, "/api/v1/investigations/", suffix="/timeline")
                    self._send_json(200, {"items": store.timeline(case_id)})
                elif path.startswith("/api/v1/investigations/") and path.endswith("/export"):
                    case_id = self._path_id(path, "/api/v1/investigations/", suffix="/export")
                    from tempfile import TemporaryDirectory
                    with TemporaryDirectory(prefix="seek-export-") as directory:
                        export_path = store.export_investigation(case_id, Path(directory) / f"investigation-{case_id}.zip")
                        payload = export_path.read_bytes()
                    self.send_response(200)
                    self._headers("application/zip", len(payload))
                    self.send_header("Content-Disposition", f'attachment; filename="seek-investigation-{case_id}.zip"')
                    self.end_headers()
                    self.wfile.write(payload)
                elif path.startswith("/api/v1/investigations/"):
                    case_id = self._path_id(path, "/api/v1/investigations/")
                    self._send_json(200, store.get_investigation(case_id))
                elif path == "/api/v1/audit":
                    self._send_json(200, store.list_audit_events(limit=self._query_int(query, "limit", 50), offset=self._query_int(query, "offset", 0)))
                elif path == "/api/v1/verify":
                    report = store.verify_integrity()
                    self._send_json(200 if report["valid"] else 409, report)
                elif path in {"/", "/index.html", "/app.js", "/app.css"}:
                    self._serve_static(path)
                else:
                    raise NotFoundError("Route was not found.")
            except OverflowError as exc:
                self._send_json(413, {"error": str(exc)})
            except ValidationError as exc:
                self._send_json(400, {"error": str(exc)})
            except NotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
            except SeekError as exc:
                self._send_json(400, {"error": str(exc)})
            except (OSError, ValueError) as exc:
                self._send_json(500, {"error": "The request could not be completed."})

        def do_POST(self) -> None:
            if not self._validate_request_origin():
                return
            parsed = urlsplit(self.path)
            path = parsed.path
            try:
                body = self._body()
                if path == "/api/v1/evidence":
                    result = store.ingest_text(body.get("content"), title=body.get("title", "Untitled evidence"),
                                               source_name=body.get("source_name", "manual-entry"),
                                               media_type=body.get("media_type", "text/plain; charset=utf-8"),
                                               tags=body.get("tags"), metadata=body.get("metadata"))
                    self._send_json(201 if result["created"] else 200, result)
                elif path == "/api/v1/investigations":
                    result = store.create_investigation(body.get("title"), body.get("description", ""))
                    self._send_json(201, result)
                elif path.startswith("/api/v1/investigations/") and path.endswith("/evidence"):
                    case_id = self._path_id(path, "/api/v1/investigations/", suffix="/evidence")
                    try:
                        evidence_id = int(body.get("evidence_id"))
                    except (TypeError, ValueError) as exc:
                        raise ValidationError("evidence_id must be an integer.") from exc
                    result = store.link_evidence(case_id, evidence_id)
                    self._send_json(201 if result["created"] else 200, result)
                elif path.startswith("/api/v1/investigations/") and path.endswith("/notes"):
                    case_id = self._path_id(path, "/api/v1/investigations/", suffix="/notes")
                    result = store.add_note(case_id, body.get("body"), author=body.get("author", "local-operator"))
                    self._send_json(201, result)
                else:
                    raise NotFoundError("Route was not found.")
            except OverflowError as exc:
                self._send_json(413, {"error": str(exc)})
            except ValidationError as exc:
                self._send_json(400, {"error": str(exc)})
            except NotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
            except SeekError as exc:
                self._send_json(400, {"error": str(exc)})
            except (OSError, ValueError) as exc:
                self._send_json(500, {"error": "The request could not be completed."})

        def do_PATCH(self) -> None:
            if not self._validate_request_origin():
                return
            path = urlsplit(self.path).path
            try:
                body = self._body()
                if path.startswith("/api/v1/investigations/"):
                    case_id = self._path_id(path, "/api/v1/investigations/")
                    result = store.update_investigation(case_id, title=body.get("title"),
                                                        description=body.get("description"), status=body.get("status"))
                    self._send_json(200, result)
                else:
                    raise NotFoundError("Route was not found.")
            except ValidationError as exc:
                self._send_json(400, {"error": str(exc)})
            except NotFoundError as exc:
                self._send_json(404, {"error": str(exc)})

        def _path_id(self, path: str, prefix: str, suffix: str = "") -> int:
            raw = path[len(prefix):]
            if suffix:
                if not raw.endswith(suffix):
                    raise NotFoundError("Route was not found.")
                raw = raw[:-len(suffix)]
            if "/" in raw or not raw.isdigit():
                raise NotFoundError("Route was not found.")
            return int(raw)

        def _serve_static(self, path: str) -> None:
            name = "index.html" if path in {"/", "/index.html"} else path.lstrip("/")
            target = (WEB_ROOT / name).resolve()
            if target.parent != WEB_ROOT.resolve() or not target.is_file():
                raise NotFoundError("Static asset was not found.")
            payload = target.read_bytes()
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
                content_type += "; charset=utf-8"
            self._send(200, payload, content_type)

    return Handler


def create_server(store: EvidenceStore, host: str = "127.0.0.1", port: int = 8765, *, allow_remote: bool = False) -> SeekHTTPServer:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        if host != "localhost":
            raise ValidationError("Use an IP address or localhost as the bind host.")
        address = ipaddress.ip_address("127.0.0.1")
    if not address.is_loopback and not allow_remote:
        raise ValidationError("SEEK binds to loopback by default. Pass --allow-remote only when protected by a trusted access-control layer.")
    if not 0 <= int(port) <= 65535:
        raise ValidationError("Port must be between 0 and 65535.")
    return SeekHTTPServer((host, int(port)), make_handler(store), store, allow_remote=allow_remote)


def serve(store: EvidenceStore, *, host: str = "127.0.0.1", port: int = 8765, allow_remote: bool = False) -> None:
    server = create_server(store, host, port, allow_remote=allow_remote)
    print(f"SEEK {__version__} listening at http://{host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping SEEK.")
    finally:
        server.server_close()
