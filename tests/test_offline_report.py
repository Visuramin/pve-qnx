"""A report must appear complete and only at an unused HTML destination."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from portlab.offline_report import publish


class OfflinePublication(unittest.TestCase):
    binding = "const records=/*RECORDS*/null"

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="report path ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "inspect.html"
        self.template = self.root / "layout.html"
        self.page = "<!doctype html><script>" + self.binding + ";</script></html>"
        self.template.write_text(self.page, encoding="utf-8")

    def emit(self):
        publish(self.template, self.out, self.binding, ["</script>"])

    def test_template_shape(self):
        for broken in ("", self.page * 2, self.page[:-7],
                       self.page.replace("records", "other"), self.page.replace(self.binding, "")):
            with self.subTest(page=broken):
                self.template.write_text(broken, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "layout.html"):
                    self.emit()
                self.assertEqual(list(self.root.iterdir()), [self.template])

    def test_preserve(self):
        self.emit()
        first = self.out.read_bytes()
        self.assertIn(b'["\\u003c/script>"]', first)
        with self.assertRaises(FileExistsError):
            self.emit()
        self.assertEqual(first, self.out.read_bytes())
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_sync_failure(self):
        with patch.object(os, "fsync", side_effect=OSError("write interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.emit()
        self.assertEqual(list(self.root.iterdir()), [self.template])
        self.emit()
        self.assertTrue(self.out.is_file())

    def test_competing_report(self):
        operation = "rename" if os.name == "nt" else "link"
        original = getattr(os, operation)

        def compete(stage, final):
            final.write_bytes(b"already here")
            original(stage, final)

        with patch.object(os, operation, side_effect=compete):
            with self.assertRaises(FileExistsError):
                self.emit()
        self.assertEqual(self.out.read_bytes(), b"already here")
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_destination(self):
        for path in (self.root / "text.txt", self.root / "absent" / "file.html"):
            self.out = path
            with self.assertRaises(ValueError):
                self.emit()
            self.assertFalse(path.exists())
