"""A historical replay needs both an exact capture and a known current reader."""
from pathlib import Path
import shutil
import tempfile
import unittest
from portlab import field, project

ROOT = Path(__file__).resolve().parents[1]


class PriorReaders(unittest.TestCase):
    def test_exact_reader_and_record(self):
        for group, module, pins in (("archive", project, project.ARCHIVE_PINS),
                                    ("telemetry", field, field.TELEMETRY_PINS)):
            rec = ROOT/"examples"/group/"record"
            actual = module.fingerprint(rec)
            seal = (rec/"manifest.json").read_bytes()
            self.assertTrue(field.capture_matches(actual, seal, True, pins))
            self.assertFalse(field.capture_matches(actual, seal, False, pins))
            self.assertFalse(field.capture_matches(actual, seal+b" ", True, pins))
            for section, name in (("engine", "portlab/field.py"), ("engine","LICENSE"),
                                  ("engine","qualification/exact.h"), ("files","inputs")):
                with self.subTest(group=group, name=name):
                    changed = module.fingerprint(rec)
                    changed[section][name] = "f"*64
                    self.assertFalse(field.capture_matches(changed, seal, True, pins))

    def test_all_archived_replays(self):
        for name, decision in (("record", "ACCEPT"), ("partial","REJECT"), ("offsets","ACCEPT"),
                               ("exact","KEEP")):
            rec = ROOT/"examples/telemetry"/name
            self.assertEqual(field.evaluate(rec)[0]["decision"], decision)
        base = ROOT/"examples/archive"
        self.assertEqual(project.evaluate(base/"record")[0]["decision"], "ACCEPT")
        with tempfile.TemporaryDirectory() as tmp:
            for name, decision in (("controls","KEEP"), ("partial","REJECT")):
                rec = Path(tmp)/name
                shutil.copytree(base/"record", rec)
                shutil.copytree(base/"variations"/name, rec, dirs_exist_ok=True)
                self.assertEqual(project.evaluate(rec)[0]["decision"], decision)
