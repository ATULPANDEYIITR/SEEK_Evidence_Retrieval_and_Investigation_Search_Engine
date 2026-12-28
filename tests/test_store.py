from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor

from seek.errors import NotFoundError, ValidationError
from seek.store import EvidenceStore


class EvidenceStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.store = EvidenceStore(self.root / "seek.sqlite3")

    def tearDown(self):
        self.temporary.cleanup()

    def test_ingestion_hashes_and_deduplicates_normalized_text(self):
        first = self.store.ingest_text(" alpha\r\nbeta  ", title="First", tags=["source"])
        second = self.store.ingest_text("alpha\nbeta", title="Different title")
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["evidence"]["id"], second["evidence"]["id"])
        self.assertEqual(first["evidence"]["sha256"], hashlib.sha256(b"alpha\nbeta").hexdigest())

    def test_concurrent_duplicate_ingestion_is_serialized(self):
        def ingest(_):
            return self.store.ingest_text("same concurrent payload", title="Concurrent")
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(ingest, range(16)))
        self.assertEqual(sum(1 for result in results if result["created"]), 1)
        self.assertEqual(self.store.summary()["evidence_count"], 1)
        self.assertEqual(self.store.summary()["audit_event_count"], 1)

    def test_ingestion_persists_metadata_and_returns_content(self):
        result = self.store.ingest_text("record", title="Record", source_name="memo.txt",
                                        tags=["alpha", "beta"], metadata={"source": "manual"})
        record = self.store.get_evidence(result["evidence"]["id"])
        self.assertEqual(record["content"], "record")
        self.assertEqual(record["tags"], ["alpha", "beta"])
        self.assertEqual(record["metadata"], {"source": "manual"})

    def test_validation_rejects_empty_content_bad_tags_and_large_metadata(self):
        with self.assertRaises(ValidationError):
            self.store.ingest_text("  ")
        with self.assertRaises(ValidationError):
            self.store.ingest_text("text", tags="not-a-list")
        with self.assertRaises(ValidationError):
            self.store.ingest_text("text", metadata={"large": "x" * 21000})

    def test_search_uses_parameterized_fallback_when_fts_is_disabled(self):
        self.store.ingest_text("Fallback retrieval finds the red vehicle.", title="Fallback record")
        self.store.fts_available = False
        result = self.store.search("red vehicle")
        self.assertEqual(result["engine"], "sqlite-like")
        self.assertEqual(result["total"], 1)

    def test_search_returns_expected_record_and_bounded_results(self):
        self.store.ingest_text("The northern bridge report identifies a damaged support.", title="Bridge report")
        self.store.ingest_text("A coastal weather bulletin reports high winds.", title="Weather bulletin")
        result = self.store.search("northern bridge")
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["title"], "Bridge report")
        self.assertIn("bridge", result["items"][0]["snippet"].lower())
        with self.assertRaises(ValidationError):
            self.store.search("!!!")
        with self.assertRaises(ValidationError):
            self.store.search("bridge", limit=101)

    def test_listing_supports_pagination(self):
        for index in range(4):
            self.store.ingest_text(f"Evidence body {index}", title=f"Evidence {index}")
        page = self.store.list_evidence(limit=2, offset=1)
        self.assertEqual(len(page["items"]), 2)
        self.assertEqual(page["total"], 4)

    def test_investigation_link_note_timeline_and_status(self):
        evidence = self.store.ingest_text("A witness described a vehicle.")["evidence"]
        case = self.store.create_investigation("Vehicle inquiry", "Initial scope")
        linked = self.store.link_evidence(case["id"], evidence["id"])
        duplicate = self.store.link_evidence(case["id"], evidence["id"])
        note = self.store.add_note(case["id"], "Interview follow-up required.")
        self.assertTrue(linked["created"])
        self.assertFalse(duplicate["created"])
        self.assertEqual(len(self.store.get_investigation(case["id"])["evidence"]), 1)
        self.assertEqual(note["sha256"], hashlib.sha256(note["body"].encode()).hexdigest())
        self.assertGreaterEqual(len(self.store.timeline(case["id"])), 3)
        updated = self.store.update_investigation(case["id"], status="on_hold")
        self.assertEqual(updated["status"], "on_hold")
        with self.assertRaises(ValidationError):
            self.store.update_investigation(case["id"], status="unknown")

    def test_missing_case_and_evidence_raise_not_found(self):
        with self.assertRaises(NotFoundError):
            self.store.get_evidence(900)
        with self.assertRaises(NotFoundError):
            self.store.get_investigation(900)
        with self.assertRaises(NotFoundError):
            self.store.link_evidence(900, 900)

    def test_evidence_and_audit_are_database_append_only(self):
        item = self.store.ingest_text("immutable")["evidence"]
        with self.store._connection() as connection:
            with self.assertRaises(Exception):
                connection.execute("UPDATE evidence SET title='changed' WHERE id=?", (item["id"],))
            with self.assertRaises(Exception):
                connection.execute("DELETE FROM audit_events")

    def test_integrity_verification_detects_record_tampering(self):
        item = self.store.ingest_text("protected text")["evidence"]
        self.assertTrue(self.store.verify_integrity()["valid"])
        with self.store._connection() as connection:
            connection.execute("DROP TRIGGER evidence_no_update")
            connection.execute("UPDATE evidence SET content='tampered' WHERE id=?", (item["id"],))
            connection.commit()
        report = self.store.verify_integrity()
        self.assertFalse(report["valid"])
        self.assertTrue(any("content hash mismatch" in failure for failure in report["failures"]))

    def test_integrity_verification_detects_audit_tampering(self):
        self.store.ingest_text("audit me")
        with self.store._connection() as connection:
            connection.execute("DROP TRIGGER audit_events_no_update")
            connection.execute("UPDATE audit_events SET action='altered' WHERE id=1")
            connection.commit()
        report = self.store.verify_integrity()
        self.assertFalse(report["valid"])
        self.assertTrue(any("audit event" in failure for failure in report["failures"]))

    def test_investigation_export_and_checksum_verification(self):
        record = self.store.ingest_text("Exportable evidence", title="Exhibit A")["evidence"]
        case = self.store.create_investigation("Export test")
        self.store.link_evidence(case["id"], record["id"])
        self.store.add_note(case["id"], "Package review note")
        package = self.store.export_investigation(case["id"], self.root / "case.zip")
        self.assertTrue(self.store.verify_export(package)["valid"])
        with zipfile.ZipFile(package, "r") as archive:
            payloads = {name: archive.read(name) for name in archive.namelist()}
        payloads["evidence/1.txt"] = b"tampered"
        damaged = self.root / "damaged.zip"
        with zipfile.ZipFile(damaged, "w") as archive:
            for name, payload in payloads.items():
                archive.writestr(name, payload)
        report = self.store.verify_export(damaged)
        self.assertFalse(report["valid"])
        self.assertIn("checksum mismatch: evidence/1.txt", report["failures"])

    def test_export_verifier_rejects_unsafe_manifest_paths_and_invalid_archives(self):
        bad_path = self.root / "unsafe.zip"
        manifest = {"format": "seek-investigation-export-v1", "files": {"../outside.txt": hashlib.sha256(b"x").hexdigest()}}
        with zipfile.ZipFile(bad_path, "w") as archive:
            archive.writestr("manifest.json", json.dumps(manifest))
            archive.writestr("../outside.txt", b"x")
        self.assertFalse(self.store.verify_export(bad_path)["valid"])
        corrupt = self.root / "corrupt.zip"
        corrupt.write_bytes(b"not a zip file")
        self.assertFalse(self.store.verify_export(corrupt)["valid"])

    def test_backup_is_consistent_and_destination_must_be_new(self):
        self.store.ingest_text("backup record")
        backup = self.store.backup(self.root / "backup.sqlite3")
        clone = EvidenceStore(backup)
        self.assertEqual(clone.summary()["evidence_count"], 1)
        with self.assertRaises(ValidationError):
            self.store.backup(backup)

    def test_summary_counts_records(self):
        self.store.ingest_text("summary record")
        self.store.create_investigation("Summary case")
        summary = self.store.summary()
        self.assertEqual(summary["evidence_count"], 1)
        self.assertEqual(summary["investigation_count"], 1)
        self.assertEqual(summary["open_investigations"], 1)


if __name__ == "__main__":
    unittest.main()
