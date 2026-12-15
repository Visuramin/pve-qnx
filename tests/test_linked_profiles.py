"""Check recorded build profiles and receipt closure without an SDK or guest."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from portlab import intake, linked, linked_build as lb


class BuildProfiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.build = self.root / "local build"
        self.build.mkdir()
        self.options = ["--host-preview", "--root", str(self.root), "--target", "app",
                        "--out", str(self.root.parent / "unused")]

    def test_one_full_make_transcript(self):
        log = self.root/"make.log"
        enter = f"make: Entering directory '{self.build}'\n"
        leave = f"make: Leaving directory '{self.build}'\n"
        command = "clang-17 -c ../a.c -o a.o\nclang-17 a.o -o app\n"
        args = self.options + ["--make-log", str(log), "--configuration", "Debug"]
        log.write_text(enter + command + leave)
        parsed = lb.parse(args)
        self.assertEqual(parsed.base, self.build)
        rows, _, links = intake._load(self.root, self.build, parsed)
        self.assertEqual(rows[0]["directory"], str(self.build))
        self.assertEqual(links, {"local build/app": ["local build/a.o"]})
        with self.assertRaisesRegex(ValueError, "conflicts"):
            intake._load(self.root, self.root, lb.parse(args + ["--base", str(self.root)]))
        for bad in (command, enter + command, enter + command + leave.replace("local", "other")):
            log.write_text(bad)
            with self.assertRaises(ValueError):
                lb.parse(args)

    def test_cmake_link_metadata_is_never_forwarded(self):
        cache = self.build/"CMakeCache.txt"
        args = self.options + ["--cmake", str(self.build)]
        for text in ("", "CMAKE_BUILD_TYPE:STRING=\n", "CMAKE_BUILD_TYPE:STRING=Debug\n"*2):
            cache.write_text(text)
            with self.assertRaises(ValueError):
                lb.parse(args)
        cache.write_text("CMAKE_BUILD_TYPE:STRING=Release\n")
        parsed = lb.parse(args)
        self.assertEqual((parsed.base, parsed.configuration), (self.build, "Release"))
        flag = "-Xlinker --dependency-file=CMakeFiles/app.dir/link.d"
        line = "clang-17 -O3 " + flag + " a.o -o app lib.a -lm"
        links = intake._records(self.root, self.build, line, cmake=True)[2]
        self.assertEqual(links, {"local build/app":["-O3", "local build/a.o", "local build/lib.a", "-lm"]})
        for bad in (flag+" "+flag, flag.replace("app", "other"), flag.replace("link.d", "../link.d"),
                    "-Xlinker -s", "-Xlinker"):
            with self.assertRaises(ValueError):
                intake._records(self.root, self.build, line.replace(flag, bad), cmake=True)
        with self.assertRaises(ValueError):
            intake._records(self.root, self.build, line)

    @unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("clang-17"), "Linux Clang 17")
    def test_bounded_parameter_dispatch(self):
        typedef = "typedef double (*Fn)(const char *,char **);\n"
        caller = typedef + "Fn lookup(int);\ndouble read_one(char *s,int n){" \
                 "Fn const read=lookup(n); return read(s,0);}\n"
        for expr, slots, count in (
                ("n & 1", "strtod,&strtod", 1), ("n?0:1", "&strtod,strtod", 1),
                ("n?1U:0U", "strtod,strtod", 1), ("n", "strtod,strtod", 0),
                ("n & 2", "strtod,strtod", 0), ("n?0:2", "strtod,strtod", 0),
                ("n++?1:0", "strtod,strtod", 0), ("n?1:0", "strtod,0", 0),
                ("n & 1", "strtod", 0), ("n & 1", "strtod,alt", 0)):
            with self.subTest(expr=expr, slots=slots):
                provider = "#include <stdlib.h>\n" + typedef + \
                    "double alt(const char *s,char **e){return 2;}\n" + \
                    "Fn lookup(int n){static Fn const v[2]={" + slots + "};return v[" + expr + "];}\n"
                units = []
                for index, (file, text) in enumerate((("call.c",caller), ("dispatch.c",provider)), 1):
                    (self.root/file).write_text(text)
                    recipe = (dict(file=file, directory=".", number=index), ["-std=c11"], file)
                    units.append(intake._inspect(self.root, recipe, linked=True))
                found = linked.resolve(units, [1,2], "app")
                self.assertEqual(len(found["sites"]), count)
                if not count:
                    self.assertIn("lookup", found["reason"])


class Evidence(unittest.TestCase):
    def test_unknown_score_is_not_a_pass(self):
        for wrong in (None, False, "", [False], [1,1], [0], [-1], [2,1]):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                lb.choose({0:[1], 1:wrong}, 1)
        self.assertEqual(lb.choose({0:[1], 1:[]}, 1), 1)

    def test_numeric_confirmation_overlap(self):
        a = [{"input":"1.00|2.0"}, {"input":"bad|-0"}]
        for text in ("1.00|2.0", "3|1.00", "0.1e1|4", "5|1.00000000000000001",
                     "bad|+0", "bad|1e99999", "bad|1e400"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                lb.separation(a, [{"input":text}])
        proof = lb.separation(a, [{"input":"3|4"}, {"input":"bad|5"}])
        self.assertEqual(proof["counts"]["binary64"], dict(selection=3, confirmation=3, shared=0))
        self.assertEqual(proof["nondecimal_fields"], dict(selection=1, confirmation=1))

    def test_reconcile_persisted_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            plan = dict(target="recorder", sibling="monitor")
            jobs = [("a0",0,False,False)]
            batches = {"select":[dict(input="1",expected="pass"),dict(input="2",expected="stop")]}
            systems, runs = {}, {}
            for system, label in (("linux","host"),("qnx","qnx")):
                sha = lb.digest(system.encode())
                systems[system] = dict(sha256=sha, build={"exit":0,label+"_binary_sha256":sha})
                key = system + "-select-a0"
                out = b"pass\nstop\n"
                runs[key] = dict(binary=sha, input=lb.digest(b"1\n2\n"), exit=0,
                                 stdout=lb.digest(out), stderr=lb.digest(b""))
                (stage/(key+".out")).write_bytes(out)
                (stage/(key+".err")).write_bytes(b"")
            builds = dict(a0=dict(target="recorder", mask=0, trace=False, builds=systems))
            for k, value in dict(payload={"a0":"p0v0","select":"p0v1"}, builds=builds,
                                 runs=runs, select=batches["select"]).items():
                lb.save(stage/(k+".json"), value)
            (stage/"guest.txt").write_bytes(b"QNX 8.0.0 x86pc\n")
            (stage/"guest.log").write_bytes(b"")
            (stage/"guest.serial").write_bytes(b"simulated\n")
            def check():
                lb.check_phase(stage, jobs, batches, builds, runs, plan)
            check()
            for name in ("guest.txt", "guest.serial", "qnx-select-a0.err", "linux-select-a0.out",
                         "qnx-select-a0.out", "builds.json", "runs.json", "select.json"):
                file = stage/name
                raw = file.read_bytes()
                file.unlink()
                with self.subTest(missing=name), self.assertRaises((OSError,ValueError)):
                    check()
                file.write_bytes(raw)
            for data in (b"stop\npass\n", b"pass\npass\n", b"pass\nsto", b"pass\nstop\nstop\n"):
                (stage/"qnx-select-a0.out").write_bytes(data)
                with self.subTest(stdout=data), self.assertRaises(ValueError):
                    check()
            (stage/"qnx-select-a0.out").write_bytes(out)
            extra = stage/"qnx-select-a1.out"
            extra.write_bytes(out)
            with self.assertRaises(ValueError):
                check()
            extra.unlink()
            for key, value in (("exit",1), ("qnx_binary_sha256","e"*64)):
                record = systems["qnx"]["build"]
                old = record[key]
                record[key] = value
                (stage/"builds.json").write_bytes(lb.pack(builds))
                with self.assertRaisesRegex(ValueError, "Failed build"):
                    check()
                record[key] = old
            (stage/"builds.json").write_bytes(lb.pack(builds))
            check()

    def test_batch_delivery_is_still_the_measured_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            for name in ("original", "search", "confirm", "export"):
                (stage/name).mkdir()
                (stage/name/"test").write_bytes((name+"\n").encode())
            profile = dict(files=lb.inventory(stage/"original"))
            patch = lb.source_patch(stage/"original", stage/"export")
            (stage/"changes.patch").write_bytes(patch)
            lb.save(stage/"profile.json", profile)
            lb.save(stage/"selection-lock.json", {})
            def seal(name):
                return lb.digest(lb.pack(lb.inventory(stage/name)))
            decision = dict(search_sha256=seal("search"), profile=lb.digest(lb.pack(profile)),
                            patch_sha256=lb.digest(patch), lock=lb.digest(lb.pack({})), confirmation={},
                            confirmation_phase_sha256=seal("confirm"), files=lb.inventory(stage/"export"),
                            status="ACCEPT", exported=True)
            lb.check_delivery(stage, profile, decision)
            for name in ("profile.json", "selection-lock.json", "original/test", "search/test",
                         "confirm/test", "export/test", "changes.patch"):
                p = stage/name
                data = p.read_bytes()
                p.write_bytes(data+b"x")
                with self.subTest(changed=name), self.assertRaises(ValueError):
                    lb.check_delivery(stage, profile, decision)
                p.write_bytes(data)
            lb.check_delivery(stage, profile, decision)
