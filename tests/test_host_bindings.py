"""Linux host controls for project import and indirect conversion proofs."""
import argparse
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from portlab import intake, linked

TYPE = "typedef double (*Read)(const char *,char **);\n"
CALLER = TYPE + """Read choose(int);
double parse(char *s,int n){
    Read const reader=choose(n);
    return reader(s,0);
}
int main(void){return parse("1",-1)!=1;}\n"""
PROVIDER = "#include <stdlib.h>\n" + TYPE + "Read choose(int n){return strtod;}\n"
OVERRIDE = """double replacement(const char *, char **) __asm__("strtod");
double replacement(const char *s, char **end) {return 42.0;}\n"""


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"), "Linux Clang 17")
class HostBindings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "test project"
        self.root.mkdir()

    def inspect(self, sources):
        units = []
        for i, (name, text) in enumerate(sources.items(), 1):
            (self.root/name).write_bytes(text.encode())
            recipe = (dict(file=name, directory=".", number=i), ["-std=c11"], name)
            units.append(intake._inspect(self.root, recipe, linked=True))
        return linked.resolve(units, list(range(1,len(units)+1)), "app")["sites"]

    def test_linker_name_can_differ_from_source_identifier(self):
        sources = {"call.c": CALLER, "provider.c": PROVIDER, "replacement.c": OVERRIDE}
        # Establish that Clang actually calls the override via the ostensibly standard symbol.
        for name, text in sources.items():
            (self.root/name).write_text(text)
        main = self.root/"call.c"
        main.write_text(CALLER.replace("!=1;", "!=42;"))
        subprocess.run(["clang-17", *sources, "-o", "witness"], cwd=self.root, check=True)
        subprocess.run(["./witness"], cwd=self.root, check=True)
        with self.assertRaisesRegex(ValueError, "strtod"):
            self.inspect(sources)
        sources["replacement.c"] = OVERRIDE.replace('"strtod"', '"unrelated"')
        self.assertEqual(len(self.inspect(sources)), 1)
        with self.assertRaisesRegex(ValueError, "strtod"):
            self.inspect({"provider.c": PROVIDER + OVERRIDE})
        with self.assertRaisesRegex(ValueError, "strtod"):
            self.inspect({"other.c": OVERRIDE.replace(' __asm__("strtod")', '') +
                'double strtod(const char*,char**) __attribute__((alias("replacement")));\n'})

    def test_unsigned_remainder_and_comparison(self):
        standard = "strtod,&strtod,strtod"
        for expr, values, count, expected in (
                ("(unsigned)n % 3", standard, 3, 1),
                ("n % 2U", "strtod,strtod", 2, 1),
                ("((unsigned int)(n)) % 1u", "strtod", 1, 1),
                ("n < 5", "strtod,strtod", 2, 1),
                ("n != 0", "strtod,&strtod", 2, 1),
                ("n % 2", "strtod,strtod", 2, 0),
                ("(unsigned)n % 3U", "strtod,strtod", 2, 0),
                ("(unsigned)n++ % 3U", standard, 3, 0),
                ("(unsigned)n % 3U", "strtod,strtod", 3, 0),
                ("(unsigned)n % 2U", "strtod,other", 2, 0),
                ("n != 0", "strtod", 1, 0),
                ("(unsigned)(n+1) % 3", standard, 3, 0)):
            provider = PROVIDER.replace("Read choose", "double other(const char*s,char**e){return 0;}\nRead choose")
            provider = provider.replace("return strtod;", f"static Read const t[{count}]={{{values}}};return t[{expr}];")
            with self.subTest(expr=expr, values=values):
                sites = self.inspect({"call.c": CALLER, "table.c": provider})
                self.assertEqual(len(sites), expected)
                if sites:
                    self.assertEqual(len(sites[0]["provider_edge"]["origins"]), count)
                    self.assertEqual(sites[0]["targets"], ["strtod"])
                    self.assertEqual(sites[0]["token"], "reader")

    def test_nested_cmake_targets(self):
        build = self.root / "build"
        rows = []
        for target, name, folder, code, command in (
                ("lib", "provider.c", "lib", PROVIDER,
                 "ar qc libconvert.a CMakeFiles/lib.dir/provider.c.o\nranlib libconvert.a"),
                ("tool", "call.c", "app", CALLER,
                 "clang-17 CMakeFiles/tool.dir/call.c.o -o tool ../lib/libconvert.a")):
            cwd = build / folder
            link = cwd / "CMakeFiles" / (target + ".dir") / "link.txt"
            link.parent.mkdir(parents=True)
            link.write_text(command + "\n")
            (self.root/name).write_text(code)
            obj = "CMakeFiles/" + target + ".dir/" + name + ".o"
            rows.append(dict(directory=str(cwd), file=str(self.root/name), output=folder+"/"+obj,
                arguments=["clang-17", "-std=c11", "-c", str(self.root/name), "-o", obj]))
        db = build / "compile_commands.json"
        db.write_text(json.dumps(rows))
        parser = argparse.ArgumentParser()
        intake.add_cli(parser.add_subparsers())
        dest = self.home / "report.json"
        args = parser.parse_args(["import-project", "--root", str(self.root), "--cmake", str(build),
                                  "--target", "build/app/tool", "--linked", "--out", str(dest)])
        with contextlib.redirect_stdout(io.StringIO()):
            intake.run(args)
        report = json.loads(dest.read_bytes())
        self.assertEqual(report["archives"], {"build/lib/libconvert.a": [1]})
        self.assertEqual(report["targets"], {"build/app/tool": [2, "build/lib/libconvert.a"]})
        self.assertEqual(len(report["linked"]["sites"]), 1)
        dest.unlink()
        for bad in ("alternate.o", "../wrong.o", "../../../external.o"):
            db.write_text(json.dumps([dict(rows[0], output=bad), rows[1]]))
            with self.subTest(output=bad), self.assertRaises(ValueError):
                intake.run(args)
            self.assertFalse(dest.exists())

    def test_dependency_output_is_never_forwarded(self):
        source = self.root / "test.c"
        source.write_text("int main(void){return 0;}\n")
        path = self.root / "object.d"
        path.write_bytes(b"already present\n")
        prefix = ["clang-17", "-std=c11", "-c", source.name, "-o", "object.o"]
        def compile_record(extra):
            return intake._compile(self.root, self.root, dict(directory=".", file=source.name,
                                   arguments=prefix+extra), 1)
        for extra in (["-MMD"], ["-MMD", "-MP", "-MF", path.name],
                      ["-MD", "-MT", "object.o", "-MF", "object.o.d"]):
            row, flags, name = compile_record(extra)
            self.assertEqual(flags, ["-std=c11"])
            self.assertEqual(row["recorded"], prefix+extra)
            with tempfile.TemporaryDirectory() as scratch:
                intake._build(self.root, [(row, flags, name)], {}, [1], Path(scratch))
            self.assertEqual(path.read_bytes(), b"already present\n")
            self.assertFalse((self.root / "object.o.d").exists())
        for extra in (["-MF", path.name], ["-MMD", "-MF", "../object.d"],
                      ["-MMD", "-MT", "other.o"], ["-MD", "-MMD"], ["-MMD", "-MP", "-MP"],
                      ["-MMD", "-MF", "test.c"], ["-MD", "-MF"], ["-MP"]):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                compile_record(extra)
