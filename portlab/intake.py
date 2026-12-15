"""Import reviewed POSIX C records. Never run project build commands or applications."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
from copy import deepcopy
import subprocess
import tempfile
import time

from . import bindings, multisite, project
from .field import pack, read, require
from .numeric_trial import tree_nodes
from .target import digest

_COMPILERS = {"cc", "gcc", "clang", "clang-17"}
_DIALECT = re.compile(r"-std=(?:c|gnu)(?:99|11|17)")
_COMMON = re.compile(r"(?:-O[0-3sgz]|-g[0-3]?|-fPIC|-fpic|-fPIE|-fpie|-Wall|-Wextra|-Werror|-Wpedantic|-pedantic|-Wno-unused-parameter)")
_DEFINE = re.compile(r"[A-Za-z_]\w*(?:=[+-]?[A-Za-z_0-9.]+)?", re.ASCII)
_PATH = re.compile(r"[A-Za-z0-9_./ +()-]{1,1024}", re.ASCII)
_HEADER = re.compile(rb'# \d+ "([^"]+)"((?: \d+)*)')
_LIMIT = 8 << 20


def add_cli(cmds):
    parser = cmds.add_parser("import-project", help="inspect reviewed C records and link a temporary host build")
    parser.add_argument("--root", type=Path, required=True, help="common parent of sources, headers and build directories")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--database", type=Path, help="compile_commands.json")
    source.add_argument("--make-log", type=Path, help="reviewed cc/ar records from one working directory")
    source.add_argument("--cmake", type=Path, help="existing CMake build with compile_commands.json and link.txt files")
    parser.add_argument("--base", type=Path, help="directory for relative directory fields or Make records (default root)")
    parser.add_argument("--link", type=Path, help="explicit version 1 target map for --database")
    parser.add_argument("--target", help="exact target name from the target map or recorded linker -o")
    parser.add_argument("--list", action="store_true", help="normalize and list records without invoking a compiler")
    parser.add_argument("--out", type=Path, required=True, help="new JSON report outside the source tree")
    parser.add_argument("--qnx-link", action="store_true", help="also cross-link the selected target with QNX SDP 8 (no execution)")
    parser.add_argument("--linked", action="store_true", help="prove simple cross-unit providers within the selected target")
    parser.add_argument("--refresh", action="store_true", help="inspect again on a blank input line, q or EOF to finish")
    parser.add_argument("--contract", type=Path, help="optional selection-free discovery input beside a compatible C11 project")


def _inside(root, base, token, kind=None):
    require(isinstance(token, str), "Expected a path.")
    spelling = token
    if os.name == "nt" and Path(token).is_absolute():
        spelling = Path(token).as_posix()
        require(re.match(r"^[A-Za-z]:/", spelling), "Use a local drive for Windows records.")
        spelling = spelling[2:]
    require(_PATH.fullmatch(spelling) and not token.startswith(("-", "+")),
            "Expected a plain POSIX path inside the reviewed tree.")
    path = base / token
    # Check even the components preceding '..'. Do not follow an intermediate symlink.
    require(path.is_relative_to(root), "Path outside project. Use a common root for source and build.")
    current = root
    for part in path.relative_to(root).parts:
        current = current.parent if part == ".." else current / part
        require(current.is_relative_to(root) and not current.is_symlink(), "Path or symlink leaves the reviewed tree.")
    if kind == "file":
        require(current.is_file() and current.stat().st_size <= _LIMIT, "Missing, oversized or nonregular source or header.")
    if kind == "dir":
        require(current.is_dir(), "Missing working or include directory.")
    return current.relative_to(root).as_posix()


def _small(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= _LIMIT, "Check the reviewed metadata file.")
    return path


def _split(line):
    require(isinstance(line, str) and not re.search(r"[\n\r;&|$<>\x60*!?~#\\]", line),
            "Use one plain quoted command per record. Shell expressions are unsupported.")
    return shlex.split(line, posix=True)


def _tool(argv):
    require(isinstance(argv, list) and 2 <= len(argv) <= 1024 and
            all(isinstance(a,str) and 0 < len(a) <= 2048 and not a.startswith("@") for a in argv),
            "Check compiler arguments. Response files are unsupported.")
    name = Path(argv[0]).name
    require(name in _COMPILERS | {"ar", "ranlib"} and (argv[0] == name or
            argv[0].startswith("/") and _PATH.fullmatch(argv[0])), "Unsupported build tool. Supply reviewed cc/ar records.")
    return name


def _option(args, i):
    a = args[i]
    for op in ("-isystem", "-iquote", "-include", "-I", "-D", "-U", "-o"):
        if a == op:
            require(i+1 < len(args), "Expected a value after "+op)
            return op, args[i+1], i+2
        if a.startswith(op) and op != "-include":
            return op, a[len(op):], i+1
    return a, None, i+1


def _compile(root, base, row, number):
    required = {"directory", "file"}
    require(type(row) is dict and (set(row)-{"output"}) in (required|{"arguments"},required|{"command"}),
            "Provide directory, file, one of arguments or command, and optional output.")
    folder = _inside(root, base, row["directory"], "dir")
    cwd = root/folder
    file = _inside(root, cwd, row["file"], "file")
    require(file.endswith(".c"), "Only C translation units are supported.")
    args = row["arguments"] if "arguments" in row else _split(row["command"])
    compiler = _tool(args)
    require(compiler in _COMPILERS and args.count("-c") == 1, "Expected one C compilation with -c.")
    flags, normalized = [], []
    dependencies = {}
    output = source = None
    i = 1
    while i < len(args):
        start = i
        op, value, i = _option(args, i)
        if op == "-o":
            require(output is None, "Duplicate object output.")
            output = _inside(root, cwd, value)
            continue
        if op == "-c":
            continue
        if op in ("-MD", "-MMD", "-MP", "-MF", "-MT"):
            # These flags only request Make dependency data. Retain the recipe
            # but never let inspection create or replace a project depfile.
            require(op not in dependencies, "Repeated Make dependency option.")
            if op in ("-MF", "-MT"):
                require(i < len(args), "Missing Make dependency path.")
                dependencies[op] = _inside(root, cwd, args[i])
                i += 1
            else:
                dependencies[op] = True
            continue
        if op in ("-I", "-iquote", "-isystem", "-include"):
            name = _inside(root,cwd,value,"file" if op == "-include" else "dir")
            require(op != "-include" or name.endswith(".h"), "Use an explicit project .h forced include.")
            normalized += [op, name]
        elif op in ("-D", "-U"):
            require(_DEFINE.fullmatch(value) and (op == "-D" or "=" not in value)
                    and not value.startswith(("pve_", "PVE_")), "Use a simple macro name or literal. PVE names are reserved.")
            normalized.append(op+value)
        elif _DIALECT.fullmatch(op) or _COMMON.fullmatch(op):
            normalized.append(op)
        elif op.endswith(".c") and not op.startswith("-"):
            require(source is None and _inside(root,cwd,op,"file") == file, "The compiler source differs from file.")
            source = op
            continue
        else:
            raise ValueError("Unsupported compile option or extra input at argument "+str(start)+". Review the original recipe.")
        flags += args[start:i]
    require(source is not None, "Compilation is missing its C source.")
    output = output or _inside(root,cwd,Path(file).stem+".o")
    require(output.endswith(".o") and ("output" not in row or _inside(root,cwd,row["output"])==output),
            "Object output and compilation metadata disagree.")
    if dependencies:
        require(len({"-MD", "-MMD"} & dependencies.keys()) == 1
                and dependencies.get("-MT", output) == output
                and dependencies.get("-MF", output+".d") in (output+".d", output[:-2]+".d"),
                "Use -MD or -MMD with this object's own optional -MT and .d file.")
    def mask(text):
        return text.replace(str(root),"$ROOT").replace(root.as_posix(),"$ROOT")
    record = {"number":number,"directory":folder,"file":file,"output":output,
              "format":"arguments" if "arguments" in row else "command",
              "recorded":[compiler,*map(mask,args[1:])], "normalized":normalized}
    return record, flags, source


def _make_frame(root, text):
    """Recognize one complete GNU Make -C transcript in the C locale."""
    lines = text.splitlines()
    first = re.fullmatch(r"make: Entering directory '(/[^']+)'", lines[0]) if lines else None
    if first is None:
        return None, text
    require(lines[-1] == "make: Leaving directory '" + first[1] + "'",
            "The Make transcript has no matching final working directory.")
    folder = root / _inside(root, root, first[1], "dir")
    return folder, "\n".join(lines[1:-1])


def _records(root, cwd, text, cmake=False):
    """Read a transcript as data. No shell, project Makefile or CMake invocation."""
    rows, archives, targets = [], {}, {}
    commands = text.splitlines()
    require(len(commands)<=4096,"Too many command records.")
    for line in commands:
        if not line.strip():
            continue
        argv = _split(line)
        tool = _tool(argv)
        if tool=="ranlib":
            require(len(argv)==2 and _inside(root,cwd,argv[1]) in archives, "Unknown ranlib archive.")
            continue
        if tool=="ar":
            require(len(argv)>=4 and argv[1] in ("rcs","qc","crs","-rcs"), "Expected a plain static archive record.")
            name = _inside(root,cwd,argv[2])
            require(name.endswith(".a") and name not in archives,"Repeated or invalid archive.")
            archives[name] = [_inside(root,cwd,v) for v in argv[3:]]
        elif "-c" in argv:
            files = [a for a in argv[1:] if a.endswith(".c") and not a.startswith("-")]
            require(not cmake and len(files)==1,"Expected one .c input in a Make compilation.")
            rows.append({"directory":str(cwd),"file":files[0],"arguments":argv})
        else:
            order, output, dependency = [], None, None
            i=1
            while i < len(argv):
                op, value, i = _option(argv,i)
                if op=="-o":
                    require(output is None,"Repeated link output.")
                    output = _inside(root,cwd,value)
                elif cmake and op == "-Xlinker":
                    # CMake 3.31 Unix Makefiles can request an auxiliary linker depfile.
                    # Never forward this output path to a compiler on the reviewed tree.
                    require(dependency is None and i < len(argv) and re.fullmatch(
                        r"--dependency-file=CMakeFiles/[A-Za-z0-9_.+-]+\.dir/link\.d", argv[i]),
                        "Expected one CMake linker dependency file. Review other linker flags.")
                    dependency = argv[i]
                    i += 1
                elif op=="-lm" or _COMMON.fullmatch(op) or _DIALECT.fullmatch(op):
                    order.append(op)
                elif op=="-D" and _DEFINE.fullmatch(value):
                    order.append(op+value)
                elif op.endswith((".o",".a")):
                    order.append(_inside(root,cwd,op))
                else:
                    raise ValueError("Unsupported link argument. Review the recorded link line.")
            require(output and output not in targets, "Supply one unique -o output per recorded target.")
            require(dependency is None or dependency ==
                    f"--dependency-file=CMakeFiles/{Path(output).name}.dir/link.d",
                    "CMake dependency record and executable target differ.")
            targets[output] = order
    return rows, archives, targets


def _load(root, base, args):
    if args.database:
        rows = read(_small(args.database))
        if not args.link:
            require(args.list,"No link order in a compilation database. Supply --link or use --list.")
            return rows, {}, {}
        link = read(_small(args.link))
        require(type(link) is dict and set(link) in ({"version","targets"},{"version","targets","archives"})
                and type(link["version"]) is int and link["version"]==1, "Expected a version 1 target map.")
        return rows, link.get("archives",{}), link["targets"]
    require(not args.link, "--link is only used with --database.")
    if args.make_log:
        folder, text = _make_frame(root, _small(args.make_log).read_text(encoding="utf-8"))
        require(folder is None or not args.base or folder == base,
                "The Make working directory conflicts with --base.")
        return _records(root, folder or base, text)
    build = root/_inside(root,root,str(args.cmake.absolute()),"dir")
    rows = read(_small(build/"compile_commands.json"))
    require(type(rows) is list and 1 <= len(rows) <= 512, "Expected 1–512 CMake compilations.")
    folders = {build}
    for row in rows:
        require(type(row) is dict and "directory" in row, "Missing CMake compilation directory.")
        folder = root / _inside(root, base, row["directory"], "dir")
        require(folder.is_relative_to(build), "CMake working directory outside the selected build.")
        folders.add(folder)
        if "output" in row:
            # Unix Makefiles records output from the top build directory.
            # The actual -o argument is relative to the compile working directory.
            # _compile still requires both identities to agree.
            row["output"] = str(root / _inside(root, build, row["output"]))
    archives, targets = {}, {}
    count = size = 0
    for folder in sorted(folders):
        # Only inspect the recorded working directories, never arbitrary
        # parallel build trees below the CMake root.
        metadata = folder / "CMakeFiles"
        if not metadata.exists():
            continue
        _inside(root, root, str(metadata), "dir")
        for path in sorted(metadata.glob("*.dir/link.txt")):
            file = _small(root / _inside(root, root, str(path), "file"))
            count += 1
            size += file.stat().st_size
            require(count <= 128 and size <= _LIMIT, "CMake link metadata too large.")
            _, libs, programs = _records(root, folder, file.read_text(encoding="utf-8"), cmake=True)
            require(not (libs.keys() & archives.keys() or programs.keys() & targets.keys()),
                    "Repeated CMake output. Check the selected build tree.")
            archives.update(libs)
            targets.update(programs)
    require(count, "Expected CMakeFiles/*.dir/link.txt. Otherwise supply --database and --link.")
    return rows, archives, targets


def _resolve(records,archives,targets):
    require(type(archives) is dict and type(targets) is dict and len(archives)+len(targets)<=256,
            "Expected named targets and static archives.")
    by_name = {}
    for entry,_,_ in records:
        for name in (entry["output"],entry["file"],"row:"+str(entry["number"])):
            by_name.setdefault(name,[]).append(entry["number"])
    def index(name):
        require(type(name) is str and len(by_name.get(name,[]))==1,
                "Unknown or ambiguous unit. Name its unique output or use row:N from --list.")
        return by_name[name][0]
    def validate(name,items):
        require(_PATH.fullmatch(name) and ".." not in name.split("/") and not name.startswith(("-","/"))
                and type(items) is list and 0<len(items)<=2048 and all(type(i) is str for i in items),
                "Supply a plain target name and ordered nonempty input list.")
    expanded = {}
    for name,items in archives.items():
        validate(name,items)
        require(name.endswith(".a"),"Only local archives rebuilt from project objects are accepted.")
        expanded[name] = [index(i) for i in items]
    links = {}
    for name,items in targets.items():
        validate(name,items)
        actual = []
        for item in items:
            if item in archives or item=="-lm" or _COMMON.fullmatch(item) or _DIALECT.fullmatch(item) or (
                    item.startswith("-D") and _DEFINE.fullmatch(item[2:])):
                actual.append(item)
            else:
                actual.append(index(item))
        require(any(type(item) is int for item in actual),"A target requires an explicit entry object.")
        links[name] = actual
    return expanded, links


def _invoke(cmd,cwd):
    result=subprocess.run(cmd,cwd=cwd,timeout=90,capture_output=True)
    if result.returncode:
        reason=next((s for s in result.stderr.decode(errors="replace").splitlines() if "error:" in s), "Check flags or missing dependencies.")
        raise ValueError("Host inspection failed. "+reason[:300])
    return result.stdout


def _context(root, recipe):
    entry,flags,source=recipe
    cwd=root/entry["directory"]
    raw=(root/entry["file"]).read_bytes()
    pre=_invoke(["clang-17",*flags,"-E","-dD",source],cwd)
    headers=set()
    active=[]
    local=False
    for line in pre.splitlines():
        mark=_HEADER.fullmatch(line)
        if not mark:
            if local and line.strip():
                active.append(line)
            continue
        token=mark[1].decode()
        local=False
        if token.startswith("<"):
            continue
        path=Path(os.path.abspath(cwd/token))
        if not path.is_relative_to(root):
            require(b"3" in mark[2].split(),"Untracked header outside the project. Review include paths.")
            continue
        name=_inside(root,cwd,token,"file")
        if name!=entry["file"]:
            headers.add(name)
        local=True
    deps = {name:digest((root/name).read_bytes()) for name in sorted(headers)}
    return raw, digest(pre), deps, b"\n".join(active)


def check_symbols(ast):
    # A sibling can replace the library symbol without ever using its C name.
    # Stop before offering any other unit's direct or linked calls for trial.
    for node in ast["inner"]:
        if node.get("kind") not in ("FunctionDecl", "VarDecl"):
            continue
        if node.get("mangledName", node.get("name")) == "strtod":
            require(node.get("name") == "strtod" and node["kind"] == "FunctionDecl"
                    and not any(n.get("kind") in ("AliasAttr", "IFuncAttr", "CompoundStmt") for n in node.get("inner", [])),
                    "The link redirects the strtod symbol. Check local definitions, aliases and assembly names.")


def check_project_symbols(base, plan, units):
    """Check each original host recipe, including declarations enabled only at -O2."""
    require(project.inventory(base) == plan["files"], "The reviewed project has changed.")
    commands, _ = project.commands("linux_native", units, plan)
    for cmd in commands:
        # Keep the exact working directory, definitions and include order.
        # Check both the analysis context and the optimized link context.
        for flags in (cmd[1:-4], [opt for opt in cmd[1:-4] if opt != "-O2"]):
            ast = json.loads(_invoke([cmd[0], *flags, "-Xclang", "-ast-dump=json",
                                      "-fsyntax-only", cmd[-3]], base))
            check_symbols(ast)
    require(project.inventory(base) == plan["files"], "Source or headers changed during symbol checks.")


def _inspect(root, recipe, context=None, linked=False):
    entry,flags,source=recipe
    cwd=root/entry["directory"]
    raw,_,headers,active=context or _context(root,recipe)
    ast=json.loads(_invoke(["clang-17",*flags,"-Werror=incompatible-pointer-types",
                            "-Werror=incompatible-pointer-types-discards-qualifiers",
                            "-Xclang","-ast-dump=json","-fsyntax-only",source],cwd))
    check_symbols(ast)
    report=bindings.classify(ast,raw,multisite._classify(ast,raw),active)
    calls=sum(1 for n in tree_nodes(ast) if n.get("kind")=="CallExpr"
              and "includedFrom" not in n["range"]["begin"].get("expansionLoc",n["range"]["begin"]))
    require(not report["declares_strtod_body"], "The link contains a local strtod definition. Inspect all bindings.")
    require((root/entry["file"]).read_bytes()==raw,"Source changed while scanning.")
    summary={}
    if linked:
        from .linked import summarize
        summary["link_summary"]=summarize(ast, raw, report)
    return {**entry,**summary,"sha256":digest(raw),"headers":sorted(headers),"calls":calls,
            "sites":report["sites"],"eligible":report["eligible"],"header_references":report["header_references"]}


def _units(order,archives):
    return [i for item in order for i in (archives[item] if item in archives else [item] if type(item) is int else [])]


def _build(root, records, archives, order, temp, system="linux", metrics=None, reuse=None):
    require(system in ("linux", "qnx"), "Choose Linux or QNX.")
    compiler = project.compiler(system)
    archive = "ar" if system=="linux" else "ntox86_64-ar"
    start = time.monotonic()
    indexes = _units(order,archives)
    objects={}
    inputs={}
    commands=[]
    for i in sorted(set(indexes)):
        row,flags,source=records[i-1]
        name="obj-"+str(i)+".o"
        cmd=[*compiler,*flags,"-c",source,"-o",str(temp/name)]
        # Reuse is confined to this inspection process. Target objects and
        # archives are always rebuilt. The linker sees the original order.
        if reuse is None or system!="linux":
            _invoke(cmd,root/row["directory"])
        else:
            old,new,keys=reuse
            cache_key=("host-object",keys[i])
            cached=old.get(cache_key)
            if cached is not None:
                content,checksum=cached
                require(digest(content)==checksum,"Cached object changed. Restart the inspection.")
                with (temp/name).open("xb") as f:
                    f.write(content)
                metrics["object_hits"].append(i)
            else:
                _invoke(cmd,root/row["directory"])
                metrics["object_builds"].append(i)
                content=(temp/name).read_bytes()
                checksum=digest(content)
            # Hard memory ceiling. A miss only affects the next compilation.
            if metrics["retained_bytes"]+len(content)<=64<<20:
                new[cache_key]=content,checksum
                metrics["retained_bytes"]+=len(content)
        commands.append({"directory":row["directory"],"argv":[
            token.replace(str(temp),"$BUILD").replace(str(root),"$ROOT") for token in cmd]})
        objects[i]=name
        inputs[name]=digest((temp/name).read_bytes())
    for item in order:
        if item in archives and item not in objects:
            name="lib"+str(len(objects))+".a"
            # SDP 8 ar otherwise records the current mtime and local owner in each member.
            cmd=[archive,"rcsD" if system=="qnx" else "rcs",name,*[objects[i] for i in archives[item]]]
            _invoke(cmd,temp)
            commands.append({"directory":"$BUILD","argv":cmd})
            objects[item]=name
            inputs[name]=digest((temp/name).read_bytes())
    name = "host-program" if system=="linux" else "qnx-program"
    command=[*compiler,*[objects.get(i,i) for i in order],"-o",name]
    linked = time.monotonic()
    _invoke(command,temp)
    if metrics is not None:
        metrics[system+"_objects_and_archives_s"]=round(linked-start,6)
        metrics[system+"_relink_s"]=round(time.monotonic()-linked,6)
    field="host_binary_sha256" if system=="linux" else "qnx_binary_sha256"
    return dict(inputs=inputs,commands=commands,link=command,exit=0,**{field:digest((temp/name).read_bytes())})


def _bridge(root, records, order, title):
    """No substitutions for unknown options. Validate against the original application contract."""
    libraries=["m"] if order[-1]=="-lm" else []
    indexes=order[:-1] if libraries else order
    require(all(type(i) is int for i in indexes),"Discovery requires explicit objects followed by optional -lm.")
    db=[]
    for index in indexes:
        row=records[index-1][0]
        require(row["directory"]=="." and row["recorded"][0]=="clang-17" and
                not any("$ROOT" in a for a in row["recorded"]), "Discovery requires root-relative clang-17 compilation.")
        db.append(dict(directory=".",file=row["file"],arguments=row["recorded"]))
    plan={"version":1,"root":root.name,"title":title,"database":db,"files":project.inventory(root),
          "libraries":libraries,"link_order":[r["file"] for r in db]}
    project.configuration(dict(plan,selected={},rows=[]))
    return plan


def _output(path,root):
    require(path.parent.is_dir() and not path.exists() and not path.is_symlink()
            and not any(p.is_symlink() for p in path.absolute().parents)
            and not path.resolve().is_relative_to(root), "Choose a new report path outside the source tree without links.")


class InspectionSession:
    """Process-private ASTs and Linux objects. Recheck every recipe and preprocessor input on each refresh.

    Never deserialize decisions, objects or binaries from a different process. On any error,
    including a failed compile or link, discard the entire uncommitted pass.
    """
    def __init__(self):
        self._previous = {}

    def inspect(self, args):
        pending = {}
        try:
            status = _run(args, self._previous, pending)
        except BaseException:
            self._previous = {}
            raise
        self._previous = pending
        return status


def run(args):
    session = InspectionSession()
    require(not (args.list and (args.qnx_link or args.refresh)), "Listing never compiles or refreshes.")
    require(not (args.contract and args.refresh), "Write a new contract only after the final inspection.")
    status = session.inspect(args)
    if args.refresh:
        print("Blank line to recheck all inputs and relink. Enter q to finish.", flush=True)
        for number, line in enumerate(sys.stdin, 2):
            if line.strip()=="q":
                break
            require(not line.strip(), "Expected a blank line or q.")
            path=args.out.with_name(f"{args.out.stem}.{number}{args.out.suffix}")
            status=session.inspect(argparse.Namespace(**{**vars(args),"out":path}))
            print("Saved", path, flush=True)
    return status


def _compiler_identity():
    path=shutil.which("clang-17")
    require(path, "Install or select Clang 17 before inspecting a C project.")
    return digest(Path(path).resolve().read_bytes())


def _input_key(root, recipe, context, compiler):
    raw,pre,deps,_=context
    return digest(pack([str(root),recipe,compiler,digest(raw),pre,deps]))


def _keys(root,recipe,context,compiler,linked):
    # Include the exact host triple, environment, working directory and
    # PVE helper revision. Do not serialize the environment in reports.
    identity = _input_key(root,recipe,context,compiler)
    return digest(pack([identity,linked]))


def _run(args, previous, pending):
    start=time.monotonic()
    require(args.root.is_dir() and not args.root.is_symlink(), "Choose a regular project directory.")
    root=args.root.resolve()
    _output(args.out,root)
    if args.contract:
        _output(args.contract,root)
        require(not args.list and args.contract.parent.resolve()==root.parent and args.contract.resolve()!=args.out.resolve(),
                "Write the separate discovery contract next to the source folder.")
    base=root/_inside(root,root,str(args.base.absolute()),"dir") if args.base else root
    rows,archives,targets=_load(root,base,args)
    require(type(rows) is list and 1<=len(rows)<=512, "Expected 1–512 recorded compilations.")
    records=[_compile(root,base,r,i) for i,r in enumerate(rows,1)]
    grouped,links=_resolve(records,archives,targets)
    report={"version":1,"source":"make" if args.make_log else "cmake" if args.cmake else "database",
            "targets":links,"archives":grouped,"units":[r[0] for r in records],
            "decision":"LISTED","compiler":"none","execution":"UNMEASURED"}
    contract=None
    if not args.list:
        require(args.target in links, "Choose a recorded --target name. Use --list to see available targets.")
        if args.contract:
            contract=_bridge(root,records,links[args.target],args.target)
        units=[]
        impact={}
        files={}
        metrics={"preprocessing_s":0.0,"analysis_s":0.0,"reparsed":[],"reused":[]}
        compiler = _compiler_identity()
        linked=bool(getattr(args,"linked",False))
        def host_state():
            return digest(pack([str(Path(shutil.which("clang-17")).resolve()),
                digest(_invoke(["clang-17","-dumpmachine"],root)),
                digest((Path(__file__).resolve().parents[1]/"qualification/exact.h").read_bytes()),
                sorted(os.environ.items())]))
        state=host_state()
        metrics.update(object_hits=[],object_builds=[],retained_bytes=0)
        keys={}
        for index,recipe in enumerate(records,1):
            begin=time.monotonic()
            context=_context(root,recipe)
            key=_keys(root,recipe,context,compiler,linked)
            keys[index]=digest(pack([key,state]))
            parsed=time.monotonic()
            metrics["preprocessing_s"]+=parsed-begin
            if key in previous:
                unit=deepcopy(previous[key])
                metrics["reused"].append(index)
            else:
                unit=_inspect(root,recipe,context,linked)
                metrics["reparsed"].append(index)
            pending[key]=deepcopy(unit)
            metrics["analysis_s"]+=time.monotonic()-parsed
            unit["targets"]=sorted(k for k,order in links.items() if index in _units(order,grouped))
            units.append(unit)
            for name in [unit["file"],*unit["headers"]]:
                value=unit["sha256"] if name==unit["file"] else context[2][name]
                require(files.setdefault(name,value)==value, "A shared project file changed during inspection.")
                impact.setdefault(name,set()).update(unit["targets"])
        require(len(files)<=8192,"Too many project dependencies.")
        with tempfile.TemporaryDirectory() as scratch:
            build=_build(root,records,grouped,links[args.target],Path(scratch),metrics=metrics,
                         reuse=(previous,pending,keys))
        if linked:
            from .linked import resolve
            report["linked"]=resolve(units,_units(links[args.target],grouped),args.target)
        if args.qnx_link:
            with tempfile.TemporaryDirectory() as scratch:
                report["cross_link"]=_build(root,records,grouped,links[args.target],Path(scratch),"qnx",metrics)
                report["cross_link"]["analysis"]="Host AST only. Verify active source and behavior on the target."
        validation=time.monotonic()
        require(_load(root,base,args)==(rows,archives,targets),"Build metadata changed during inspection.")
        require(_compiler_identity()==compiler and host_state()==state, "Clang changed during inspection.")
        for recipe in records:
            key=_keys(root,recipe,_context(root,recipe),compiler,linked)
            require(key in pending,"Active inputs changed during the build. Refresh the project.")
        metrics["revalidation_s"]=round(time.monotonic()-validation,6)
        report.update(refresh=metrics, compiler_sha256=compiler)
        require(all(digest((root/n).read_bytes())==h for n,h in files.items()),"Project changed during the host build.")
        if contract is not None:
            require(project.inventory(root)==contract["files"],"Source inventory changed.")
            report["discovery_profile"]="C11 -O2 -D_XOPEN_SOURCE=700. QNX also defines _QNX_SOURCE. Reinspect on both systems."
        report.update(units=units,files=files,affected_targets={k:sorted(v) for k,v in impact.items()},
                      target=args.target,build=build,decision="HOST_LINKED",compiler="clang-17",
                      totals=dict(files=len(files),records=len(units),linked_units=len(set(_units(links[args.target],grouped))),
                      calls=sum(u["calls"] for u in units),sites=sum(len(u["sites"]) for u in units),
                      eligible=sum(len(u["eligible"]) for u in units)))
    report["elapsed_seconds"]=round(time.monotonic()-start,6)
    with args.out.open("xb") as dest:
        dest.write(pack(report))
    if contract is not None:
        with args.contract.open("xb") as dest:
            dest.write(pack(contract))
    print(report["decision"],"|",len(records),"records | targets",", ".join(links) or "not supplied")
    return 0
