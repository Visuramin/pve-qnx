"""Resolve direct libc calls in declared C functions with Clang's syntax tree."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
from .emit import FORMATS, header

def nodes(node):
    yield node
    for child in node.get("inner",[]):
        yield from nodes(child)

def span(node):
    r=node["range"]
    if any("offset" not in v or "includedFrom" in v for v in r.values()):
        raise ValueError("REVIEW: macro expansion or included call")
    return r["begin"]["offset"],r["end"]["offset"]+r["end"]["tokLen"]

def adapt_unit(path, contract, model, clang="clang-17"):
    raw=path.read_bytes()
    if len(raw)>131072 or not raw.isascii():
        raise ValueError("REVIEW: expected an ASCII C translation unit up to 128 KiB")
    # This source analysis intentionally excludes conditional builds and macro-written sites.
    for line in raw.splitlines():
        if line.lstrip().startswith(b"#") and not re.fullmatch(
            rb"\s*#\s*include\s*<(time|stdio|string|stdlib|stddef|errno|stdint|limits)\.h>\s*",line):
            raise ValueError("REVIEW: conditional source, macro or unreviewed include")
    if any(x in raw for x in [b"??",b"%:",b"\\\n",b"\\\r",b"pve_"]):
        raise ValueError("REVIEW: alternate preprocessing syntax or reserved identifier")
    if (contract.get("locale"),contract.get("failure"),contract.get("unknown")) != (
            "C","match measured source fields","keep native and flag review"):
        raise ValueError("REVIEW: unsupported caller contract")
    callers=contract.get("callers",{})
    if not callers or not isinstance(callers,dict):
        raise ValueError("REVIEW: declare the expected API and literal formats for each caller")
    command=[clang,"-std=c11","-D_XOPEN_SOURCE=700","-fsyntax-only","-Xclang","-ast-dump=json",str(path)]
    run=subprocess.run(command,capture_output=True,timeout=30)
    if run.returncode:
        raise ValueError("REVIEW: Clang rejected the unit: "+run.stderr.decode(errors="replace")[:400])
    ast=json.loads(run.stdout)
    definitions={f.get("name"):f for f in ast.get("inner",[]) if f.get("kind")=="FunctionDecl" and
                 any(it.get("kind")=="CompoundStmt" for it in f.get("inner",[]))}
    apis={"strptime","strftime","snprintf"}
    if apis & definitions.keys():
        raise ValueError("REVIEW: locally defined time API")
    changes=[]; sites=[]; reviewed=set()
    for fname, expected in callers.items():
        if fname not in definitions:
            raise ValueError(f"REVIEW: missing caller {fname}")
        found=[]
        for call in nodes(definitions[fname]):
            if call.get("kind")!="CallExpr": continue
            callee,*args=call["inner"]
            refs=[n for n in nodes(callee) if n.get("kind")=="DeclRefExpr"]
            if len(refs)!=1: continue
            ref=refs[0]
            api=ref["referencedDecl"].get("name")
            if api not in apis:continue
            if ref["referencedDecl"].get("kind")!="FunctionDecl":
                raise ValueError("REVIEW: indirect or shadowed call")
            pos=1 if api=="strptime" else 2
            literals=[n for n in nodes(args[pos]) if n.get("kind")=="StringLiteral"]
            if len(literals)!=1: raise ValueError("REVIEW: a single direct format literal is required")
            a,b=span(args[pos]); fmt=json.loads(literals[0]["value"])
            if raw[a:b]!=json.dumps(fmt).encode():raise ValueError("REVIEW: computed or composed format")
            ia,ib=span(ref)
            reviewed.add(ref["id"])
            if raw[ia:ib]!=api.encode():raise ValueError("REVIEW: indirect implementation")
            found.append(api+" "+fmt)
            if api=="strptime":
                if fmt not in FORMATS:raise ValueError("REVIEW: unmeasured format "+fmt)
                r=model["formats"][fmt]
                change=bool(r["changed_queries"])
                if change: changes.append((ia,ib,f"pve_parse_{FORMATS.index(fmt)}".encode()))
                reason={"expand":r["expand"],"calendar":r["calendar"],"rollback":r["rollback"],
                        "queries":r["changed_queries"]}
            else:
                replacement=model["render" if api=="strftime" else "buffer"].get(fmt)
                if replacement is None:raise ValueError("REVIEW: unmeasured output format "+fmt)
                change=replacement!=fmt
                if change:changes.append((a,b,json.dumps(replacement).encode()))
                reason={"measured_output_format":replacement}
            sites.append(dict(function=fname,api=api,format=fmt,line=raw[:ia].count(b"\n")+1,
                              decision="ADAPT" if change else "KEEP",reason=reason))
        if sorted(found)!=sorted(expected):
            raise ValueError(f"REVIEW: declared sites in {fname} differ from Clang's direct calls")
    for item in ast.get("inner",[]):
        loc=item.get("loc",{})
        if "offset" not in loc or "includedFrom" in loc:continue
        for node in nodes(item):
            if node.get("kind")=="DeclRefExpr" and node.get("referencedDecl",{}).get("name") in apis and node["id"] not in reviewed:
                raise ValueError("REVIEW: undeclared caller or indirect API reference")
    updated=raw
    for a,b,replacement in sorted(changes,reverse=True):updated=updated[:a]+replacement+updated[b:]
    if any(s["api"]=="strptime" and s["decision"]=="ADAPT" for s in sites):
        updated=b'#include "generated.h"\n'+updated
    return updated, {"source_sha256":hashlib.sha256(raw).hexdigest(),"sites":sites}
