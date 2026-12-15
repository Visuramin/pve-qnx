"""Tests for the separately reviewed long-decimal profile."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from portlab import longspan


class LongDecimal(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.dest = self.root / "copy"

    def test_unreviewed_checkout(self):
        with self.assertRaisesRegex(ValueError, "regular upstream"):
            longspan.stage(self.source, self.dest, "")
        self.assertFalse(self.dest.exists())

    def test_header_identity(self):
        with patch.object(longspan, "ROOT", self.root):
            for name, (relative, _) in longspan.SUPPORT.items():
                header = self.root / relative
                header.parent.mkdir(parents=True, exist_ok=True)
                header.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "reviewed support"):
                longspan.support()

    def test_publication_guards(self):
        self.dest.mkdir()
        with self.assertRaisesRegex(ValueError, "unused"):
            longspan.stage(self.source, self.dest, "")
        with self.assertRaisesRegex(ValueError, "outside"):
            longspan.stage(self.source, self.source / "new", "")
        payload = ({"file": b"contents"}, "diff", {"review": "new"})
        with patch.object(longspan, "candidate", return_value=payload):
            with self.assertRaisesRegex(ValueError, "preview|Preview"):
                longspan.stage(self.source, self.root / "stale", "old")
            with self.assertRaisesRegex(ValueError, "regular upstream"):
                longspan.stage(self.source, self.root / "changed", "new")
        self.assertEqual(set(self.root.iterdir()), {self.dest, self.source})

    @unittest.skipUnless(shutil.which("clang-17"), "requires Clang 17")
    def test_rounding_cursor_and_limits(self):
        for name, data in longspan.support().items():
            (self.root / name).write_bytes(data)
        test = r"""
#include <assert.h>
int main(void) {
    char literal[4110] = "1.00000000000000011102230246251565404236316680908203125";
    size_t used = strlen(literal);
    memset(literal + used, '0', sizeof literal - used);
    literal[1001] = '+';
    errno = EDOM;
    assert(pve_literal(literal, literal + 1001, -7.0) == 1.0);
    assert(errno == EDOM);
    literal[1000] = '1';
    assert(pve_literal(literal, literal + 1001, -7.0) == 0x1.0000000000001p0);
    assert(literal[1001] == '+');
    literal[1001] = '0';
    assert(pve_literal(literal, literal + 4096, -7.0) == 0x1.0000000000001p0);
    assert(pve_literal(literal, literal + 4097, -7.0) == -7.0);
    assert(pve_literal(literal, literal, -7.0) == -7.0);
    const char hex[] = "0x2A";
    assert(pve_literal(hex, hex + 4, -7.0) == -7.0);
    assert(!fesetround(FE_DOWNWARD));
    assert(pve_literal(literal, literal + 1001, -7.0) == -7.0);
}
"""
        (self.root / "probe.c").write_bytes(longspan.PREAMBLE + test.encode())
        subprocess.run(["clang-17", "-std=c11", "-O2", "probe.c", "-lm", "-o", "probe"],
                       cwd=self.root, check=True, timeout=30)
        subprocess.run([str(self.root / "probe")], check=True, timeout=5)
