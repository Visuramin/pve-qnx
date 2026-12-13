"""Build only the pinned C formatting exercises, then record their raw streams."""
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

from portlab.jansson import configure
from portlab.target import capture, digest, target

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "guide/cformat"
FLAGS = ["-std=c11", "-O2", "-D_XOPEN_SOURCE=700"]
CC = {"linux": ["clang-17"], "qnx": ["qcc", "-Vgcc_ntox86_64", "-D_QNX_SOURCE"]}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, payload):
    path.write_bytes((json.dumps(payload, indent=2, sort_keys=True) + "\n").encode())


def hashes(root):
    return {path.relative_to(root).as_posix(): digest(path.read_bytes())
            for path in sorted(root.rglob("*")) if path.is_file()}


def originals(work, archive):
    plan = json.loads((ROOT/"guide/jansson/qualification.json").read_bytes())
    check(digest(archive.read_bytes()) == plan["archive_sha256"], "Jansson archive changed")
    src = work/"original"
    src.mkdir()
    with tarfile.open(archive) as bundle:
        prefix = f"jansson-{plan['upstream_commit']}/"
        for name in ["src/strconv.c", "src/jansson.h", "src/jansson_config.h.in",
                     "src/jansson_private.h", "src/hashtable.h", "src/strbuffer.h", "LICENSE"]:
            f = bundle.getmember(prefix+name)
            check(f.isfile(), "Expected regular Jansson source")
            (src/Path(name).name).write_bytes(bundle.extractfile(f).read())
    check((src/"strconv.c").read_bytes() == (ROOT/"jansson-record/strconv.c").read_bytes(),
          "Source differs from prior upstream receipt")
    configure(src)
    pins = json.loads((ROOT/"qualification/upstream.json").read_bytes())["tomlc99"]["files"]
    for name in ("toml.h", "toml.c", "toml_cat.c", "LICENSE"):
        raw = (ROOT/"qualification/upstream/tomlc99"/name).read_bytes()
        check(digest(raw) == pins[name], "tomlc99 source differs from pin")
        (src/("TOML-LICENSE" if name == "LICENSE" else name)).write_bytes(raw)
    return src


class Session:
    """Use only fixed local program names and arguments from this experiment."""

    def __init__(self, work, record):
        self.work = work
        self.record = record
        self.payload = work/"payload"
        self.payload.mkdir()
        self.builds = {}
        self.jobs = {}
        self.executions = {}
        for system in CC:
            (record/system).mkdir()
        save(record/"versions.json", {
            "clang": subprocess.check_output(["clang-17", "--version"], text=True).splitlines()[0],
            "qcc": subprocess.check_output(["qcc", "-Vgcc_ntox86_64", "--version"], text=True).splitlines()[0],
            "qemu": subprocess.check_output(["qemu-system-x86_64", "--version"], text=True).splitlines()[0],
        })

    def build(self, name, src, units, args=(), extra=()):
        self.jobs[name] = args
        for system, compiler in CC.items():
            folder = self.work/(system+"-"+name)
            folder.mkdir()
            for f in src.iterdir():
                if f.is_file():
                    shutil.copyfile(f, folder/f.name)
            receipt = {"inputs": hashes(folder), "objects": {}, "commands": []}
            self.builds[folder.name] = receipt

            def run(cmd):
                proc = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=60)
                receipt["commands"].append({"argv": cmd, "rc": proc.returncode,
                                            "stdout": proc.stdout.decode(), "stderr": proc.stderr.decode()})
                save(self.record/"build.json", self.builds)
                proc.check_returncode()

            for unit in units:
                obj = Path(unit).stem + ".o"
                run([*compiler, *FLAGS, "-I.", *extra, "-c", unit, "-o", obj])
                receipt["objects"][obj] = digest((folder/obj).read_bytes())
            run([*compiler, *FLAGS, *receipt["objects"], "-lm", "-o", name])
            output = folder/name
            receipt["sha256"] = digest(output.read_bytes())
            receipt["bytes"] = output.stat().st_size
            save(self.record/"build.json", self.builds)
            if system == "qnx":
                shutil.copyfile(output, self.payload/name)

    def run(self, disk):
        def keep(system, name, rc, out, err):
            dest = self.record/system
            (dest/(name+".out")).write_bytes(out)
            (dest/(name+".err")).write_bytes(err)
            self.executions[f"{system}-{name}"] = {
                "args": self.jobs[name], "rc": rc, "out": digest(out), "err": digest(err),
                "binary": self.builds[f"{system}-{name}"]["sha256"]}
            save(self.record/"execution.json", self.executions)
            check(rc == 0, "Failed execution: "+name)

        for name, args in self.jobs.items():
            cmd = [str(self.work/("linux-"+name)/name), *args]
            p = subprocess.run(cmd, cwd=self.payload, capture_output=True, timeout=60,
                               env=os.environ | {"LC_ALL": "C", "TZ": "UTC0"})
            keep("linux", name, p.returncode, p.stdout, p.stderr)
        save(self.record/"transfer.json", hashes(self.payload))
        with target(disk, self.payload, self.record/"qemu.log") as guest:
            (self.record/"identity.txt").write_bytes(guest("uname -srm"))
            for name, args in self.jobs.items():
                # Keep stderr (including optional instrumentation) out of stdout.
                cmd = " ".join(["./"+name, *args])
                rc = int(guest(cmd+" > out 2> err; echo $?"))
                keep("qnx", name, rc, capture(guest, "cat out"), capture(guest, "cat err"))

