from pathlib import Path
import tempfile
import unittest

from seek.errors import ValidationError
from seek.extract import extract_text, normalize_text


class ExtractionTests(unittest.TestCase):
    def test_plain_text_normalizes_line_endings(self):
        self.assertEqual(normalize_text("a\r\nb  \r\n"), "a\nb")

    def test_html_extraction_omits_active_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "page.html"
            path.write_text("<h1>Report</h1><script>steal()</script><p>Finding alpha</p>", encoding="utf-8")
            content, media = extract_text(path)
        self.assertIn("Report", content)
        self.assertIn("Finding alpha", content)
        self.assertNotIn("steal", content)
        self.assertEqual(media, "text/plain; charset=utf-8")

    def test_json_is_validated_and_pretty_printed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.json"
            path.write_text('{"key":"value"}', encoding="utf-8")
            content, _ = extract_text(path)
            self.assertIn('"key": "value"', content)
            path.write_text("{invalid", encoding="utf-8")
            with self.assertRaises(ValidationError):
                extract_text(path)

    def test_csv_is_transformed_to_readable_text(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text("id,name\n1,Alpha\n", encoding="utf-8")
            content, _ = extract_text(path)
        self.assertIn("id | name", content)
        self.assertIn("1 | Alpha", content)

    def test_unsupported_and_oversized_inputs_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            unsupported = Path(directory) / "payload.bin"
            unsupported.write_bytes(b"abc")
            with self.assertRaises(ValidationError):
                extract_text(unsupported)
            large = Path(directory) / "payload.txt"
            large.write_text("12345", encoding="utf-8")
            with self.assertRaises(ValidationError):
                extract_text(large, max_bytes=4)

    def test_invalid_utf8_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.txt"
            path.write_bytes(b"\xff\xfe")
            with self.assertRaises(ValidationError):
                extract_text(path)


if __name__ == "__main__":
    unittest.main()
