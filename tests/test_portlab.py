import json
from pathlib import Path
import shutil
import tempfile
import unittest
from portlab.trial import ROOT,model_at
from portlab.sites import adapt_unit
from portlab.verify import verify

class Records(unittest.TestCase):
    def test_recompute(self):
        result=verify(ROOT/"record")
        self.assertEqual(result["different_cases"]["full"],0)
        self.assertEqual(result["calendar_rows"],148800)

    def test_corrupt_record(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"record";shutil.copytree(ROOT/"record",p)
            with (p/"cycles.txt").open("ab") as f:f.write(b"0")
            with self.assertRaisesRegex(ValueError,"SHA-256"):verify(p)

@unittest.skipUnless(shutil.which("clang-17"),"source analysis requires Clang 17")
class CallSites(unittest.TestCase):
    def setUp(self):
        self.model=model_at(ROOT/"record")
        self.contract=json.loads((ROOT/"apps/contracts.json").read_text())["service_log"]
        self.raw=(ROOT/"apps/service_log.c").read_text()
    def apply(self,raw):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source.c";p.write_text(raw)
            return adapt_unit(p,self.contract,self.model)
    def test_renamed_variable(self):
        edited,report=self.apply(self.raw.replace("fields","parsed"))
        self.assertIn(b'pve_parse_2(entry,"%D",&parsed)',edited)
    def test_computed_format(self):
        with self.assertRaisesRegex(ValueError,"REVIEW"):
            self.apply(self.raw.replace('strptime(entry,"%D"', 'strptime(entry,entry'))
    def test_hidden_call(self):
        with self.assertRaisesRegex(ValueError,"undeclared caller"):
            self.apply(self.raw+'\nchar *another(char *s,struct tm *v){return strptime(s,"%F",v);}\n')
    def test_conditional(self):
        with self.assertRaisesRegex(ValueError,"conditional"):self.apply("#if 1\n"+self.raw+"#endif\n")
    def test_unmeasured_format(self):
        with self.assertRaisesRegex(ValueError,"unmeasured"):self.apply(self.raw.replace('"%D"','"%c"'))
