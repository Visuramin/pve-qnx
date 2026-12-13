"""Replay or measure the Lua 5.4.8 signed and precision-qualified decimal experiment."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT))
from guide.lua.extended.cases import PLAN, check, equivalent_hex, oracle, probe, series
from guide.lua.fixed import qualify as old
from portlab.target import capture, digest, target

V10=old.HERE/"record"
V10_RECIPE="b9757adbee1341e38aa427c1e42743ee9572d8a2f1ff32ef4edcb2e42a804da8"
ADAPTED="1c15fe19bfe972f6feb4118da7e680aac332075a4c6963ddf61c1c0ae8b615f9"
PATCH="db3347b22c73b79419be8f76d0fb367cd7ad91ff52ab0bbc1b7116f4fba7bc84"
ENGINE=(*old.ENGINE, "LICENSE", "guide/lua/fixed/record/build.json",
        *("guide/lua/extended/"+p for p in ("plan.json","cases.py","guards.c","lua_decimal_format.h","qualify.py")))
BINS=("fixed","extended","guards")
ARMS=tuple(f"{s}-{x}" for s in old.SYSTEMS for x in BINS)
FILES=("inputs","identity.txt","build.json","fixed.patch","extended.patch","executions.json",
       *(a+".txt" for a in ARMS))


def commands():
    for cmd in old.commands():
        if cmd[-1]=="fixed":
            yield cmd
            yield ["../../extended.c" if s=="../../lstrlib.c" else s for s in cmd[:-1]]+["extended"]
        elif cmd[-1]=="guards":
            yield ["../../shape.c" if s=="../../guards.c" else s for s in cmd]


def sources():
    return {**old.sources(),"extended.c":ADAPTED,
            "shape.c":digest((HERE/"guards.c").read_bytes()),
            "lua_decimal_format.h":digest((HERE/"lua_decimal_format.h").read_bytes())}


def fingerprint(record):
    return {"engine":{p:digest((ROOT/p).read_bytes()) for p in ENGINE},
            "files":{p:digest((record/p).read_bytes()) for p in FILES}}


def receipt(arm,binary,output):
    return {"binary":binary,"output":digest(output),"exit":0,
            "inputs":None if arm.endswith("guards") else digest(probe())}


def guard_results(raw):
    lines=raw.decode("ascii").splitlines()
    check(raw.endswith(b"\n") and len(lines)==26,"Missing guard results")
    check(lines[:4]==["PASS modes=4 fallback=3 synthetic_comma=1 helper_capacity=3 flags_unchanged=4 errno=4 eval=4",
                      "C sizes=7,7,7 upper=8 [1.500000]","C printf [   1.50]","C printf bytes=19"],
          "Rounding, buffer or C API guard failed")
    observed=[]
    for i,line in enumerate(lines[4:20]):
        spec=PLAN["known"][i//8]
        form=("%+f","%F","%.17e","%.17E","%.17g","%.17G","%a","%A")[i%8]
        match=re.fullmatch(r"C sample ([0-9a-f]{16}) (\S+) (\d+) \[([ -~]+)\]",line)
        check(match and match.group(1,2)==(spec["bits"],form) and
              str(len(match[4]))==match[3],"Malformed C numeric control")
        actual=match[4]
        identical=(equivalent_hex(spec["bits"],actual) if form[-1] in "aA" else
                   oracle(spec["bits"],form.replace("F","f"))==actual)
        observed.append(dict(word=spec["bits"],form=form,length=len(actual),matches=identical))
    for i,line in enumerate(lines[20:]):
        check(re.fullmatch(fr"C strtod {i} [0-9a-f]{{16}} consumed=\d+ errno=\d+ range=[01] flags=[0-9a-f]+",line),
              "Missing C strtod control")
    return observed


def inspect(baseline,candidate,system):
    old_word_count=len(old.decimal.cases())
    previous=(V10/(system+"-fixed.txt")).read_bytes().splitlines(keepends=True)
    new=list(series())
    n=len(previous)
    base=baseline.splitlines(keepends=True)
    trial=candidate.splitlines(keepends=True)
    check(len(base)==len(trial)==n+len(new) and base[:n]==previous,"Wrong V10 capture or incomplete output")
    keep=old_word_count+88
    check(trial[:keep]==base[:keep],"V10 decimal or fixed regression")
    changed=[]
    for i,(group,bits,form) in enumerate(old.series(),1):
        j=old_word_count+i-1
        if group=="native" and form[-1] in "feEgG" and bits not in old.PLAN["nonfinite"]:
            expected=oracle(bits,form)
            check(trial[j]==f"{i}\t{bits}\t{form}\t[{expected}]\n".encode(),"Migrated control mismatch")
            if trial[j]!=base[j]: changed.append(i)
        else:
            check(trial[j]==base[j],"Original native control or invalid format changed")
    groups={}
    for i,(group,bits,form,token) in enumerate(new,1):
        j=n+i-1
        def parse(row):
            fields=row.decode("ascii").removesuffix("\n").split("\t")
            check(row.endswith(b"\n") and len(fields)==6 and
                  fields[:4]==[str(i),bits,form,"1"],"Incorrect word, call count, format or order")
            size,output=fields[4:]
            if group=="invalid":
                check((size,output)==("-1","error"),"Invalid Lua form accepted")
                return None
            check(re.fullmatch(r"\[[ -~]+\]",output) and size==str(len(output)-2),"Wrong Lua length or text")
            return output[1:-1]
        before,after=parse(base[j]),parse(trial[j])
        label=group+"/"+form[-1]
        item=groups.setdefault(label,dict(rows=0,corrected=[],remaining=[]))
        item["rows"]+=1
        if group in ("hex_control","nonfinite","invalid") or form[-1] in "aA":
            check(before==after,"Original format changed")
            if group!="nonfinite" and form in ("%a","%A") and not equivalent_hex(bits,after):
                item["remaining"].append(i)
            continue
        want=oracle(bits,form)
        check(after==want,f"New decimal output failed {system} row {i} {form} {bits}")
        if before!=want: item["corrected"].append(i)
    if system=="qnx":
        check(groups["known/f"]["corrected"]==[1,2],"Both signed baseline differences must be visible")
    return {"groups":groups,"changed_v10_controls":changed}


def evaluate(record):
    check(not record.is_symlink() and all(p.is_file() and not p.is_symlink() for p in record.iterdir()),
          "Use a plain capture directory")
    expected=set(FILES)|{"manifest.json"}
    if (record/"decision.json").exists(): expected.add("decision.json")
    check(set(p.name for p in record.iterdir())==expected,"Missing or unexpected file")
    seal=fingerprint(record)
    check(seal==json.loads((record/"manifest.json").read_bytes()),"Changed record")
    check((record/"identity.txt").read_bytes()==b"QNX 8.0.0 x86pc\n","Wrong target")
    check((record/"inputs").read_bytes()==probe(),"Wrong input suite")
    check(digest((record/"extended.patch").read_bytes())==PATCH and
          digest((record/"fixed.patch").read_bytes())==old.PATCH_SHA,"Wrong source patch")
    old.replay(V10)
    check(digest((V10/"build.json").read_bytes())==V10_RECIPE,"Wrong fixed recipe")
    previous=json.loads((V10/"build.json").read_bytes())["binaries"]
    build=json.loads((record/"build.json").read_bytes())
    binaries=build["binaries"]
    check(build=={"commands":list(commands()),"sources":sources(),"binaries":binaries,"compiler_exit":[0]*len(ARMS)}
          and set(binaries)==set(ARMS) and len(set(binaries.values()))==len(ARMS)
          and all(re.fullmatch("[a-f0-9]{64}",s) for s in binaries.values()),"Invalid compilation record")
    results={arm:(record/(arm+".txt")).read_bytes() for arm in ARMS}
    logs=json.loads((record/"executions.json").read_bytes())
    check(logs=={a:receipt(a,binaries[a],results[a]) for a in ARMS},"Wrong execution record")
    decision={"status":"ACCEPT_RESTRICTED_LUA_DECIMAL_FORMATS",
              "new_suite_rows":len(list(series())),"unique_new_suite_words":len(set(s[1] for s in series())),
              "repeated_v10_rows":len((V10/"linux-fixed.txt").read_bytes().splitlines()),
              "systems":{}}
    for system in old.SYSTEMS:
        check(previous[system+"-fixed"]==binaries[system+"-fixed"],"Changed reference executable")
        result=inspect(results[system+"-fixed"],results[system+"-extended"],system)
        result["native_c_controls"]=guard_results(results[system+"-guards"])
        decision["systems"][system]=result
    check(seal==fingerprint(record),"Capture changed during replay")
    return decision


def replay(record):
    result=evaluate(record)
    check(result==json.loads((record/"decision.json").read_bytes()),"Contradictory saved decision")
    return result


def qualify(archive,disk,out):
    check(not any(p.is_symlink() for p in (out,*out.absolute().parents)),"Unsafe output path")
    out.mkdir()
    record=out/"record"
    record.mkdir()
    with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
        work=Path(tmp)
        src,_=old.prepare(archive,record,work)
        original=(src/"lstrlib.c").read_bytes()
        modified=(work/"lstrlib.c").read_bytes().replace(b'"lua_fixed.h"',b'"lua_decimal_format.h"').replace(
            b"pve_lua_fixed(",b"pve_format_decimal(")
        (work/"extended.c").write_bytes(modified)
        (record/"extended.patch").write_bytes(old.patch(original,modified))
        shutil.copyfile(HERE/"guards.c",work/"shape.c")
        shutil.copyfile(HERE/"lua_decimal_format.h",work/"lua_decimal_format.h")
        source=sources()
        old.verify_inputs(src,work,source)
        payload=work/"payload"
        payload.mkdir()
        data=probe()
        for folder in (record,payload): (folder/"inputs").write_bytes(data)
        recipes=list(commands())
        build={"sources":source,"commands":recipes,"binaries":{},"compiler_exit":[]}
        executions={}
        for arm,cmd in zip(ARMS,recipes,strict=True):
            system,name=arm.split("-")
            dest=(work if system=="linux" else payload)/name
            subprocess.run(cmd[:-1]+[str(dest)],cwd=src,check=True,timeout=180)
            build["compiler_exit"].append(0)
            sha=digest(dest.read_bytes())
            build["binaries"][arm]=sha
            if system=="linux":
                output=subprocess.check_output(["./"+name,*([] if name=="guards" else ["payload/inputs"])],
                         cwd=work,env={"LC_ALL":"C","TZ":"UTC0"},timeout=30)
                (record/(arm+".txt")).write_bytes(output)
                executions[arm]=receipt(arm,sha,output)
        old.decimal.save(record/"build.json",build)
        old.verify_inputs(src,work,source)
        inspect((record/"linux-fixed.txt").read_bytes(),(record/"linux-extended.txt").read_bytes(),"linux")
        guard_results((record/"linux-guards.txt").read_bytes())
        with target(disk,payload,out/"guest.log") as run:
            (record/"identity.txt").write_bytes(run("uname -srm"))
            check(run("openssl dgst -sha256 inputs").split()[-1].decode()==digest(data),"Transfer changed inputs")
            for name in BINS:
                arm="qnx-"+name
                sha=run("openssl dgst -sha256 "+name).split()[-1].decode()
                check(sha==build["binaries"][arm],"Transfer changed program")
                output=capture(run,"./"+name+("" if name=="guards" else " inputs"))
                (record/(arm+".txt")).write_bytes(output)
                executions[arm]=receipt(arm,sha,output)
        old.decimal.save(record/"executions.json",executions)
        old.decimal.save(record/"manifest.json",fingerprint(record))
        decision=evaluate(record)
        old.decimal.save(record/"decision.json",decision)
        old.verify_inputs(src,work,source)
        with tempfile.TemporaryDirectory(dir=out) as temp:
            stage=Path(temp)/"approved"
            stage.mkdir()
            for name in ("lobject.c","extended.c","exact.h","lua_decimal_format.h"):
                dest=stage/("lstrlib.c" if name=="extended.c" else name)
                shutil.copyfile(work/name,dest)
                check(digest(dest.read_bytes())==source[name],"Overlay changed")
            shutil.copyfile(old.OLD/"LUA-LICENSE",stage/"LUA-LICENSE")
            shutil.copyfile(ROOT/"LICENSE",stage/"PVE-LICENSE")
            stage.rename(out/"approved")
        return decision


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--record",type=Path)
    choice.add_argument("--archive",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--disk",type=Path)
    args=parser.parse_args()
    try:
        if args.record:
            if args.disk or args.out: parser.error("Use --record on its own")
            result=replay(args.record)
        else:
            if not args.disk or not args.out or sys.version_info<(3,12) or sys.platform!="linux":
                parser.error("Fresh execution requires Python 3.12+ on Linux, --disk and --out")
            result=qualify(args.archive,args.disk,args.out)
        print(json.dumps(result,indent=2))
    except (KeyError,ValueError,TypeError,OSError,RuntimeError,IndexError,subprocess.SubprocessError) as exc:
        sys.exit("REVIEW | "+str(exc))
