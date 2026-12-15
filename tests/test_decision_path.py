"""A mismatch in the chain must never look like a valid offline replay."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT/"guide/decision-path"


def module(folder, label):
    spec = spec_from_file_location(label, folder/"check.py")
    obj = module_from_spec(spec)
    sys.path.insert(0, str(folder))
    try:
        spec.loader.exec_module(obj)
    finally:
        sys.path.pop(0)
    return obj


class DecisionPath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lab = module(LAB, "archive_replay")
        cls.yajl = module(ROOT/"replay", "yajl_replay")

    def test_receiver(self):
        phases, inputs, result = self.lab.replay(self.lab.study())
        self.assertEqual([28,41], [r[0] for r in phases])
        self.assertEqual([0,0], [r[7] for r in phases])
        self.assertEqual((120,60,0), (len(inputs),result["improved"],result["worse"]))

    def test_detached_evidence(self):
        for key in ("selection","confirmation","patch_sha256"):
            with self.subTest(key=key):
                data = self.lab.study()
                data["handoff"][key] = "0"*64
                with self.assertRaises(ValueError):
                    self.lab.replay(data)

    def test_broken_messages(self):
        data = self.lab.study()
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            for key, text in data["raw"].items():
                (folder/key).write_bytes(text.encode())
            rows = self.lab.replay(data)[1]
            raw = data["raw"]["ipc"].splitlines()
            broken = [raw[:-1], raw[:121]+raw[122:], raw[:1]+raw[2:3]+raw[1:2]+raw[3:],
                      raw[:1]+raw, [raw[0],raw[1].replace("CHANGED","MATCH")]+raw[2:],
                      ["BEGIN 0 101 101"]+raw[1:], raw[:-1]+["EMPTY EINVAL"]]
            for i, lines in enumerate(broken):
                with self.subTest(case=i):
                    (folder/"ipc").write_bytes(("\n".join(lines)+"\n").encode())
                    with self.assertRaises(ValueError):
                        self.lab.decisions(folder, rows)
            (folder/"ipc").write_bytes(data["raw"]["ipc"].encode())
            (folder/"linux1").write_bytes(b"INVALID\n")
            with self.assertRaises(ValueError):
                self.lab.decisions(folder, rows)

    def test_incomplete_timing(self):
        raw = self.lab.study()["raw"]["timing"].splitlines()
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            for lines in (raw[1:],raw[:1]+raw[2:],raw[:-1],raw[:4]+raw[3:]):
                (folder/"timing").write_bytes(("\n".join(lines)+"\n").encode())
                with self.assertRaises(ValueError):
                    self.lab.cost(folder)

    def test_stale_regression(self):
        index = self.yajl.load("runs")
        rec = self.yajl.load("regression")
        self.yajl.verify_controller(index, rec, ROOT)
        for key in ("select","confirm"):
            data = self.yajl.load("regression")
            del data["phases"][key]["raw"]["qnx-t9.raw"]
            with self.assertRaises(ValueError):
                self.yajl.verify_controller(index, data, ROOT)
        rec["source_sha256"] = index["source_sha256"]
        with self.assertRaisesRegex(ValueError, "Source mismatch"):
            self.yajl.verify_controller(index, rec, ROOT)

    def test_invalid_id(self):
        child = subprocess.run([sys.executable, "-B", str(LAB/"check.py"), "--row", "120"],
                               capture_output=True, timeout=20)
        self.assertEqual(child.returncode, 2)
        self.assertIn(b"0 to 119", child.stderr)
