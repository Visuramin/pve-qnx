import json
from pathlib import Path
import shutil
import tempfile
import unittest

from portlab.build import ROOT
from portlab.jansson_evidence import cli_observation, corpus, evaluate, parse_transcript
from portlab.qualification import changed, inspect_file
from portlab.jansson import replay


@unittest.skipUnless(shutil.which("clang-17"), "Clang 17 required")
class SourceBindingTest(unittest.TestCase):
    def inspect(self,source,**flags):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"unit.c"
            p.write_text(source)
            return inspect_file(p,**flags)

    def test_incompatible_declaration_is_not_a_trial(self):
        info=self.inspect("extern double strtod(int,int);\ndouble parse(int a){return strtod(a,0);}")
        self.assertEqual(info["decision"],"REVIEW")
        self.assertIn("type",info["reason"])

    def test_mixed_direct_and_indirect_conversion_is_not_silently_partial(self):
        src="#include <stdlib.h>\ndouble parse(char*s){double (*cv)(const char*,char**)=strtod;return strtod(s,0)+cv(s,0);}"
        self.assertIn("indirect",self.inspect(src)["reason"])

    def test_configured_site_changes_only_the_callee(self):
        src="#include <stdlib.h>\n#ifdef PARSE_METRIC\ndouble changed_name(const char **s,char **p){return strtod(*s++,p);}\n#endif\n"
        self.assertEqual(self.inspect(src)["decision"],"REVIEW")
        site=self.inspect(src,defines=["PARSE_METRIC=1"])["site"]
        self.assertEqual(site["caller"],"changed_name")
        raw=src.encode()
        self.assertIn(b"pve_exact(*s++,p)",changed(raw,site))
        with self.assertRaisesRegex(ValueError,"source receipt changed"):
            changed(raw+b"\n",site)

    def test_macro_needs_manual_review(self):
        src="#include <stdlib.h>\n#define CV strtod\ndouble read_one(const char *p){return CV(p,0);}"
        self.assertIn("macro",self.inspect(src)["reason"])

    def test_file_scope_alias_needs_review(self):
        src="#include <stdlib.h>\nstatic double (*cv)(const char *,char **)=strtod;\ndouble parse(char*s){return strtod(s,0)+cv(s,0);}"
        self.assertIn("file-scope",self.inspect(src)["reason"])

    def test_empty_for_loop_syntax_nodes_are_valid(self):
        src="#include <stdlib.h>\ndouble parse(char*s){for(;;){return strtod(s,0);}}"
        self.assertEqual(self.inspect(src)["decision"],"TRIAL")


class DocumentGateTest(unittest.TestCase):
    def test_failed_process_is_not_a_numeric_value(self):
        self.assertEqual(cli_observation((1,"","1 26 26\nreal number overflow\n")),("OVERFLOW",None))
        with self.assertRaises(ValueError):
            cli_observation((127,"","program missing"))
        self.assertEqual(len(corpus()),52)

    def test_truncated_capture_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_transcript(b"@@RUN 0 appc 0\n{}",52)

    def test_saved_decision_is_checked_against_all_raw_routes(self):
        record=ROOT/"jansson-record"
        with tempfile.TemporaryDirectory() as d:
            copy=Path(d)/"record"
            shutil.copytree(record,copy)
            result=json.loads((copy/"decision.json").read_bytes())
            result["decision"]="REVIEW"
            (copy/"decision.json").write_text(json.dumps(result))
            with self.assertRaisesRegex(ValueError,"Saved decision"):
                replay(copy)

    def test_numerically_wrong_candidate_is_rejected_independently_of_digest(self):
        raw=(ROOT/"jansson-record/linux.txt").read_bytes()
        portions=raw.split(b"@@RUN 0 appc 0\n")
        self.assertEqual(len(portions),2)
        content,rest=portions[1].split(b"\n@@ERR\n",1)
        doc=json.loads(content)
        doc["v"]=0.25
        altered=portions[0]+b"@@RUN 0 appc 0\n"+json.dumps(doc).encode()+b"\n@@ERR\n"+rest
        failures=evaluate(altered,"linux")["failures"]
        self.assertIn([0,"candidate","cli","roundtrip mismatch"],failures)
