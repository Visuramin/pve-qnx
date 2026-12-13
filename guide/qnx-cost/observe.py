"""Rebuild only the reviewed archive sources. Record raw process and IPC measurements."""
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RECORD = ROOT / "examples/archive/record"
sys.path.insert(0, str(ROOT))
from portlab.target import capture, digest, target

FLAGS = {"linux": ["clang-17"], "qnx": ["qcc", "-Vgcc_ntox86_64", "-D_QNX_SOURCE"]}
SOURCES = [("src/archive.c", ["include","vendor/cJSON","vendor/parson"]),
           ("vendor/cJSON/cJSON.c", []), ("vendor/parson/parson.c", []),
           ("src/serial.c", ["include"])]
VARIANTS = ("native", "trial")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def identity(p):
    return digest(p.read_bytes())

def load():
    return {"loadavg": list(os.getloadavg()), "cpus": os.cpu_count(),
            "utc": datetime.now(timezone.utc).isoformat()}

def store(p, obj):
    p.write_text(json.dumps(obj, indent=2, sort_keys=True)+"\n", encoding="utf-8")

def local(cmd, cwd, log, stdin=None):
    start = monotonic()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, input=stdin, timeout=90,
                       env=os.environ | {"LC_ALL":"C", "TZ":"UTC0"})
    log.append(dict(argv=cmd, seconds=monotonic()-start, exit=p.returncode,
                    stdout_sha256=digest(p.stdout), stderr_sha256=digest(p.stderr)))
    if p.stderr:
        print(p.stderr.decode(errors="replace"), file=sys.stderr, flush=True)
    p.check_returncode()
    return p.stdout

def build(main, scratch, platform, folder, evidence, logs):
    record = json.loads((RECORD / "build.json").read_bytes())
    prefix = FLAGS[platform]
    base = prefix + ["-std=c11", "-O2", "-D_XOPEN_SOURCE=700"]
    sizecmd, nmcmd = (("ntox86_64-size", "ntox86_64-nm") if platform=="qnx"
                      else ("size", "nm"))
    results = {}
    for variant in VARIANTS:
        name = platform + "_" + variant
        prior = record[name]
        root = RECORD / ("original" if variant=="native" else "trial")
        d = scratch / name
        shutil.copytree(root, d)
        inventory = {str(p.relative_to(d)):identity(p) for p in d.rglob("*") if p.is_file()}
        objects = []
        for i,(src,inc) in enumerate(SOURCES):
            obj = "obj-"+str(i)+".o"
            flags = base + ["-I"+v for v in inc] + (["-I."] if variant=="trial" and i else [])
            cmd = flags+["-c",src,"-o",obj]
            require(prior["objects"][i]["command"]==cmd and
                    prior["objects"][i]["source_sha256"]==inventory[src], "Unreviewed source or build")
            local(cmd,d,logs)
            objects.append(dict(source=src, command=cmd, sha256=identity(d/obj),
                                index=len(logs)-1, historical_match=identity(d/obj)==prior["objects"][i]["object_sha256"]))
        link = prefix + [f"obj-{i}.o" for i in range(4)] + ["-lm","-o","application"]
        require(link==prior["link"], "Unreviewed link")
        local(link,d,logs)
        idx=len(logs)-1
        exe = d/"application"
        shutil.copyfile(exe, folder/variant)
        (folder/variant).chmod(0o700)
        (evidence/(name+".sections")).write_bytes(local([sizecmd, "-A", "application"],d,logs))
        symbols = local([nmcmd,"-u","application"],d,logs)
        (evidence/(name+".symbols")).write_bytes(symbols)
        stack = []
        for i,item in enumerate(objects):
            flag = "-Wc,-fstack-usage" if platform=="qnx" else "-fstack-usage"
            cmd = item["command"][:-2] + [flag, "-o", "estimate.o"]
            local(cmd,d,logs)
            su = d/(item["source"]+".su" if platform=="qnx" else "estimate.su")
            require(su.is_file(), "Missing compiler estimate")
            stack.append(dict(source=item["source"], command=cmd, index=len(logs)-1,
                              object_match=identity(d/"estimate.o")==item["sha256"],
                              frames=su.read_text().splitlines()))
        results[name] = dict(files=inventory, objects=objects, link=link, index=idx,
                             bytes=exe.stat().st_size, sha256=identity(exe), frames=stack,
                             historical_match=identity(exe)==prior["binary_sha256"])
    for name in (["batch","receiver"] if platform=="qnx" else ["batch"]):
        src = name+".c"
        shutil.copyfile(HERE/src,scratch/src)
        local(base+["-Wall","-Wextra",src,"-o",name],scratch,logs)
        shutil.copyfile(scratch/name,folder/name)
        (folder/name).chmod(0o700)
        main["probes"][platform+"_"+name] = dict(source=identity(HERE/src),binary=identity(folder/name),index=len(logs)-1)
    shutil.copyfile(RECORD/"inputs",folder/"inputs")
    return results

def perform(output, scratch, disk):
    evidence = output
    logs = []
    main = dict(start=load(), observer=identity(Path(__file__)), target=identity(ROOT/"portlab/target.py"),
                inputs=identity(RECORD/"inputs"), contract=identity(RECORD/"contract.json"),
                source_patch=identity(RECORD/"project.patch"), builds={},probes={},calls=logs,
                timings={},provenance={},qnx_commands=[])
    start = monotonic()
    try:
        for arg in (["qcc","--version"],["clang-17","--version"],["qemu-system-x86_64","--version"],
                    ["uname","-srm"]):
            main["provenance"][arg[0]]=local(arg,scratch,logs).decode().splitlines()[0]
        for platform in FLAGS:
            folder = scratch/platform
            folder.mkdir()
            main["builds"].update(build(main,scratch,platform,folder,evidence,logs))
        main["timings"]["stage_and_build_s"] = monotonic()-start
        main["payload"] = {p.name:identity(p) for p in (scratch/"qnx").iterdir()}
        main["before_linux"] = load()
        host = scratch/"linux"
        begin=monotonic()
        for i,v in enumerate(VARIANTS):
            out = local(["./"+v],host,logs,(host/"inputs").read_bytes())
            (host/f"ref{i}").write_bytes(out)
            (evidence/("linux_"+v+".txt")).write_bytes(out)
        (evidence/"linux-batch.txt").write_bytes(local(["./batch"],host,logs))
        main["timings"]["host_workflow_s"] = monotonic()-begin
        main["before_boot"] = load()
        begin = monotonic()
        with target(disk,scratch/"qnx",evidence/"guest.log") as execute:
            main["timings"]["boot_and_transfer_s"] = monotonic()-begin
            def run(cmd):
                t0 = monotonic()
                receipt = dict(command=cmd)
                main["qnx_commands"].append(receipt)
                try:
                    out=execute(cmd)
                except Exception:
                    receipt["failed"]=True
                    raise
                finally:
                    receipt["serial_roundtrip_s"]=monotonic()-t0
                receipt.update(exit=0, stdout_sha256=digest(out))
                return out
            main["guest"]=run("uname -srm").decode().strip()
            for i,v in enumerate(VARIANTS):
                run(f"./{v} < inputs > ref{i}")
                (evidence/("qnx_"+v+".txt")).write_bytes(capture(run,f"cat ref{i}"))
            main["before_qnx_batch"] = load()
            failures=[]
            for name in ("batch", "receiver"):
                try:
                    run("./"+name+" > "+name+"out")
                except Exception as exc:
                    failures.append(str(exc))
                try:
                    (evidence/("qnx-"+name+".txt")).write_bytes(capture(run,"cat "+name+"out"))
                except Exception as exc:
                    failures.append(str(exc))
                main["after_qnx_"+name] = load()
            require(not failures, str(failures))
        main["completed"] = True
    finally:
        main["finish"]=load()
        main["timings"]["total_s"]=monotonic()-start
        main["records"]={p.name:identity(p) for p in sorted(evidence.iterdir())}
        store(evidence/"observations.json",main)

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--disk",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--scratch",type=Path,required=True)
    p.add_argument("--execute-reviewed",action="store_true")
    args=p.parse_args()
    if not args.execute_reviewed or not args.disk.is_file():
        p.error("A local QNX disk and explicit --execute-reviewed are required")
    def cancel(sig,frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,cancel)
    args.output.mkdir()
    args.scratch.mkdir()
    perform(args.output.resolve(),args.scratch.resolve(),args.disk)
