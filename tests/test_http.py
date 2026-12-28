from __future__ import annotations

import json
import http.client
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from seek.errors import ValidationError
from seek.http import create_server
from seek.store import EvidenceStore


class HTTPAPITests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.store = EvidenceStore(Path(self.temporary.name) / "api.sqlite3")
        self.server = create_server(self.store, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temporary.cleanup()

    def request(self, path, *, method="GET", body=None, headers=None):
        raw = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base + path, data=raw, method=method, headers=headers or {})
        with urlopen(request, timeout=3) as response:
            content = response.read()
            if response.headers.get_content_type() == "application/json":
                return response.status, json.loads(content)
            return response.status, content

    def test_health_summary_and_static_workspace(self):
        status, health = self.request("/api/v1/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        status, summary = self.request("/api/v1/summary")
        self.assertEqual(summary["evidence_count"], 0)
        status, html = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"SEEK", html)

    def test_evidence_search_and_investigation_workflow(self):
        status, created = self.request("/api/v1/evidence", method="POST", body={
            "title": "Bridge inspection", "content": "Northern bridge support requires inspection.", "tags": ["bridge"]
        })
        self.assertEqual(status, 201)
        evidence_id = created["evidence"]["id"]
        status, results = self.request("/api/v1/search?q=northern%20bridge")
        self.assertEqual(results["total"], 1)
        status, case = self.request("/api/v1/investigations", method="POST", body={"title": "Bridge case"})
        case_id = case["id"]
        status, linked = self.request(f"/api/v1/investigations/{case_id}/evidence", method="POST", body={"evidence_id": evidence_id})
        self.assertTrue(linked["linked"])
        status, note = self.request(f"/api/v1/investigations/{case_id}/notes", method="POST", body={"body": "Arrange site follow-up."})
        self.assertEqual(note["investigation_id"], case_id)
        status, detail = self.request(f"/api/v1/investigations/{case_id}")
        self.assertEqual(len(detail["evidence"]), 1)
        self.assertEqual(len(detail["notes"]), 1)
        status, timeline = self.request(f"/api/v1/investigations/{case_id}/timeline")
        self.assertGreaterEqual(len(timeline["items"]), 3)
        status, _ = self.request(f"/api/v1/investigations/{case_id}", method="PATCH", body={"status": "closed"})
        self.assertEqual(status, 200)
        status, package = self.request(f"/api/v1/investigations/{case_id}/export")
        self.assertTrue(package.startswith(b"PK"))

    def test_invalid_json_and_missing_routes_return_controlled_errors(self):
        with self.assertRaises(HTTPError) as missing:
            self.request("/api/v1/no-such-route")
        self.assertEqual(missing.exception.code, 404)
        request = Request(self.base + "/api/v1/evidence", data=b"not-json", method="POST",
                          headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as invalid:
            urlopen(request, timeout=3)
        self.assertEqual(invalid.exception.code, 400)

    def test_foreign_host_and_origin_are_rejected(self):
        request = Request(self.base + "/api/v1/health", headers={"Host": "attacker.example"})
        with self.assertRaises(HTTPError) as host_error:
            urlopen(request, timeout=3)
        self.assertEqual(host_error.exception.code, 421)
        request = Request(self.base + "/api/v1/health", headers={"Origin": "https://attacker.example"})
        with self.assertRaises(HTTPError) as origin_error:
            urlopen(request, timeout=3)
        self.assertEqual(origin_error.exception.code, 403)

    def test_request_body_limit_returns_413(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        connection.putrequest("POST", "/api/v1/evidence")
        connection.putheader("Host", f"127.0.0.1:{self.server.server_port}")
        connection.putheader("Content-Type", "application/json")
        connection.putheader("Content-Length", str(1024 * 1024 + 1))
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 413)
        self.assertIn(b"1 MiB", response.read())
        connection.close()

    def test_remote_bind_requires_explicit_opt_in(self):
        with self.assertRaises(ValidationError):
            create_server(self.store, host="0.0.0.0", port=0)


if __name__ == "__main__":
    unittest.main()
