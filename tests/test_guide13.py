"""Unattended and prompted flows. These tests never execute a project or start a guest."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from portlab import discovery_ui, guide, project


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,obj):
    path.write_text(json.dumps(obj),encoding="utf-8")
    return path


class GuideTests(unittest.TestCase):
    def test_negative_samples_are_literal(self):
        self.cli("init", self.code, "--sample", "-2.0,-2.5", "HOLD",
                 "--sample", "-.125e-2", "-1.2E+7", "--sample", "pve-literal-3", "-0.0",
                 "--out", self.profile)
        rows = json.loads((self.profile/"cases.json").read_bytes())
        self.assertEqual([(x["input"], x["expected"]) for x in rows],
                         [("-2.0,-2.5", "HOLD"), ("-.125e-2", "-1.2E+7"), ("pve-literal-3", "-0.0")])

    def test_missing_expected_cannot_consume_out_option(self):
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            guide.parse(guide.parser(), ["init", str(self.code), "--sample", "-2e-3", "--out", str(self.profile)])
        self.assertEqual(stop.exception.code, 2)
        self.assertFalse(self.profile.exists())

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.folder = Path(self.scratch.name)/"ölçüm alanı"
        self.folder.mkdir()
        self.code = self.folder/"main.c"
        self.code.write_bytes(
            b'#include <stdlib.h>\r\n#include <stdio.h>\r\n'
            b'int main(void){char s[64];if(!fgets(s,sizeof s,stdin))return 1;'
            b'printf("%.2f\\n", strtod(s,0)); return 0;}')
        self.profile = self.folder/"profile"

    def cli(self,*args,expected=0,stdin=""):
        process = subprocess.run([sys.executable,"-B","-m","portlab.guide",*map(str,args)],
                                 cwd=project.ROOT,input=stdin.encode(),capture_output=True,timeout=120)
        self.assertNotIn(b"Traceback",process.stderr)
        self.assertEqual(process.returncode,expected,(process.stderr,process.stdout))
        return json.loads(process.stdout)

    def test_replay_and_occupied_folder(self):
        result = self.cli("example","--out",self.profile)
        self.assertIn("replay",result["origin"])
        self.assertEqual(result["status"],"ACCEPT")
        self.assertEqual(result["matches"]["original"],dict(linux=96,qnx=61))
        self.assertEqual(result["matches"]["comparison"],dict(linux=96,qnx=96))
        detail = json.loads((self.profile/"findings.json").read_bytes())
        self.assertEqual(detail["first_difference"]["original"]["row"],1)
        self.assertEqual(len(detail["selection"]["trials"]),8)
        self.assertEqual(detail["policy"],"V12 replay only")
        self.assertEqual(detail["selection"]["untested"],0)
        partial = next(trial for trial in detail["selection"]["trials"] if trial["mask"]==3)
        self.assertEqual(partial["errors"]["qnx"],[33,36,44])
        self.assertEqual(partial["first_failure"]["row"],33)
        self.assertEqual(detail["selection"]["removals"][2]["witness"],[33,36,44])
        self.assertFalse(any(row["witness"] for row in detail["confirmation_removals"]))
        self.assertFalse((self.profile/"approved").exists())
        before = {f:sha(f) for f in self.profile.iterdir()}
        refusal = self.cli("example","--out",self.profile,expected=13)
        self.assertIn("already exists",refusal["reason"])
        self.assertEqual(before,{f:sha(f) for f in self.profile.iterdir()})

    def test_single_draft_and_verification(self):
        saved = sha(self.code)
        plan = self.cli("init",self.code,"--out",self.profile)
        self.assertEqual(plan["cases"],0)
        self.assertEqual(json.loads((self.profile/"cases.json").read_bytes()),[])
        self.assertEqual(saved,sha(self.profile/"source/main.c"))
        result = self.cli("verify","--profile",self.profile,"--project",self.code)
        self.assertEqual(result["original_files"],1)
        self.code.write_bytes(self.code.read_bytes()+b"\n")
        self.assertEqual(self.cli("verify","--profile",self.profile,"--project",self.code,expected=13)["status"],"REVIEW")
        self.assertNotEqual(saved,sha(self.code))

    def test_recorded_choices(self):
        root = self.folder/"sources"
        root.mkdir()
        for name in ("one.c","two.c"):
            shutil.copyfile(self.code,root/name)
        db = write(self.folder/"compile_commands.json",
                   [dict(directory=".",file=name,arguments=["clang-17","-std=c11","-O2","-c",name])
                    for name in ("one.c","two.c")])
        link = write(self.folder/"targets.json",dict(version=1,targets=dict(left=["one.c"],right=["two.c","-lm"])))
        args = ["init",db,"--root",root]
        self.assertIn("link order",self.cli(*args,"--list",expected=13)["reason"])
        args.extend(["--link",link])
        self.assertEqual(sorted(self.cli(*args,"--list")["targets"]),["left","right"])
        self.assertEqual(self.cli(*args,"--out",self.profile,expected=13)["status"],"REVIEW")
        chosen = self.cli(*args,"--target","right","--sample","1.25","1.25","--out",self.profile)
        self.assertEqual(chosen["units"],["two.c"])
        self.assertFalse((self.profile/"source/one.c").exists())
        self.assertEqual(self.cli("verify","--profile",self.profile,"--project",root)["original_files"],2)

    def test_prompt_and_missing_tools(self):
        # Check causes no execution, even when tools are present on the host.
        status = self.cli(expected=14,stdin="4\n"+str(self.folder/"missing.img")+"\n")
        self.assertIn("QNX x86-64 raw image",status["missing"])
        self.assertEqual(self.cli(stdin="9\n",expected=13)["status"],"REVIEW")
        self.assertEqual(self.cli("init",self.folder/"none.c","--out",self.profile,expected=13)["status"],"REVIEW")
        self.assertFalse(self.profile.exists())

    def test_contract_validation(self):
        document = '{"channel":[-0.0,1,{"flag":true,"voltage":1.234e-12}]}'
        result = self.cli("init",self.code,"--kind","json-tree","--sample",document,document,
                          "--out",self.profile)
        self.assertEqual(result["cases"],1)
        self.assertIn("real",result["comparison"])
        new = self.folder/"duplicate"
        self.cli("init",self.code,"--sample","1","1","--sample","1","2","--out",new,expected=13)
        self.assertFalse(new.exists())
        self.cli("init",self.folder,"--out",self.folder/"nested",expected=13)

    def test_limits_before_execution(self):
        self.cli("init",self.code,"--sample","1e999","OUT","--out",self.profile)
        report = self.cli("search","--profile",self.profile,"--out",self.folder/"search",expected=13)
        self.assertIn("finite binary64",report["reason"])
        self.assertFalse((self.folder/"search").exists())
        unsupported = self.cli("init",self.code,"--kind","json-tree","--sample","[]","[1e999]",
                               "--out",self.folder/"bad",expected=13)
        self.assertIn("numeric range",unsupported["reason"])

    def test_no_execution_without_authorization(self):
        self.cli("init",self.code,"--sample","1","1","--out",self.profile)
        out = self.folder/"search"
        args = guide.parser().parse_args(["search","--profile",str(self.profile),"--out",str(out)])
        with patch.object(guide,"environment",return_value={"missing":[]}), \
             patch.object(guide.discover,"run",side_effect=AssertionError("Execution attempted")):
            with self.assertRaisesRegex(ValueError,"Execution withheld"):
                guide.process(args,False)
        self.assertFalse(out.exists())

    def test_historical_or_unconfirmed_cannot_get_handoff(self):
        for status,legacy,origin in [("PROPOSED",False,"fresh"),("ACCEPT",False,"pinned replay"),
                                     ("ACCEPT",True,"fresh")]:
            with self.assertRaisesRegex(ValueError,"fresh accepted"):
                guide.handoff(self.folder,dict(status=status,legacy=legacy,origin=origin,
                                               selection="retained",winner=1))
        self.assertFalse((self.folder/"REBUILD.md").exists())

    @unittest.skipUnless(shutil.which("clang-17"),"Needs installed Clang 17 for AST inspection")
    def test_preview_does_not_execute_or_approve(self):
        saved = sha(self.code)
        args = ["preview","--profile",self.profile,"--out",self.folder/"view"]
        self.cli("init",self.code,"--sample","1.25","1.25","--out",self.profile)
        plan = self.cli(*args)
        self.assertEqual(plan["eligible"],1)
        self.assertIn("strtod",(self.folder/"view/preview.patch").read_text(encoding="utf8"))
        self.assertFalse((self.folder/"view/approved").exists())
        self.assertEqual(saved,sha(self.code))
        build = self.profile/"build.json"
        record = json.loads(build.read_bytes())
        record["database"][0]["arguments"].insert(1,"-DCHANGED")
        write(build,record)
        self.assertIn("changed",self.cli(*args[:-1],self.folder/"retry",expected=13)["reason"])

    def test_inert_html_text(self):
        page = self.folder/"report.html"
        text = '</script><span id="fake">'+"uzun_alan_ş"*40+" 1e+8192"
        discovery_ui.write(page,{"title":text})
        self.assertNotIn(text,page.read_text(encoding="utf8"))
        self.assertIn(r"\u003c/script\u003e",page.read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
