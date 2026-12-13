"""Integration tests for the live import session and its invalidation rules."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from portlab import intake


def stable(report):
    return {k:v for k,v in report.items() if k not in {"elapsed_seconds","refresh"}}


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"),"Linux Clang 17 required")
class Refresh(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.root = self.top/"sample"
        self.src = self.root/"source tree"
        self.build = self.root/"build tree"
        self.src.mkdir(parents=True)
        self.build.mkdir()
        self.db = self.build/"compile_commands.json"
        self.link = self.top/"targets.json"
        self.header = self.build/"generated.h"
        self.header.write_text("#define DELTA 2\n")
        self.entry = self.src/"main.c"
        self.entry.write_text("int calc(void); int main(void){return calc()==DELTA+1 ? 0 : 1;}\n")
        self.lib = self.src/"calc.c"
        self.lib.write_text("int calc(void){return DELTA+UNIT;}\n")
        self.rows = [
            dict(directory="build tree",file="../source tree/main.c",output="main.o",
                 command='cc -std=c11 -include generated.h -c "../source tree/main.c" -o main.o'),
            *[dict(directory=str(self.build),file=str(self.lib),output=f"{name}.o",
                  arguments=["/usr/bin/cc","-std=c17","-DUNIT="+str(n),"-include","generated.h",
                             "-c",str(self.lib),"-o",f"{name}.o"])
              for n,name in [(1,"one"),(2,"two")]]]
        self.db.write_text(json.dumps(self.rows))
        self.link.write_text(json.dumps(dict(version=1,targets={
            name:["build tree/main.o",f"build tree/{name}.o","-lm"] for name in ["one","two"]})))
        self.session = intake.InspectionSession()
        self.counter = 0

    def scan(self,target="one",clean=False,cmake=False):
        parser = argparse.ArgumentParser()
        intake.add_cli(parser.add_subparsers())
        self.counter += 1
        self.out = self.top/f"result-{self.counter}.json"
        source = ["--cmake",str(self.build)] if cmake else ["--database",str(self.db),"--link",str(self.link)]
        args = parser.parse_args(["import-project","--root",str(self.root),*source,
                                  "--target",target,"--out",str(self.out)])
        with redirect_stdout(io.StringIO()):
            (intake.InspectionSession() if clean else self.session).inspect(args)
        return json.loads(self.out.read_bytes())

    def test_sources_flags_targets_and_header(self):
        first = self.scan()
        self.assertEqual(first["affected_targets"]["build tree/generated.h"], ["one","two"])
        second = self.scan("two")
        self.assertEqual(second["refresh"]["reused"],[1,2,3])
        self.assertNotEqual(first["build"]["host_binary_sha256"],second["build"]["host_binary_sha256"])
        self.rows[2]["arguments"][2] = "-DUNIT=3"
        self.db.write_text(json.dumps(self.rows))
        flags = self.scan("two")
        self.assertEqual(flags["refresh"]["reparsed"],[3])
        self.assertEqual(stable(flags),stable(self.scan("two",clean=True)))
        self.lib.write_text("int calc(void){return DELTA+UNIT+7;}\n")
        self.entry.write_text("int calc(void); int main(void){return calc()==DELTA+8 ? 0 : 1;}\n")
        both = self.scan()
        self.assertEqual(both["refresh"]["reparsed"],[1,2,3])
        self.assertEqual(stable(both),stable(self.scan(clean=True)))
        self.header.write_text("#define DELTA 7\n")
        common = self.scan()
        self.assertEqual(common["refresh"]["reparsed"],[1,2,3])
        self.assertEqual(stable(common),stable(self.scan(clean=True)))

    def test_compile_link_and_missing_metadata_clear_state(self):
        base = self.scan()
        for p,content in [(self.lib,"int calc(void){return ; !}\n"),
                          (self.lib,"int other(void){return 0;}\n"),
                          (self.link,'{"version":1,"targets":{}}')]:
            original = p.read_bytes()
            p.write_text(content)
            with self.assertRaises(ValueError):
                self.scan()
            self.assertFalse(self.out.exists())
            p.write_bytes(original)
            retry = self.scan()
            self.assertEqual(retry["refresh"]["reparsed"],[1,2,3])
            self.assertEqual(stable(retry),stable(base))

    def test_changed_during_build(self):
        self.scan()
        build = intake._build
        def replace_header(*args,**kw):
            result = build(*args,**kw)
            self.header.write_text("#define DELTA 9\n")
            return result
        with patch.object(intake,"_build",replace_header), self.assertRaisesRegex(ValueError,"changed during"):
            self.scan()
        self.assertFalse(self.out.exists())
        self.assertEqual(self.scan()["refresh"]["reparsed"],[1,2,3])

    def test_cmake_schema_only(self):
        # Hand-authored fixture. This does not claim an actual CMake export.
        for name in ["one","two"]:
            folder = self.build/"CMakeFiles"/f"{name}.dir"
            folder.mkdir(parents=True)
            (folder/"link.txt").write_text(f"/usr/bin/cc main.o {name}.o -lm -o {name}\n")
        cmake = self.scan("build tree/one",cmake=True)
        self.assertEqual(cmake["targets"],{"build tree/one":[1,2,"-lm"],"build tree/two":[1,3,"-lm"]})
        self.assertEqual(cmake["build"],self.scan()["build"])
        self.rows[0]["output"]="wrong.o"
        self.db.write_text(json.dumps(self.rows))
        with self.assertRaisesRegex(ValueError,"output"):
            self.scan("build tree/one",cmake=True)
