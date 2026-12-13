"""Qualify a numerical caller, its C-library contract and the local QNX message path."""
import difflib
import json
import math
import re
import os
from pathlib import Path
import secrets
import shutil
import statistics
import subprocess
import tempfile
from .build import ROOT,compile_c
from .numeric_trial import check_engine,checked,read,save
from .source_review import inspect_source as inspect_file
from .target import capture,digest
from qualification.cases import edges,word,floatword,config_rows

Q=ROOT/"qualification"
UP=Q/"upstream"
FILES=("qualification/exact.h","qualification/edge.c","qualification/config.c","qualification/ipc.c",
       "qualification/cases.py","qualification/modern.c","portlab/qualification.py","portlab/numeric_trial.py","decimal/numeric.h",
       "portlab/source_review.py")
CAL=["95316.9925487","+384.941","1.7976931348623158e308","6.605405401318802e-324",
     "1."+("0"*85)+"1","-7.410984687618698162648531893023320585475897039214871466383785237510132e-324"]

def checked_pins():
    pins=read(Q/"upstream.json")
    for lib,p in pins.items():
        for n,v in p["files"].items():
            checked(digest((UP/lib/n).read_bytes())==v,"upstream source identity changed: "+n)
    return pins


def changed(raw,site):
    start,end=site["offset"],site["end"]
    checked(0<=start<end<=len(raw) and end-start==6 and site["source_sha256"]==digest(raw) and raw[start:end]==b"strtod","source receipt changed")
    return b'/* PVE adaptation: selected decimal conversion. */\n#include "exact.h"\n'+raw[:site["offset"]]+b"pve_exact"+raw[site["end"]:]

def header(path,name,values):
    path.write_text("static const char *const "+name+"[]={\n"+",\n".join(json.dumps(v) for v in values)+"\n};\n")

def contract_rows(seed=None):return [("selection",s,s,"exact") for s in CAL]+edges(seed)

def run_qualification(out,disk,seed=None):
    pins=checked_pins()
    rec=out/"qualification-record";rec.mkdir()
    work=out/"qualification-work";work.mkdir()
    bins=work/"bin";bins.mkdir()
    sites={k:inspect_file(UP/k/f) for k,f in [("tomlc99","toml.c"),("tinyexpr","tinyexpr.c"),("tomlc17","src/tomlc17.c")]}
    checked(sites["tomlc99"]["decision"]=="TRIAL","tomlc99 source requires review")
    checked(sites["tinyexpr"]["decision"]=="REVIEW","unexpected second conversion site")
    engine={f:digest((ROOT/f).read_bytes()) for f in FILES}
    seed=seed or secrets.token_hex(12)
    rows=config_rows(seed);header(work/"config_inputs.h","values",rows)
    header(work/"edge_inputs.h","inputs",[t for _,t,_,_ in contract_rows(seed)])
    up=UP/"tomlc99";raw=(up/"toml.c").read_bytes()
    fixed=work/"adapted.c";fixed.write_bytes(changed(raw,sites["tomlc99"]["site"]))
    site=sites["tomlc99"]["site"]
    bounded=work/"bounded.c"
    bounded.write_bytes(b'#include "numeric.h"\n'+raw[:site["offset"]]+b"pve_nearest"+raw[site["end"]:])
    delta="".join(difflib.unified_diff(raw.decode().splitlines(True),fixed.read_bytes().decode().splitlines(True),fromfile="upstream/toml.c",tofile="candidate/toml.c"))
    (rec/"toml.patch").write_bytes(delta.encode())
    builds={}
    mod=UP/"tomlc17";msrc=mod/"src/tomlc17.c";mfix=work/"tomlc17_adapted.c"
    checked(sites["tomlc17"]["decision"]=="TRIAL","current upstream source requires review")
    mfix.write_bytes(changed(msrc.read_bytes(),sites["tomlc17"]["site"]))
    (rec/"modern.patch").write_bytes("".join(difflib.unified_diff(msrc.read_bytes().decode().splitlines(True),mfix.read_bytes().decode().splitlines(True),fromfile="upstream/tomlc17.c",tofile="candidate/tomlc17.c")).encode())
    header(work/"modern_inputs.h","values",config_rows(seed+"-independent"))
    for plat in ("linux","qnx"):
        dest=work if plat=="linux" else bins
        for exe,sources,incs in [("edge",[Q/"edge.c"],[ROOT/"decimal",work,Q]),("told",[Q/"config.c",up/"toml.c"],[up,work]),
                ("tnew",[Q/"config.c",fixed],[up,work,Q]),("tbounded",[Q/"config.c",bounded],[up,work,ROOT/"decimal"]),("sampleo",[up/"toml_sample.c",up/"toml.c"],[up]),
                ("samplen",[up/"toml_sample.c",fixed],[up,Q]),
                ("mold",[Q/"modern.c",msrc],[mod/"src",work]),("mnew",[Q/"modern.c",mfix],[mod/"src",work,Q]),
                ("demoold",[mod/"simple/simple.c",msrc],[mod/"src"]),("demonew",[mod/"simple/simple.c",mfix],[mod/"src",Q])]:
            compile_c(dest/exe,sources,plat,incs,libraries=["-lm"])
            builds[plat+"-"+exe]={"bytes":(dest/exe).stat().st_size,"sha256":digest((dest/exe).read_bytes())}
            if plat=="linux":(rec/("linux-"+exe+".txt")).write_bytes(subprocess.check_output([dest/exe],cwd=(mod/"simple" if exe.startswith("demo") else up),env=os.environ|{"LC_ALL":"C"}))
    compile_c(bins/"ipctime",[Q/"ipc.c"],"qnx")
    shutil.copyfile(up/"sample.toml",bins/"sample")
    shutil.copyfile(mod/"simple/simple.toml",bins/"simple")
    with target_context(disk,bins,out/"qualification.log") as guest:
        guest("cp sample sample.toml && cp simple simple.toml")
        for exe in ("edge","told","tbounded","tnew","sampleo","samplen","mold","mnew","demoold","demonew","ipctime"):
            (rec/("qnx-"+exe+".txt")).write_bytes(capture(guest,"./"+exe))
            if exe=="edge":
                choice=select_conversion(rec/"qnx-edge.txt")
                print("TOML selection before application runs:",choice,flush=True)
    save(rec/"trial.json",{"seed":seed,"pins":pins,"engine":engine,"sites":sites,"builds":builds,"selected":choice})
    save(rec/"manifest.json",{f.name:digest(f.read_bytes()) for f in rec.iterdir()})
    return evaluate_qualification(rec)

from .target import target as target_context

def select_conversion(file):
    errors=[0,0,0]
    seen=set()
    for line in file.read_text().splitlines():
        parts=line.split()
        if parts[0]!="E" or parts[1]!="0":continue
        i,k=map(int,parts[2:4])
        if i>=len(CAL):continue
        checked((i,k) not in seen,"duplicate calibration sample")
        seen.add((i,k))
        errors[k]+=int(parts[4],16)!=word(CAL[i]) or int(parts[5])!=len(CAL[i])
    checked(len(seen)==3*len(CAL) and 0 in errors,"no calibrated conversion")
    return ("native","bounded","exact")[errors.index(0)]

def edge_result(file,seed=None):
    rows=contract_rows(seed); items={}; local={}; globs=[]; skipped=[]; pairs={};std_mask=None
    for line in file.read_text().splitlines():
        kind,*v=line.split()
        checked(len(v)=={"E":7,"G":2,"S":1,"F":1,"P":9,"L":3}.get(kind),
                "malformed boundary observation")
        if kind=="E":
            m,i,k=map(int,v[:3]); key=(m,i,k)
            checked(key not in items and m in range(4) and i in range(len(rows)) and k in range(3),
                    "duplicate or unexpected number observation")
            items[key]=(int(v[3],16),*map(int,v[4:]))
        elif kind=="G":
            checked(int(v[0])==len(globs),"pattern order");globs.append(int(v[1]))
        elif kind=="S":skipped.append(int(v[0]))
        elif kind=="F":
            checked(std_mask is None and int(v[0])>0,"invalid or repeated FP mask")
            std_mask=int(v[0])
        elif kind=="P":
            m,i,ea,eb,fa,fb=map(int,v[:6])
            checked((m,i) not in pairs and m in range(4) and i in range(len(rows)),
                    "duplicate or unexpected paired sample")
            pairs[m,i]=(ea,eb,fa,fb,int(v[6],16),int(v[7]),int(v[8],16))
        elif kind=="L":
            checked(int(v[0]) not in local and v[1] in ("0","1") and (v[1]=="0")== (v[2]=="-"),
                    "invalid or repeated locale")
            local[int(v[0])]=v[1:]
        else:raise ValueError("unknown boundary record")
    checked(globs==[1,0,0,1,0,1,1,0,1,0,1,1],"fnmatch control needs review")
    checked(not skipped, "all four rounding modes are required for target qualification")
    checked(set(local)==set(range(4)) and local[0]==["1","."],"C locale evidence missing")
    counts={"selection":[0,0,0],"holdout":[0,0,0]}; meta=[0,0,0];flags=[0,0,0]; mismatch=[];modes=list(range(4))
    checked(len(items)==len(rows)*3*len(modes) and len(pairs)==len(rows)*len(modes) and std_mask,"incomplete boundary evidence")
    standard=[0,0,0];paired=0;repeat_flags=0
    for m in modes:
        for i,(group,token,prefix,policy) in enumerate(rows):
            native=items[m,i,0]
            if m==0 and policy=="exact":
                expected=word(prefix)
                checked(expected==floatword(prefix),"independent binary64 oracle disagreement")
            else:expected=native[0]
            ea,eb,fa,fb,inside,repeated_flags,repeated_word=pairs[m,i]
            paired+= ea!=eb or fa!=fb or (m==0 and policy=="exact" and inside!=expected)
            repeat_flags+=fa!=repeated_flags
            for k in range(3):
                got=items[m,i,k]
                meta[k]+=got[1:3]!=native[1:3];flags[k]+=got[3]!=native[3]
                standard[k]+=bool((got[3]^native[3])&std_mask)
                if got[0]!=expected:
                    counts["selection" if group=="selection" else "holdout"][k]+=1
                    if k==2:mismatch.append([m,i,group])
    return {"selection_errors":counts["selection"],"held_errors":counts["holdout"],"position_or_errno_changes":meta,
            "flag_changes":flags,"native_repeat_flags_changed":repeat_flags,"standard_flag_changes":standard,"same_call_changes":paired,"paired_observations":len(pairs),"new_mismatches":mismatch,"rounding_modes":modes,"locales":local,
            "held_inputs":len(rows)-len(CAL),"rows_including_selection":len(rows),"glob_controls":len(globs)}

def ipc_result(file):
    freq=None; times={1:[],16:[]}; rates={1:[],16:[]}; cpus={1:[],16:[]};seen=set();timeout=None
    for line in file.read_text().splitlines():
        label,*tokens=line.split();v=list(map(int,tokens))
        if label=="H":
            checked(freq is None and len(v)==1 and v[0]>0,"invalid or repeated clock rate")
            freq=v[0]
        elif label=="T":
            checked(timeout is None and len(v)==2 and v[0]==1 and freq and v[1]>0,
                    "invalid or repeated timeout")
            timeout=1000*v[1]/freq
        elif label=="R":
            rep,b,n,elapsed,cpu,*samples=v
            checked(freq and timeout is None and cpu>=0 and (rep,b) not in seen and b in times and n==(390+b-1)//b and len(samples)==n and min(samples)>0 and elapsed>=sum(samples),"invalid IPC sample")
            seen.add((rep,b))
            if rep:
                times[b].extend(1e6*x/freq for x in samples);rates[b].append(390*freq/elapsed);cpus[b].append(cpu/1e6)
        else: raise ValueError("invalid IPC record")
    checked(seen=={(i,b) for i in range(11) for b in (1,16)} and timeout is not None,"IPC trials incomplete")
    out={}
    for b,vals in times.items():
        s=sorted(vals)
        out[str(b)]={"round_trips":len(s),"median_us":round(statistics.median(s),3),"p95_us":round(s[math.ceil(.95*len(s))-1],3),
                     "p99_us":round(s[math.ceil(.99*len(s))-1],3),"max_us":round(s[-1],3),
                     "median_values_s":round(statistics.median(rates[b])),"median_sender_cpu_ms":round(statistics.median(cpus[b]),3)}
    return {"batches":out,"receive_timeout_ms":round(timeout,3)}

def evaluate_qualification(rec):
    pins=checked_pins();trial=read(rec/"trial.json")
    checked(read(rec/"manifest.json")=={f.name:digest(f.read_bytes()) for f in rec.iterdir() if f.name!="manifest.json"},"qualification digest mismatch")
    check_engine(trial["engine"],FILES,
                 {"763d8ef0dd00e820b5c48160f4a168ca311a8768a18ed155e0a552c52107a892",
                  "20546e56f1ea8fa2bcbcd6ec2b9a4ca5dfbcfeba673b83be47108dec22dfd9cd"},
                 {"portlab/qualification.py","portlab/numeric_trial.py","portlab/source_review.py"})
    checked(trial["pins"]==pins,"qualification input changed")
    builds=trial["builds"]
    programs=("edge","told","tnew","tbounded","sampleo","samplen","mold","mnew","demoold","demonew")
    checked(set(builds)=={os+"-"+name for os in ("linux","qnx") for name in programs},
            "incomplete TOML build record")
    digests=set()
    for key, info in builds.items():
        sha=info["sha256"]
        checked(type(info["bytes"]) is int and info["bytes"]>0 and
                re.fullmatch("[a-f0-9]{64}",sha) and sha not in digests,
                "invalid or repeated TOML build digest for "+key)
        digests.add(sha)
    checked(trial["sites"]["tinyexpr"]["decision"]=="REVIEW","unexpected tinyexpr qualification")
    for library, caller in (("tomlc99","toml_rtod_ex"), ("tomlc17","scan_float")):
        binding=trial["sites"][library]
        checked(binding["decision"]=="TRIAL" and binding["site"]["caller"]==caller,
                "the recorded TOML source did not pass inspection")
    site=trial["sites"]["tomlc99"]["site"];raw=(UP/"tomlc99/toml.c").read_bytes()
    source=changed(raw,site)
    delta="".join(difflib.unified_diff(raw.decode().splitlines(True),source.decode().splitlines(True),fromfile="upstream/toml.c",tofile="candidate/toml.c"))
    checked((rec/"toml.patch").read_bytes()==delta.encode(),"source diff disagrees with receipt")
    choice=select_conversion(rec/"qnx-edge.txt")
    checked(choice==trial["selected"],"calibration choice changed")
    boundary={plat:edge_result(rec/(plat+"-edge.txt"),trial["seed"]) for plat in ("linux","qnx")}
    for a in boundary.values():
        checked(not(a["selection_errors"][2] or a["held_errors"][2] or a["position_or_errno_changes"][2] or a["standard_flag_changes"][2] or a["same_call_changes"]),"exact conversion or same-call native metadata diverged")
    values=config_rows(trial["seed"]); measured={}
    for plat in ("linux","qnx"):
        for exe in ("told","tbounded","tnew","mold","mnew"):
            values=config_rows(trial["seed"]+"-independent") if exe.startswith("m") else config_rows(trial["seed"])
            lines=(rec/(plat+"-"+exe+".txt")).read_text().splitlines()
            checked(len(lines)==len(values),"incomplete config stream")
            diffs=[]
            for i,(line,s) in enumerate(zip(lines,values)):
                idx,ok,b=line.split()
                checked(int(idx)==i and ok=="1","config evaluation failed")
                if int(b,16)!=word(s.replace("_","")):diffs.append(i)
            measured[plat+"-"+exe]=diffs
        for name in ("sampleo","samplen"):
            checked((rec/(plat+"-"+name+".txt")).read_bytes()==b"host: example.com\nport: 8080 8181 8282 \n","upstream program changed output")
        for exe in ("demoold","demonew"):
            checked((rec/(plat+"-"+exe+".txt")).read_bytes()==b"server.host = www.example.com\nserver.port = [8080, 8181, 8282]\n","current upstream example mismatch")
    modern_source=(UP/"tomlc17/src/tomlc17.c").read_bytes()
    modern_fixed=changed(modern_source,trial["sites"]["tomlc17"]["site"])
    expected_diff="".join(difflib.unified_diff(modern_source.decode().splitlines(True),modern_fixed.decode().splitlines(True),fromfile="upstream/tomlc17.c",tofile="candidate/tomlc17.c"))
    checked((rec/"modern.patch").read_bytes()==expected_diff.encode(),"current upstream patch mismatch")
    checked(not measured["qnx-mnew"] and not measured["linux-mnew"] and not measured["linux-mold"],"current upstream holdout diverged")
    checked(choice=="exact","REVIEW: this target selects a different strategy; the extended overlay requires an exact qualification")
    checked(not measured["qnx-tnew"] and not measured["linux-tnew"] and not measured["linux-told"],"TOML holdout diverged")
    return {"selected":choice,"source":site,"modern_source":trial["sites"]["tomlc17"]["site"],"config_rows":len(values),"config_differences":measured,"boundary":boundary,
            "ipc":ipc_result(rec/"qnx-ipctime.txt"),"source_review":trial["sites"]["tinyexpr"],"upstream_sample":"8 matching runs across two upstream examples"}

def install_qualified(numeric,rec,destination,result,alternative=False,format_record=None):
    from .numeric_trial import publish_overlay
    qual=evaluate_qualification(rec)
    if destination.exists() or any(p.is_symlink() for p in (destination,*destination.absolute().parents)):
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as td:
        stage=Path(td)/"tree"
        publish_overlay(numeric,stage,result,alternative)
        up=UP/"tomlc99"; d=stage/"tomlc99";d.mkdir()
        for name in ("LICENSE","toml.h"):shutil.copyfile(up/name,d/name)
        (d/"toml.c").write_bytes(changed((up/"toml.c").read_bytes(),qual["source"]))
        mod=UP/"tomlc17";md=stage/"tomlc17";md.mkdir()
        shutil.copyfile(mod/"LICENSE",md/"LICENSE");shutil.copyfile(mod/"src/tomlc17.h",md/"tomlc17.h")
        (md/"tomlc17.c").write_bytes(changed((mod/"src/tomlc17.c").read_bytes(),qual["modern_source"]))
        shutil.copyfile(Q/"exact.h",stage/"exact.h")
        receipt=read(stage/"decision.json");receipt["qualification_record_sha256"]=digest((rec/"manifest.json").read_bytes())
        receipt["tomlc17"]=receipt["tomlc99"]="exact";save(stage/"decision.json",receipt)
        if format_record is not None:
            from .fixed_trial import attach
            attach(format_record,stage)
        stage.rename(destination)
