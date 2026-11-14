import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import converter


class ConverterTests(unittest.TestCase):
    def test_missing_file_returns_structured_error(self):
        res = converter.convert_file("Z:/nonexistent_dir_12345/missing.pdf")
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["completeness"], "error")

    def test_markitdown_conversion_and_truncation_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "note.html"
            src.write_text("<h1>Title</h1><p>Body</p>", encoding="utf-8")
            fake_proc = mock.Mock(stdout="# Title\n\nBody\n", stderr="", returncode=0)
            with mock.patch.object(converter, "check_markitdown", return_value=True), \
                 mock.patch.object(converter.subprocess, "run", return_value=fake_proc):
                res = converter.convert_file(str(src))
            self.assertEqual(res["status"], "success")
            self.assertEqual(res["completeness"], "full")
            self.assertIn("# Title", res["output"])


if __name__ == "__main__":
    unittest.main()
