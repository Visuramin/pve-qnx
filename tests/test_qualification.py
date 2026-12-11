import shutil,tempfile,unittest
from pathlib import Path
from qualification.cases import word,edges,config_rows,floatword
from portlab.qualification import ROOT,inspect_file,evaluate_qualification
class QualificationTest(unittest.TestCase):
    def test_rational_extremes(self):
        for _,_,p,policy in edges("test-08"):
            if policy=="exact":self.assertEqual(word(p),floatword(p))
    def test_holdout_changes_without_changing_calibration(self):
        self.assertNotEqual(config_rows("one")[5:],config_rows("two")[5:])
        self.assertEqual(edges("one")[:-48],edges("two")[:-48])
    @unittest.skipUnless(shutil.which("clang-17"),"Clang 17 required")
    def test_local_definition_is_reviewed(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"a.c"; f.write_text("double strtod(const char *p,char **e){return 0;}\ndouble call(const char *s){return strtod(s,0);}")
            self.assertEqual(inspect_file(f)["decision"],"REVIEW")
    def test_modified_timing_does_not_pass(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)/"record";shutil.copytree(ROOT/"qualification-record",r)
            with (r/"qnx-ipctime.txt").open("ab") as f:f.write(b"T 1 123\n")
            with self.assertRaisesRegex(ValueError,"digest"):evaluate_qualification(r)
