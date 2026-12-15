"""Structural hints, preserved inputs, offline replay and incomplete evidence."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from portlab import span

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "guide/threshold/check.py"


class Threshold(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    @unittest.skipUnless(shutil.which("clang-17"), "needs Clang 17")
    def test_pattern_is_only_a_hint(self):
        source = self.folder / "cursor.c"
        s = ("/* λ */ struct stream { const char *next; };\r\n"
             "static double get(struct stream *s){ const char *q=s->next;"
             "double d=0; while(*q)q++; s->next = q; return d; }")
        for body, count in [(s,1), (s.replace("q++","q--"),0),
                            (s.replace("return d","return d+1"),0),
                            (s.replace("static double","double"),0)]:
            raw = b"\xef\xbb\xbf" + body.encode()
            source.write_bytes(raw)
            result = span.inspect(source)
            self.assertEqual(result["status"], "REVIEW")
            self.assertEqual(len(result["sites"]), count)
            if count:
                self.assertTrue(raw[result["sites"][0]["offset"]:].startswith(b"s->next = q;"))
            self.assertEqual(source.read_bytes(), raw)

    def test_no_overwrite_or_nested_stage(self):
        outside = self.folder / "keep"
        outside.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError,"unused"):
            span.stage(self.folder,outside,"")
        with self.assertRaisesRegex(ValueError,"outside"):
            span.stage(self.folder,self.folder/"future","")
        self.assertEqual(outside.read_bytes(),b"keep")

    def test_unreviewed_inputs(self):
        (self.folder/"tinyexpr.c").write_bytes(b"other checkout")
        with self.assertRaisesRegex(ValueError,"Unexpected bytes"):
            span.candidate(self.folder)

    def test_existing_file_preserved_on_interrupt(self):
        source = self.folder/"input"
        source.mkdir()
        note = ({"f":b"copy"},"diff",{"review":"ok"})
        with patch.object(span,"candidate",return_value=note):
            with self.assertRaisesRegex(ValueError,"digest"):
                span.stage(source,self.folder/"trial","stale")
            with patch.object(span,"_input",side_effect=OSError("interrupted")):
                with self.assertRaisesRegex(OSError,"interrupted"):
                    span.stage(source,self.folder/"trial","ok")
        self.assertEqual(list(self.folder.iterdir()), [source])

    def run_check(self,*args):
        return subprocess.run([sys.executable,"-B",str(CHECK),*args],
                              text=True,capture_output=True,timeout=20)

    def test_rows_and_receivers(self):
        p = self.run_check("--row","1")
        self.assertEqual(p.returncode,0,p.stderr)
        for line in ("40deb0c000000000 | 31427 | 1","40deb0bfffffffff | 31427 | 0",
                     "16 -> 0 of 72","14 -> 0 of 96"):
            self.assertIn(line,p.stdout)
        self.assertNotEqual(self.run_check("--row","88").returncode,0)

    def test_existing_report(self):
        path = self.folder/"case.html"
        self.assertEqual(self.run_check("--out",path).returncode,0)
        first = path.read_bytes()
        self.assertNotIn(b"/*ROWS*/null",first)
        self.assertNotEqual(self.run_check("--out",path).returncode,0)
        self.assertEqual(first,path.read_bytes())

    def test_record_cannot_silently_lose_a_sample(self):
        for name in ("check.py","generate.py"):
            shutil.copyfile(CHECK.with_name(name),self.folder/name)
        rec = json.loads(CHECK.with_name("record.json").read_bytes())
        rec["receiver"]["n"].pop()
        (self.folder/"record.json").write_text(json.dumps(rec))
        p = subprocess.run([sys.executable,"-B",str(self.folder/"check.py")],
                           text=True,capture_output=True,timeout=20)
        self.assertNotEqual(p.returncode,0)
        self.assertIn("Measurement file changed",p.stderr)
