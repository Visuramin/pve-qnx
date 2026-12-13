import codecs
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from portlab.multisite import analyze, preview
from portlab.target import digest


@unittest.skipUnless(shutil.which("clang-17"), "Clang 17 required")
class MultisiteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "my reader.c"
        self.trial = self.root / "trial output"

    def unit(self, body):
        self.source.write_text("#include <stdlib.h>\n" + body)

    def test_utf8_crlf_bom_parentheses_conditional_no_final_newline(self):
        raw = codecs.BOM_UTF8 + (
            '/* ölçüm Δ */\r\n#include <stdlib.h>\r\n#ifdef CAL\r\n'
            'static inline double f(char *s){return (strtod)(s,0);}\r\n#endif\r\n'
            'double g(char *s){return strtod(s,0) + strtod(s,0);}').encode()
        self.source.write_bytes(raw)
        self.assertEqual(analyze(self.source)["eligible"], [1, 2])
        result = preview(self.source, self.trial, defines=["CAL=1"], selected=[3, 1])
        self.assertEqual(result["selected"], [1, 3])
        self.assertEqual(result["eligible"], [1, 2, 3])
        self.assertEqual(result["source_sha256"], digest(raw))
        self.assertEqual(result["target"], "UNMEASURED")
        self.assertEqual(result, json.loads((self.trial / "receipt.json").read_bytes()))
        for key, checksum in result["files"].items():
            self.assertEqual(digest((self.trial / key).read_bytes()), checksum)
        self.assertEqual([(s["caller"], s["line"]) for s in result["sites"]], [("f", 4), ("g", 6), ("g", 6)])
        original = raw.split(b"strtod")
        expected = original[0][3:] + b"pve_exact" + original[1] + b"strtod" + original[2] + b"pve_exact" + original[3]
        adapted = (self.trial / "adapted.c").read_bytes()
        self.assertTrue(adapted.startswith(codecs.BOM_UTF8))
        self.assertTrue(adapted.endswith(expected))
        self.assertEqual(self.source.read_bytes(), raw)
        self.assertIn(b"No newline at end of file", (self.trial / "source.patch").read_bytes())
        with self.assertRaises(ValueError):
            preview(self.trial / "adapted.c", self.root / "again")

    def test_header_indirect_macro_and_direct_coexist(self):
        folder = self.root / "include"
        folder.mkdir()
        (folder / "local.h").write_text("static inline double aux(char *s){ return strtod(s,0); }")
        self.unit('#include <local.h>\n#define READ(s) strtod(s,0)\n'
                  'double f(char *s){ double (*p)(const char*,char**)=strtod;\n'
                  'return p(s,0) + READ(s) + strtod(s,0); }')
        report = preview(self.source, self.trial, includes=[folder])
        self.assertEqual(report["selected"], [3])
        self.assertEqual(report["header_references"][0]["caller"], "aux")
        self.assertIn("indirect", report["sites"][0]["reason"])
        self.assertIn("Macro", report["sites"][1]["reason"])
        self.assertTrue((self.trial / "adapted.c").read_text().endswith(
            "return p(s,0) + READ(s) + pve_exact(s,0); }"))

    def test_reject_empty_bad_duplicate_boolean_and_review_ids(self):
        self.unit("double f(char *s){return sizeof(strtod(s,0)) + strtod(s,0);}")
        for ids in ([], [1], [0], [3], [2, 2], [2, 1], [True], ["2"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                preview(self.source, self.trial, selected=ids)
            self.assertFalse(self.trial.exists())

    def test_inactive_unevaluated_and_cast_references(self):
        self.unit("double f(char *s){ if(0) return strtod(s,0);\n"
                  "return sizeof(strtod(s,0)) + _Generic(strtod(s,0),double: 1) +\n"
                  "0 * (0 && strtod(s,0)) + ((double(*)(const char*,char**))strtod)(s,0) + strtod(s,0);}")
        report = analyze(self.source)
        self.assertEqual(report["eligible"], [6])
        self.assertIn("unevaluated", report["sites"][1]["reason"])
        self.assertIn("cast", report["sites"][4]["reason"])

    def test_redirect_shadow_local_vararg_and_unresolved_type(self):
        cases = [
            'extern double strtod(const char *,char **) __asm__("elsewhere");',
            'extern double strtod(const char *,...);',
            'typedef char c; typedef c d; extern double strtod(d *,char **);',
            'extern double strtod(volatile char *,char **);',
            'static double strtod(const char *s,char **p){return 0;}',
            'double strtod(const char *s,char **p){return 0;}',
        ]
        for declaration in cases:
            self.source.write_text(declaration + "\ndouble f(char *s){return strtod(s,0);}")
            with self.subTest(declaration=declaration):
                self.assertEqual(analyze(self.source)["eligible"], [])
        self.unit("double f(char *s){extern double strtod(const char *, char **); return strtod(s,0);}")
        self.assertIn("block-scope", analyze(self.source)["sites"][0]["reason"])
        self.unit("double f(char *s, double (*strtod)(const char*,char**)){ return strtod(s,0); }")
        self.assertEqual(analyze(self.source)["eligible"], [])
        self.source.write_text("double (*strtod)(const char *,char **);")
        with self.assertRaisesRegex(ValueError, "redefinition"):
            analyze(self.source)
        self.source.write_text("typedef const char c; typedef c d; extern double strtod(d *,char **);\n"
                               "double f(char *s){return strtod(s,0);}")
        self.assertEqual(analyze(self.source)["eligible"], [1])

    def test_feature_switches_helper_binding_and_pointer_arguments(self):
        from portlab.preview import preview as single
        code = "double f(char *s){return strtod(s,0);}"
        (self.root / "feature.h").write_text("#define _GNU_SOURCE 1\n")
        for prefix in ("#define _GNU_SOURCE 1", '#include "feature.h"', "#pragma weak strtod",
                       "extern int pve_digit(char);\nint g(void){return pve_digit('4');}"):
            self.source.write_text(prefix + "\n#include <stdlib.h>\n" + code)
            with self.subTest(prefix=prefix):
                self.assertEqual(analyze(self.source)["eligible"], [])
                for fn in (single, preview):
                    with self.assertRaises(ValueError):
                        fn(self.source, self.trial)
                    self.assertFalse(self.trial.exists())
        for body in ("double f(int *s){return strtod(s,0);}",
                     "double f(char *s,void **end){return strtod(s,end);}"):
            self.unit(body)
            with self.assertRaisesRegex(ValueError, "incompatible pointer"):
                preview(self.source, self.trial)
        self.unit("double f(char *s){if(!1)return strtod(s,0);for(;0;)return strtod(s,0);"
                  "return __builtin_constant_p(strtod(s,0)) + strtod(s,0);}")
        self.assertEqual(analyze(self.source)["eligible"], [4])

    def test_macro_named_strtod_and_line_mapping(self):
        self.unit("extern double other(char *, char **);\n#define strtod other\n"
                  "double f(char *s){return strtod(s,0);}")
        self.assertIn("Macro", analyze(self.source)["sites"][0]["reason"])
        self.unit('#line 44 "elsewhere.c"\ndouble f(char *s){return strtod(s,0);}')
        with self.assertRaisesRegex(ValueError, "#line"):
            preview(self.source, self.trial)

    def test_changed_header_branch_collision_and_macro(self):
        for hdr in ("#ifdef PVE_EXACT_H\n#define OFFSET 1\n#else\n#define OFFSET 2\n#endif\n",
                    "#define pve_exact(s,p) 0\n#define OFFSET 1\n",
                    "static int pve_exact;\n#define OFFSET 0\n"):
            (self.root / "local.h").write_text(hdr)
            self.unit('#include "local.h"\ndouble f(char *s){return OFFSET + strtod(s,0);}')
            with self.subTest(header=hdr), self.assertRaises(ValueError):
                preview(self.source, self.trial)
            self.assertFalse(self.trial.exists())

    def test_side_effects_end_errno_file_line_and_nested_calls(self):
        self.unit(r'''#include <errno.h>
#include <stdio.h>
static int calls=0;
static const char *next(const char *text){++calls;return text;}
static const char *pick(double n){return n==2.5 ? "1.25mm" : "0";}
int main(void){
    char *end;
    errno=0;
    double x=strtod(pick(strtod(next("2.5"),0)),&end);
    int e=errno;
    printf("%s %d %d %d %s %.2f\n",__FILE__,__LINE__,calls,e,end,x);
}
''')
        report = preview(self.source, self.trial)
        self.assertEqual(report["selected"], [1, 2])
        for source, flags in [(self.source, report["original_flags"]),
                              (self.trial / "adapted.c", report["trial_flags"])]:
            exe = self.root / "test"
            subprocess.run(["clang-17", *flags, str(source), "-lm", "-o", str(exe)], check=True)
            self.assertEqual(subprocess.check_output([exe]), b"my reader.c 12 1 0 mm 1.25\n")

    def test_changed_source_preexisting_output_and_failed_write(self):
        self.unit("double f(char *s){return strtod(s,0);}")
        with patch("portlab.multisite.save", side_effect=OSError("out of space")), self.assertRaises(OSError):
            preview(self.source, self.trial)
        with patch("portlab.multisite.save", side_effect=lambda *_: self.unit("int x;")), \
             self.assertRaisesRegex(ValueError, "Source changed"):
            preview(self.source, self.trial)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        self.trial.mkdir()
        with self.assertRaises(ValueError):
            preview(self.source, self.trial)
