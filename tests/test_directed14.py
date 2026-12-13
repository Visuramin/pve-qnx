"""Smoke checks for explicit directed decimal profiles. No SDK or guest required."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DirectedProfiles(unittest.TestCase):
    @unittest.skipUnless(shutil.which("clang-17"), "requires clang-17 and C11 headers")
    def test_directed_conversions(self):
        with tempfile.TemporaryDirectory() as scratch:
            exe = Path(scratch) / "check"
            subprocess.run(["clang-17", "-std=c11", "-O2", "-Iqualification",
                            "-Iguide/cformat", "-Iguide/lua/extended",
                            "guide/cformat/profiles/check_directed.c", "-lm", "-o", exe],
                           cwd=ROOT, check=True, timeout=45)
            out = subprocess.check_output([exe], cwd=scratch, timeout=10)
            self.assertEqual(out, b"Four modes passed\n")
