"""Exercise the public preview boundary with a separate two-target C fixture."""
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from portlab import intake, linked_build as lb


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"), "Linux Clang 17")
class LinkedPreview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "new project"
        self.build = self.root / "build"
        self.build.mkdir(parents=True)
        (self.build / "config.h").write_text("#define BASE 20\n")
        (self.root / "api.h").write_text(
            "typedef double (*Convert)(const char*,char**);\nConvert picker(int);\n")
        (self.root / "parser.c").write_text(
            '#include "api.h"\n#include <stdlib.h>\nConvert picker(int n){return strtod;}\n')
        (self.root / "reader.c").write_bytes((
            '\ufeff/* ölçüm */\r\n#include "api.h"\r\n#include "config.h"\r\n#include <stdio.h>\r\n'
            'int main(void){\r\n int calls=0;\r\n Convert const parse=picker(++calls);\r\n'
            ' char *end;\r\n double x=parse("4.5k",&end);\r\n'
            ' printf("%d %.1f %s %d\\n",BASE+MODE,x,end,calls); return 0;}').encode())
        self.log = self.home / "commands"
        self.log.write_text(
            "clang-17 -std=c11 -c ../parser.c -o p.o\nar rcs parser.a p.o\n"
            "clang-17 -std=c11 -I. -DMODE=1 -c ../reader.c -o a.o\n"
            "clang-17 a.o parser.a -lm -o alpha\n"
            "clang-17 -std=c11 -I. -DMODE=2 -c ../reader.c -o b.o\n"
            "clang-17 b.o parser.a -lm -o beta\n")
        self.out = self.home / "preview"
        self.options = ["--root", str(self.root), "--base", str(self.build),
                        "--target", "build/alpha", "--configuration", "Release",
                        "--make-log", str(self.log), "--out", str(self.out)]
        self.args = lb.parse(self.options + ["--host-preview"])

    def test_preview_rebuild_and_profile(self):
        before = lb.inventory(self.root)
        with patch.object(lb.target, "target", side_effect=AssertionError("guest access")), \
                patch.object(lb, "run_profiles", side_effect=AssertionError("execution")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(lb.main(self.options + ["--host-preview"]), 0)
        self.assertEqual(before, lb.inventory(self.root))
        result = lb.read(self.out / "preview.json")
        self.assertEqual(result["status"], "HOST_PREVIEW")
        self.assertFalse(result["approval_issued"] or result["exported"])
        self.assertEqual(result["changed_files"], ["PVE-LICENSE", "exact.h", "reader.c"])
        self.assertEqual(result["calls"], 1)
        manifest = lb.inventory(self.out)
        del manifest["manifest.json"]
        self.assertEqual(manifest, lb.read(self.out / "manifest.json"))
        self.assertEqual(result["profile_sha256"], manifest["profile.json"])
        self.assertEqual(result["patch_sha256"], manifest["changes.patch"])
        self.assertNotIn("export", {p.name for p in self.out.iterdir()})
        self.args.preview_sha256 = result["profile_sha256"]
        plan = lb.assess(self.args)
        builds = lb.read(self.out / "builds.json")
        self.assertEqual(builds["trial"]["build/beta"]["active"], builds["original"]["build/beta"]["active"])
        self.assertNotEqual(builds["trial"]["build/alpha"]["active"], builds["original"]["build/alpha"]["active"])
        for phase in ("original", "trial"):
            tree = self.out / phase
            for name, tag in (("build/alpha", 21), ("build/beta", 22)):
                with tempfile.TemporaryDirectory() as d:
                    dest = Path(d)
                    receipt = intake._build(tree, lb.staged(tree, plan), plan["archives"], plan["links"][name], dest)
                    self.assertEqual(receipt, builds[phase][name]["build"])
                    # Explicitly execute our own fixture after and outside preview.
                    self.assertEqual(subprocess.check_output([dest / "host-program"]), f"{tag} 4.5 k 1\n".encode())
        copy = self.home / "rebuild"
        shutil.copytree(self.out / "original", copy)
        for opts, name in (([], "trial"), (["--reverse"], "original")):
            subprocess.run(["git", "apply", *opts, self.out / "changes.patch"], cwd=copy, check=True)
            self.assertEqual(lb.inventory(copy), lb.inventory(self.out / name))
        with self.assertRaises(ValueError):
            lb.host_preview(self.args)
        for path in (self.root / "reader.c", self.root / "api.h", self.build / "config.h"):
            raw = path.read_bytes()
            path.write_bytes(raw + b"\n")
            with self.assertRaisesRegex(ValueError, "reviewed preview"):
                lb.assess(self.args)
            path.write_bytes(raw)
        self.log.write_text(self.log.read_text().replace("-DMODE=2", "-DMODE=3"))
        with self.assertRaisesRegex(ValueError, "reviewed preview"):
            lb.assess(self.args)

    def test_interrupted_preview_and_incompatible_modes(self):
        before = lb.inventory(self.root)
        for error in (subprocess.TimeoutExpired("clang-17", 90), ValueError("compile failed"), OSError("interrupted")):
            with patch.object(intake, "_build", side_effect=error), self.assertRaises(type(error)):
                lb.host_preview(self.args)
            self.assertFalse(self.out.exists())
            self.assertEqual(before, lb.inventory(self.root))
        for options in ([], ["--execute-reviewed"], ["--host-preview", "--execute-reviewed"],
                        ["--host-preview", "--disk", "unused"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                lb.parse(self.options + options)

    def test_compare_intervening_active_lines_without_a_guest(self):
        plan = lb.assess(self.args)
        site = plan["sites"][0]
        unit = site["unit"]
        mapping = {(plan["consumer"], 7): "Convert const parse=picker(++calls);",
                   (plan["consumer"], 9): 'double x=parse("4.5k",&end);'}
        altered = {**mapping, (plan["consumer"], 8): "const Convert *p=&parse;"}
        records = [(row, [], None) for row in plan["records"]]
        plan["links"][plan["target"]] = [unit]
        for data in (mapping, altered):
            with patch.object(lb, "preprocess", return_value=data):
                def check():
                    lb.active_check(plan, self.root, records, plan["target"], "qnx", 0,
                                    {("linux",unit): mapping})
                if data is mapping:
                    check()
                else:
                    with self.assertRaisesRegex(ValueError, "Consumer differs"):
                        check()

    def test_broken_link_leaves_no_output(self):
        self.log.write_text(self.log.read_text().replace("a.o parser.a", "parser.a a.o"))
        with self.assertRaises(ValueError):
            lb.host_preview(self.args)
        self.assertFalse(self.out.exists())
