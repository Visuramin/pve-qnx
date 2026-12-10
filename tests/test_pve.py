from pathlib import Path
import shutil
import tempfile
import unittest

import pve


class DateComparisonTests(unittest.TestCase):
    def setUp(self):
        self.src = pve.ROOT / "example/linux"
        self.dst = pve.ROOT / "example/qnx"

    def test_measured_qnx_differences(self):
        r = pve.compare(self.src, self.dst)
        self.assertEqual((r["decision"], r["different_cases"], r["target_rows"]), ("REVIEW", 11, 80))
        leap = r["differences"][1]
        self.assertEqual(leap["format"], "%Y-%m-%d")
        self.assertEqual(leap["seeds"][0]["fields"], {"tm_wday":[4,0], "tm_yday":[59,0]})
        self.assertEqual(leap["seeds"][0]["fields"], leap["seeds"][1]["fields"])

    def test_linux_cannot_be_used_as_qnx(self):
        with self.assertRaisesRegex(ValueError, "expected QNX"):
            pve.compare(self.src, self.src)

    def test_partial_duplicate_and_invalid_offset(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copyfile(self.dst/"facts.stdout", target/"facts.stdout")
            rows = (self.dst/"observer.stdout").read_text().splitlines()
            variants = [rows[:-1], [rows[0], rows[0], *rows[2:]],
                        [rows[0].replace("0 0 0 -1 ", "0 0 0 500 "), *rows[1:]]]
            for edited in variants:
                with self.subTest(row_count=len(edited)):
                    (target/"observer.stdout").write_text("\n".join(edited)+"\n")
                    with self.assertRaises(ValueError):
                        pve.compare(self.src, target)

    def test_both_error_seeds_are_compared(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copyfile(self.dst/"facts.stdout", target/"facts.stdout")
            rows = (self.dst/"observer.stdout").read_text().splitlines()
            row = rows[1].split()
            row[4] = "22"
            rows[1] = " ".join(row)
            (target/"observer.stdout").write_text("\n".join(rows)+"\n")
            changes = pve.compare(self.src,target)["differences"][0]["seeds"]
            self.assertNotIn("errno",changes[0]["fields"])
            self.assertEqual(changes[1]["fields"]["errno"], ["EDOM","EINVAL"])
