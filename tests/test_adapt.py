import tempfile
import unittest
from pathlib import Path
from shutil import copytree
from adapt import generate

ROOT = Path(__file__).resolve().parents[1]

class AdaptationGateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = ROOT/"example/linux"
        self.target = ROOT/"example/qnx"
        self.unit = ROOT/"calendar/civil.c"
        self.out = self.folder/"generated.c"

    def test_two_reviewed_spellings_produce_the_same_unit(self):
        digest = generate(self.source, self.target, self.unit, self.out)
        short = self.folder/"short.c"
        short.write_bytes(self.unit.read_bytes().replace(b'"%Y-%m-%d"', b'"%F"'))
        self.assertEqual(digest, generate(self.source, self.target, short, self.folder/"second.c"))

    def test_unreviewed_source_gets_no_candidate(self):
        unit = self.folder/"unknown.c"
        unit.write_bytes(self.unit.read_bytes().replace(b"2399", b"9999"))
        with self.assertRaisesRegex(ValueError, "unreviewed"):
            generate(self.source, self.target, unit, self.out)
        self.assertFalse(self.out.exists())

    def test_different_capture_gets_no_candidate(self):
        changed = self.folder/"changed"
        copytree(self.target, changed)
        path = changed/"observer.stdout"
        rows = path.read_bytes().splitlines(keepends=True)
        fields = rows[2].split()
        fields[11] = b"4"  # Query 1 now returns Thursday instead of the measured zero.
        rows[2] = b" ".join(fields) + b"\n"
        self.assertNotEqual(rows[2], path.read_bytes().splitlines(keepends=True)[2])
        path.write_bytes(b"".join(rows))
        with self.assertRaisesRegex(ValueError, "unrecognized target"):
            generate(self.source, changed, self.unit, self.out)
        self.assertFalse(self.out.exists())

    def test_existing_output_survives(self):
        self.out.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            generate(self.source, self.target, self.unit, self.out)
        self.assertEqual(self.out.read_bytes(), b"existing")
