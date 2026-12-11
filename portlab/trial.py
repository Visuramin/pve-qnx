"""Build a paired trial and return small signed-by-digest captures from the guest."""
import copy
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import time
from .build import ROOT,compile_c
from .target import capture,digest,target
from .model import learn,learn_render
from .emit import header
from .sites import adapt_unit
from .fixture import relay
from .buffer import check_buffer
from adapt import generate

def save(path,obj):path.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n",encoding="utf-8")
def model_at(base):
    m=learn(base/"linux",base/"qnx")
    m["render"]=learn_render(base/"linux",base/"qnx")
    m["buffer"]=check_buffer(base/"linux",base/"qnx")
    return m
def freeze():
    return {p.relative_to(ROOT).as_posix():digest(p.read_bytes()) for p in
            [ROOT/"portlab"/n for n in ("model.py","emit.py","sites.py","calendar.inc","buffer.py")]}

def prepare(out,seed=None):
    from sys import path
    path.insert(0,str(ROOT/"calendar"))
    from verify import EDGE_INPUTS
    model=model_at(out)
    plan=out/"generated"
    plan.mkdir()
    bins=out/"apps";bins.mkdir()
    public=out/"record";public.mkdir()
    for platform in ("linux","qnx"):
        (public/platform).mkdir()
        for n in ("observer","facts","render","buffer"):
            shutil.copyfile(out/platform/(n+".stdout"),public/platform/(n+".stdout"))
    frozen=freeze()
    seed=seed or secrets.token_hex(16)
    generated,relay_contract,expected=relay(seed)
    (plan/"relay.c").write_text(generated)
    (public/"relay.expected").write_text(expected)
    save(public/"fixture.json",{"seed":seed,"engine":frozen,"source_sha256":digest(generated.encode())})
    contracts=json.loads((ROOT/"apps/contracts.json").read_bytes())|{"relay":relay_contract}
    build_report={}
    machine={}
    (plan/"generated.h").write_text(header(model))
    for i,(name,contract) in enumerate(contracts.items()):
        unit=plan/"relay.c" if name=="relay" else ROOT/"apps"/(name+".c")
        t=time.perf_counter_ns()
        transformed,details=adapt_unit(unit,contract,model)
        elapsed=time.perf_counter_ns()-t
        for s in details["sites"]:
            print(f"{s['decision']:5} {name}/{s['function']}:{s['line']}  {s['api']} {s['format']}",flush=True)
        build_report[name]=details
        # The manual baseline replays pre-authored libc substitutions. No human time is inferred.
        t=time.perf_counter_ns()
        manual=b'#include "manual.h"\n'+unit.read_bytes().replace(b"strptime(",b"manual_parse(").replace(b"strftime(",b"manual_render(")
        elapsed_manual=time.perf_counter_ns()-t
        machine[name]={"ast_and_edit_ns":elapsed,"manual_edit_replay_ns":elapsed_manual}
        ci=plan/(name+"-pve.c");ci.write_bytes(transformed)
        cm=plan/(name+"-manual.c");cm.write_bytes(manual)
        host=plan/(name+"-host")
        compile_c(host,[unit])
        env=os.environ|{"LC_ALL":"C","TZ":"UTC0"}
        (public/"linux"/(name+".out")).write_bytes(subprocess.check_output([host],env=env))
        inc=[plan,ROOT/"apps"]
        for tag,src in [("n",unit),("g",ci),("m",cm)]:
            compile_c(bins/(tag+str(i)),[src],"qnx",inc)
        # Cross-link is optional and explicitly reported separately from execution.
        try:
            compile_c(plan/(name+"-aarch64"),[ci],"arm",inc)
            elf=(plan/(name+"-aarch64")).read_bytes()
            if elf[:4]!=b"\x7fELF" or int.from_bytes(elf[18:20],"little")!=183:raise ValueError("Unexpected AArch64 ELF")
            machine[name]["aarch64_elf"]=digest(elf)
        except subprocess.CalledProcessError:
            machine[name]["aarch64_elf"]=None
    save(public/"sites.json",build_report);save(public/"build.json",machine)
    obs=(ROOT/"probes/observer.c").read_text()
    before="strptime(q->input, q->format, &value)"
    if obs.count(before)!=1:raise ValueError("Observer entry changed")
    for variant in ("full","alias","nocal","notx"):
        m=copy.deepcopy(model)
        for r in m["formats"].values():
            if variant in ("nocal","alias"):r["calendar"]=False
            if variant in ("notx","alias"):r["rollback"]=False
        variant_dir=plan/variant;variant_dir.mkdir()
        (variant_dir/"generated.h").write_text(header(m))
        app=variant_dir/"observer.c";app.write_text('#include "generated.h"\n'+obs.replace(before,"pve_observe(q->input, q->format, &value)"))
        compile_c(bins/variant,[app],"qnx",[variant_dir,ROOT/"probes"])
    compile_c(bins/"timing",[ROOT/"probes/cost.c"],"qnx",[plan,ROOT/"apps"])
    original=ROOT/"calendar/civil.c"
    legacy=plan/"civil-legacy.c";generate(out/"linux",out/"qnx",original,legacy)
    contract={"locale":"C","failure":"match measured source fields","unknown":"keep native and flag review",
              "callers":{"parse_civil":["strptime %Y-%m-%d"]}}
    civil_source,civil_site=adapt_unit(original,contract,model)
    fixed=plan/"civil.c";fixed.write_bytes(civil_source)
    save(public/"civil-site.json",civil_site)
    for name,unit in [("civil",fixed),("legacy",legacy),("utc",ROOT/"calendar/manual.c"),("old",original)]:
        compile_c(bins/name,[unit,ROOT/"calendar/dispatch.c"],"qnx",[plan])
    guard=plan/"guard.c"
    guard.write_text('''#include "generated.h"
#include <stdio.h>
int main(void) {
 struct tm a={0},b={0};
 const char *s="2024-2-29";
 char *x=strptime(s,"%F",&a), *y=pve_parse_0(s,"%F",&b);
 printf("review=%u same=%d\\n",pve_review_calls,(x==y && a.tm_mday==b.tm_mday && a.tm_year==b.tm_year));
 return 0;
}
''')
    compile_c(bins/"guard",[guard],"qnx",[plan])
    return list(contracts),EDGE_INPUTS

def measure(out,disk,seed=None):
    from . import numeric_trial
    names,edges=prepare(out,seed)
    numeric_trial.prepare(out,seed)
    rec=out/"record"
    with target(disk,out/"apps",out/"applications.log") as run:
        for cmd in ("uname -srm","./old 2024-02-29","./civil 2024-02-29","./civil 2024-03-02"):
            response=run(cmd).decode().strip()
            print(f"qnx$ {cmd}\n{response}",flush=True)
            with (rec/"demo.txt").open("a") as log:log.write(f"qnx$ {cmd}\n{response}\n")
        for variant in ("full","alias","nocal","notx"):
            d=rec/variant;d.mkdir()
            shutil.copyfile(rec/"qnx/facts.stdout",d/"facts.stdout")
            (d/"observer.stdout").write_bytes(capture(run,"./"+variant))
        for i,name in enumerate(names):
            for key,mode in [("n","native"),("g","generated"),("m","manual")]:
                (rec/"qnx"/(name+"-"+mode+".out")).write_bytes(capture(run,"./"+key+str(i)))
        (rec/"cycles.txt").write_bytes(capture(run,"./timing"))
        (rec/"guard.txt").write_bytes(capture(run,"./guard"))
        logs={}
        for name in ("civil","legacy","utc","old"):
            (rec/(name+".edges")).write_bytes(capture(run,"./"+name+" "+" ".join(map(shlex.quote,edges))))
            run("./"+name+" --sweep > result")
            logs[name]={"rows":int(run("wc -l < result").strip()),"sha256":run("openssl dgst -sha256 result").split()[-1].decode()}
        save(rec/"sweeps.json",logs)
        numeric_trial.run_apps(out,run)
    save(rec/"manifest.json",{p.relative_to(rec).as_posix():digest(p.read_bytes()) for p in sorted(rec.rglob("*")) if p.is_file()})
