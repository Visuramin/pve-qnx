import json
import tempfile
import unittest
from pathlib import Path
import shutil

from portlab.build import ROOT
from portlab.jansson import replay
from portlab.numeric_trial import evaluate, read, save
from portlab.qualification import evaluate_qualification
from portlab.target import digest


class BuildIdentityTests(unittest.TestCase):
    def alter(self, folder, file, change):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        rec = Path(scratch.name)/folder
        shutil.copytree(ROOT/folder, rec)
        raw = rec/file
        data = change(raw.read_bytes())
        self.assertNotEqual(data, raw.read_bytes())
        raw.write_bytes(data)
        manifest = read(rec/"manifest.json")
        manifest.get("files",manifest)[file] = digest(data)
        save(rec/"manifest.json",manifest)
        if (rec/"decision.json").exists():
            decision=read(rec/"decision.json")
            decision["manifest_sha256"]=digest((rec/"manifest.json").read_bytes())
            save(rec/"decision.json",decision)
        return rec

    def test_deleted_toml_build_log(self):
        rec=self.alter("qualification-record","trial.json",
                       lambda b:json.dumps({**json.loads(b),"builds":{}}).encode())
        with self.assertRaisesRegex(ValueError, "build"):
            evaluate_qualification(rec)

    def test_substituted_executable(self):
        def reuse(b):
            data=json.loads(b)
            data["ccand"]["binary_sha256"]=data["cnative"]["binary_sha256"]
            return json.dumps(data).encode()
        rec=self.alter("numeric-record","builds.json",reuse)
        with self.assertRaisesRegex(ValueError,"executable"):
            evaluate(rec)

    def test_missing_configuration(self):
        rec=self.alter("jansson-record","jansson_config.h",lambda b:b"")
        with self.assertRaisesRegex(ValueError, "configuration"):
            replay(rec)
