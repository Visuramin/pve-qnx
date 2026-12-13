"""The independent Jansson session must not be silently mixed with other runs."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from portlab.build import ROOT
from portlab.dashboard import write_page
from portlab.numeric_trial import evaluate


NUMERIC = ROOT / "numeric-record"
JANSSON = ROOT / "jansson-record"


class JanssonDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = evaluate(NUMERIC)

    def payload(self, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "report.html"
            write_page(page, NUMERIC, self.report, **kwargs)
            text = page.read_text(encoding="utf-8").split("const evidence=", 1)[1]
            return json.JSONDecoder().raw_decode(text)[0]

    def test_jansson_requires_an_explicit_companion(self):
        self.assertNotIn("jansson", self.payload())

    def test_each_route_and_system_matches_its_own_receipt(self):
        panel = self.payload(jansson_record=JANSSON)["jansson"]
        receipt = json.loads((JANSSON / "decision.json").read_bytes())
        self.assertEqual(panel["upstream"], receipt["upstream"])
        self.assertEqual(panel["manifest"], receipt["manifest_sha256"])
        rows = panel["rows"]
        self.assertEqual([r["reference"] for r in rows[44:]], ["OVERFLOW"] * 4 + ["SYNTAX"] * 4)
        self.assertEqual(rows[8]["reference"], "8000000000000000")
        for system in ("qnx", "linux"):
            for arm in ("native", "candidate"):
                counts = receipt["os"][system]["arms"][arm]["counts"]
                for route in ("cli", "file", "string", "buffer"):
                    with self.subTest(system=system, arm=arm, route=route):
                        values = [r[system][arm][route] for r in rows]
                        self.assertEqual([v[0] for v in values[44:]], [r["reference"] for r in rows[44:]])
                        self.assertEqual(sum(v[0] != "OK" for v in values[:44]),
                                         counts.get(route + "_finite_reject", 0))
                        metrics = ("roundtrip",) if route == "cli" else ("stored", "dumps", "dumpf")
                        for index, metric in enumerate(metrics, 1):
                            self.assertEqual(sum(v[index] == r["reference"] for v, r in zip(values[:44], rows)),
                                             counts[route + "_" + metric + "_equal"])

    def test_bad_companion_cannot_leave_a_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "report.html"
            damaged = shutil.copytree(JANSSON, Path(tmp) / "copy")
            (damaged / "qnx.txt").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                write_page(page, NUMERIC, self.report, jansson_record=damaged)
            self.assertFalse(page.exists())
