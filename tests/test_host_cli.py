"""Exercise the actual workflow entry points with local C fixtures only."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from portlab import project
from portlab.build import ROOT

CUSTOM = """double substitute(const char *, char **) __asm__("strtod");
double substitute(const char *s, char **end){return 42;}
"""
DIRECT = """#include <stdlib.h>
double sample(const char *s){return strtod(s,0);}
int main(void){return sample("1")!=1;}
"""


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"), "Linux Clang 17")
class CommandChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        self.root = self.top / "app"
        self.root.mkdir()
        self.source = self.root / "example.c"
        self.out = self.top / "result"

    def command(self, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT/"workflow.py"), *args],
                              cwd=self.top, capture_output=True, timeout=60)

    def test_space_in_parent_and_profile_filename(self):
        folder = self.top / "own source"
        folder.mkdir()
        for name, code in [("my_tank.c", 0), ("my tank.c", 2)]:
            path = folder / name
            path.write_text(DIRECT)
            p = self.command("inspect", "--for-profile", "--input", path)
            self.assertEqual(p.returncode, code, p.stderr)
            if code:
                self.assertIn(b"my_tank.c", p.stderr)
            self.assertEqual(path.read_text(), DIRECT)

    def test_review_and_optimized_alias_stop_automation(self):
        for body in ("int main(void){return 0;}", "#ifdef __OPTIMIZE__\n"+CUSTOM+"#endif\n"+DIRECT):
            self.source.write_text(body)
            p = self.command("inspect", "--input", self.source)
            self.assertEqual(p.returncode, 2)
            self.assertIn(b"REVIEW", p.stdout+p.stderr)

    def test_single_file_rejects_substitute_from_active_header(self):
        headers = self.top / "include dir"
        headers.mkdir()
        (headers/"alias.h").write_text("#if ENABLE\n"+CUSTOM+"#endif\n")
        self.source.write_text('#include "alias.h"\n'+DIRECT)
        for mode in ("inspect","scan"):
            common = [mode, "--input", self.source, "-I", headers]
            declined = self.top / ("declined-"+mode)
            for opts in ([], ["--out",declined]):
                with self.subTest(mode=mode, preview=bool(opts)):
                    result = self.command(*common,"-D","ENABLE=1",*opts)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn(b"strtod", result.stderr)
                    self.assertFalse(declined.exists())
            result = self.command(*common,"-D","ENABLE=0","--out",self.out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["target"], "UNMEASURED")
            self.assertIn(b"pve_exact(s,0)", (self.out/"adapted.c").read_bytes())
            self.out.rename(self.top/mode)

    def test_project_scan_and_preview_see_optimized_sibling(self):
        self.source.write_text(DIRECT)
        sibling = self.root/"other.c"
        sibling.write_text("#ifdef __OPTIMIZE__\n"+CUSTOM+"#endif\n")
        files = ["example.c","other.c"]
        rows = [dict(directory=".", file=name,
                     arguments=["clang-17","-c","-std=c11","-O2",name]) for name in files]
        contract = self.top/"contract.json"
        def write_contract():
            contract.write_text(json.dumps(dict(version=1, title="test", root="app",
                files=project.inventory(self.root), database=rows, link_order=files, libraries=["m"],
                selected={"example.c":[1]}, rows=[])))
        write_contract()
        declined = self.top / "declined"
        for action,opts in (("scan",[]),("preview",["--out",declined])):
            with self.subTest(action=action):
                result = self.command("project",action,"--contract",contract,*opts)
                self.assertEqual(result.returncode,2)
                self.assertIn(b"strtod",result.stderr)
                self.assertFalse(declined.exists())
        sibling.write_text(CUSTOM.replace('"strtod"','"unrelated"'))
        write_contract()
        result = self.command("project","preview","--contract",contract,"--out",self.out)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn(b"pve_exact(s,0)", (self.out/"record/trial/example.c").read_bytes())

    def test_discovery_plan_rejects_replacement(self):
        build, io, cases = [self.top / name for name in ("build.json", "io.json", "cases.json")]
        io.write_text(json.dumps(dict(kind="text",input="stdin",output="stdout",argv=[])))
        cases.write_text(json.dumps([dict(group="test",input="1",expected="")]))
        row = dict(directory=".",file="example.c",
                   arguments=["clang-17","-c","-std=c11","-O2","example.c"])
        for label, code, expected in (("redirect",CUSTOM+DIRECT,"REVIEW"), ("plain",DIRECT,"PLAN")):
            self.source.write_text(code)
            build.write_text(json.dumps(dict(version=1,title="demo",root="app",files=project.inventory(self.root),
                database=[row],link_order=["example.c"],libraries=["m"])))
            out = self.top / label
            proc = self.command("discover","--plan","--build",build,"--io",io,"--cases",cases,"--out",out)
            result = json.loads(proc.stdout)
            self.assertEqual(result["status"], expected, proc.stderr)
            self.assertFalse(result["approval_issued"])
            self.assertEqual((out/"preview.patch").exists(), expected=="PLAN")

    def test_header_change_prevents_delivery(self):
        import argparse
        import workflow
        from portlab import preview
        header = self.root/"alias.h"
        header.write_text("/* no override */\n")
        self.source.write_text('#include "alias.h"\n'+DIRECT)
        args = argparse.Namespace(mode="inspect",input=self.source,out=self.out,include_dir=[],define=[])
        run = preview.preview
        def change_header(*args):
            result = run(*args)
            header.write_text(CUSTOM)
            return result
        with patch.object(preview,"preview",side_effect=change_header), self.assertRaisesRegex(ValueError,"strtod"):
            workflow.review_source(args)
        self.assertFalse(self.out.exists())
        self.assertEqual(list(self.top.iterdir()), [self.root])

    def test_field_rejects_alias_before_execution(self):
        from contextlib import redirect_stderr
        import io
        import workflow
        from portlab.target import digest
        self.source.write_text("#ifdef __OPTIMIZE__\n"+CUSTOM+"#endif\n"+DIRECT)
        contract = self.top/"contract.json"
        contract.write_text(json.dumps(dict(title="sample",source_sha256=digest(self.source.read_bytes()),
            defines=[],selected=[1],rows=[dict(input="x",expected="y",group="demo")])))
        args = ["workflow.py","field","--input",str(self.source),"--contract",str(contract),
                "--execute-reviewed","--disk","unused","--out",str(self.out)]
        with patch.object(sys,"argv",args), patch("portlab.field.run",side_effect=AssertionError("execution")), \
                redirect_stderr(io.StringIO()) as err:
            self.assertEqual(workflow.main(),2)
        self.assertIn("strtod",err.getvalue())
        self.assertFalse(self.out.exists())
