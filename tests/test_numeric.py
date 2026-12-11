import json
from pathlib import Path
import shutil,tempfile,unittest
from portlab.numeric_trial import ROOT,evaluate,publish_overlay,resolve,selection_errors,select_recipe
from portlab.numeric_cases import bits_of,selection

class DecimalTrial(unittest.TestCase):
    def test_ties_and_sign(self):
        self.assertEqual(bits_of("9007199254740993"),bits_of("9007199254740992"))
        self.assertEqual(bits_of("-0"),1<<63)
        self.assertNotEqual(bits_of("1.00000000000000011102230246251565404236316680908203126"),bits_of("1"))

    def test_selection_without_midpoints(self):
        errors=selection_errors(ROOT/"numeric-record/qnx-probe.txt")
        self.assertEqual(select_recipe(errors,range(len(selection())-24)),"wide")
        self.assertEqual(select_recipe(errors,range(len(selection()))),"nearest")

    def test_reject_leaves_source_and_prior_directory(self):
        rec=ROOT/"numeric-record"
        result=evaluate(rec)
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"accepted";dest.mkdir()
            (dest/"marker").write_text("prior approval")
            with self.assertRaisesRegex(ValueError,"REJECT"):publish_overlay(rec,dest,result,True)
            self.assertEqual(list(dest.iterdir()),[dest/"marker"])
            self.assertEqual((dest/"marker").read_text(),"prior approval")

    def test_changed_raw_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            rec=Path(tmp)/"record";shutil.copytree(ROOT/"numeric-record",rec)
            with (rec/"cnative-catalog.txt").open("ab") as f:f.write(b"0\n")
            with self.assertRaisesRegex(ValueError,"digest mismatch"):evaluate(rec)

    @unittest.skipUnless(shutil.which("clang-17"),"Clang 17 required")
    def test_indirect_conversion_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"indirect.c"
            src.write_text("#include <stdlib.h>\ndouble parse(const char *s){double (*fn)(const char*,char**)=strtod;return fn(s,0);}\n")
            with self.assertRaisesRegex(ValueError,"direct strtod"):resolve(src,"parse")
