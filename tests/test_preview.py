import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from portlab.preview import preview
from portlab.source_review import inspect_source
from portlab.target import digest


@unittest.skipUnless(shutil.which("clang-17"), "Clang 17 required")
class PreviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.unit = self.root / "telemetry.c"
        self.out = self.root / "new trial"

    def test_declared_symbol_and_type_are_both_checked(self):
        cases = [
            ('extern double strtod(const char *,char **) __asm__("parse_local");', "redirected"),
            ("typedef char constchar; extern double strtod(constchar *,char **);", "type"),
        ]
        for prefix, reason in cases:
            with self.subTest(prefix=prefix):
                self.unit.write_text(prefix + "\ndouble parse(char *s) { return strtod(s,0); }")
                with self.assertRaisesRegex(ValueError, reason):
                    preview(self.unit, self.out)
                self.assertFalse(self.out.exists())

    def test_active_conversion_in_an_included_helper_requires_review(self):
        (self.root / "helper.h").write_text("static inline double helper(char *s) { return strtod(s,0); }")
        self.unit.write_text('#include <stdlib.h>\n#include "helper.h"\n'
                             'double parse(char *s) { return strtod(s,0); }')
        self.assertIn("included file", inspect_source(self.unit)["reason"])

    def test_configuration_and_argument_side_effects_survive(self):
        includes = self.root / "sensor headers"
        includes.mkdir()
        (includes / "sensor.h").write_text("typedef const char *reading;\n")
        (self.root / "local.h").write_text("#include <stdlib.h>\n")
        raw = ('/* Δ */\r\n#include "local.h"\r\n#include <sensor.h>\r\n#ifdef DEVICE\r\n'
               'double parse(reading *s,char **p) { return (strtod)(*s++,p); }\r\n#endif').encode()
        self.unit.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "No direct"):
            preview(self.unit, self.out, includes=[includes])
        result = preview(self.unit, self.out, includes=[includes], defines=["DEVICE=1"])
        self.assertEqual(result["decision"], "TRIAL")
        self.assertEqual(result["target"], "UNMEASURED")
        self.assertEqual(result["site"]["source_sha256"], digest(raw))
        self.assertEqual(result, json.loads((self.out / "receipt.json").read_bytes()))
        for name, checksum in result["files"].items():
            self.assertEqual(digest((self.out / name).read_bytes()), checksum)
        adapted = self.out / "adapted.c"
        self.assertTrue(adapted.read_bytes().endswith(raw.replace(b"strtod", b"pve_exact")))
        self.assertEqual(self.unit.read_bytes(), raw)
        with self.assertRaises(ValueError):
            preview(self.unit, self.out, includes=[includes], defines=["DEVICE=1"])
        with self.assertRaises(ValueError):
            preview(adapted, self.root / "second")
        self.assertFalse((self.root / "second").exists())

    def test_helper_must_not_change_the_selected_branch(self):
        self.unit.write_text("#include <stdlib.h>\n#ifndef PVE_EXACT_H\n"
                             "double parse(char *s) { return strtod(s,0); }\n#endif\n")
        with self.assertRaisesRegex(ValueError, "Preprocessing"):
            preview(self.unit, self.out)
        self.assertFalse(self.out.exists())

    def test_source_file_and_line_are_stable_for_diagnostic_macros(self):
        self.unit.write_text('#include <stdlib.h>\nconst char *origin=__FILE__;\nint line=__LINE__;\n'
                             'double parse(char *s){return strtod(s,0);}\n')
        preview(self.unit, self.out)
        self.assertIn(b'#line 1 "telemetry.c"\n', (self.out / "adapted.c").read_bytes())

    def test_local_helper_shadow_is_refused(self):
        self.unit.write_text("#include <stdlib.h>\ndouble parse(char *s,double (*pve_exact)(char*,char**))"
                             "{ return strtod(s,0); }")
        with self.assertRaisesRegex(ValueError, "helper name"):
            preview(self.unit, self.out)

    def test_interrupted_write_leaves_source_and_output_untouched(self):
        raw = b"#include <stdlib.h>\ndouble parse(const char *s) { return strtod(s,0); }"
        self.unit.write_bytes(raw)
        with patch("portlab.preview.save", side_effect=OSError("no space")):
            with self.assertRaisesRegex(OSError, "no space"):
                preview(self.unit, self.out)
        self.assertEqual(self.unit.read_bytes(), raw)
        self.assertEqual(list(self.root.iterdir()), [self.unit])
