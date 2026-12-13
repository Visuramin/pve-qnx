"""Equal or self-consistently hashed outputs may still be incomplete."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from portlab.build import ROOT
from portlab.verify import verify
from portlab.fixed_trial import evaluate
from portlab.target import digest


class ReportContractTests(unittest.TestCase):
    def mutate(self, group, edits):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        root = Path(holder.name) / group
        shutil.copytree(ROOT / group, root)
        manifest = root / "manifest.json"
        hashes = json.loads(manifest.read_bytes())
        for name, edit in edits.items():
            path = root / name
            old = path.read_bytes()
            new = edit(old)
            self.assertNotEqual(new, old)
            path.write_bytes(new)
            hashes[name] = digest(new)
        manifest.write_bytes(json.dumps(hashes).encode())
        return root

    def test_empty_json_on_both_systems(self):
        rec = self.mutate("format-record", {os+"-ajson.txt":lambda _: b"" for os in ("linux","qnx")})
        with self.assertRaisesRegex(ValueError, "JSON"):
            evaluate(rec)

    def test_truncated_format_control(self):
        rec = self.mutate("format-record", {"qnx-fixed.txt":lambda b:b.split(b"control ")[0]+b"control \n"})
        with self.assertRaisesRegex(ValueError, "control"):
            evaluate(rec)

    def test_corrupt_native_word(self):
        rec = self.mutate("format-record", {"qnx-fixed.txt":lambda b:b.replace(b"|0\n",b"|\n",1)})
        with self.assertRaisesRegex(ValueError, "native"):
            evaluate(rec)

    def test_missing_date_builds(self):
        rec = self.mutate("record", {"build.json":lambda _:b"{}"})
        with self.assertRaisesRegex(ValueError, "build"):
            verify(rec)

    def test_inverted_site_decision(self):
        rec = self.mutate("record", {"sites.json":lambda b:b.replace(b'"ADAPT"',b'"KEEP"',1)})
        with self.assertRaisesRegex(ValueError, "decision"):
            verify(rec)
