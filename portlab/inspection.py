"""Read-only checks of the measured record and the handoff, with no execution."""
from pathlib import Path
from .field import require, pack
from .target import digest
from . import project, discovery_build


def envelope(data, stage):
    status=data["status"]
    origin=data.get("origin", "unmeasured")
    issued=status=="ACCEPT" and origin=="fresh" and stage=="confirm" and bool(data.get("selection"))
    return dict(schema=2,stage=stage,origin=origin,policy=data.get("policy"),
                source_sha256=digest(pack(data["build"]["files"])) if data.get("build") else None,
                selection_sha256=data.get("selection") or (data.get("seal") if status=="PROPOSED" else None),
                validation_sha256=data.get("seal") if data.get("selection") else None,
                approval_issued=issued,usable_for_export=issued)


def inspect(folder,pin,mask=None,row=None):
    from .discover import verify
    data,parent=verify(folder,pin)
    check=mask is None
    data["origin"]="read-only replay"
    answer=envelope(data,"verify-export" if check else "explain")
    answer.update(status="PLAN",recorded_status=data["status"],seal=data["seal"])
    if check:
        require(pin and parent and data["status"]=="ACCEPT" and data["winner"]
                and not data.get("legacy"),"A retained confirmation digest and complete accepted export are required.")
        w=data["winner"]
        _,files,patch=discovery_build.tree(folder/"record/original",data["build"],data["files"],data["sites"],w)
        selected=data["builds"]["a"+str(w)]
        actual=project.inventory(folder/"approved")
        require(files==actual and digest(pack(actual))==selected['tree_sha256']
                and digest(patch)==data["patch_sha256"], "Approved files differ. Preserve your edits and use a clean export.")
        from .guide import handoff_bytes
        for name,expected in handoff_bytes(data,files).items():
            f=folder/name
            require(f.is_file() and not f.is_symlink() and f.read_bytes()==expected,
                    "Inconsistent "+name+". Restore the original handoff and recheck.")
        answer.update(reason="Export matches the pinned measurements. No code executed or issued.",
                      files=len(files),binary_sha256={k:v["binary_sha256"] for k,v in selected["arms"].items()},
                      rollback="Rebuild record/original using the Original blocks in REBUILD.md.")
        return answer
    key='a'+str(mask)
    require(key in data['parsed'] and type(row) is int and 1<=row<=len(data["rows"]),
            "Use a measured mask, not its index, and a one-based row in this phase.")
    k=row-1
    def arm(name):
        return {s:dict(run[k],raw=str(Path('record')/(s+'-'+name+'.txt')),
                       binary=data["builds"][name]["arms"][s]["binary_sha256"])
                for s,run in data["parsed"][name].items()}
    witnesses=[]
    for j,site in enumerate(data["sites"]):
        if not mask >> j & 1:continue
        undo=mask^(1<<j)
        events=data["parsed"].get("t"+str(mask),{}).get("qnx")
        witnesses.append(dict(location=site,site_index=j,without=undo,
                    changes=[e for e in events[k]['events'] if e[0]==j and e[2]!=e[3]] if events else None,
                    removal=arm('a'+str(undo)) if 'a'+str(undo) in data["parsed"] else None,
                    necessary_here=any(t['site']==j and row in t['witness'] for t in data['proof']) if mask==data['winner'] else None))
    base=arm("a0"); current=arm(key)
    answer.update(reason="Row reconstructed from both measured streams.",phase="confirmation" if parent else "selection",
                  row=row,frame=k,mask=mask,contract=data["rows"][k],original=base,trial=current,
                  first_error={s:next((i+1 for i,x in enumerate(a) if not x["correct"]),None)
                               for s,a in data['parsed']['a0'].items()},edits=witnesses)
    return answer
