"""Guided discovery. Prompts go to stderr and the final JSON result goes to stdout."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from . import discover, intake, project
from .contract import values
from .discovery_io import protocol
from .field import pack, read, require
from .target import digest

PREFIX = "py -3" if os.name == "nt" else "python3"
COMMAND = PREFIX + " -B -m portlab.guide "
KINDS = {
    "decimal-pair": "Two signed decimal fields, no quoting. Two exact words or diagnostic with status 2.",
    "text": "One exact output line. Omit the final LF in expected.",
    "bytes-text": "Exact UTF-8 text including line breaks.",
    "json-real-array": "One JSON real in an array. Supply the 16 lowercase hex digits of its binary64 word.",
    "json-tree": "Complete typed JSON in expected. Compare integer spelling and binary64 real values including signed zero.",
}


def parser():
    cli = argparse.ArgumentParser(description=__doc__, epilog="Omit the action for a guided session. Terminal read/write choices: python3 -m portlab.console --help. Linked targets: python3 -m portlab.linked_build --help.")
    actions = cli.add_subparsers(dest="action")
    for name in ("explain","verify-export"):
        cmd=actions.add_parser(name,help="read-only row evidence" if name=="explain" else "audit the pinned handoff without rebuilding")
        cmd.add_argument("--record",type=Path,required=True)
        cmd.add_argument("--expect-sha256",required=name=="verify-export")
        if name=="explain":
            cmd.add_argument("--mask",type=int,required=True,help="measured mask value, not table index")
            cmd.add_argument("--row",type=int,required=True,help="one-based case number")
    for action, text in (
        ("example", "recheck bundled evidence offline"),
        ("init", "inspect project metadata and create an isolated editable profile"),
        ("preview", "inspect the calls and all eligible edits without running the application"),
        ("verify", "compare an original project and the profile snapshot with the saved inventory"),
        ("check", "check local target prerequisites without booting a guest"),
        ("search", "measure a reviewed profile on Linux and QNX"),
        ("confirm", "test a previously locked proposal with separate cases"),
    ):
        p = actions.add_parser(action, help=text, description=text)
        if action == "init":
            p.add_argument("project", type=Path, help="single .c, source directory or compilation database")
            p.add_argument("--root", type=Path, help="source root when the positional argument is a database")
            p.add_argument("--database", type=Path, help="compilation database for a directory")
            p.add_argument("--link", type=Path, help="ordered version 1 target map")
            p.add_argument("--target", help="exact name from the target map")
            p.add_argument("--list", action="store_true", help="list targets only, without creating a profile")
            p.add_argument("--kind", choices=KINDS, default="text")
            p.add_argument("--input", choices=["stdin","file"], default="stdin")
            p.add_argument("--output", choices=["stdout","file"], default="stdout")
            p.add_argument("--arg", action="append", default=[], help="one literal argument, e.g. --arg=--env")
            group = p.add_mutually_exclusive_group()
            group.add_argument("--sample", nargs=2, action="append", metavar=("INPUT","EXPECTED"))
            group.add_argument("--cases", type=Path, help="independent expected cases as a JSON array")
        if action in ("preview","verify","search"):
            p.add_argument("--profile", required=True, type=Path, help="directory made by init")
        if action == "verify":
            p.add_argument("--project", required=True, type=Path, help="original file or source directory")
        if action in ("check","search","confirm"):
            p.add_argument("--disk", type=Path, help="reviewed local QNX 8 x86-64 raw image")
        if action in ("search","confirm"):
            p.add_argument("--execute-reviewed", action="store_true",
                           help="allow execution of trusted sources and arguments on Linux and a disposable QNX guest")
        if action == "confirm":
            p.add_argument("--record", required=True, type=Path)
            p.add_argument("--expect-sha256", required=True, help="independently retained proposal seal")
            p.add_argument("--cases", required=True, type=Path)
        if action not in ("check","verify"):
            p.add_argument("--out", type=Path, required=action!="init", help="new directory outside sources and records")
    return cli


def parse(cli, argv):
    """Preserve negative CSV and exponent literals in both --sample fields."""
    args = list(argv)
    literals = {}
    if args[:1] == ["init"]:
        for pos, option in enumerate(args):
            if option != "--sample":
                continue
            for index in range(pos + 1, min(pos + 3, len(args))):
                if re.match(r"^-(?:[0-9]|\.[0-9])", args[index]):
                    # argparse treats e.g. -2.0,-2.5 as a flag. Only protect
                    # numeric prefixes here. Missing fields must still fail.
                    token = f"pve-literal-{index}"
                    while token in args or token in literals.values():
                        token += "_"
                    literals[token] = args[index]
                    args[index] = token
    parsed = cli.parse_args(args)
    if literals and parsed.sample:
        parsed.sample = [[literals.get(x, x) for x in pair] for pair in parsed.sample]
    return parsed


def say(message):
    print(message, file=sys.stderr, flush=True)


def ask(label, default=""):
    say(label + (f" [{default}]" if default else ""))
    line = sys.stdin.readline()
    if not line:
        raise EOFError("Input closed. Use --help for unattended commands.")
    return line.rstrip("\r\n") or default


def wizard(cli):
    say("PVE   /   Local guide\n"
        "1  Inspect recorded evidence     Python only, no program execution\n"
        "2  Prepare your project          copy sources and draft a contract\n"
        "3  Preview eligible edits        Clang 17, no program execution\n"
        "4  Check QNX prerequisites       no guest boot\n"
        "5  Search on Linux and QNX       runs reviewed code\n"
        "6  Confirm a locked proposal     runs reviewed code with new inputs\n"
        "7  Verify original sources       compare SHA-256 inventories\n"
        "Use Ctrl+C to stop. Use a new output directory to retry.")
    action = ask("Choose a number", "1")
    require(action in list("1234567"), "Choose a number from 1 to 7.")
    args = [["example"],["init"],["preview"],["check"],["search"],["confirm"],["verify"]][int(action)-1]
    if action == "2":
        source = ask("Standalone C file, source directory or compilation database")
        require(source, "Choose a project first.")
        args.append(source)
        if source.endswith(".json"):
            args.extend(["--root", ask("Source directory", str(Path(source).parent))])
        elif Path(source).is_dir():
            database = ask("Compilation database path (blank for default C11 -O2)")
            if database:
                args.extend(["--database", database])
        link = ask("Version 1 link map (blank only for one default C source)")
        if link:
            args.extend(["--link", link])
        listing = initialize(cli.parse_args(args+["--list"]))
        say(json.dumps(listing, indent=2))
        require(listing["targets"], listing["next"])
        if len(listing["targets"]) > 1:
            args.extend(["--target", ask("Choose a target name")])
        say("Defaults are stdin and stdout with no arguments. Use init --help for files or argv.")
        kind = ask("Choose " + ", ".join(KINDS), "text")
        require(kind in KINDS, "Choose a listed comparison.")
        say(KINDS[kind])
        args.extend(["--kind",kind])
        path = ask("Cases JSON path (blank to enter examples)")
        if path:
            args.extend(["--cases",path])
        else:
            while line := ask("Input line (blank to finish)"):
                args.extend(["--sample",line,ask("Independently expected result")])
    if action in ("3","5","7"):
        args.extend(["--profile",ask("Saved profile directory","profile")])
    if action == "6":
        args.extend(["--record",ask("Selection directory","search"),
                     "--expect-sha256",ask("Previously retained proposal seal"),
                     "--cases",ask("New independent cases JSON")])
    if action == "7":
        args.extend(["--project",ask("Original C file or directory")])
    if action in ("4","5","6"):
        path = ask("Local raw image",os.getenv("PVE_DISK",""))
        if path:
            args.extend(["--disk",path])
    if action not in ("4","7"):
        args.extend(["--out",ask("New output directory", "evidence-view" if action=="1" else
                                  "profile" if action=="2" else args[0])])
    return parse(cli, args)


def environment(disk):
    missing = [name for name in ("clang-17","qcc","qemu-img","qemu-system-x86_64") if not shutil.which(name)]
    if sys.platform != "linux" or platform.machine() != "x86_64":
        missing.append("Linux x86-64 host")
    if not disk or not disk.is_file():
        missing.append("QNX x86-64 raw image")
    return dict(status="ENVIRONMENT" if missing else "PLAN", missing=missing,
                reason="Missing local prerequisites." if missing else "Required names and image present. No guest boot or license test.",
                next="Load the licensed SDP environment and supply --disk on Linux. Offline replay needs only Python."
                     if missing else "Review the source, arguments and plan before authorizing a search.")


def destination(out, *excluded):
    require(out is not None, "Supply --out NEW_DIRECTORY, or use --list for read-only discovery.")
    require(not out.exists() and not out.is_symlink(), f"{out} already exists. Keep it and choose a new --out.")
    require(out.parent.is_dir() and not any(p.is_symlink() for p in out.absolute().parents),
            "Choose an existing regular parent directory without links.")
    for root in excluded:
        require(not out.resolve().is_relative_to(root.resolve()), "Keep --out outside the project and records.")
    # Test the filesystem before a long measurement. Never substitute a replacing rename.
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        src = Path(temp)/"probe"
        src.mkdir()
        try:
            discover.publish(src, Path(temp)/"published")
        except OSError as exc:
            raise ValueError("This filesystem refused atomic delivery. In WSL use a new directory under /tmp or your Linux home.") from exc


def original(path):
    require(path.exists() and not path.is_symlink(), f"Missing project or unsupported link at {path}. Check the path.")
    if path.is_dir():
        return path.resolve(), project.inventory(path)
    require(path.is_file() and path.suffix==".c" and path.stat().st_size <= 4*1024*1024,
            "Use a standalone .c file or a directory of sources and headers.")
    return path.resolve().parent, {project.path_ok(path.name):digest(path.read_bytes())}


def metadata(a):
    source, database = a.project, a.database
    if source.suffix == ".json" and not source.is_dir():
        require(not database, "Supply one compilation database.")
        database, source = source, a.root or source.parent
    else:
        require(not a.root, "Use --root only with a compilation database as the project argument.")
    root, files = original(source)
    require(not source.is_file() or not (database or a.link), "For build records, select the source directory.")
    sources = sorted(k for k in files if k.endswith(".c"))
    require(sources, "No .c sources found. Select the source root.")
    if not database and source.is_dir() and (root/"compile_commands.json").exists():
        database = root/"compile_commands.json"
    require(not (source.is_dir() and not database and (root/"CMakeLists.txt").exists()),
            "A CMake project needs its compilation database and explicit link map. See guide/import-project.md.")
    if database:
        rows = read(intake._small(database))
    else:
        rows = [dict(directory=".",file=k,arguments=["clang-17","-std=c11","-O2","-c",k]) for k in sources]
    require(type(rows) is list and 1<=len(rows)<=512, "Supply a supported compilation database.")
    records = [intake._compile(root,root,item,i) for i,item in enumerate(rows,1)]
    if a.link:
        links = read(intake._small(a.link))
        require(set(links)=={"version","targets"} and type(links["version"]) is int and links["version"]==1,
                "Supply a version 1 object target map. For archives use workflow.py import-project.")
        _,targets = intake._resolve(records,{},links["targets"])
    elif len(sources)==1 and not database:
        targets = {Path(sources[0]).stem:[1,"-lm"]}
    else:
        targets = {}
    assumptions = ["Reviewed compilation database" if database else "Default clang-17 -std=c11 -O2",
                   "Explicit link map" if a.link else "Single source plus libm" if targets else "No link order provided",
                   "Discovery also defines _XOPEN_SOURCE=700 and uses _QNX_SOURCE on QNX."]
    return source,root,files,records,targets,assumptions,database


def initialize(a):
    source,root,files,records,targets,assumptions,database = metadata(a)
    listing = dict(targets=targets,assumptions=assumptions,files=len(files),compilations=len(records),
                   units=[r[0] for r in records],execution="UNMEASURED")
    if not targets:
        return dict(listing,status="REVIEW",reason="Compilation records do not establish link order.",
                    next='Supply --link with your real order, for example {"version":1,"targets":{"tool":["main.c","parse.c","-lm"]}}.')
    if a.list:
        require(not a.out, "Use --list alone or omit it to create a profile.")
        return dict(listing,status="PLAN",next="Use init with --target NAME and --out PROFILE.")
    name = a.target if a.target else next(iter(targets)) if len(targets)==1 else None
    if name not in targets:
        return dict(listing,status="REVIEW",reason="Choose one of the listed targets.",
                    next="Retry with --target NAME. Use row:N or unique object names for alternate configurations.")
    order = targets[name]
    libs = ["m"] if order[-1]=="-lm" else []
    units = order[:-1] if libs else order
    require(all(type(i) is int for i in units), "For discovery use explicit objects followed by optional -lm.")
    db = []
    for i in units:
        row = records[i-1][0]
        require(row["directory"]=="." and row["recorded"][0]=="clang-17" and
                not any("$ROOT" in x for x in row["recorded"]), "Use root-relative clang-17 records for discovery.")
        db.append(dict(directory=".",file=row["file"],arguments=row["recorded"]))
    selected = [r["file"] for r in db]
    skip = {p.resolve() for p in [a.link,database,a.cases] if p}
    inventory = {k:v for k,v in files.items() if (not k.endswith(".c") or k in selected)
                 and (root/k).resolve() not in skip}
    build = dict(version=1,title=name,root="source",database=db,files=inventory,libraries=libs,link_order=selected)
    project.configuration(dict(build,selected={},rows=[]))
    channels = dict(kind=a.kind,input=a.input,output=a.output,argv=a.arg)
    cases = read(intake._small(a.cases)) if a.cases else [
        dict(input=i,expected=e,group="provided") for i,e in a.sample or []]
    require(type(cases) is list, "Supply a JSON array of examples.")
    if cases:
        protocol(channels,cases)
    profile = dict(listing,target=name,original=files,standalone=source.is_file(),
                   build_sha256=digest(pack(build)),
                   expected_origin="supplied file" if a.cases else "typed examples" if cases else "empty draft",
                   comparison=KINDS[a.kind],tolerance="None")
    destination(a.out,source)
    with tempfile.TemporaryDirectory(dir=a.out.parent) as scratch:
        tmp = Path(scratch)/"profile"
        tree = tmp/"source"
        tree.mkdir(parents=True)
        for k in inventory:
            dest = tree/k
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/k,dest)
        for path,item in (("build",build),("profile",profile),("io",channels),("cases",cases)):
            (tmp/(path+".json")).write_bytes(pack(item))
        (tmp/"CONTRACT.md").write_text(
            "# Review before running\n\n"+KINDS[a.kind]+" No tolerance is inferred.\n\n"
            "Edit cases.json with independent examples. Each row needs input, expected and group. "
            "Use a printable input line. The default exit is 0 and stderr is empty. "
            "Add exit and stderr explicitly for expected errors. For file output also check stdout. "
            "Include the required business decision in expected. Keep confirmation inputs separate.\n\n"
            "For example, a text echo program could use "
            '`[{"group":"control","input":"1.25","expected":"1.25"}]`. '
            "Review io.json, the target, compiler settings and source snapshot. "
            "Any original change calls for a new profile. This directory contains no approval.\n",encoding="utf8")
        require(project.inventory(tree)==inventory and original(source)[1]==files, "Project changed during import.")
        discover.publish(tmp,a.out)
    return dict(status="PLAN",reason="Isolated profile prepared. No program executed.",target=name,source_sha256=digest(pack(inventory)),
                targets=list(targets),source_files=len(files),snapshot_files=len(inventory),units=selected,
                assumptions=assumptions,cases=len(cases),contract=channels,comparison=KINDS[a.kind],
                next=("Add independent examples in cases.json. " if not cases else "")+
                     "Review CONTRACT.md, then "+COMMAND+"preview --profile "+shlex.quote(str(a.out))+" --out preview")


def snapshot(profile):
    receipt = read(profile/"profile.json")
    root, build = discover.inputs(profile/"build.json")
    require(build["root"]=="source" and not profile.is_symlink() and
            digest(pack(build))==receipt["build_sha256"] and project.inventory(root)==build["files"] and
            receipt["target"]==build["title"] and
            all(receipt["original"].get(k)==v for k,v in build["files"].items()),
            "Snapshot or target changed. Import again under a new name.")
    return receipt,build


def coverage(channels, rows, *, before_execution=False):
    """Explain the confirmation boundary without substituting a new decision rule."""
    try:
        _, complete = values(channels["kind"], rows)
    except OverflowError as exc:
        message = "An input exceeds finite binary64 range. Use a finite reference set for confirmation."
        if before_execution:
            raise ValueError(message) from exc
        return message
    except (ValueError, TypeError) as exc:
        return "Cannot classify a numeric field for confirmation. " + str(exc)
    if not complete:
        return ("Partial numeric coverage. Confirmation requires supported numeric lines, "
                "snapshot records or valid JSON. Other inputs may be inspected but prevent approval.")
    return "Complete real-field coverage. Confirmation still needs independent inputs."


def findings(data, parent):
    """Summarize verified rows for terminal readers. Never decide eligibility or approval here."""
    def counts(run, key):
        return {system:sum(r["correct"] for r in streams) for system,streams in run["parsed"][key].items()}

    def example(run, key, index):
        return dict(row=index+1,case=run["rows"][index],
                    streams={system:stream[index] for system,stream in run["parsed"][key].items()})

    key = "a"+str(data["winner"] or 0)
    row = next((i for i in range(len(data["rows"])) if any(
        not data["parsed"][arm][system][i]["correct"]
        for arm in ("a0", key) for system in ("qnx", "linux"))),None)
    run = parent or data
    trials = []
    for trial in run["table"]:
        wrong = trial["errors"]["qnx"] or trial["errors"]["linux"]
        trials.append(dict(trial,first_failure=example(run,"a"+str(trial["mask"]),wrong[0]-1) if wrong else None))
    return dict(status=data["status"],reason=data["reason"],seal=data["seal"],
                stage="confirmation" if parent else "selection",rows=len(data["rows"]),
                policy="V12 replay only" if data.get("legacy") else ("V13 replay only" if data.get("historical") else ("V14 replay only" if data.get("v14") else "V15")),
                overlap=data.get("overlap"),
                matches=dict(original=counts(data,"a0"),comparison=counts(data,key)),
                first_difference=dict(original=example(data,"a0",row),comparison=example(data,key,row))
                    if row is not None else None,
                selection=dict(scope=run["scope"],rows=len(run["rows"]),winner=run["winner"],
                               trials=trials,sites=run["sites"],removals=run["proof"],
                               explored=len(trials),possible=1<<len(run["sites"]),
                               untested=(1<<len(run["sites"]))-len(trials)),
                confirmation_removals=data["proof"] if parent else [],
                numbering="Rows start at 1. Site indexes start at 0. Trial numbers identify sets of edits.")


def handoff(folder, data):
    """Add instructions only to an already issued, freshly verified export."""
    require(data["status"]=="ACCEPT" and data["selection"] and data["winner"] and
            not data.get("legacy") and data.get("origin")=="fresh",
            "A fresh accepted confirmation is required for handoff.")
    files = project.inventory(folder/"approved")
    selected = data["builds"]["a"+str(data["winner"])]
    require(digest(pack(files))==selected["tree_sha256"], "Accepted source inventory changed.")
    for name,content in handoff_bytes(data,files).items():
        with (folder/name).open("xb") as stream:
            stream.write(content)


def handoff_bytes(data, files):
    selected = data["builds"]["a"+str(data["winner"])]
    instructions = [
        "# Rebuild the accepted source", "",
        "Keep approved/ intact. Make a separate clean working copy of that directory for each build. "
        "Run each block from inside its copy. These commands compile and link the application. "
        "They run no test inputs. Keep all project notices, exact.h and PVE-LICENSE (MIT).",
        "", "The exact tested source inventory and executable digests are in handoff.json. "
        "The original is in record/original. The unified proposal.patch covers token changes and include lines. "
        "The helper and license are supplied separately in approved/.",
        "", "Check decision.json, evidence.html and the independently retained seal before use. "
        "Keep the selection, confirmation and raw files together for replay. "
        "These checks cover the recorded inputs, platforms and build flags only.", ""]
    binaries = {}
    for system, title in (("linux","Linux x86-64 with Clang 17"),("qnx","QNX x86-64 with a licensed SDP 8 environment")):
        arm = selected["arms"][system]
        commands = [o["command"] for o in arm["objects"]]+[arm["link"]]
        binaries[system] = arm["binary_sha256"]
        instructions.extend(["## "+title,"","Run in a fresh copy and stop if a command fails.","","\x60\x60\x60sh","set -e",
                             *[shlex.join(cmd) for cmd in commands],"sha256sum application","\x60\x60\x60",
                             "", "Recorded application SHA-256 is \x60"+binaries[system]+"\x60.", ""])
    instructions.extend(["## Roll back","",
                         "Point your build at the unchanged original tree and use its original flags and link order. "
                         "The original commands are in Build records in evidence.html. Preserve both trees for review. "
                         "No in-place restoration or automatic deletion is needed.",
                         "Run each block from a clean copy of record/original, never from approved/.", ""])
    for system in ("linux","qnx"):
        arm = data["builds"]["a0"]["arms"][system]
        commands = [o["command"] for o in arm["objects"]]+[arm["link"]]
        instructions.extend(["### Original on "+system.upper(),"","```sh","set -e",
                             *[shlex.join(cmd) for cmd in commands],"sha256sum application","```",
                             "", "Original SHA-256 is `"+arm["binary_sha256"]+"`.", ""])
    return {"handoff.json":pack(dict(selection=data["selection"],confirmation=data["seal"],files=files,
                                      binary_sha256=binaries,patch_sha256=data["patch_sha256"])),
            "REBUILD.md":"\n".join(instructions).encode("utf8")}


def call_list(files):
    return [dict(path=f["path"],line=s.get("line"),call=s.get("token"),caller=s.get("caller"),
                 decision=s.get("decision"),reason=s.get("reason"))
            for f in files for s in f["sites"]]


@contextlib.contextmanager
def progress(action):
    if action not in ("search","confirm"):
        yield
        return
    start = time.monotonic()
    stop = threading.Event()
    def report():
        while not stop.wait(10):
            say(f"{action} · {time.monotonic()-start:.0f} seconds elapsed · Ctrl+C to stop")
    thread = threading.Thread(target=report,daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def process(a, interactive):
    if a.action in ("explain","verify-export"):
        from .inspection import inspect
        if a.action=="verify-export" and not (a.record/"approved").is_dir():
            raise ValueError("Missing approved/ under the selected record. A recorded example or a proposal has no export.")
        return inspect(a.record,a.expect_sha256,getattr(a,"mask",None),getattr(a,"row",None))
    if a.action=="init":
        return initialize(a)
    if a.action=="verify":
        receipt,build = snapshot(a.profile)
        require(a.project.is_file()==receipt["standalone"] and original(a.project)[1]==receipt["original"],
                "The original file set or content differs. Keep the current files and inspect the changes.")
        return dict(status="PLAN",reason="Original and snapshot match their saved SHA-256 inventories.",
                    source_sha256=digest(pack(build["files"])),original_files=len(receipt["original"]),snapshot_files=len(build["files"]),
                    next="Rebuild from the untouched original for rollback. This check compares files only.")
    if a.action=="check":
        return environment(a.disk)
    excluded = []
    if a.action in ("preview","search"):
        receipt,build = snapshot(a.profile)
        excluded.append(a.profile)
        if a.action=="preview" and not shutil.which("clang-17"):
            return dict(status="ENVIRONMENT",reason="Clang 17 is missing.",
                        next="Use a configured Linux host. The example runs without a compiler.")
        a.build,a.io,a.cases = [a.profile/(key+".json") for key in ("build","io","cases")]
        a.mode,a.plan = "discover",a.action=="preview"
        if a.plan:
            a.execute_reviewed = False
        require(read(a.cases),"The draft is empty. Add independent examples to cases.json as shown in CONTRACT.md.")
    elif a.action=="confirm":
        a.mode = "confirm"
        excluded.append(a.record)
        a.io = a.record/"record/io.json"
    else:
        a.mode,a.example,a.expect_sha256 = "proof",False,None
        excluded.extend([project.ROOT/"examples",project.ROOT/"portlab"])
    out = a.out
    destination(out,*excluded)
    if a.action!="example":
        channels,rows = read(a.io),read(a.cases)
        protocol(channels,rows)
        report = coverage(channels,rows,before_execution=a.action in ("search","confirm"))
        say(json.dumps(dict(comparison=KINDS[channels["kind"]],tolerance="none",channels=channels,
                            cases=len(rows),first=rows[0],default_exit=0,default_stderr="",
                            numeric_coverage=report),ensure_ascii=True))
    if a.action in ("search","confirm"):
        check = environment(a.disk)
        if check["missing"]:
            return check
        say("Run this reviewed program and its variants as your Linux user and in a disposable QNX guest. "
            "Use trusted sources and inputs only. Ctrl+C stops the run. Retry with a new directory.")
        if interactive:
            a.execute_reviewed = ask("Type RUN to authorize this operation")=="RUN"
        require(a.execute_reviewed,"Execution withheld. Review the profile and supply --execute-reviewed only for trusted code.")
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        a.out = Path(temp)/"result"
        if a.action=="example":
            a.record = discover.restore_example(Path(temp)/"capture")
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer), progress(a.action):
            code = discover.run(a)
        result = json.loads(buffer.getvalue())
        require(code==discover.CODES[result["status"]],"The operation and its exit status disagree.")
        if not a.out.exists():
            if a.action=="preview" and "proven calls" in result.get("reason",""):
                files = discover.b.inspect(a.profile/"source",build)
                result.update(call_decisions=call_list(files),
                              next="Inspect each binding. Resolve mutable or ambiguous targets and import again.")
            return result
        if a.action=="preview":
            plan = read(a.out/"plan.json")
            calls = call_list(plan["files"])
            result.update(source_sha256=digest(pack(build["files"])),capacity=plan["capacity"],target=build["title"],total_files=len(build["files"]),units=len(plan["files"]),
                          eligible=plan["calls"],call_decisions=calls,
                          initial_variants=len(plan["masks"]),maximum_variants=plan["maximum_variants"],
                          target_measurement="UNMEASURED",numeric_coverage=report,
                          next="Inspect plan.json and preview.patch. A refused site may coexist with eligible calls. "
                               "Resolve ambiguity before approval. Use check --disk IMAGE before search.")
        else:
            data,parent = discover.verify(a.record if a.action=="example" else a.out,result["seal"])
            summary = findings(data,parent)
            data["origin"] = summary["origin"] = result.get("origin","recorded capture")
            (a.out/"findings.json").write_bytes(pack(summary))
            result.update(matches=summary["matches"],first_difference=summary["first_difference"],
                          policy_label=summary["policy"],stage=summary["stage"],
                          report=str(out/"evidence.html"),next="Inspect evidence.html, findings.json and decision.json.")
            if a.action=="example":
                result["next"] += " Recorded evidence only. Replay never exports code."
            if a.action=="search" and result["status"]=="PROPOSED":
                result["next"] = ("Retain the seal separately. Use new disjoint cases with "+COMMAND+
                                  "confirm --record "+shlex.quote(str(out))+" --expect-sha256 "+data["seal"]+
                                  " --cases NEW.json --disk IMAGE --execute-reviewed --out checked")
            if a.action=="confirm" and result["status"]=="ACCEPT":
                handoff(a.out,data)
                result["next"] = "Read REBUILD.md and check handoff.json before using the separate approved tree."
        if a.action in ("preview","search"):
            require(snapshot(a.profile)==(receipt,build), "Profile changed. Import and inspect again.")
        discover.publish(a.out,out)
        return result


def main(argv=None):
    started = time.monotonic()
    cli = parser()
    argv = sys.argv[1:] if argv is None else argv
    action = "guide"
    try:
        require(sys.version_info >= (3,11),"Use Python 3.11 or newer.")
        require(Path.cwd().resolve()==project.ROOT.resolve(), "Run from the extracted folder containing workflow.py.")
        a = parse(cli, argv) if argv else wizard(cli)
        action = a.action
        result = process(a, not argv)
    except (EOFError, KeyboardInterrupt):
        result = dict(status="REVIEW",reason="Stopped before completion.",
                      next="Inspect existing outputs and retry with a fresh directory.")
    except OverflowError:
        result = dict(status="REVIEW",reason="A value exceeds the supported numeric range.",
                      next="Review the input and expected values. Use finite binary64 data for numeric comparisons.")
    except (OSError,ValueError,RuntimeError,IndexError,KeyError,TypeError,AttributeError,
            subprocess.SubprocessError) as exc:
        result = dict(status="REVIEW",reason=str(exc),
                      next="Check the paths and contract. Retry with an unused output name. Run "+COMMAND+action+
                           " --help." if action!="guide" else "Run "+COMMAND+"--help.")
        if action in ("verify", "verify-export", "explain"):
            recovery = {
                "verify": "Keep your edits. Compare the original with the imported snapshot before using it again.",
                "verify-export": "Use the complete directory from a successful confirm and its separately retained seal digest. For recorded rows use "+COMMAND+"explain --help.",
                "explain": "Choose a measured mask and a row starting at 1 in the same record.",
            }
            result["next"] = recovery[action]+" Run "+COMMAND+action+" --help."
    if "approval_issued" not in result:
        from .inspection import envelope
        result={**envelope(result,action),**result}
    result.update(action=action,elapsed_seconds=round(time.monotonic()-started,3))
    print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    return discover.CODES[result["status"]]


if __name__=="__main__":
    raise SystemExit(main())
