"""No SDK required. Test the opt-in checked API from a separate directory."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class CheckedDecimal(unittest.TestCase):
    @unittest.skipUnless(shutil.which("clang-17"), "requires clang-17 and C11 headers")
    def test_checked_api(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "decimal15"
            subprocess.run(["clang-17", "-std=c11", "-O2", "-Iqualification", "-Idecimal",
                            "guide/cformat/profiles/check_decimal15.c", "-lm", "-o", binary],
                           cwd=root, check=True, timeout=45)
            result = subprocess.check_output([binary], cwd=tmp, timeout=15)
            self.assertEqual(result, b"40 single-call checks and 4 early refusals passed\n")
