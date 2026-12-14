"""Regression labels for written declarations and single-file receipts."""
import codecs
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from portlab import bindings, multisite, preview, project_sites, source_review


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"), "Linux Clang 17")
class SourceReceipts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.file = self.home / "parse.c"
        self.out = self.home / "trial"

    def test_declarations(self):
        unit = 'double f(const char*s){return strtod(s,0);}'
        for prefix, expected in (
            ("double strtod();", "REVIEW"),
            ("#include <stdlib.h>\ndouble strtod();", "REVIEW"),
            ("extern double strtod(const char *, char **);", "TRIAL"),
            ("#include <stdlib.h>\n", "TRIAL"),
            ("double strtod(const char*,...);", "REVIEW"),
            ("double strtod(const char*s,char**e){return 7;}", "REVIEW"),
            ("#include <stdlib.h>\n#define strtod(s,e) (strtod)((s),(e))\n", "REVIEW"),
        ):
            self.file.write_text(prefix + unit)
            for fn in (source_review.inspect_source, preview.inspect_one, multisite.analyze,
                       project_sites.analyze, bindings.analyze):
                with self.subTest(prefix=prefix, fn=fn.__module__ + "." + fn.__name__):
                    self.assertEqual(fn(self.file)["decision"], expected)

    def test_single_bom(self):
        raw = codecs.BOM_UTF8 + ('/* ölçüm */\r\n#include <stdlib.h>\r\n'
                               'double f(const char*s){return strtod(s,0);}').encode()
        self.file.write_bytes(raw)
        result = preview.preview(self.file, self.out)
        data = (self.out / "adapted.c").read_bytes()
        self.assertTrue(data.startswith(codecs.BOM_UTF8))
        self.assertTrue(data.endswith(raw[3:].replace(b"strtod", b"pve_exact")))
        self.assertEqual(self.file.read_bytes(), raw)
        self.assertEqual(result["target"], "UNMEASURED")
        self.assertEqual(result["site"]["line"], 3)

    def test_concurrent_empty_destination_is_preserved(self):
        from portlab.discover import publish
        self.file.write_text('#include <stdlib.h>\ndouble f(char*s){return strtod(s,0);}')
        def competing_writer(stage, dest):
            dest.mkdir()
            publish(stage, dest)
        for fn in (preview.preview, multisite.preview, project_sites.preview):
            with self.subTest(fn=fn.__module__), patch("portlab.discover.publish", side_effect=competing_writer):
                with self.assertRaises(FileExistsError):
                    fn(self.file, self.out)
                self.assertEqual(list(self.out.iterdir()), [])
                self.out.rmdir()
