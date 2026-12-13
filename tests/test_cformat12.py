"""Fresh offline tests for PVE's C-only formatting exercise."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT/"guide/cformat"
sys.path.insert(0, str(HERE))
try:
    import sites
    from trial import SELECTION
    from vectors import bits, decimal, jansson, number, vectors, words
finally:
    sys.path.remove(str(HERE))


class CFormatTests(unittest.TestCase):
    def test_integer_oracle_against_python(self):
        total = 0
        for row in vectors(SELECTION)["probe"]:
            if row["group"] not in ("decimal", "edge"):
                continue
            pattern = r"%([-+# 0]*)(\*|\d+)?(?:\.(\*|\d*))?([fFeEgG])"
            flags, w, p, family = re.fullmatch(pattern, row["spec"]).groups()
            w = row["w"] if w == "*" else int(w or "0")
            p = row["p"] if p == "*" else int(p or "0") if p is not None else 6
            left = "-" in flags or w < 0
            form = (("<" if left else "") + ("+" if "+" in flags else " " if " " in flags else "")
                    + ("#" if "#" in flags else "") + ("0" if "0" in flags and not left else "")
                    + f"{abs(w)}.{6 if p < 0 else p}{family}")
            self.assertEqual(format(number(row["word"]), form),
                             decimal(row["spec"], row["word"], row["w"], row["p"]), row)
            total += 1
        self.assertEqual(total, 804)

    def test_after_rounding(self):
        self.assertEqual(decimal("%#.4g", bits(9999.875)), "1.000e+04")
        self.assertEqual(decimal("%.0e", bits(9.5)), "1e+01")
        self.assertEqual(decimal("%+0*.*F", bits(-0.), -12, -3), "-0.000000   ")
        self.assertEqual(decimal("%.0f", bits(2.5)), "2")
        self.assertEqual(decimal("%.0f", bits(3.5)), "4")
        self.assertEqual(jansson(bits(1e-8), 6), "1e-8")

    def test_data_separation(self):
        used = words(vectors(SELECTION))
        rows = vectors("controlled-test-only", used)
        self.assertFalse(words(rows) & used)
        self.assertEqual(len(words(rows)), 704)

    def test_typed_formats(self):
        for form, args in [("%*.*F", ["int", "int", "double"]), ("%.*g", ["int", "double"]),
                           ("%#.0E", ["double"]), ("%0*G", ["int", "double"])]:
            self.assertIsNotNone(sites.shape("snprintf", form, args))
        for form, args in [("%g", ["long double"]), ("%*f", ["double"]), ("%Lf", ["long double"]),
                           ("%a", ["double"]), ("%.100f", ["double"]), ("%1$g", ["double"]),
                           ("%f%f", ["double", "double"]), ("%f\0", ["double"]),
                           ("v=%g", ["double"]), ("%.*e", ["unsigned int", "double"])]:
            self.assertIsNone(sites.shape("snprintf", form, args))
        self.assertIsNotNone(sites.shape("printf", "id=%s; %+.7E\n", ["const char *", "double"]))

    def test_cannot_run_without_consent(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"new"
            result = subprocess.run([sys.executable, "-B", str(HERE/"trial.py"), "--out", str(path)],
                                    capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"--allow-run", result.stderr)
            self.assertFalse(path.exists())

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"),
                         "Clang 17 Linux AST preflight")
    def test_literal_source_guard(self):
        with tempfile.TemporaryDirectory() as root, patch.object(sites, "CC", {"linux": ["clang-17"]}):
            directory = Path(root)
            file = directory/"other.c"
            file.write_text('#include <stdio.h>\n#define ALIAS snprintf\n'
                            'void other(char *b, const char *fmt, double x, int p) {\n'
                            '  snprintf(b, 72, "%.*G", p, x);\n'
                            '  ALIAS(b, 72, "%f", x);\n'
                            '  snprintf(b, 72, fmt, x);\n'
                            '  snprintf(b, 72, "%Lf", (long double)x);\n}\n')
            scan = sites.inspect(directory, [file.name])
            self.assertEqual(len(scan["proposals"]), 1)
            self.assertEqual(len(scan["review"]), 3)
            file.write_text(file.read_text()+"\n")
            with self.assertRaisesRegex(ValueError, "Stale"):
                sites.overlay(directory, directory/"new", directory/"delta", scan, 1, False)
            self.assertFalse((directory/"new").exists())

