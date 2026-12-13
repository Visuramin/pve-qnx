"""Qualify a pinned TOML command's two fixed-precision printf calls."""
from itertools import product
from pathlib import Path
import os
import random
import re
import shutil
import struct
import subprocess
from .build import ROOT, compile_c
from .numeric_trial import check_engine, checked, read, save
from .target import target, capture, digest

Q = ROOT/"qualification"
UP = Q/"upstream/tomlc99"
FILES = ("qualification/fixed.h","qualification/format_probe.c","portlab/fixed_trial.py")
EDITS = {
    b'printf("%s = %f,\\n", key, d.u.d)': b'pve_fixed_named(key, d.u.d)',
    b'printf("%f,\\n", d.u.d)': b'pve_fixed_item(d.u.d)',
}

def source():
    raw=(UP/"toml_cat.c").read_bytes()
    pin=read(Q/"upstream.json")["tomlc99"]["files"]["toml_cat.c"]
    checked(digest(raw)==pin,"format caller digest changed")
    for before,after in EDITS.items():
        checked(raw.count(before)==1,"expected one pinned printf call")
        raw=raw.replace(before,after)
    return b'/* PVE adaptation: fixed formatting at two reviewed calls. */\n#include "fixed.h"\n'+raw

def rows(seed):
    values=[0,1,0x000fffffffffffff,0x0010000000000000,0x7fefffffffffffff,
            0x7ff0000000000000,0x7ff8000000000000,0x44a52d02c7e14af6,
            0x3fe0000000000000,0x3ff8000000000000,0x4004000000000000,
            0x3fefffffffffffff,0x3ff0000000000001,0x3f50624dd2f1a9fc]
    stable=[(v|sign,p) for v,sign,p in product(values,(0,1<<63),(0,1,6,12,18))]
    rng=random.Random("fixed-evaluation:"+seed)
    # Sample all exponent regions and additional rounding-sensitive magnitudes.
    fresh=[]
    for _ in range(160):
        e=rng.choice((rng.randrange(2047),rng.randrange(990,1090)))
        fresh.append((rng.getrandbits(1)<<63 | e<<52 | rng.getrandbits(52),rng.randrange(19)))
    return stable+fresh

def oracle(bits,p,mode):
    negative=bool(bits>>63)
    sign="-" if negative else ""
    value=struct.unpack(">d",(bits&((1<<63)-1)).to_bytes(8,"big"))[0]
    if value==float("inf"):return sign+"inf"
    if value!=value:return sign+"nan"
    n,d=value.as_integer_ratio()
    q,r=divmod(n*10**p,d)
    q+=bool(r and ((mode==0 and (2*r>d or (2*r==d and q%2))) or
                  (mode==1 and negative) or (mode==2 and not negative)))
    s=str(q).zfill(p+1)
    return sign+(s[:-p]+"."+s[-p:] if p else s)

def application_outputs():
    """Recover the two application contracts directly from the fixed TOML fixtures."""
    groups = []
    for n in (1, 5):
        lines = (UP/f"stdex/float{n}.toml").read_text().splitlines()
        groups.append([tuple(field.strip().replace("_","") for field in line.split("="))
                       for line in lines if line.strip() and not line.startswith("#")])
    text = "".join("{\n" + "".join(f"  {key} = {float(token):.6f},\n" for key,token in group)
                   + "}\n" for group in groups)
    documents = "".join("{" + ",".join('"%s":{"type":"float","value":"%s"}' % pair for pair in group)
                        + "}\n" for group in groups)
    return text.encode(), documents.encode()


def evaluate(rec):
    info=read(rec/"trial.json")
    check_engine(info["engine"], FILES,
                 {"789442490ec77cb77918005bbead306f287b966a21bf8e03de0d12c2792e8f8a"},
                 {"portlab/fixed_trial.py"})
    checked(read(rec/"manifest.json")=={p.name:digest(p.read_bytes()) for p in rec.iterdir() if p.name!="manifest.json"},
            "format qualification digest changed")
    checked(info["source"]==digest(source()),"format source identity changed")
    inputs=rows(info["seed"])
    control_index=inputs.index((0x44a52d02c7e14af6,6))
    expected=[(m,i,oracle(b,p,m)) for m in range(4) for i,(b,p) in enumerate(inputs)]
    results={}
    text, documents=application_outputs()
    for osname in ("linux","qnx"):
        lines=(rec/(osname+"-fixed.txt")).read_text().splitlines()
        checked(len(lines)==len(expected)+1 and lines[-1].startswith("control "),"incomplete formatting stream")
        native=0
        for line,(m,i,want) in zip(lines,expected):
            fields,original=line.split("|")
            checked(fields==f"{m} {i} {want}","candidate differs from exact fixed-point oracle")
            places=inputs[i][1]
            fraction=rf"\.[0-9]{{{places}}}" if places else ""
            checked(re.fullmatch(r"-?(?:inf|nan|[0-9]+"+fraction+r")", original),
                    "missing or malformed native fixed output")
            native+=want!=original
        control=lines[-1][8:].split("|")
        checked(control==[lines[control_index].split("|")[1],"5.000000e+22","5e+22"],
                "fixed, scientific or general control incomplete or inconsistent")
        for role in ("o","a"):
            checked((rec/f"{osname}-{role}json.txt").read_bytes()==documents,
                    "JSON output differs from the two source fixtures")
            expected_text=text
            if role=="o" and osname=="qnx":
                expected_text=text.replace(expected[control_index][2].encode(),control[0].encode())
            checked((rec/f"{osname}-{role}cat.txt").read_bytes()==expected_text,
                    "fixed application output differs from the source fixtures or native control")
        results[osname]={"native_errors":native,"candidate_errors":0,"fixed_e_g":control}
    results["upstream_original_target_differs"]=(rec/"qnx-ocat.txt").read_bytes()!=(rec/"qnx-acat.txt").read_bytes()
    return {"comparisons_per_system":len(expected),"results":results,"adapted_source_sha256":info["source"]}

def qualify(out,disk,seed,accepted_toml):
    rec=out/"format-record";rec.mkdir()
    work=out/"format-work";work.mkdir()
    bins=work/"bin";bins.mkdir()
    temp=work/"fixed_cat.c";temp.write_bytes(source())
    (work/"format_cases.h").write_text("static const struct {uint64_t bits; unsigned precision;} samples[]={\n"+
        "".join(f"{{UINT64_C(0x{b:016x}),{p}}},\n" for b,p in rows(seed))+"};\n")
    for n in (1,5):shutil.copyfile(UP/f"stdex/float{n}.toml",bins/f"float{n}")
    executables=("fixed","ocat","acat","ojson","ajson")
    for platform in ("linux","qnx"):
        dest=work if platform=="linux" else bins
        for name in executables:
            if name=="fixed":
                files=[Q/"format_probe.c"];includes=[Q,work]
            else:
                adapted=name.startswith("a")
                lib=accepted_toml if adapted else UP
                driver=(UP/"toml_json.c" if name.endswith("json") else temp if adapted else UP/"toml_cat.c")
                files=[driver,lib/"toml.c"];includes=[lib,accepted_toml.parent,Q]
            compile_c(dest/name,files,platform,includes,libraries=["-lm"])
            if platform=="linux":
                args=[] if name=="fixed" else ["float1","float5"]
                (rec/("linux-"+name+".txt")).write_bytes(subprocess.check_output([dest/name,*args],cwd=bins,env=os.environ|{"LC_ALL":"C"}))
    with target(disk,bins,out/"format.log") as guest:
        for name in executables:
            (rec/("qnx-"+name+".txt")).write_bytes(capture(guest,"./"+name+("" if name=="fixed" else " float1 float5")))
    save(rec/"trial.json",{"seed":seed,"engine":{f:digest((ROOT/f).read_bytes()) for f in FILES},"source":digest(source())})
    save(rec/"manifest.json",{f.name:digest(f.read_bytes()) for f in rec.iterdir()})
    return evaluate(rec)

def attach(rec,tree):
    evaluate(rec)
    d=tree/"tomlc99"
    (d/"toml_cat.c").write_bytes(source())
    shutil.copyfile(Q/"fixed.h",tree/"fixed.h")
    shutil.copyfile(ROOT/"LICENSE",tree/"PVE-LICENSE")
    receipt=read(tree/"decision.json")
    receipt["format_record_sha256"]=digest((rec/"manifest.json").read_bytes())
    receipt["files_sha256"]={p.relative_to(tree).as_posix():digest(p.read_bytes())
                             for p in tree.rglob("*") if p.is_file() and p!=tree/"decision.json"}
    save(tree/"decision.json",receipt)

