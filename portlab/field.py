"""Compare a reviewed stdin/stdout C program against a predeclared line contract."""
import codecs
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from .build import ROOT
from .multisite import preview
from .preview import patch
from .target import target, capture, digest


ARMS = ("linux_native", "linux_trial", "qnx_native", "qnx_trial")
ENGINE = ("portlab/field.py", "portlab/multisite.py", "portlab/preview.py",
          "portlab/source_review.py", "portlab/target.py", "qualification/exact.h", "LICENSE")
RAW = ("source.c", "adapted.c", "source.patch", "sites.json", "contract.json",
       "inputs", "build.json", "execution.json", "identity.txt", *(a+".txt" for a in ARMS))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pack(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()


def read(file):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj)==len(pairs), "Repeated JSON key in "+file.name)
        return obj
    return json.loads(file.read_bytes(), object_pairs_hook=unique)


def check_plan(plan):
    require(type(plan) is dict and set(plan)=={"title","rows","selected","defines","source_sha256"},
            "Expected title, rows, selected, defines and source_sha256. See examples/telemetry.")
    require(isinstance(plan["title"],str) and 0<len(plan["title"].strip())<=100, "Missing or long title.")
    require(re.fullmatch("[a-f0-9]{64}",plan["source_sha256"]), "Set source_sha256 from the reviewed C file.")
    ids=plan["selected"]
    require(type(ids) is list and ids and all(type(i) is int and i>0 for i in ids)
            and ids==sorted(set(ids)), "Select unique site numbers in increasing order.")
    flags=plan["defines"]
    require(type(flags) is list and len(flags)<=20 and all(re.fullmatch(
            r"[A-Za-z][A-Za-z_0-9]*(?:=[A-Za-z_0-9]+)?",f) for f in flags)
            and len({f.split("=")[0] for f in flags})==len(flags), "Check the build defines.")
    rows=plan["rows"]
    require(type(rows) is list and 0<len(rows)<=512, "Supply 1 to 512 contract rows.")
    for row in rows:
        require(type(row) is dict and set(row)=={"input","expected","group"} and
                all(type(v) is str and re.fullmatch(r"[ -~]{1,240}",v) for v in row.values()),
                "Every row needs group, input and expected as single nonempty ASCII lines.")
    require(len({row["input"] for row in rows})==len(rows), "Repeated contract input.")
    return "".join(row["input"]+"\n" for row in rows).encode()


def command(arm, plan, name):
    os_name, variant=arm.split("_")
    compiler = ["clang-17"] if os_name=="linux" else ["qcc","-Vgcc_ntox86_64","-D_QNX_SOURCE"]
    unit = name if variant=="native" else "adapted.c"
    return [*compiler, "-std=c11", "-O2", "-D_XOPEN_SOURCE=700",
            *["-D"+s for s in plan["defines"]],unit,"-lm","-o",arm]


def check_source(rec, plan):
    raw=(rec/"source.c").read_bytes()
    info=read(rec/"sites.json")
    require(digest(raw)==plan["source_sha256"]==info["source_sha256"], "Source digest mismatch.")
    name=info["original"]
    require(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.c",name) and name!="adapted.c",
            "Use a simple C filename other than adapted.c.")
    sites=info["sites"]
    require(all(type(s["id"]) is int for s in sites) and
            [s["id"] for s in sites]==list(range(1,len(sites)+1)) and
            pack(info["selected"])==pack(plan["selected"]) and plan["selected"][-1]<=len(sites),
            "Source site list or selection changed.")
    cursor=0
    edits=[]
    for site in sites:
        if site["id"] not in plan["selected"]:
            continue
        left,right=site["offset"],site["end"]
        require(site["decision"]=="TRIAL" and type(left) is int and type(right) is int
                and cursor<=left<right<=len(raw) and raw[left:right]==b"strtod"
                and type(site["line"]) is int and site["line"]==raw.count(b"\n",0,left)+1,
                "Wrong or overlapping conversion site.")
        edits.append(raw[cursor:left]+b"pve_exact")
        cursor=right
    new=b"".join(edits)+raw[cursor:]
    prefix=(f'/* PVE adaptation: selected decimal conversion. */\n#include "exact.h"\n'
            f'#line 1 "{name}"\n').encode("ascii")
    n=3 if raw.startswith(codecs.BOM_UTF8) else 0
    new=new[:n]+prefix+new[n:]
    require((rec/"adapted.c").read_bytes()==new and (rec/"source.patch").read_bytes()==patch(raw,new),
            "Candidate bytes or diff disagree with the selected source calls.")
    return name,sites


def fingerprint(rec):
    return {"engine":{k:digest((ROOT/k).read_bytes()) for k in ENGINE},
            "files":{k:digest((rec/k).read_bytes()) for k in RAW}}


def capture_matches(actual, seal, saved, pins):
    """Only an exact historical capture can use its recorded Python controller.

    All raw files, C helpers, license, input and output bytes must still match.
    Recompute the decision with today's verifier and keep export opt-in.
    Fresh captures and unknown records must match the entire current engine.
    """
    if pack(actual) == seal:
        return True
    if not saved or digest(seal) not in pins:
        return False
    from .replay_profiles import CHECKED_READERS
    recorded = json.loads(seal)
    return (digest(pack(actual["engine"])) in CHECKED_READERS
            and recorded["engine"].keys() == actual["engine"].keys()
            and recorded["files"] == actual["files"]
            and all(recorded["engine"][name] == value for name, value in actual["engine"].items()
                    if not name.endswith(".py")))


TELEMETRY_PINS = frozenset((
    "276fc658a6e65d267261af6b0620ad93ff6e03df913305e6270f038872a40913",
    "8ae2f88e8c4e18b387afb091ec3402db31335c772deb5c8517fd39372cb41094",
    "e0dc6c01bb33ef5219d4e7a722cbcd191cd5abb3050882bebaaf79681e444006",
    "985dafdb1ce49fa55808b44256e81863058804b125f0fe7c8b3c2360f7c9436f",
))


def evaluate(rec, expected_hash=None, *, saved=True):
    """Replay never invokes the compiler, the application, or the guest."""
    require(rec.is_dir() and not rec.is_symlink() and
            all(p.is_file() and not p.is_symlink() for p in rec.iterdir()), "Select a plain capture folder.")
    expected=set(RAW)|{"manifest.json"}
    if saved:
        expected.add("decision.json")
    require({p.name for p in rec.iterdir()}==expected, "Missing or unexpected capture file.")
    seal=(rec/"manifest.json").read_bytes()
    stamp=digest(seal)
    require(expected_hash is None or expected_hash==stamp, "Capture does not match the trusted SHA-256.")
    actual = fingerprint(rec)
    require(capture_matches(actual, seal, saved, TELEMETRY_PINS), "Capture, helper or analysis engine changed.")
    plan=read(rec/"contract.json")
    inputs=check_plan(plan)
    require(inputs==(rec/"inputs").read_bytes(), "Input bytes or order changed.")
    name,sites=check_source(rec,plan)
    identity=(rec/"identity.txt").read_bytes()
    require(identity==b"QNX 8.0.0 x86pc\n", "Unexpected target identity.")
    builds=read(rec/"build.json")
    runs=read(rec/"execution.json")
    require(set(builds)==set(runs)==set(ARMS), "Incomplete run or build ledger.")
    rows=[dict(row,id=i) for i,row in enumerate(plan["rows"],1)]
    errors={}
    for arm in ARMS:
        src="source.c" if arm.endswith("native") else "adapted.c"
        build=builds[arm]
        binary=build["binary_sha256"]
        require(re.fullmatch("[0-9a-f]{64}",binary) and type(build["bytes"]) is int and build["bytes"]>0
                and build["command"]==command(arm,plan,name) and type(build["exit"]) is int and build["exit"]==0
                and build["source_sha256"]==digest((rec/src).read_bytes())
                and build["helper_sha256"]==(digest((ROOT/"qualification/exact.h").read_bytes())
                                             if src=="adapted.c" else None), "Invalid build record for "+arm)
        stream=(rec/(arm+".txt")).read_bytes()
        receipt={"binary_sha256":binary, "input_sha256":digest(inputs), "exit":0,
                 "output_sha256":digest(stream),"system":"linux" if arm.startswith("linux") else "QNX 8.0.0 x86pc"}
        require(pack(runs[arm])==pack(receipt), "Execution record does not match build or output for "+arm)
        lines=stream.split(b"\n")
        require(len(lines)==len(rows)+1 and lines[-1]==b"" and
                all(re.fullmatch(rb"[ -~]{1,240}",line) for line in lines[:-1]),
                "Incomplete or malformed application output for "+arm)
        for row,line in zip(rows,lines):
            row[arm]=line.decode("ascii")
        errors[arm]=[row["id"] for row in rows if row[arm]!=row["expected"]]
    require(len({builds[a]["binary_sha256"] for a in ARMS})==4, "Indistinguishable builds. Review the selected calls.")
    if errors["linux_native"] or errors["linux_trial"] or errors["qnx_trial"]:
        verdict="REJECT"
    elif errors["qnx_native"]:
        verdict="ACCEPT"
    else:
        verdict="KEEP"
    result={"decision":verdict,"mismatch_rows":errors,"rows":len(rows),
            "regressions":sorted(set(errors["qnx_trial"])-set(errors["qnx_native"])),
            "manifest_sha256":stamp,"selected":plan["selected"],"source_sha256":plan["source_sha256"]}
    if saved:
        require((rec/"decision.json").read_bytes()==pack(result), "Saved decision disagrees with the observed rows.")
    require(fingerprint(rec)==actual and (rec/"manifest.json").read_bytes()==seal,
            "A record changed during verification.")
    page={**result,"rows":rows,"source":name,"sites":sites,"title":plan["title"],
          "identity":identity.decode().strip(),"patch":(rec/"source.patch").read_text(encoding="utf-8-sig")}
    return result,page


def execute(source, contract, disk, work, rec, logs):
    require(sys.platform=="linux" and disk.is_file(), "Use Linux with a licensed QNX 8 raw image.")
    require(source.is_file() and not source.is_symlink() and source.suffix==".c"
            and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.c",source.name) and source.name!="adapted.c",
            "Select one regular C file with a simple name other than adapted.c.")
    raw=source.read_bytes()
    plan_bytes=contract.read_bytes()
    (rec/"contract.json").write_bytes(plan_bytes)
    plan=read(rec/"contract.json")
    inputs=check_plan(plan)
    require(plan["source_sha256"]==digest(raw), "Source changed. Review the file and regenerate the contract.")
    (rec/"inputs").write_bytes(inputs)
    (rec/"source.c").write_bytes(raw)
    # Only one reviewed file, with no shell command or build recipe from the contract.
    unit=work/source.name
    unit.write_bytes(raw)
    draft=work/"trial"
    info=preview(unit,draft,defines=plan["defines"],selected=plan["selected"])
    (rec/"sites.json").write_bytes(pack({k:info[k] for k in ("sites","selected","source_sha256","original")}))
    for file in ("source.patch","adapted.c"):
        shutil.copyfile(draft/file,rec/file)
    name,_=check_source(rec,plan)
    bins=work/"payload"
    bins.mkdir()
    (bins/"inputs").write_bytes(inputs)
    builds={}; runs={}
    for arm in ARMS:
        d=work/("build-"+arm)
        d.mkdir()
        trial=arm.endswith("trial")
        src=d/("adapted.c" if trial else name)
        shutil.copyfile(rec/("adapted.c" if trial else "source.c"),src)
        if trial:
            shutil.copyfile(ROOT/"qualification/exact.h",d/"exact.h")
        cmd=command(arm,plan,name)
        proc=subprocess.run(cmd,cwd=d,timeout=90,capture_output=True)
        if proc.returncode:
            raise ValueError("Compiler failed for "+arm+": "+proc.stderr.decode(errors="replace")[:500])
        exe=d/arm
        builds[arm]={"binary_sha256":digest(exe.read_bytes()),"bytes":exe.stat().st_size,
                     "source_sha256":digest(src.read_bytes()),"command":cmd,"exit":proc.returncode,
                     "helper_sha256":digest((d/"exact.h").read_bytes()) if trial else None}
        if arm.startswith("qnx"):
            shutil.copyfile(exe,bins/("trial" if trial else "native"))
    (rec/"build.json").write_bytes(pack(builds))

    def record(arm, data, sha, input_sha, system):
        require(sha==builds[arm]["binary_sha256"] and input_sha==digest(inputs),
                "Program or input digest changed at execution.")
        (rec/(arm+".txt")).write_bytes(data)
        runs[arm]={"binary_sha256":sha,"input_sha256":input_sha,"exit":0,
                   "system":system,"output_sha256":digest(data)}

    for arm in ARMS[:2]:
        exe=work/("build-"+arm)/arm
        sha=digest(exe.read_bytes())
        proc=subprocess.run([str(exe)],cwd=exe.parent,input=inputs,capture_output=True,timeout=15,
                            env={"LC_ALL":"C","TZ":"UTC0"})
        require(proc.returncode==0,"Linux application exit "+str(proc.returncode)+" in "+arm)
        record(arm,proc.stdout,sha,digest(inputs),"linux")
    with contextlib.redirect_stdout(sys.stderr), target(disk,bins,logs/"guest.log") as guest:
        identity=guest("uname -srm").strip()
        (rec/"identity.txt").write_bytes(identity+b"\n")
        for arm,prog in zip(ARMS[2:],("native","trial")):
            sha=guest("openssl dgst -sha256 "+prog).split()[-1].decode()
            input_sha=guest("openssl dgst -sha256 inputs").split()[-1].decode()
            require(sha==builds[arm]["binary_sha256"] and input_sha==digest(inputs),"Target transfer differs.")
            data=capture(guest,"./"+prog+" < inputs")
            record(arm,data,sha,input_sha,identity.decode())
    require(source.read_bytes()==raw and contract.read_bytes()==plan_bytes, "Source or contract changed during measurement.")
    (rec/"execution.json").write_bytes(pack(runs))
    (rec/"manifest.json").write_bytes(pack(fingerprint(rec)))
    result,_=evaluate(rec,saved=False)
    (rec/"decision.json").write_bytes(pack(result))


def run(args):
    from .field_report import write_page
    out=args.out
    fresh=args.input is not None
    if fresh:
        require(args.execute_reviewed and args.disk and args.contract and args.expect_sha256 is None,
                "Fresh measurement runs reviewed code. Supply --contract, --disk and --execute-reviewed.")
    else:
        require(not any((args.disk,args.contract,args.execute_reviewed)), "Replay needs only --record, --out and an optional --expect-sha256.")
    require(out.parent.is_dir() and not out.exists() and not any(p.is_symlink() for p in (out,*out.absolute().parents)),
            "Choose a new output directory under an existing parent without links.")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp)/"result"
        stage.mkdir()
        rec=args.record
        if fresh:
            rec=stage/"record"
            rec.mkdir()
            with tempfile.TemporaryDirectory(dir="/var/tmp",prefix="pve-field-") as work:
                execute(args.input,args.contract,args.disk,Path(work),rec,stage)
        result,page=evaluate(rec,args.expect_sha256)
        export=result["decision"]=="ACCEPT" and (fresh or args.expect_sha256 is not None)
        write_page(stage/"evidence.html",dict(page,exported=export))
        if export:
            selected=stage/"approved"
            selected.mkdir()
            for file in ("adapted.c","source.patch","decision.json"):
                shutil.copyfile(rec/file,selected/file)
            shutil.copyfile(ROOT/"qualification/exact.h",selected/"exact.h")
            shutil.copyfile(ROOT/"LICENSE",selected/"PVE-LICENSE")
            require(digest((selected/"adapted.c").read_bytes())==read(rec/"build.json")["qnx_trial"]["source_sha256"],
                    "Export differs from the target source.")
        evaluate(rec,result["manifest_sha256"])
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        stage.rename(out)
    response={**result, "mode":"QNX_EXECUTED" if fresh else "OFFLINE_REPLAY_VERIFIED",
              "exported":export, "report":str(out/"evidence.html")}
    print(json.dumps(response,indent=2))
    return 2 if result["decision"]=="REJECT" else 0
