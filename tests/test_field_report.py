"""Synthetic application data for renderer tests only."""
import json
from pathlib import Path
import tempfile
import unittest

from portlab.field_report import BUILDS, write_page


def sample():
    def case(index, group, token, expected, original):
        row = {build: expected for build in BUILDS}
        return dict(row, id=index, group=group, input=token, expected=expected, qnx_native=original)

    return {
        "title": "Synthetic renderer fixture", "identity": "QNX 8.0.0 x86pc",
        "source": "fixture.c", "source_sha256": "a"*64, "manifest_sha256": "b"*64,
        "decision": "ACCEPT", "selected": [1, 2], "sites": [
            dict(id=1, caller="start", line=3, decision="TRIAL", reason="Direct call."),
            dict(id=2, caller="finish", line=6, decision="TRIAL", reason="Direct call."),
            dict(id=3, caller="legacy", line=10, decision="REVIEW", reason="Indirect call."),
        ],
        "patch": "@@ -3 +3 @@\n- value = strtod(text, &end);\n+ value = pve_exact(text, &end);\n",
        "rows": [
            case(1, "valid", "1,2", "UP 3ff0000000000000 4000000000000000",
                 "UP 3ff0000000000001 4000000000000000"),
            case(2, "invalid", "bad,2", "INVALID", "INVALID"),
            case(3, "valid", "1,1", "EVEN 3ff0000000000000 3ff0000000000000",
                 "EVEN 3ff0000000000000 3ff0000000000000 "),
        ],
    }


class FieldReportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "report.html"

    def test_preserves_source_text_and_whitespace(self):
        data = sample()
        data["patch"] += '</script><h1>ignore</h1><!-- \u2028ß & " </SCRIPT>'
        data["rows"][0]["input"] = "λ < > \t & \u2029"
        write_page(self.path, data)
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text.count("</script>"), 2)
        blob = text.split('<script type="application/json" id="payload">')[1].split("</script>")[0]
        self.assertNotIn("<", blob)
        self.assertEqual(json.loads(blob), data)

    def test_excludes_extra_internal_metadata_and_preserves_existing_files(self):
        data = sample()
        data["flags"] = ["/local/build/path"]
        data["sites"][0]["debug"] = "/local/build/path"
        data["rows"][0]["debug"] = "/local/build/path"
        write_page(self.path, data)
        before = self.path.read_bytes()
        self.assertNotIn(b"/local/build/path", before)
        with self.assertRaises(FileExistsError):
            write_page(self.path, data)
        self.assertEqual(self.path.read_bytes(), before)

    def test_incomplete_or_inconsistent_payload_writes_nothing(self):
        for change in [
            lambda data: data.update(rows=[]),
            lambda data: data.update(selected=[1, 1]),
            lambda data: data.update(selected=[3]),
            lambda data: data.update(decision="MAYBE"),
            lambda data: data.update(manifest_sha256=""),
            lambda data: data["rows"][0].pop("linux_trial"),
            lambda data: data["rows"][0].update(qnx_trial="INVALID"),
            lambda data: data["rows"][0].update(linux_native="INVALID"),
            lambda data: data["rows"][1].update(id=1),
        ]:
            data = sample()
            change(data)
            with self.assertRaises(ValueError):
                write_page(self.path, data)
            self.assertFalse(self.path.exists())

    def test_no_gain_means_keep_and_no_overlay(self):
        data = sample()
        for row in data["rows"]:
            row["qnx_native"] = row["expected"]
        data.update(decision="KEEP", exported=True)
        with self.assertRaisesRegex(ValueError, "overlay"):
            write_page(self.path, data)
        data.update(exported=False)
        write_page(self.path, data)
        self.assertIn(b'"decision":"KEEP"', self.path.read_bytes())

    def test_review_without_a_resolvable_line_does_not_hide_other_sites(self):
        data = sample()
        data["sites"][2]["line"] = None
        data["rows"][0]["qnx_trial"] = "INVALID"
        data["decision"] = "REJECT"
        write_page(self.path, data)
        self.assertIn(b'"decision":"REJECT"', self.path.read_bytes())
