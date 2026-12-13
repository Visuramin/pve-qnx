"""Fresh standalone conversion check and sampled QNX memory at 11 input milestones."""
from observe import (Path, HERE, ROOT, RECORD, FLAGS, VARIANTS, build, capture, target,
                     argparse, identity, json, load, local, monotonic, require, signal,
                     shutil, store, digest)

def observe(prior, evidence, scratch, disk):
    old=json.loads((prior/"observations.json").read_bytes())
    require(old.get("completed") and old["inputs"]==identity(RECORD/"inputs"), "Missing previous session")
    payload=scratch/"payload"
    payload.mkdir()
    logs=[]
    result=dict(start=load(), previous=identity(prior/"observations.json"), calls=logs, qnx=[],
                source=identity(Path(__file__)), observer=identity(HERE/"observe.py"),
                target=identity(ROOT/"portlab/target.py"))
    t=monotonic()
    try:
        # Rebuild, do not execute binary files from an earlier outcome directory.
        stage=dict(probes={})
        result["builds"]=build(stage,scratch,"qnx",payload,evidence,logs)
        for v in VARIANTS:
            require(identity(payload/v)==old["builds"]["qnx_"+v]["sha256"], "Clean executable differs")
        (payload/"batch").unlink()
        (payload/"receiver").unlink()
        result["unused_builds"]=stage["probes"]
        result["diagnostics"]={}
        for osname,src,name in (("linux","context","host"),("qnx","context","context"),("qnx","footprint","sample")):
            shutil.copyfile(HERE/(src+".c"),scratch/(src+".c"))
            base=FLAGS[osname]+["-std=c11","-O2","-D_XOPEN_SOURCE=700"]
            local(base+["-Wall","-Wextra","-c",src+".c","-o",name+".o"],scratch,logs)
            local(FLAGS[osname]+[name+".o","-lm","-o",name],scratch,logs)
            result["diagnostics"][name]=dict(source=identity(scratch/(src+".c")),object=identity(scratch/(name+".o")),
                                            binary=identity(scratch/name),index=len(logs)-1)
            if osname=="qnx":
                shutil.copyfile(scratch/name,payload/name)
        (evidence/"linux-context.txt").write_bytes(local(["./host"],scratch,logs,(payload/"inputs").read_bytes()))
        result["payload"]={p.name:identity(p) for p in payload.iterdir()}
        begin=monotonic()
        with target(disk,payload,evidence/"guest.log") as run:
            result["boot_and_transfer_s"]=monotonic()-begin
            def logged(cmd):
                b=run(cmd)
                result["qnx"].append(dict(command=cmd,exit=0,stdout_sha256=digest(b)))
                return b
            result["guest"]=logged("uname -srm").decode().strip()
            failures=[]
            for name,cmd in (("context","./context < inputs"),("sample","./sample"),
                             ("native","cat out0"),("trial","cat out1")):
                try:
                    b=capture(logged,cmd)
                    (evidence/("qnx-"+name+".txt")).write_bytes(b)
                    if name in VARIANTS:
                        require(b==(prior/("qnx_"+name+".txt")).read_bytes(), "Output changed")
                except Exception as exc:
                    failures.append(str(exc))
            require(not failures, str(failures))
        result["completed"]=True
    finally:
        result["end"]=load()
        result["total_s"]=monotonic()-t
        result["records"]={p.name:identity(p) for p in evidence.iterdir()}
        store(evidence/"observations.json",result)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for flag in ("--prior","--output","--scratch","--disk"):
        parser.add_argument(flag,type=Path,required=True)
    parser.add_argument("--execute-reviewed",action="store_true")
    a=parser.parse_args()
    if not a.execute_reviewed or not a.disk.is_file():
        parser.error("Review the local sources and give an explicit --execute-reviewed")
    def cancel(sig,frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,cancel)
    a.output.mkdir()
    a.scratch.mkdir()
    observe(a.prior.resolve(),a.output.resolve(),a.scratch.resolve(),a.disk)
