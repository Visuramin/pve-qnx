"""A valid checksum alone cannot establish a complete, consistent guest run."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from portlab.build import ROOT
from portlab.numeric_trial import evaluate, save
from portlab.qualification import evaluate_qualification
from portlab.target import digest


class CaptureContractTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def change_capture(self, group, filename, change):
        record = self.root / group
        shutil.copytree(ROOT / group, record)
        file = record / filename
        initial = file.read_bytes()
        edited = change(initial)
        self.assertNotEqual(initial, edited)
        file.write_bytes(edited)
        manifest = record / "manifest.json"
        hashes = json.loads(manifest.read_bytes())
        hashes[filename] = digest(edited)
        save(manifest, hashes)
        return record

    def test_loss_of_entire_rounding_mode(self):
        def omit(data):
            return b"S 3\n" + b"".join(line for line in data.splitlines(True)
                                   if not line.startswith((b"E 3 ", b"P 3 ")))
        record = self.change_capture("qualification-record", "qnx-edge.txt", omit)
        with self.assertRaisesRegex(ValueError, "rounding"):
            evaluate_qualification(record)

    def test_repeated_timeout(self):
        record = self.change_capture("qualification-record", "qnx-ipctime.txt",
                                     lambda data: data + b"T 1 123\n")
        with self.assertRaisesRegex(ValueError, "timeout"):
            evaluate_qualification(record)

    def test_repeated_ipc_field(self):
        record = self.change_capture("numeric-record", "ccand-ipc.txt",
                                     lambda data: data.replace(b"rows=390", b"rows=0 rows=390"))
        with self.assertRaisesRegex(ValueError, "IPC"):
            evaluate(record)

    def test_wrong_source_diff(self):
        record = self.change_capture("numeric-record","c.patch",lambda data: b"outdated patch\n")
        with self.assertRaisesRegex(ValueError, "patch"):
            evaluate(record)

    def test_incomplete_overlay_cannot_approve(self):
        for group in ("record", "numeric-record", "qualification-record"):
            shutil.copytree(ROOT / group, self.root / group)
        destination = self.root / "unexpected"
        result = subprocess.run([sys.executable,"-B",str(ROOT/"workflow.py"),"overlay",
                                 "--record",str(self.root/"record"),"--out",str(destination)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("format-record", result.stderr)
        self.assertFalse(destination.exists())

    def test_overlay_includes_reproducible_sources_and_notices(self):
        from portlab.qualification import install_qualified
        numeric=ROOT/"numeric-record"
        out=self.root/"approved"
        install_qualified(numeric, ROOT/"qualification-record", out, evaluate(numeric),
                          format_record=ROOT/"format-record")
        self.assertEqual((out/"PVE-LICENSE").read_bytes(), (ROOT/"LICENSE").read_bytes())
        receipt=json.loads((out/"decision.json").read_bytes())
        self.assertEqual(receipt["files_sha256"], {
            file.relative_to(out).as_posix():digest(file.read_bytes())
            for file in out.rglob("*") if file.is_file() and file.name!="decision.json"})
