"""Review a portable, explicitly linked C11 application. Never run a build recipe."""
from pathlib import Path
import argparse
import codecs
import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

from .build import ROOT
from .field import pack, read, require, check_plan, ARMS
from .preview import patch
from .project_sites import analyze, preview
from .target import digest, target, capture

ENGINE = ("portlab/project.py","portlab/project_sites.py","portlab/multisite.py","portlab/preview.py",
          "portlab/field.py","portlab/source_review.py","portlab/target.py","qualification/exact.h","LICENSE")
HELPERS = {"exact.h":"qualification/exact.h","PVE-LICENSE":"LICENSE"}
PLAN = {"version","title","root","files","database","link_order","libraries","selected","rows"}


def add_cli(cmds):
    p=cmds.add_parser("project",help="review, build and compare a multi-file C11 project")
    modes=p.add_subparsers(dest="action",required=True)
    init=modes.add_parser("init",help="write a draft contract beside a reviewed source-only folder")
    init.add_argument("--root",type=Path,required=True)
    init.add_argument("--database",type=Path,required=True,help="portable compile_commands.json")
    init.add_argument("--out",type=Path,required=True,help="new draft JSON beside the root directory")
    for name,description in [("scan","classify calls without running the program"),
                              ("preview","stage selected edits and link two host programs without running them"),
                              ("verify","build and run the reviewed program on Linux and QNX 8"),
                              ("replay","verify a captured project offline without executing it")]:
        sub=modes.add_parser(name,help=description)
        if name=="replay":
            sub.add_argument("--record",type=Path,required=True)
            sub.add_argument("--expect-sha256",help="independently trusted manifest digest for export")
        else:
            sub.add_argument("--contract",type=Path,required=True,help="reviewed project JSON, relative to its parent")
        if name!="scan":
            sub.add_argument("--out",type=Path,required=True,help="new directory outside the project")
        if name=="verify":
            sub.add_argument("--disk",type=Path,required=True)
            sub.add_argument("--execute-reviewed",action="store_true",required=True,help="authorize both reviewed builds")


def path_ok(name):
    require(type(name) is str and len(name)<=240 and all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_+.-]*",s)
            and not s.endswith(".") for s in name.split("/")), "Expected a simple relative project path.")
    return name


def inventory(d,limit=514):
    require(d.is_dir() and not d.is_symlink(),"Select a regular project directory.")
    result={}
    for p in sorted(d.rglob("*")):
        require(not p.is_symlink(),"Links are outside the closed project. Copy regular files only.")
        if p.is_dir(): continue
        name=path_ok(p.relative_to(d).as_posix())
        require(p.is_file() and p.stat().st_size<=4*1024*1024 and len(result)<limit, "Use a small source-only project.")
        result[name]=digest(p.read_bytes())
    return result


def flags(item, files):
    require(set(item) in ({"directory","file","arguments"},{"directory","file","command"}),
            "Use one compile_commands.json arguments or command entry per unit.")
    require(item["directory"]==".","Normalize the compilation directory to the project root (.).")
    file=path_ok(item["file"])
    require(file.endswith(".c") and file in files,"Missing C translation unit: "+file)
    args=item["arguments"] if "arguments" in item else shlex.split(item["command"])
    require(type(args) is list and args and args[0] in ("cc","clang","clang-17","gcc")
            and all(type(x) is str for x in args),"Declare portable C compile flags; no shell commands.")
    inc=[]; defs=[]; found=set()
    i=1
    while i<len(args):
        a=args[i]; i+=1
        if a in ("-I","-D","-o"):
            require(i<len(args),"Missing compiler argument.")
            a+=args[i]; i+=1
        if a in ("-std=c11","-O2","-c",file):
            require(a not in found,"Repeated compiler argument: "+a)
            found.add(a)
        elif a.startswith("-o") and a.endswith(".o"):
            path_ok(a[2:])
            require("-o" not in found,"Repeated output option.")
            found.add("-o")
        elif a.startswith("-I"):
            folder=path_ok(a[2:])
            require(any(p.startswith(folder+"/") for p in files),"Unavailable include directory: "+folder)
            inc.append(folder)
        elif a.startswith("-D") and re.fullmatch(r"[A-Za-z]\w*(?:=[a-zA-Z_0-9]+)?",a[2:],re.ASCII):
            require(not a[2:].startswith(("PVE_","pve_")) and a[2:].split("=")[0] not in
                    [d.split("=")[0] for d in defs],"Repeated or reserved define.")
            defs.append(a[2:])
        else:
            raise ValueError("Unsupported option "+a+". Provide an explicit C11 -O2 configuration. No options are inferred.")
    require({"-c","-O2","-std=c11",file}<=found, "Each recipe needs -c -std=c11 -O2 and the exact unit path.")
    return {"path":file,"includes":inc,"defines":defs}


def configuration(plan):
    require(type(plan) is dict and set(plan)==PLAN and type(plan["version"]) is int and plan["version"]==1,
            "Expected project contract v1. See examples/archive.")
    files=plan["files"]
    path_ok(plan["root"])
    require(type(files) is dict and 1<=len(files)<=512 and len(set(k.lower() for k in files))==len(files),
            "Missing or conflicting project inventory.")
    for name,h in files.items():
        path_ok(name)
        require(re.fullmatch("[0-9a-f]{64}",h) and Path(name).name.lower() not in ("exact.h","pve-license")
                and name!="application" and not re.fullmatch(r"obj-\d+\.o",name),
                "Invalid source digest or helper name collision: "+name)
    require(type(plan["database"]) is list and 1<=len(plan["database"])<=64,"Supply 1–64 compilation units.")
    db={}
    for item in plan["database"]:
        unit=flags(item,files)
        require(unit["path"] not in db,"Multiple configurations for one file. Select one configuration.")
        db[unit["path"]]=unit
    order=plan["link_order"]
    require(type(order) is list and sorted(order)==sorted(db)==sorted(k for k in files if k.endswith(".c"))
            and plan["libraries"] in ([],["m"]), "Declare each source exactly once in link_order. Only libm is optional.")
    selected=plan["selected"]
    require(type(selected) is dict and set(selected)<=set(db),"Selection contains an unknown file.")
    for ids in selected.values():
        require(type(ids) is list and ids and all(type(n) is int and n>0 for n in ids) and ids==sorted(set(ids)),
                "Select each call once, in increasing source order.")
    require(type(plan["title"]) is str and 0<len(plan["title"].strip())<=100,"Choose a short title.")
    return [db[k] for k in order]


def inputs(plan):
    return check_plan(dict(title=plan["title"],rows=plan["rows"],defines=[],selected=[1],
                           source_sha256=digest(pack(plan["files"]))))


def load_contract(path):
    require(path.is_file() and not path.is_symlink(),"Choose a regular project contract.")
    plan=read(path)
    require(type(plan) is dict,"Expected a project contract object.")
    if type(plan.get("database")) is str:
        p=path.parent/path_ok(plan["database"])
        require(p.is_file() and not p.is_symlink(),"Check the compilation database path.")
        plan["database"]=read(p)
    units=configuration(plan)
    base=path.parent/path_ok(plan["root"])
    require(inventory(base)==plan["files"],"Project bytes differ from the contract. Review sources and refresh the inventory.")
    return base.resolve(),plan,units


def scan(root,plan,units):
    files=[]
    for unit in units:
        name=unit["path"]
        info=analyze(root/name,[root/i for i in unit["includes"]],unit["defines"])
        require(info["source_sha256"]==plan["files"][name],"File changed while scanning "+name)
        require(not info.get("declares_strtod_body"),"Local strtod implementation in "+name+". Review the entire link.")
        files.append({**unit,"sha256":plan["files"][name],"sites":info["sites"],
                      "header_references":info.get("header_references",[]),
                      "selected":plan["selected"].get(name,[]),"eligible":info["eligible"]})
    return files


def location(raw,position,token):
    start,stop=position["offset"],position["end"]
    require(all(type(position[k]) is int for k in ("offset","end","line","column")) and
            0<=start<stop<=len(raw) and raw[start:stop]==token.encode("ascii") and
            position["line"]==raw.count(b"\n",0,start)+1 and
            position["column"]==start-raw.rfind(b"\n",0,start),"Incorrect token, line or column.")


def reconstruct(raw,unit):
    name=unit["path"]
    sites=unit["sites"]
    require([s["id"] for s in sites]==list(range(1,len(sites)+1)) and
            all(type(s["id"]) is int for s in sites),"Incorrect source IDs.")
    require(pack(unit["eligible"])==pack([s["id"] for s in sites if s["decision"]=="TRIAL"]),
            "Eligibility list disagrees with source decisions.")
    for s in sites:
        if s["decision"]=="TRIAL":
            location(raw,s,s["token"])
        else:
            require(s["decision"]=="REVIEW","Unknown source decision.")
    require(all(i in unit["eligible"] and i<=len(sites) for i in unit["selected"]),
            "Selected site needs REVIEW in "+name+". Check the scan and configuration.")
    edits=[]; cursor=0
    for i in unit["selected"]:
        s=sites[i-1]
        left,right=s["offset"],s["end"]
        require(type(left) is int and type(right) is int and cursor<=left<right<=len(raw)
            and raw[left:right]==s["token"].encode("ascii") and s["decision"]=="TRIAL"
            and s["line"]==1+raw[:left].count(b"\n") and s["targets"]==["strtod"],"Wrong token or call range in "+name)
        if s["kind"]=="direct":
            require(s["token"]=="strtod" and s["binding_chain"]==[],"Direct token mismatch.")
        else:
            chain=s["binding_chain"]
            require(s["kind"]=="indirect" and chain and chain[0]["name"]==s["token"] and
                    chain[-1]["initializer"]=="strtod","Unresolved indirect target.")
            require(pack(s["declaration"])==pack(chain[0]["declaration"]),"Indirect declaration changed.")
            before=left
            for pos,c in enumerate(chain):
                key=c["origin"]
                expect=chain[pos+1]["name"] if pos+1<len(chain) else "strtod"
                location(raw,key,expect)
                location(raw,c["declaration"],c["name"])
                require(c["declaration"]["end"]<=key["offset"]<before,"Pointer declaration order changed.")
                before=c["declaration"]["offset"]
                require(c["initializer"]==expect and raw[key["offset"]:key["end"]]==expect.encode("ascii")
                        and key["end"]<=left,"Pointer initializer changed.")
        edits.append(raw[cursor:left]+b"pve_exact")
        cursor=right
    if not edits:return raw
    body=b"".join(edits)+raw[cursor:]
    bom=3 if body.startswith(codecs.BOM_UTF8) else 0
    prefix=('/* PVE adaptation: selected decimal conversion. */\n#include "exact.h"\n#line 1 "' + name + '"\n').encode()
    return body[:bom]+prefix+body[bom:]


def prepare(base,plan,units,work,record):
    require(plan["selected"],"Select an eligible call after scanning.")
    original=record/"original"; candidate=record/"trial"
    shutil.copytree(base,original,symlinks=True)
    require(inventory(original)==plan["files"],"Sources changed during staging.")
    shutil.copytree(original,candidate)
    files=scan(original,plan,units)
    for i,unit in enumerate(files):
        name=unit["path"]
        src=original/name; raw=src.read_bytes()
        adapted=reconstruct(raw,unit)
        if unit["selected"]:
            draft=work/("preview-"+str(i))
            preview(src,draft,[original/j for j in unit["includes"]],unit["defines"],unit["selected"])
            from_preview=(draft/"adapted.c").read_bytes()
            # Use the root-relative translation unit name in the linked application.
            require(from_preview.replace(('#line 1 "'+src.name+'"').encode(),('#line 1 "'+name+'"').encode(),1)==adapted,
                    "Selected edits differ from the reviewed trial.")
            (candidate/name).write_bytes(adapted)
        unit["patch"]=patch(raw,adapted).decode("utf-8-sig").replace("--- original.c\n+++ adapted.c\n",
                        "--- a/"+name+"\n+++ b/"+name+"\n",1)
    for name,file in HELPERS.items():shutil.copyfile(ROOT/file,candidate/name)
    (record/"project.patch").write_bytes("".join(x["patch"] for x in files).encode())
    (record/"contract.json").write_bytes(pack(plan))
    return files


def compiler(system):
    return (["clang-17"] if system=="linux" else ["qcc","-Vgcc_ntox86_64","-D_QNX_SOURCE"])


def commands(arm,units,plan):
    system,variant=arm.split("_")
    tool=compiler(system)
    recipes=[]; objects=[]
    for i,u in enumerate(units):
        options=["-std=c11","-O2","-D_XOPEN_SOURCE=700",*["-I"+p for p in u["includes"]],
                 *["-D"+d for d in u["defines"]]]
        if variant=="trial" and u["selected"]: options+=["-I."]
        obj=f"obj-{i}.o"
        recipes.append([*tool,*options,"-c",u["path"],"-o",obj])
        objects.append(obj)
    return recipes,[*tool,*objects,*(["-lm"] if plan["libraries"] else []),"-o","application"]


def invoke(cmd,folder):
    proc=subprocess.run(cmd,cwd=folder,timeout=90,capture_output=True)
    if proc.returncode:
        raise ValueError("Build failed: "+" ".join(cmd)+": "+proc.stderr.decode(errors="replace")[:500])
    return proc.stdout


def active(text,folder,names):
    # Preserve line mapping across includes, built-ins and expansions.
    active={}; line=0; file=None; cache={}
    for raw in text.decode("utf-8").splitlines():
        mark=re.fullmatch(r'#\s*(\d+)\s+"([^"]+)"(?:\s+\d+)*\s*',raw)
        if mark:
            line=int(mark[1]); f=mark[2]
            if f.startswith("<"):file=None
            else:
                if f not in cache:
                    path=(folder/f).resolve()
                    cache[f]=path.relative_to(folder).as_posix() if path.is_relative_to(folder) else None
                file=cache[f]
                require(file is None or file in names or file=="exact.h","Unregistered include: "+str(file))
            continue
        if file and file!="exact.h" and raw.strip():
            k=(file,line)
            active[k]=(active.get(k,"")+" "+raw.strip()).strip()
        line+=1
    return active


def prove(unit,a,b):
    # Compare the target compiler's own active source before and after.
    name=unit["path"]
    expected=dict(a)
    by_line={}
    for i in unit["selected"]:
        s=unit["sites"][i-1]
        k=name,s["line"]
        by_line.setdefault(k,[]).append(s)
        for c in s["binding_chain"]:
            origin=a.get((name,c["origin"]["line"]),"")
            require(re.search(r'\b'+re.escape(c["initializer"])+r'\b',origin),"Inactive pointer initializer on target.")
    for k,changes in by_line.items():
        line=a.get(k,"")
        # When multiple identical callees share a line, account for every one.
        for token in {s["token"] for s in changes}:
            pat=r"\b"+re.escape(token)+r"\b"
            locations=[s for s in unit["sites"] if s["line"]==k[1] and s["token"]==token]
            require(len(re.findall(pat,line))==len(locations),"Inactive or ambiguous call in "+name+" at "+str(k[1]))
            selected=iter(s["id"] in unit["selected"] for s in locations)
            line=re.sub(pat,lambda m:"pve_exact" if next(selected) else token,line)
        expected[k]=line
    if expected!=b:
        where=next(k for k in sorted(set(expected)|set(b)) if expected.get(k)!=b.get(k))
        raise ValueError(f"Compiler preprocessing changed unrelated content in {where[0]} line {where[1]}.")
    return {"active_sha256":digest(pack(sorted(a.items()))),"trial_sha256":digest(pack(sorted(b.items()))),
            "headers":sorted({k[0] for k in a if k[0]!=name})}


def build(record,work,plan,files,systems):
    builds={}; maps={}
    for system in systems:
        for variant in ("native","trial"):
            arm=system+"_"+variant
            d=work/arm
            origin=record/("original" if variant=="native" else "trial")
            shutil.copytree(origin,d)
            recipes,link=commands(arm,files,plan)
            objects=[]
            for u,cmd in zip(files,recipes):
                name=u["path"]
                pre=invoke(cmd[:-4]+["-E",name],d)
                mapping=active(pre,d,plan["files"])
                if variant=="native":
                    if system=="qnx":
                        names={"strtod","pve_exact"}
                        for site in u["sites"]:
                            for c in site.get("binding_chain",[]):names.add(c["name"])
                        def references(m):
                            return [(k," ".join(s.split())) for k,s in sorted(m.items())
                                    if any(re.search(r"\b"+re.escape(n)+r"\b",s) for n in names)]
                        require(references(mapping)==references(maps[("linux",name)]),
                                "Target call, pointer use or symbol differs from the host in "+name)
                    maps[(system,name)]=mapping
                else:
                    proof=prove(u,maps[(system,name)],mapping)
                    u.setdefault("preprocessing",{})[system]=proof
                    u["header_dependencies"]=sorted(set(u.get("header_dependencies",[]))|set(proof["headers"]))
                invoke(cmd,d)
                objects.append({"command":cmd,"source":name,"source_sha256":digest((d/name).read_bytes()),
                                "object_sha256":digest((d/cmd[-1]).read_bytes()),"exit":0})
            invoke(link,d)
            binary=(d/"application").read_bytes()
            builds[arm]={"objects":objects,"link":link,"exit":0,"bytes":len(binary),"binary_sha256":digest(binary)}
    (record/"units.json").write_bytes(pack(files))
    (record/"build.json").write_bytes(pack(builds))
    return builds


def execute(record,work,plan,builds,disk,logs,timings):
    payload=work/"payload"; payload.mkdir()
    content=inputs(plan)
    (payload/"inputs").write_bytes(content)
    (record/"inputs").write_bytes(content)
    runs={}

    def receipt(arm,binary,results):
        require(binary==builds[arm]["binary_sha256"],"Program changed at launch.")
        runs[arm]={"binary_sha256":binary,"input_sha256":digest(content),"exit":0,"output_sha256":digest(results)}
        (record/(arm+".txt")).write_bytes(results)

    start=time.monotonic()
    for arm in ARMS[:2]:
        folder=work/arm
        exe=folder/"application"
        binary=digest(exe.read_bytes())
        proc=subprocess.run([str(exe)],cwd=folder,input=content,capture_output=True,
                            timeout=15,env={"LC_ALL":"C","TZ":"UTC0"})
        require(proc.returncode==0,arm+" exited "+str(proc.returncode))
        receipt(arm,binary,proc.stdout)
    for variant in ("native","trial"):
        shutil.copyfile(work/("qnx_"+variant)/"application",payload/variant)
    timings["host_application_s"]=time.monotonic()-start
    start=time.monotonic()
    with contextlib.redirect_stdout(sys.stderr),target(disk,payload,logs/"guest.log") as guest:
        timings["guest_boot_and_transfer_s"]=time.monotonic()-start
        (record/"identity.txt").write_bytes(guest("uname -srm").strip()+b"\n")
        for variant in ("native","trial"):
            ident=guest("openssl dgst -sha256 "+variant).split()[-1].decode()
            require(guest("openssl dgst -sha256 inputs").split()[-1].decode()==digest(content) and
                    ident==builds["qnx_"+variant]["binary_sha256"],"Target transfer changed.")
            receipt("qnx_"+variant,ident,capture(guest,"./"+variant+" < inputs"))
    (record/"execution.json").write_bytes(pack(runs))


def fingerprint(rec):
    return {"engine":{p:digest((ROOT/p).read_bytes()) for p in ENGINE},
            "files":{p:h for p,h in inventory(rec,1050).items() if p not in ("manifest.json","decision.json")}}


ARCHIVE_PINS = frozenset((
    "3416f6a884621a46d04e47d7b2e2a7ab1e639ac2e461bbd94cd4057df884a7e8",
    "3114dc78e782e6d41f1b2b3d4ffa0ae1e561d1e08e9bd06115cbaa916fa1486e",
    "051c95cccb93ddbe28d3a8d88210182004f76e34879dab187e72199d3ccda322",
))


def evaluate(rec,expected_hash=None,saved=True):
    from .field import capture_matches
    names={"original","trial","units.json","contract.json","project.patch","inputs","identity.txt",
           "execution.json","build.json","manifest.json",*(arm+".txt" for arm in ARMS)}
    if saved:names.add("decision.json")
    require(not rec.is_symlink() and {p.name for p in rec.iterdir()}==names,"Missing or extra project record.")
    actual=fingerprint(rec)
    seal=(rec/"manifest.json").read_bytes()
    stamp=digest(seal)
    require(capture_matches(actual,seal,saved,ARCHIVE_PINS),"Capture or project verifier changed.")
    require(expected_hash is None or expected_hash==stamp,"Trusted manifest does not match.")
    plan=read(rec/"contract.json")
    units=configuration(plan)
    content=inputs(plan)
    require(content==(rec/"inputs").read_bytes(),"Input sequence changed.")
    require((rec/"identity.txt").read_bytes()==b"QNX 8.0.0 x86pc\n","Unexpected target identity.")
    require(inventory(rec/"original")==plan["files"],"Original sources disagree with contract.")
    files=read(rec/"units.json")
    expected=dict(plan["files"])
    expected.update({f:digest((ROOT/h).read_bytes()) for f,h in HELPERS.items()})
    require(plan["selected"] and len(units)==len(files),"Missing selected unit.")
    for config,u in zip(units,files):
        name=config["path"]
        require(all(u[k]==value for k,value in config.items()) and u["sha256"]==plan["files"][name]
                and pack(u["selected"])==pack(plan["selected"].get(name,[])), "Source configuration changed.")
        raw=(rec/"original"/name).read_bytes()
        modified=reconstruct(raw,u)
        expected[name]=digest(modified)
        diff=patch(raw,modified).decode("utf-8-sig").replace("--- original.c\n+++ adapted.c\n",
                                                           "--- a/"+name+"\n+++ b/"+name+"\n",1)
        require(diff==u["patch"],"Invalid file patch.")
        require(set(u["preprocessing"])=={"qnx","linux"},"Missing preprocessing proof.")
        for proof in u["preprocessing"].values():
            require(all(re.fullmatch("[0-9a-f]{64}",proof[k]) for k in ("active_sha256","trial_sha256"))
                    and (proof["active_sha256"]!=proof["trial_sha256"])==bool(u["selected"]) and
                    set(proof["headers"])<=set(plan["files"]),"Missing active target proof for "+name)
        require(u["header_dependencies"]==sorted(set().union(*(set(p["headers"]) for p in u["preprocessing"].values()))),
                "Header inventory changed.")
    require(inventory(rec/"trial")==expected and (rec/"project.patch").read_bytes()=="".join(
        f["patch"] for f in files).encode(),"Source trial, helper, notice or patch changed.")
    rows=[dict(row,id=i+1) for i,row in enumerate(plan["rows"])]
    builds=read(rec/"build.json"); runs=read(rec/"execution.json")
    require(set(builds)==set(runs)==set(ARMS),"Missing build or execution.")
    errors={}; binaries={}
    for arm in ARMS:
        cmds,link=commands(arm,files,plan)
        build=builds[arm]; exe=build["binary_sha256"]
        require(build["link"]==link and type(build["exit"]) is int and build["exit"]==0
                and len(build["objects"])==len(cmds) and re.fullmatch("[0-9a-f]{64}",exe)
                and type(build["bytes"]) is int and build["bytes"]>0,"Invalid link or executable record.")
        binaries[arm]=exe
        for cmd,obj in zip(cmds,build["objects"]):
            name=cmd[-3]
            hashes=expected if arm.endswith("trial") else plan["files"]
            require(obj["command"]==cmd and type(obj["exit"]) is int and obj["exit"]==0 and obj["source"]==name
                    and obj["source_sha256"]==hashes[name] and re.fullmatch("[0-9a-f]{64}",obj["object_sha256"]),
                    "Wrong object, command or input source.")
        stream=(rec/(arm+".txt")).read_bytes()
        require(pack(runs[arm])==pack({"binary_sha256":exe,"input_sha256":digest(content),"exit":0,
                    "output_sha256":digest(stream)}),"Execution does not match build or output.")
        lines=stream.split(b"\n")
        require(len(lines)==len(rows)+1 and lines[-1]==b"" and
                all(re.fullmatch(rb"[ -~]{1,240}",s) for s in lines[:-1]),"Missing or incomplete output lines.")
        for row,line in zip(rows,lines):row[arm]=line.decode()
        errors[arm]=[row["id"] for row in rows if row[arm]!=row["expected"]]
    require(len(set(binaries.values()))==4,"Indistinguishable builds. Verify selected call execution.")
    for platform in ("linux","qnx"):
        a,b=(builds[platform+"_"+variant]["objects"] for variant in ("native","trial"))
        for u,x,y in zip(files,a,b):
            require(bool(u["selected"])==(x["object_sha256"]!=y["object_sha256"]),
                    "An unselected object changed or an edit disappeared: "+u["path"])
    regressions=sorted(set(errors["qnx_trial"])-set(errors["qnx_native"]))
    decision="REJECT" if any(errors[k] for k in ("linux_native","linux_trial","qnx_trial")) else (
             "ACCEPT" if errors["qnx_native"] else "KEEP")
    result=dict(decision=decision,rows=len(rows),mismatch_rows=errors,regressions=regressions,
                manifest_sha256=stamp,project_sha256=digest(pack(plan["files"])))
    if saved:require((rec/"decision.json").read_bytes()==pack(result),"Saved project verdict is inconsistent.")
    require(fingerprint(rec)==actual and (rec/"manifest.json").read_bytes()==seal,
            "Project record changed during verification.")
    page={**result,"title":plan["title"],"identity":"QNX 8.0.0 x86pc","rows":rows,
          "files":files,"link_order":plan["link_order"],"binaries":binaries}
    return result,page


def run(args):
    start=time.monotonic()
    if args.action=="init":
        require(not args.root.is_symlink() and args.root.resolve().parent==args.out.parent.resolve(),
                "Write the contract beside the source folder.")
        db=read(args.database)
        require(type(db) is list and all(type(u) is dict for u in db),"Expected a compilation database array.")
        plan=dict(version=1,title=args.root.name,root=args.root.name,files=inventory(args.root),database=db,
                  link_order=[u["file"] for u in db],libraries=[],selected={},rows=[])
        configuration(plan)
        with args.out.open("xb") as f:f.write(pack(plan))
        print(pack(dict(status="DRAFT",contract=str(args.out),
                       next="Check link_order, set libraries, scan sites and supply independent expectations.")).decode())
        return 0
    fresh=args.action=="verify"
    if args.action!="replay":
        require(sys.platform=="linux","Use a Linux host for project analysis.")
        base,plan,units=load_contract(args.contract)
        if args.action=="scan":
            files=scan(base,plan,units)
            print(pack(dict(mode="SOURCE_INSPECTED",target="UNMEASURED",files=files)).decode())
            return 0
        require(not args.out.resolve().is_relative_to(base),"Choose an output directory outside the source project.")
        if fresh:
            require(args.disk.is_file() and args.execute_reviewed,"Review sources before allowing execution.")
            inputs(plan)
    else:
        require(not args.out.resolve().is_relative_to(args.record.resolve()),"Keep output outside the record.")
    out=args.out.absolute()
    require(out.parent.is_dir() and not out.exists() and not any(p.is_symlink() for p in (out,*out.parents)),
            "Choose a new output directory with an existing parent and no links.")
    timings={}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage=Path(tmp)/"result";stage.mkdir()
        if args.action!="replay":
            rec=stage/"record";rec.mkdir()
            with tempfile.TemporaryDirectory(prefix="pve-project-",dir="/var/tmp") as wd:
                work=Path(wd)
                files=prepare(base,plan,units,work,rec)
                split=time.monotonic()
                timings["analysis_preview_s"]=split-start
                print("Reviewed "+str(len(files))+" units. Building original and trial.",file=sys.stderr)
                builds=build(rec,work,plan,files,("linux","qnx") if fresh else ("linux",))
                timings["compile_link_s"]=time.monotonic()-split
                if fresh:
                    split=time.monotonic()
                    execute(rec,work,plan,builds,args.disk,stage,timings)
                    timings["execution_with_boot_s"]=time.monotonic()-split
                require(load_contract(args.contract)[:2]==(base,plan),"Project or contract changed during this run.")
            if fresh:
                (rec/"manifest.json").write_bytes(pack(fingerprint(rec)))
                (rec/"decision.json").write_bytes(pack(evaluate(rec,saved=False)[0]))
                pin=None
            else:
                result=dict(decision="TRIAL",mode="HOST_COMPILED",target="UNMEASURED",
                            selected=plan["selected"],patch=str(args.out/"record/project.patch"),exported=False)
        else:
            rec=args.record;pin=args.expect_sha256
        if args.action!="preview":
            from .project_report import write_page
            result,page=evaluate(rec,pin)
            export=result["decision"]=="ACCEPT" and (fresh or pin is not None)
            mode="QNX_EXECUTED" if fresh else "OFFLINE_REPLAY_VERIFIED"
            write_page(stage/"evidence.html",dict(page,exported=export,mode=mode))
            if export:
                shutil.copytree(rec/"trial",stage/"approved",symlinks=True)
                require(inventory(stage/"approved")==inventory(rec/"trial"),"Project export changed.")
            evaluate(rec,result["manifest_sha256"])
            result.update(exported=export,mode=mode,report=str(args.out/"evidence.html"))
        require(not out.exists() and not out.is_symlink(),"Output appeared during this operation.")
        stage.rename(out)
    timings["total_s"]=time.monotonic()-start
    print(pack(dict(result,timings=timings)).decode())
    return 2 if result["decision"]=="REJECT" else 0
