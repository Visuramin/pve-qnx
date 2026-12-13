"""Check project closure, rollback and semantic decisions without starting QEMU."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from portlab import project as p
from portlab.build import ROOT


RECORD = ROOT / "examples/archive/record"
QUALIFICATION_ROWS = 120


def edit(path, change):
    value = p.read(path)
    change(value)
    path.write_bytes(p.pack(value))


def reseal(rec):
    """Update the manifest and its reference so only semantic checks can fail."""
    manifest = p.pack(p.fingerprint(rec))
    (rec / "manifest.json").write_bytes(manifest)
    stamp = p.digest(manifest)
    edit(rec / "decision.json", lambda d: d.update(manifest_sha256=stamp))
    return stamp


def put_output(rec, arm, data):
    (rec / (arm + ".txt")).write_bytes(data)
    edit(rec / "execution.json", lambda runs: runs[arm].update(output_sha256=p.digest(data)))
    return reseal(rec)


class ProjectBase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def args(self, action="replay", **kwargs):
        defaults = dict(action=action, contract=self.root/"contract.json", record=RECORD,
                        expect_sha256=None, execute_reviewed=False, disk=None, out=self.root/"result")
        return SimpleNamespace(**{**defaults, **kwargs})


class Configuration(ProjectBase):
    def setUp(self):
        super().setUp()
        self.app = self.root / "app"
        (self.app / "include").mkdir(parents=True)
        (self.app / "include/reader.h").write_text("double field(const char *text);\n")
        (self.app / "main.c").write_text('#include "reader.h"\nint main(void){return field("1.25")!=1.25;}\n')
        (self.app / "reader.c").write_text("""#include <stdlib.h>
#include "reader.h"
double field(const char *text){
#ifdef MUTABLE
    double (*read_value)(const char *,char **) = strtod;
#else
    double (*const read_value)(const char *,char **) = strtod;
#endif
    return read_value(text,0);
}
""")
        self.plan = dict(version=1, title="Two local units", root="app", files=p.inventory(self.app),
                         database=[dict(file="main.c", directory=".",
                                        command="cc -O2 -c -std=c11 -I include main.c -o main.o"),
                                   dict(file="reader.c", directory=".",
                                        arguments=["clang-17","-std=c11","-O2","-Iinclude","-c","reader.c"])],
                         link_order=["main.c","reader.c"], libraries=["m"], selected={"reader.c":[1]},
                         rows=[dict(input="1.25",expected="1.25",group="control")])
        self.contract = self.root / "contract.json"
        self.contract.write_bytes(p.pack(self.plan))

    def test_external_database_and_order(self):
        (self.root/"compile_commands.json").write_bytes(p.pack(self.plan["database"]))
        self.contract.write_bytes(p.pack(dict(self.plan, database="compile_commands.json")))
        base, plan, units = p.load_contract(self.contract)
        self.assertEqual(base, self.app)
        self.assertEqual(plan, self.plan)
        self.assertEqual([u["path"] for u in units], self.plan["link_order"])
        self.assertEqual(units[0]["includes"], ["include"])
        with self.assertRaises(ValueError):
            p.load_contract(self.root/"compile_commands.json")
        (self.app/"include/reader.h").write_text("/* changed */")
        with self.assertRaises(ValueError):
            p.load_contract(self.contract)

    def test_draft_contains_no_inferred_decision_or_execution(self):
        database = self.root / "db.json"
        database.write_bytes(p.pack(self.plan["database"]))
        args = self.args("init",database=database,root=self.app,out=self.root/"draft.json")
        with patch.object(p,"build") as build, patch.object(p,"execute") as execute, redirect_stdout(io.StringIO()):
            self.assertEqual(p.run(args),0)
            with self.assertRaises((ValueError,FileExistsError)):
                p.run(args)
            build.assert_not_called()
            execute.assert_not_called()
        draft = p.read(args.out)
        self.assertEqual(draft["files"], self.plan["files"])
        self.assertEqual(draft["link_order"], self.plan["link_order"])
        self.assertEqual((draft["rows"],draft["libraries"],draft["selected"]),([],[],{}))

    def test_incomplete_or_unspecified_build_configuration(self):
        for change in (
            lambda d: d["database"].append(dict(d["database"][0])),
            lambda d: d["database"].pop(),
            lambda d: d["database"][0].update(directory="somewhere"),
            lambda d: d["database"][0].update(arguments=[]),
            lambda d: d["database"][1]["arguments"].remove("-O2"),
            lambda d: d["database"][1]["arguments"].extend(["-DCOUNT=1","-DCOUNT=2"]),
            lambda d: d["database"][1]["arguments"].append("-include"),
            lambda d: d["database"][1]["arguments"].append("-UCHOOSE"),
            lambda d: d["database"][1]["arguments"].append("-Imissing"),
            lambda d: d["link_order"].append("reader.c"),
            lambda d: d.update(libraries=["external"]),
            lambda d: d.update(selected={"unknown.c":[1]}),
            lambda d: d.update(selected={"reader.c":[1,1]}),
            lambda d: d.update(selected={"reader.c":[True]}),
            lambda d: d["files"].update({"include/exact.h":"1"*64}),
            lambda d: d["files"].update({"MAIN.C":"1"*64}),
        ):
            plan = deepcopy(self.plan)
            change(plan)
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                p.configuration(plan)

    def test_reordered_and_inactive_target_lines(self):
        site = dict(id=1, line=4, token="parse", binding_chain=[dict(initializer="strtod",origin={"line":3})])
        unit = dict(path="reader.c",sites=[site],selected=[1])
        before = {("reader.c",3):"Read const parse=strtod;", ("reader.c",4):"return parse(text,0);"}
        after = {**before, ("reader.c",4):"return pve_exact(text,0);"}
        proof = p.prove(unit, before, after)
        self.assertNotEqual(proof["active_sha256"], proof["trial_sha256"])
        for key, line in [(3,"Read const parse=other;"), (4,"return other(text,0);"),
                          (4,"return parse(text,0)+parse(text,0);")]:
            with self.subTest(line=line), self.assertRaises(ValueError):
                p.prove(unit, {**before, ("reader.c",key):line}, after)
        with self.assertRaises(ValueError):
            p.prove(unit,before,{**after, ("reader.h",2):"int extra;"})

    @unittest.skipUnless(sys.platform == "linux", "Project builds use Linux")
    def test_preview_output_and_execution_authorization(self):
        self.args().out.mkdir()
        (self.args().out/"prior").write_bytes(b"keep")
        with patch.object(p,"prepare") as prepare:
            for args in [self.args("preview"), self.args("preview",out=self.app/"out"),
                         self.args("verify",out=self.root/"no",disk=self.contract,execute_reviewed=False)]:
                with self.subTest(action=args.action), self.assertRaises(ValueError):
                    p.run(args)
            prepare.assert_not_called()
        self.assertEqual((self.args().out/"prior").read_bytes(), b"keep")

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("clang-17"), "Linux and Clang 17 required")
    def test_real_link_no_execution_then_ambiguous_call_and_failed_link(self):
        out = self.root / "preview"
        with patch.object(p,"execute") as execute, redirect_stdout(io.StringIO()):
            self.assertEqual(p.run(self.args("preview",out=out)),0)
            self.assertFalse((out/"approved").exists())
            self.assertEqual(p.inventory(self.app),self.plan["files"])
            self.assertEqual((out/"record/trial/main.c").read_bytes(),(self.app/"main.c").read_bytes())
            self.assertIn(b"return pve_exact(text,0);",(out/"record/trial/reader.c").read_bytes())
            stable = p.inventory(out)
            unproven = deepcopy(self.plan)
            unproven["database"][1]["arguments"].append("-DMUTABLE=1")
            self.contract.write_bytes(p.pack(unproven))
            with self.assertRaisesRegex(ValueError,"REVIEW"):
                p.run(self.args("preview"))
            self.assertFalse(self.args().out.exists())
            (self.app/"main.c").write_text("int missing(void);\nint main(void){return missing();}\n")
            self.plan["files"]=p.inventory(self.app)
            self.contract.write_bytes(p.pack(self.plan))
            with self.assertRaisesRegex(ValueError,"Build failed"):
                p.run(self.args("preview"))
            self.assertFalse(self.args().out.exists())
            self.assertEqual(p.inventory(self.app), self.plan["files"])
            self.assertEqual(p.inventory(out), stable)
            execute.assert_not_called()

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("clang-17"), "Linux and Clang 17 required")
    def test_implementation_in_sibling_header_blocks_link(self):
        (self.app/"include/private.h").write_text("double strtod(const char *s,char **end){return 3;}\n")
        (self.app/"main.c").write_text('#include "private.h"\nint main(void){return 0;}\n')
        self.plan["files"]=p.inventory(self.app)
        self.contract.write_bytes(p.pack(self.plan))
        with self.assertRaisesRegex(ValueError,"strtod"):
            p.run(self.args("preview"))
        self.assertFalse(self.args().out.exists())

    @unittest.skipUnless(sys.platform == "linux", "Project builds use Linux")
    def test_timeout_leaves_no_published_output(self):
        with patch.object(p,"prepare",return_value=[]), patch.object(p,"build",side_effect=subprocess.TimeoutExpired("cc",90)):
            with self.assertRaises(subprocess.TimeoutExpired):
                p.run(self.args("preview"))
        self.assertFalse(self.args().out.exists())
        self.assertEqual(p.inventory(self.app),self.plan["files"])


class ProjectReplay(ProjectBase):
    def copy(self):
        return shutil.copytree(RECORD, Path(tempfile.mkdtemp(dir=self.root)) / "capture")

    def replay(self, rec, pin, name):
        out=self.root/name
        stream=io.StringIO()
        with redirect_stdout(stream), patch.object(p,"execute") as execute, patch.object(p,"build") as build:
            rc=p.run(self.args(record=rec,expect_sha256=pin,out=out))
            build.assert_not_called()
            execute.assert_not_called()
        info=json.loads(stream.getvalue())
        self.assertEqual(info["mode"],"OFFLINE_REPLAY_VERIFIED")
        self.assertEqual((out/"approved").is_dir(),info["exported"])
        self.assertTrue((out/"evidence.html").is_file())
        return rc,info

    def test_accepted_project_exports_only_with_a_pin(self):
        rc,result=self.replay(RECORD,None,"view")
        self.assertEqual((rc,result["decision"],result["rows"],result["exported"]),(0,"ACCEPT",QUALIFICATION_ROWS,False))
        self.assertTrue(result["mismatch_rows"]["qnx_native"])
        self.assertEqual(result["regressions"],[])
        rc,trusted=self.replay(RECORD,p.digest((RECORD/"manifest.json").read_bytes()),"trusted")
        self.assertTrue(trusted["exported"])
        self.assertEqual(p.inventory(self.root/"trusted/approved"),p.inventory(RECORD/"trial"))

    def test_trusted_pin_refuses_substitution(self):
        rec=self.copy()
        pin=p.digest((rec/"manifest.json").read_bytes())
        edit(rec/"contract.json",lambda c:c.update(title="Different record"))
        reseal(rec)
        with self.assertRaisesRegex(ValueError,"Trusted manifest"):
            p.run(self.args(record=rec,expect_sha256=pin))
        self.assertFalse(self.args().out.exists())

    def test_missing_extra_or_unsealed_file(self):
        for mode in ["missing","extra","unsealed"]:
            rec=self.copy()
            if mode=="missing":
                (rec/"inputs").unlink()
            elif mode=="extra":
                (rec/"unexpected.txt").write_bytes(b"extra")
            else:
                (rec/"inputs").write_bytes(b"modified")
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                p.evaluate(rec)

    def test_resealed_source_patch_helper_and_notice(self):
        for relative in ["identity.txt","inputs","original/src/serial.c","trial/src/serial.c",
                         "trial/PVE-LICENSE","trial/exact.h","project.patch"]:
            rec=self.copy()
            item=rec/relative
            item.write_bytes(item.read_bytes()+b"X")
            reseal(rec)
            with self.subTest(file=relative), self.assertRaises(ValueError):
                p.evaluate(rec)

    def test_resealed_call_proof_and_configuration(self):
        def serial(files):
            return next(f for f in files if f["path"]=="src/serial.c")
        def site(files):
            return serial(files)["sites"][0]
        for change in (
            lambda files: serial(files)["eligible"].append(999),
            lambda files: serial(files).update(selected=[]),
            lambda files: serial(files).update(defines=["MUTABLE=1"]),
            lambda files: site(files).update(column=999),
            lambda files: site(files).update(targets=["other"]),
            lambda files: site(files)["binding_chain"][0].update(initializer="other"),
            lambda files: site(files)["binding_chain"][0]["origin"].update(line=999),
            lambda files: site(files)["binding_chain"][0]["declaration"].update(line=999),
            lambda files: serial(files)["preprocessing"].pop("qnx"),
            lambda files: serial(files)["preprocessing"]["qnx"].update(active_sha256=""),
            lambda files: serial(files).update(header_dependencies=["unlisted.h"]),
        ):
            rec=self.copy()
            edit(rec/"units.json",change)
            reseal(rec)
            with self.subTest(change=change.__code__.co_firstlineno), self.assertRaises(ValueError):
                p.evaluate(rec)

    def test_resealed_objects_link_and_executables(self):
        for change in (
            lambda b:b["qnx_trial"]["objects"].pop(),
            lambda b:b["qnx_trial"]["objects"][0].update(source_sha256="1"*64),
            lambda b:b["qnx_trial"]["objects"][0].update(exit=False),
            lambda b:b["qnx_trial"]["objects"][0].update(object_sha256="0"*64),
            lambda b:b["qnx_trial"]["objects"][-1].update(object_sha256=b["qnx_native"]["objects"][-1]["object_sha256"]),
            lambda b:b["qnx_trial"]["objects"][0]["command"].append("-Dsneaky"),
            lambda b:b["linux_trial"]["link"].pop(),
            lambda b:b["linux_trial"].update(exit=1),
            lambda b:b["qnx_trial"].update(binary_sha256="1"*64),
        ):
            rec=self.copy()
            edit(rec/"build.json",change)
            reseal(rec)
            with self.subTest(change=change.__code__.co_firstlineno), self.assertRaises(ValueError):
                p.evaluate(rec)
        rec=self.copy()
        for ledger in ("execution.json","build.json"):
            edit(rec/ledger,lambda r:r["qnx_trial"].update(binary_sha256=r["qnx_native"]["binary_sha256"]))
        reseal(rec)
        with self.assertRaisesRegex(ValueError,"Indistinguishable"):
            p.evaluate(rec)

    def test_resealed_input_order_and_execution_status(self):
        for filename,change in [
            ("contract.json",lambda c:c["rows"].reverse()),
            ("contract.json",lambda c:c["rows"].append(c["rows"][0])),
            ("execution.json",lambda e:e["qnx_trial"].update(exit=1)),
            ("execution.json",lambda e:e["linux_native"].update(input_sha256="0"*64)),
            ("execution.json",lambda e:e.pop("qnx_native")),
            ("decision.json",lambda d:d.update(decision="REJECT"))]:
            rec=self.copy()
            edit(rec/filename,change)
            reseal(rec)
            with self.subTest(file=filename), self.assertRaises(ValueError):
                p.evaluate(rec)

    def test_resealed_incomplete_stream(self):
        for data in (b"",b"missing rows\n",(RECORD/"qnx_trial.txt").read_bytes()[:-1]):
            rec=self.copy()
            put_output(rec,"qnx_trial",data)
            with self.subTest(length=len(data)), self.assertRaisesRegex(ValueError,"output"):
                p.evaluate(rec)

    def test_recompute_reject_and_keep_without_export(self):
        # Synthetic controls. A new self-consistent receipt cannot turn one
        # wrong output into ACCEPT. The original measured files are untouched.
        for arm in ("qnx_trial","linux_trial","linux_native","qnx_native"):
            rec=self.copy()
            data=(rec/"qnx_trial.txt").read_bytes()
            control=arm=="qnx_native"
            expected="KEEP" if control else "REJECT"
            if not control:
                original=(rec/"qnx_native.txt").read_bytes().splitlines()
                trial=data.splitlines()
                idx=next(i for i,(a,b) in enumerate(zip(original,trial)) if a==b)
                trial[idx]=b"WRONG"
                data=b"\n".join(trial)+b"\n"
            stamp=put_output(rec,arm,data)
            with self.assertRaisesRegex(ValueError,"verdict"):
                p.evaluate(rec)
            (rec/"decision.json").unlink()
            (rec/"decision.json").write_bytes(p.pack(p.evaluate(rec,saved=False)[0]))
            rc,result=self.replay(rec,stamp,arm)
            self.assertEqual(result["decision"],expected)
            self.assertEqual(rc,0 if control else 2)
            self.assertFalse(result["exported"])
            if arm=="qnx_trial":
                self.assertEqual(result["regressions"],[idx+1])
