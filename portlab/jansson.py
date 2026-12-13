"""Build and qualify a pinned upstream CLI, or verify its per-document captures offline."""
import difflib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from .build import ROOT
from .jansson_evidence import HERE, PLAN, PROGRAMS, corpus, dispatch, evaluate
from .numeric_trial import save
from .qualification import changed
from .source_review import inspect_source
from .target import capture, digest, target

ENGINE = ("portlab/jansson.py", "portlab/jansson_evidence.py", "portlab/source_review.py",
          "portlab/qualification.py", "portlab/numeric_trial.py", "portlab/target.py",
          "qualification/exact.h", "qualification/cases.py", "guide/jansson/routes.c",
          "guide/jansson/qualification.json","workflow.py")
RAW = ("linux.txt", "qnx.txt", "docs", "batch", "identity.txt", "source.patch", "build.json",
       "jansson_config.h", "jansson_private_config.h", "site.json", "strconv.c", "JANSSON-LICENSE")
UPSTREAM_SOURCE = "ac6aa840fa809651f198a50a836cbd88180cca2b9bcf4ca485afda06e85c5cea"
UPSTREAM_CLI = "37e61cbff242e5b2e73038aa02fa4261f552cdef632a0109f4b4a1a1fe07c813"
# Exact public V8 receipt and the normalized 34-command recipe for the pinned source.
V8_MANIFEST = "d321477affb069673e96fee26fd2e4a3265b5a7d9c118a0a107750581ec3a4d2"
V9_MANIFEST = "863b2d9840300d76b266008f7e453018b0ff008cee664bfac9159dde5277072c"
V10_MANIFEST = "81b57ee2fb7282adf79abb8c2b048193c68c452240df278dc734a82383ea75f3"
V11_MANIFEST = "318d2af9122ffb7a2e56182a8fd648cde123e51f74b0a9ce3dda9ff78825e1e3"
BUILD_RECIPE = "a777f3ada884b7224ca905bc22473ab77b4e950eac90f9750d552262dcf27d21"
PINNED_INPUTS = {
    "jansson_config.h": "3fbee9af15d0707d4aba19e14397f8657b02b91898a8d3f03da41539798e5d1b",
    "jansson_private_config.h": "eda0e1cae906be1cede1c11a0f14e5b9ec1c7f54a2bc10e5a6a579b401c0257d",
    "JANSSON-LICENSE": "1fff7d37d22157bcd81ab53b6c54da755d7c2f868f15807d9bde920f10730da0",
}


def configure(src):
    # Upstream documents manual substitutions for installations without configure.
    public = (src / "jansson_config.h.in").read_text()
    for name, value in {"json_inline":"inline", "json_have_long_long":"1",
                        "json_have_localeconv":"1", "json_have_atomic_builtins":"1",
                        "json_have_sync_builtins":"1"}.items():
        public = public.replace("@" + name + "@", value)
    if re.search(r"^#define .*@[a-z_]+@", public, re.MULTILINE):
        raise ValueError("Incomplete Jansson public configuration")
    (src / "jansson_config.h").write_text(public)
    available = ("HAVE_FCNTL_H HAVE_SCHED_H HAVE_UNISTD_H HAVE_SYS_STAT_H HAVE_SYS_TIME_H "
                 "HAVE_SYS_TYPES_H HAVE_STDINT_H HAVE_CLOSE HAVE_GETPID HAVE_GETTIMEOFDAY "
                 "HAVE_OPEN HAVE_READ HAVE_SCHED_YIELD HAVE_ATOMIC_BUILTINS HAVE_LOCALE_H "
                 "HAVE_SETLOCALE HAVE_INT32_T HAVE_UINT32_T HAVE_UINT16_T HAVE_UINT8_T "
                 "HAVE_SSIZE_T USE_URANDOM").split()
    private = "\n".join("#define " + name + " 1" for name in available)
    (src / "jansson_private_config.h").write_text(private + "\n#define INITIAL_HASHTABLE_ORDER 3\n")


def compile_programs(src, app, work, payload, commands):
    for platform, compiler, destination in [
        ("linux", ["clang-17"], work), ("qnx", ["qcc", "-Vgcc_ntox86_64", "-D_QNX_SOURCE"], payload)
    ]:
        # Keep source paths embedded by assertions stable across independent build roots.
        flags = [f"-ffile-prefix-map={work}=pve-build", f"-ffile-prefix-map={ROOT}=pve-source",
                 "-std=c11", "-O2", "-D_XOPEN_SOURCE=700", "-DHAVE_CONFIG_H", "-I"+str(src),
                 "-I"+str(ROOT / "qualification")]
        def build(args):
            cmd = compiler + flags + list(map(str, args))
            commands.append(cmd)
            subprocess.run(cmd, check=True)
        common = []
        for unit in sorted(src.glob("*.c")):
            if unit.name == "strconv.c":
                continue
            obj = work / (platform + "-" + unit.stem + ".o")
            build(["-c", unit, "-o", obj])
            common.append(obj)
        for kind, conversion in [("n", src / "strconv.c"), ("c", work / "adapted.c")]:
            obj = work / (platform + kind + ".o")
            build(["-c", conversion, "-o", obj])
            for prefix, main in (("app", app), ("bits", HERE / "routes.c")):
                build([main, obj, *common, "-lm", "-o", destination / (prefix + kind)])


def unified_patch(original, modified):
    return "".join(difflib.unified_diff(original.decode().splitlines(True),
                    modified.decode().splitlines(True), "upstream/src/strconv.c", "qualified/src/strconv.c")).encode()


def expected_files():
    cases = corpus()
    return ("\n".join(row[1] for row in cases)+"\n").encode(), dispatch(cases).encode()


def verify_build(build):
    if not isinstance(build, dict) or not isinstance(build.get("executables"),dict):
        raise ValueError("Incomplete Jansson build receipt.")
    commands = json.dumps(build.get("commands"), separators=(",",":")).encode()
    if digest(commands) != BUILD_RECIPE:
        raise ValueError("Missing or inconsistent Jansson compiler and linker commands.")
    binaries = build["executables"]
    if set(binaries) != {"linux", "qnx"}:
        raise ValueError("Expected Linux and QNX executable receipts.")
    digests = set()
    for platform, programs in binaries.items():
        if not isinstance(programs,dict) or set(programs) != set(PROGRAMS):
            raise ValueError("Incomplete executable receipt for "+platform)
        for sha in programs.values():
            if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{64}", sha) or sha in digests:
                raise ValueError("Invalid or repeated executable digest for "+platform)
            digests.add(sha)


def replay(record, *, check_saved=True):
    manifest = (record/"manifest.json").read_bytes()
    receipt = json.loads(manifest)
    plan = json.loads(PLAN.read_bytes())
    current = {name:digest((ROOT/name).read_bytes()) for name in ENGINE}
    if any(receipt["files"].get(k)!=v for k,v in PINNED_INPUTS.items()):
        raise ValueError("Unexpected Jansson configuration or upstream notice.")
    if receipt["engine"] != current:
        # The two earlier receipts predate the extra CLI commands.
        fixed = ("qualification/exact.h", "qualification/cases.py", "guide/jansson/routes.c",
                 "guide/jansson/qualification.json", "portlab/target.py")
        if digest(manifest) not in (V8_MANIFEST,V9_MANIFEST,V10_MANIFEST,V11_MANIFEST) or any(receipt["engine"][k] != current[k] for k in fixed):
            raise ValueError("The capture belongs to another qualification engine.")
    if receipt["files"] != {name:digest((record/name).read_bytes()) for name in RAW}:
        raise ValueError("Evidence digest mismatch.")
    if receipt["upstream"] != plan["upstream_commit"] or receipt["archive_sha256"] != plan["archive_sha256"]:
        raise ValueError("The upstream source identity changed.")
    raw = (record/"strconv.c").read_bytes()
    site = json.loads((record/"site.json").read_bytes())
    if (digest(raw) != UPSTREAM_SOURCE or receipt["source_sha256"] != UPSTREAM_SOURCE or
            receipt["cli_sha256"] != UPSTREAM_CLI or site["decision"] != "TRIAL"):
        raise ValueError("The upstream source does not match the inspected release.")
    call = site["site"]
    offset = raw.index(b"strtod(strbuffer->value, &end)")
    if (call["caller"] != "jsonp_strtod" or call["offset"] != offset or
            call["line"] != raw.count(b"\n",0,offset)+1 or call["return"] != "double" or
            call["end_position_argument"] is not True):
        raise ValueError("Call-site metadata disagrees with the pinned conversion.")
    candidate = changed(raw, call)
    if receipt["adapted_sha256"] != digest(candidate) or (record/"source.patch").read_bytes() != unified_patch(raw,candidate):
        raise ValueError("The source patch does not match the qualified call.")
    verify_build(json.loads((record/"build.json").read_bytes()))
    if (record/"identity.txt").read_text().strip() != "QNX 8.0.0 x86pc":
        raise ValueError("The target identity is not the qualified guest.")
    docs, batch = expected_files()
    if (record/"docs").read_bytes()!=docs or (record/"batch").read_bytes()!=batch:
        raise ValueError("The capture does not match the registered inputs or invocation order.")
    arms = {os_name: evaluate((record/(os_name+".txt")).read_bytes(), os_name) for os_name in ("linux","qnx")}
    accepted = all(not arm["failures"] for arm in arms.values())
    result = {"decision":"ACCEPT" if accepted else "REVIEW", "os":arms,
              "upstream":plan["upstream_commit"], "manifest_sha256":digest(manifest)}
    if check_saved and result != json.loads((record/"decision.json").read_bytes()):
        raise ValueError("Saved decision disagrees with the fresh review of raw evidence.")
    return result


def print_result(result):
    print("Jansson 2.14 | independent documents on Linux and QNX 8.0.0")
    for os_name, arm in result["os"].items():
        for name, variant in arm["arms"].items():
            c = variant["counts"]
            print(f"{os_name:5} {name:9} CLI: {c.get('cli_roundtrip_equal',0)} correct finite documents, "
                  f"{c.get('cli_roundtrip_unequal',0)} different values, {c.get('cli_finite_reject',0)} finite rejections")
        if arm["failures"]:
            print("Qualification failures:",arm["failures"][:10])
    print(result["decision"])


def qualify(archive, disk, out):
    plan = json.loads(PLAN.read_bytes())
    if digest(archive.read_bytes()) != plan["archive_sha256"]:
        raise ValueError("Supply the pinned Jansson 2.14 archive listed in guide/jansson/README.md.")
    if not disk.is_file():
        raise ValueError("Supply an existing QNX 8 x86-64 raw image.")
    if any(p.is_symlink() for p in (out,*out.absolute().parents)):
        raise ValueError("Choose a new evidence directory without symlinks.")
    out.mkdir()
    record = out/"record"
    record.mkdir()
    with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
        work = Path(tmp)
        with tarfile.open(archive) as bundle:
            bundle.extractall(work, filter="data")
        upstream = work/("jansson-"+plan["upstream_commit"])
        src = upstream/"src"
        original = src/"strconv.c"
        app = upstream/"test/bin/json_process.c"
        raw = original.read_bytes()
        if digest(raw)!=UPSTREAM_SOURCE or digest(app.read_bytes())!=UPSTREAM_CLI:
            raise ValueError("The selected sources differ from the pinned release.")
        (record/"strconv.c").write_bytes(raw)
        shutil.copyfile(upstream/"LICENSE",record/"JANSSON-LICENSE")
        configure(src)
        for name in ("jansson_config.h", "jansson_private_config.h"):
            shutil.copyfile(src/name,record/name)
        info = inspect_source(original, includes=[src], defines=["HAVE_CONFIG_H"])
        save(record/"site.json", info)
        if info["decision"] != "TRIAL":
            raise ValueError("Source inspection requested manual review: "+str(info))
        candidate = changed(raw,info["site"])
        (record/"source.patch").write_bytes(unified_patch(raw,candidate))
        (work/"adapted.c").write_bytes(candidate)
        payload = work/"payload"
        payload.mkdir()
        docs, batch = expected_files()
        for name, content in (("docs",docs),("batch",batch)):
            (payload/name).write_bytes(content)
            (record/name).write_bytes(content)
            (work/name).write_bytes(content)
        commands = []
        try:
            compile_programs(src,app,work,payload,commands)
        finally:
            # Retain portable commands without disclosing the builder's workspace.
            public_commands = [[arg.replace(str(work),"<BUILD>").replace(str(ROOT),"<PVE>") for arg in command]
                               for command in commands]
            save(record/"build.json",{"commands":public_commands, "executables":{
                platform:{name:digest((location/name).read_bytes()) for name in PROGRAMS
                          if (location/name).is_file()} for platform,location in (("linux",work),("qnx",payload))}})
        verify_build(json.loads((record/"build.json").read_bytes()))
        proc = subprocess.run(["sh","batch"],cwd=work,check=True,stdout=subprocess.PIPE)
        (record/"linux.txt").write_bytes(proc.stdout)
        with target(disk,payload,out/"guest.log") as execute:
            (record/"identity.txt").write_bytes(execute("uname -srm"))
            transcript = capture(execute, '(sh batch 2> batcherr; rc=$?; printf "\\nPVE_BATCH_EXIT %d\\n" "$rc")')
            raw_qnx, marker, status = transcript.rpartition(b"\nPVE_BATCH_EXIT ")
            (record/"qnx.txt").write_bytes(raw_qnx)
            if not marker or status.strip()!=b"0":
                (out/"batch-error.txt").write_bytes(capture(execute,"cat batcherr"))
                raise ValueError("QNX batch did not complete; inspect the saved partial transcript and batch-error.txt.")
        manifest = {"engine":{name:digest((ROOT/name).read_bytes()) for name in ENGINE},
                    "files":{name:digest((record/name).read_bytes()) for name in RAW},
                    "upstream":plan["upstream_commit"],"archive_sha256":plan["archive_sha256"],
                    "source_sha256":digest(raw),"adapted_sha256":digest(candidate),"cli_sha256":digest(app.read_bytes())}
        save(record/"manifest.json",manifest)
        if original.read_bytes()!=raw:
            raise ValueError("The original source changed during qualification.")
        decision = replay(record,check_saved=False)
        save(record/"decision.json",decision)
        print_result(decision)
        if decision["decision"] != "ACCEPT":
            raise ValueError("The registered contract failed. Inspect record/decision.json. No overlay published.")
        with tempfile.TemporaryDirectory(dir=out) as stage:
            overlay = Path(stage)/"overlay"
            overlay.mkdir()
            (overlay/"strconv.c").write_bytes(candidate)
            shutil.copyfile(ROOT/"qualification/exact.h",overlay/"exact.h")
            shutil.copyfile(upstream/"LICENSE",overlay/"JANSSON-LICENSE")
            shutil.copyfile(ROOT/"LICENSE",overlay/"PVE-LICENSE")
            shutil.copyfile(record/"decision.json",overlay/"decision.json")
            overlay.rename(out/"approved")
        print("Qualified sources:",out/"approved")
