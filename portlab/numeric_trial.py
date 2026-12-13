"""Resolve one reviewed numeric call, compare candidates, then verify on two upstream libraries."""
import difflib
import hashlib
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import statistics
import subprocess
import tempfile
from .build import ROOT,compile_c
from .target import capture,digest
from .numeric_cases import HERE,cases,selection,bits_of,write_header

LIBS={"cJSON":("cJSON.c","parse_number","c"),"parson":("parson.c","parse_number_value","p")}
MODES=("native","wide","nearest")
ENGINE_FILES=("decimal/numeric.h","decimal/numeric_rc3.h","portlab/numeric_trial.py","portlab/numeric_cases.py",
              "decimal/consumer.c","decimal/catalog_file.c","decimal/supervisor.c","decimal/probe.c",
              "decimal/wire.h","decimal/guard.c")
def save(path,data):
    path.write_bytes((json.dumps(data,indent=2,sort_keys=True)+"\n").encode())
def checked(value,message):
    if not value:raise ValueError(message)
def read(path):return json.loads(path.read_bytes())


def check_engine(saved, files, historical_maps, replaced):
    """Recognize exact historical code maps while still pinning shared inputs."""
    current = {name: digest((ROOT/name).read_bytes()) for name in files}
    if current == saved:
        return
    stamp = digest(json.dumps(saved, sort_keys=True, separators=(",", ":")).encode())
    checked(stamp in historical_maps and all(current.get(name) == value
            for name, value in saved.items() if name not in replaced),
            "qualification engine or input changed")


def source_patch(raw, candidate, lib, name):
    diff = difflib.unified_diff(raw.decode().splitlines(True), candidate.decode().splitlines(True),
                                fromfile=f"upstream/{lib}/{name}", tofile=f"candidate/{lib}/{name}")
    return "".join(diff).encode()

def pin_sources():
    pins=read(HERE/"upstream.json")
    for lib in LIBS:
        for name,sha in pins[lib]["files"].items():
            checked(digest((HERE/"upstream"/lib/name).read_bytes())==sha,"upstream source differs: "+name)
    return pins

def build_probes(out):
    d=out/"numeric-record";d.mkdir()
    plan=out/"numeric-work";plan.mkdir()
    write_header([("selection",s) for s in selection()],plan)
    for platform,exe in [("linux",plan/"probe"),("qnx",out/"probes"/"decprobe")]:
        compile_c(exe,[HERE/"probe.c"],platform,[plan],libraries=["-lm"])
        if platform=="linux":
            (d/"host-probe.txt").write_bytes(subprocess.check_output([exe]))
def capture_probe(out,run):
    (out/"numeric-record"/"qnx-probe.txt").write_bytes(capture(run,"./decprobe"))

def selection_errors(path):
    values=selection()
    result={m:[] for m in MODES}
    lines=path.read_text().splitlines()
    checked(len(lines)==len(values)*3,"Incomplete numeric calibration")
    for pos,line in enumerate(lines):
        i,m,b,end,err=line.split()
        row,mode=divmod(pos,3)
        checked(int(i)==row and int(m)==mode,"Numeric probe order")
        if int(b,16)!=bits_of(values[row]) or int(end)!=len(values[row]) or int(err):
            result[MODES[mode]].append(row)
    return result
def select_recipe(errors,indices):
    for mode in MODES:
        if not set(indices).intersection(errors[mode]):return mode
    raise ValueError("REVIEW: no decimal candidate matches the selection contract")

def tree_nodes(node):
    yield node
    for child in node.get("inner",[]):yield from tree_nodes(child)

def resolve(path,caller):
    args=["clang-17","-std=c11","-D_XOPEN_SOURCE=700","-Xclang","-ast-dump=json","-fsyntax-only",str(path)]
    tree=json.loads(subprocess.check_output(args,timeout=45))
    targets=[f for f in tree["inner"] if f.get("kind")=="FunctionDecl" and f.get("name")==caller and
             any(n.get("kind")=="CompoundStmt" for n in f.get("inner",[]))]
    checked(len(targets)==1,"REVIEW: expected one defined caller")
    sites=[]
    for n in tree_nodes(targets[0]):
        if n.get("kind")!="CallExpr":continue
        callee,*args=n["inner"]
        refs=[r for r in tree_nodes(callee) if r.get("kind")=="DeclRefExpr"]
        if len(refs)!=1:continue
        ref=refs[0];decl=ref["referencedDecl"]
        if decl.get("name")!="strtod":continue
        checked(decl.get("kind")=="FunctionDecl" and n["type"]["qualType"]=="double" and len(args)==2,
                "REVIEW: expected libc double conversion")
        ranges=ref["range"]
        checked(all("offset" in v and "includedFrom" not in v for v in ranges.values()),"REVIEW: indirect or macro call")
        start=ranges["begin"]["offset"];stop=ranges["end"]["offset"]+ranges["end"]["tokLen"]
        raw=path.read_bytes()
        checked(raw[start:stop]==b"strtod","REVIEW: unexpected spelling of direct call")
        sites.append({"offset":start,"end":stop,"line":raw[:start].count(b"\n")+1,"caller":caller,
                      "source_sha256":digest(raw),"return":"double","end_position_argument":True})
    checked(len(sites)==1,"REVIEW: expected exactly one direct strtod call")
    return sites[0]

def transformed(raw,site,mode):
    checked(digest(raw)==site["source_sha256"] and raw[site["offset"]:site["end"]]==b"strtod","source binding mismatch")
    if mode=="native":return raw
    name={"wide":b"pve_wide","nearest":b"pve_nearest"}[mode]
    header=b"numeric_rc3.h" if mode=="nearest" and site["caller"]=="parse_number" else b"numeric.h"
    return b'#include "'+header+b'"\n'+raw[:site["offset"]]+name+raw[site["end"]:]

def prepare(out,seed):
    pin_sources()
    rec=out/"numeric-record";p=out/"numeric-work"
    errors=selection_errors(rec/"qnx-probe.txt")
    checked(not selection_errors(rec/"host-probe.txt")["native"],"Linux reference disagrees with exact oracle")
    choice=select_recipe(errors,range(len(selection())))
    frozen={n:digest((ROOT/n).read_bytes()) for n in ENGINE_FILES}
    seed=seed or secrets.token_hex(16)
    rows=cases(seed);write_header(rows,p)
    catalog=HERE/"catalog.geojson"
    checked(digest(catalog.read_bytes())==read(HERE/"catalog.json")["raw_sha256"],"Original catalog changed")
    shutil.copyfile(catalog,out/"apps"/"catalog")
    shutil.copyfile(catalog,p/"catalog")
    save(rec/"trial.json",{"selected":choice,"seed":seed,"engine":frozen,"upstream":pin_sources()})
    builds={};sites={}
    for lib,(name,caller,code) in LIBS.items():
        up=HERE/"upstream"/lib; original=up/name
        site=resolve(original,caller);sites[lib]=site;raw=original.read_bytes()
        print(f"{lib}  {caller}:{site['line']}  strtod -> {choice}",flush=True)
        defines=["-DUSE_CJSON"] if lib=="cJSON" else []
        includes=[up,p,HERE]
        host=p/(code+"host")
        driver=[HERE/"consumer.c",HERE/"catalog_file.c"]
        compile_c(host,[*driver,original],"linux",includes,extra=defines,libraries=["-lm"])
        (rec/(code+"-linux.txt")).write_bytes(subprocess.check_output([host]))
        (rec/(code+"host-catalog.txt")).write_bytes(subprocess.check_output([host,"catalog"],cwd=p))
        for label,mode in [("native","native"),("wide","wide"),("cand",choice)]:
            src=p/(code+label+".c");src.write_bytes(transformed(raw,site,mode))
            exe=out/"apps"/(code+label)
            compile_c(exe,[*driver,src],"qnx",includes,extra=defines,libraries=["-lm"])
            builds[exe.name]={"bytes":exe.stat().st_size,"binary_sha256":digest(exe.read_bytes()),"source_sha256":digest(src.read_bytes())}
            if label=="cand":
                try:
                    arm=p/(code+"-arm")
                    compile_c(arm,[*driver,src],"arm",includes,extra=defines,libraries=["-lm"])
                    elf=arm.read_bytes()
                    checked(elf[:4]==b"\x7fELF" and int.from_bytes(elf[18:20],"little")==183,"AArch64 ELF identity")
                    builds[exe.name]["aarch64_elf_sha256"]=digest(elf)
                except subprocess.CalledProcessError:
                    builds[exe.name]["aarch64_elf_sha256"]=None
                (rec/(code+".patch")).write_bytes(source_patch(raw,src.read_bytes(),lib,name))
    save(rec/"sites.json",sites);save(rec/"builds.json",builds)
    compile_c(out/"apps"/"compare",[HERE/"supervisor.c"],"qnx",[p,HERE])
    compile_c(out/"apps"/"guarddec",[HERE/"guard.c"],"qnx",[HERE],libraries=["-lm"])
    print("Calibration mismatches:",{k:len(v) for k,v in errors.items()},flush=True)

def run_apps(out,run):
    rec=out/"numeric-record"
    for _,(_,_,code) in LIBS.items():
        for label in ("native","wide","cand"):
            exe=code+label
            (rec/(exe+".txt")).write_bytes(capture(run,"./"+exe))
            (rec/(exe+"-catalog.txt")).write_bytes(capture(run,"./"+exe+" catalog"))
            (rec/(exe+"-ipc.txt")).write_bytes(capture(run,"./compare ./"+exe+" 16"))
            if label=="cand":
                (rec/(exe+"-single.txt")).write_bytes(capture(run,"./compare ./"+exe+" 1"))
            if label!="wide":
                (rec/(exe+"-bench.txt")).write_bytes(capture(run,"./"+exe+" bench"))
    (rec/"guard.txt").write_bytes(capture(run,"./guarddec"))
    save(rec/"manifest.json",{f.name:digest(f.read_bytes()) for f in sorted(rec.iterdir()) if f.is_file()})

def observed(path,rows):
    lines=path.read_text().splitlines()
    checked(len(lines)==len(rows),"Incomplete application trace")
    values=[]
    for k,line in enumerate(lines):
        i,ok,b=line.split()
        checked(int(i)==k and int(ok) in (0,1) and len(b)==16,"Malformed application trace")
        values.append((int(ok),int(b,16)))
    return values

def ipc_record(path,expected,standalone,batch):
    lines=path.read_text().splitlines()
    n=len(expected)
    checked(len(lines)==n+1,"missing QNX IPC per-value record")
    stream=[]
    for index,line in enumerate(lines[:-1]):
        i,ok,b=line.split()
        checked(int(i)==index and int(ok) in (0,1) and len(b)==16,"invalid QNX IPC scalar record")
        stream.append((int(ok),int(b,16)))
    errors=sum(x!=y for x,y in zip(stream,expected))
    fields=lines[-1].split()
    required={"rows","mismatch","messages","payload_bytes","ticks","hz"}
    checked(len(fields)==len(required) and {field.partition("=")[0] for field in fields}==required,
            "incomplete or repeated QNX IPC fields")
    d={k:int(v) for k,v in (field.split("=") for field in fields)}
    count=(n+batch-1)//batch
    checked(d["rows"]==n and d["mismatch"]==errors and d["messages"]==count and d["payload_bytes"]==16*n+8*count and
            d["ticks"]>0 and d["hz"]>0,"QNX IPC verdict disagrees with returned rows")
    d["different_from_standalone"]=sum(x!=y for x,y in zip(stream,standalone))
    return d
def bench(path,n):
    ns=[]
    for i,line in enumerate(path.read_text().splitlines()):
        batch,calls,ticks,hz=map(int,line.split())
        checked(batch==i and calls==8*n and ticks>0 and hz>0,"invalid performance record")
        ns.append(ticks*1e9/hz/calls)
    checked(len(ns)==7,"missing performance batch")
    return round(statistics.median(ns),1)

def evaluate(rec):
    pins=pin_sources();trial=read(rec/"trial.json")
    checked(trial["upstream"]==pins,"library versions differ")
    checked(read(rec/"manifest.json")=={f.name:digest(f.read_bytes()) for f in rec.iterdir() if f.name!="manifest.json"},"numeric evidence digest mismatch")
    check_engine(trial["engine"],ENGINE_FILES,
                 {"33f13132a66c08bdfb03c0cb9925ea7c09d4e74eeaa81fc94efe518e20dda5a7"},
                 {"portlab/numeric_trial.py"})
    checked(not selection_errors(rec/"host-probe.txt")["native"],"Linux probe contract changed")
    errors=selection_errors(rec/"qnx-probe.txt");mode=select_recipe(errors,range(len(selection())))
    checked(mode==trial["selected"],"selection disagrees with the captures")
    rows=cases(trial["seed"]);counts={k:sum(group==k for group,_ in rows) for k,_ in rows}
    expected=[(1,bits_of(s)) for _,s in rows]
    result={"selected":mode,"calibration":{k:len(v) for k,v in errors.items()},"counts":counts,"libraries":{}}
    sites=read(rec/"sites.json");builds=read(rec/"builds.json")
    checked(set(sites)==set(LIBS) and set(builds)=={code+label for _,_,code in LIBS.values()
            for label in ("native","wide","cand")}, "incomplete numerical build ledger")
    # A different recipe has a different implementation. Identical recipes may
    # legitimately give the same digest if calibration chose a control arm.
    executable_ids={}
    for lib,(name,caller,code) in LIBS.items():
        raw=(HERE/"upstream"/lib/name).read_bytes();site=sites[lib]
        checked(site["caller"]==caller and site["return"]=="double" and site["end_position_argument"] is True
                and 0<=site["offset"]<site["end"]<=len(raw)
                and site["line"]==raw[:site["offset"]].count(b"\n")+1,"unexpected caller")
        candidate=transformed(raw,site,mode)
        checked((rec/(code+".patch")).read_bytes()==source_patch(raw,candidate,lib,name),
                "recorded source patch disagrees with selected conversion")
        checked(observed(rec/(code+"-linux.txt"),rows)==expected,"Linux application contract failed")
        summary={};seen={}
        for label,recipe in [("native","native"),("wide","wide"),("cand",mode)]:
            exe=code+label;vals=observed(rec/(exe+".txt"),rows)
            sha=builds[exe]["binary_sha256"]
            checked(type(builds[exe]["bytes"]) is int and builds[exe]["bytes"]>0 and
                    re.fullmatch("[a-f0-9]{64}",sha) and executable_ids.setdefault(sha,(lib,recipe))==(lib,recipe),
                    "invalid executable receipt")
            fails={k:sum(obs!=want for obs,want,(g,_) in zip(vals,expected,rows) if g==k) for k in counts}
            bad=sum(fails.values());record=ipc_record(rec/(exe+"-ipc.txt"),expected,vals,16)
            summary[label]={"differences":fails,"total":bad,"ipc16":record,"elf_bytes":builds[exe]["bytes"]}
            checked(digest(transformed(raw,site,recipe))==builds[exe]["source_sha256"],"built source disagrees with reconstructed source")
            if label=="cand":summary[label]["ipc1"]=ipc_record(rec/(exe+"-single.txt"),expected,vals,1)
            if label!="wide":summary[label]["median_ns_per_document"]=bench(rec/(exe+"-bench.txt"),len(rows))
            seen[label]=vals
        for label in ("wide","cand"):
            summary[label]["new_errors"]=sum(b==want and c!=want for b,c,want in zip(seen["native"],seen[label],expected))
        result["libraries"][lib]=summary
    checked((rec/"guard.txt").read_text().splitlines()==["fallback and contract checks 12/12"],"fallback checks failed")
    fixture=read(HERE/"catalog.json")
    raw=(HERE/"catalog.geojson").read_bytes()
    checked(digest(raw)==fixture["raw_sha256"],"USGS document digest differs")
    events=json.loads(raw,parse_float=str)["features"]
    originals=[{"event":e["id"],"values":list(map(str,[*e["geometry"]["coordinates"],e["properties"]["mag"]]))} for e in events]
    checked(originals==fixture["events"],"catalog projection differs from the source document")
    expected_catalog=[(e["event"],str(j),f"{bits_of(v):016x}") for e in originals for j,v in enumerate(e["values"])]
    for lib,(_,_,code) in LIBS.items():
        for label in ("host","native","wide","cand"):
            lines=[tuple(s.split()) for s in (rec/(code+label+"-catalog.txt")).read_text().splitlines()]
            checked(len(lines)==len(expected_catalog) and all(a[:2]==b[:2] for a,b in zip(lines,expected_catalog)),"catalog extraction identity")
            mismatches=sum(a!=b for a,b in zip(lines,expected_catalog))
            if label=="host":checked(mismatches==0,"native Linux document failed")
            else:
                checked(mismatches==result["libraries"][lib][label]["differences"]["catalog"],"whole document and scalar test disagree")
                result["libraries"][lib][label]["whole_document_errors"]=mismatches
    return result

def publish_overlay(rec,destination,result,alternative=False):
    """A rejected trial cannot replace any approved source. Install only in a new directory."""
    checked(result==evaluate(rec),"numeric decision changed before source export")
    label="wide" if alternative else "cand"
    mode="wide" if alternative else result["selected"]
    for library,r in result["libraries"].items():
        checked(r[label]["total"]==0 and r[label]["new_errors"]==0 and r[label]["ipc16"]["mismatch"]==0 and
                (alternative or r[label]["ipc1"]["mismatch"]==0),
                f"REJECT {mode} at {library}: {r[label]['total']} unequal values; no overlay installed")
    if destination.exists():raise FileExistsError(destination)
    sites=read(rec/"sites.json")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        tree=Path(temp)/"approved";tree.mkdir()
        shutil.copyfile(HERE/"numeric.h",tree/"numeric.h")
        shutil.copyfile(HERE/"numeric_rc3.h",tree/"numeric_rc3.h")
        for lib,(n,_,_) in LIBS.items():
            origin=HERE/"upstream"/lib; d=tree/lib;d.mkdir()
            (d/n).write_bytes(transformed((origin/n).read_bytes(),sites[lib],mode))
            for f in origin.iterdir():
                if f.name!=n:shutil.copyfile(f,d/f.name)
        save(tree/"decision.json",{"mode":mode,"record_sha256":digest((rec/"manifest.json").read_bytes())})
        tree.rename(destination)
def display_numeric(result):
    print("Decimal conversion:",result["selected"],"| calibration errors",result["calibration"])
    for lib,r in result["libraries"].items():
        print(f"{lib} native={r['native']['total']} wide={r['wide']['total']} selected={r['cand']['total']} mismatches | native groups {r['native']['differences']}")
