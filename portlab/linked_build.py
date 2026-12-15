"""Measure a small reviewed linked C program using its actual build records.

The importer never executes Makefiles. This command requires a separate execution
opt-in, two different stdin contracts and an existing QNX SDK and guest image.
It supports one consumer source, a unique external provider and one sibling
target distinguished by an explicit integer compile definition.
"""
import argparse
import codecs
import difflib
from fractions import Fraction
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import intake, linked, project, target
from .build import ROOT
from .contract import DECIMAL, word
from .discovery_build import trace_func
from .discovery_io import TRACE
from .discover import publish
from .field import pack, read, require
from .target import digest


def save(path, item):
    with path.open("xb") as stream:
        stream.write(pack(item))


def contracts(path):
    rows = read(intake._small(path))
    require(type(rows) is list and 1 <= len(rows) <= 512 and all(
        type(row) is dict and set(row) == {"input", "expected"} and
        all(isinstance(x, str) and re.fullmatch(r"[ -~]{1,512}", x) for x in row.values())
        for row in rows), "Supply 1-512 single-line ASCII input/expected pairs.")
    inputs = [row["input"] for row in rows]
    require(len(inputs) == len(set(inputs)), "Duplicate input in contract.")
    return rows


def separation(selection, confirmation):
    """Check raw inputs plus complete decimal fields in the linked example's pipe format."""
    def fields(rows):
        inputs, names, rationals, words = set(), set(), set(), set()
        other = 0
        for row in rows:
            inputs.add(row["input"])
            for field in row["input"].split("|"):
                text = field.strip()
                if not DECIMAL.fullmatch(text):
                    other += 1
                    continue
                try:
                    words.add(word(text))
                except OverflowError as exc:
                    raise ValueError("A decimal field is outside finite binary64.") from exc
                names.add(text)
                rationals.add(Fraction(text))
        return dict(inputs=inputs, spellings=names, rationals=rationals, binary64=words), other
    a, left = fields(selection)
    b, right = fields(confirmation)
    counts = {}
    for key in a:
        require(a[key].isdisjoint(b[key]), "Selection and confirmation overlap in " + key + ".")
        counts[key] = dict(selection=len(a[key]), confirmation=len(b[key]), shared=0)
    return dict(counts=counts, nondecimal_fields=dict(selection=left, confirmation=right),
                scope="Input lines and full decimal fields separated by |. Other fields only checked by line.")


def flags(options):
    """The last -D/-U takes effect. Use only explicit decimal definitions."""
    result = {}
    for opt in options:
        if opt.startswith("-U"):
            result.pop(opt[2:], None)
        elif opt.startswith("-D"):
            name, _, value = opt[2:].partition("=")
            result[name] = value
    return result


def selector(records, consumer, links, archives, name):
    """Find a compile-time discriminator that the neighboring target cannot share."""
    rows = [records[i-1][0] for i in intake._units(links[name], archives)]
    selected = [r for r in rows if r["file"] == consumer]
    require(len(selected) == 1, "Choose one consumer object in the selected target.")
    other = next(t for t in links if t != name)
    adjacent = [records[i-1][0] for i in intake._units(links[other], archives)
                if records[i-1][0]["file"] == consumer]
    require(len(adjacent) == 1, "Expected one copy of the shared source in each link.")
    a, b = (flags(row["normalized"]) for row in (selected[0], adjacent[0]))
    for key in sorted(a.keys() & b.keys()):
        if (a[key] != b[key] and all(re.fullmatch(r"0|[1-9]\d{0,7}", v)
                                      for v in (a[key], b[key]))):
            return key, a[key], b[key]
    raise ValueError("No distinct numeric -D flag for the shared source. Use target-specific definitions.")


def render(raw, sites, mask, guard, trace=False):
    """A shared file keeps its original token on the neighboring target."""
    if not mask:
        return raw
    name = sites[0]["file"]
    chosen = [(i, site) for i, site in enumerate(sites) if mask >> i & 1]
    require(chosen and mask < (1 << len(sites)), "Invalid linked mask.")
    # Validate ranges, SHA-256 and exact UTF-8 byte locations before changing any token.
    linked.trial_bytes(raw, name, [site for _, site in chosen])
    require(not re.search(rb"\b(?:PVE_LINK_\w+|pve_exact|pve_audit_\d+)\b", raw),
            "Reserved helper or selector already present in the consumer.")
    key, value, sibling = guard
    source = raw
    for i, site in reversed(chosen):
        source = source[:site["offset"]] + f"PVE_LINK_{i}".encode() + source[site["end"]:]
    offset = 3 if raw.startswith(codecs.BOM_UTF8) else 0
    head = (f'#if defined({key}) && {key} == {value}\n#include "exact.h"\n').encode()
    for i, site in chosen:
        if trace:
            head += trace_func(i, True)
        fn = f"pve_audit_{i}" if trace else "pve_exact"
        head += f"#define PVE_LINK_{i} {fn}\n".encode()
    head += b"#else\n"
    for i, site in chosen:
        head += f'#define PVE_LINK_{i} {site["token"]}\n'.encode()
    head += f'#endif\n#line 1 "{name}"\n'.encode()
    return source[:offset] + head + source[offset:]


def inventory(tree):
    return {p.relative_to(tree).as_posix(): digest(p.read_bytes())
            for p in tree.rglob("*") if p.is_file()}


def cmake_configuration(build):
    cache = intake._small(build / "CMakeCache.txt").read_text()
    entries = re.findall(r"^CMAKE_BUILD_TYPE:STRING=(.*)$", cache, re.M)
    require(len(entries) == 1 and re.fullmatch(r"[A-Za-z0-9_.+-]+", entries[0]),
            "Require one named CMake build type in the cache.")
    return entries[0]


def assess(args):
    root = args.root.resolve()
    base = root / intake._inside(root, root, str(args.base.absolute()), "dir")
    rows, archives, targets = intake._load(root, base, args)
    if args.cmake:
        require(base == args.cmake.resolve() and cmake_configuration(base) == args.configuration,
                "Check the generated CMake build type against the requested configuration.")
    require(1 <= len(rows) <= 64, "Expected a small build, at most 64 compilation records.")
    records = [intake._compile(root, base, r, i) for i, r in enumerate(rows, 1)]
    grouped, links = intake._resolve(records, archives, targets)
    require(len(links) == 2 and args.target in links,
            "Select one of two targets. Recorded targets " + ", ".join(sorted(links)) +
            ". Inspect the compile definitions with workflow.py import-project --list.")
    require(all(r[0]["recorded"][0] == "clang-17" and not any(
        x.startswith("-g") for x in r[0]["normalized"]) for r in records),
        "Record clang-17 builds without path-dependent debug symbols.")
    units, files = [], {}
    for record in records:
        context = intake._context(root, record)
        unit = intake._inspect(root, record, context, True)
        units.append(unit)
        for path, sha in {unit["file"]:unit["sha256"], **context[2]}.items():
            require(files.setdefault(path, sha) == sha, "Inputs changed while reading the build.")
    proof = linked.resolve(units, intake._units(links[args.target], grouped), args.target)
    sites = sorted(proof["sites"], key=lambda s: s["offset"])
    require(1 <= len(sites) <= 6 and len({s["file"] for s in sites}) == 1,
            "Need 1-6 proven cross-unit calls in one consumer. " +
            proof.get("reason", "Review providers and archive order."))
    name = sites[0]["file"]
    guard = selector(records, name, links, grouped, args.target)
    for extra in args.extra:
        file = intake._inside(root, root, extra, "file")
        require(Path(file).name in ("Makefile", "CMakeLists.txt", "LICENSE", "NOTICE") or
                file.endswith((".cmake", ".in", ".md")), "Only build templates and notices can be added.")
        files[file] = digest((root / file).read_bytes())
    require(not any((root / Path(name).parent / n).exists() for n in ("exact.h", "PVE-LICENSE")),
            "A helper name is already in use.")
    engine = {n:digest((ROOT / n).read_bytes()) for n in
              ("portlab/intake.py", "portlab/linked.py", "portlab/linked_build.py", "portlab/contract.py",
               "portlab/bindings.py", "portlab/target.py", "portlab/discovery_build.py",
               "portlab/multisite.py", "portlab/project_sites.py", "portlab/source_review.py",
               "portlab/preview.py", "portlab/discover.py", "portlab/field.py",
               "portlab/project.py", "qualification/exact.h", "LICENSE")}
    plan = dict(version=1, platform="QNX 8.0.0 x86pc and Linux x86_64",
                type="cmake" if args.cmake else "make", configuration=args.configuration,
                records=[r[0] for r in records], archives=grouped, links=links,
                target=args.target, sibling=next(n for n in links if n != args.target),
                files=files, consumer=name, guard=guard, sites=sites, engine=engine,
                host_compiler_sha256=intake._compiler_identity())
    pin = getattr(args, "preview_sha256", None)
    require(pin is None or pin == digest(pack(plan)),
            "The source, build or tools differ from the reviewed preview. Run --host-preview again.")
    return plan


def snapshot(root, dst, plan):
    dst.mkdir()
    for name, checksum in plan["files"].items():
        content = (root / name).read_bytes()
        require(digest(content) == checksum, "Source or build template changed.")
        (dst / name).parent.mkdir(parents=True, exist_ok=True)
        (dst / name).write_bytes(content)
    require(inventory(dst) == plan["files"], "Snapshot does not match inspection.")


def materialize(original, dst, plan, mask, trace=False):
    shutil.copytree(original, dst)
    if not mask:
        return
    path = dst / plan["consumer"]
    path.write_bytes(render(path.read_bytes(), plan["sites"], mask, plan["guard"], trace))
    for name, src in (("exact.h","qualification/exact.h"), ("PVE-LICENSE","LICENSE")):
        data = (ROOT / src).read_bytes()
        require(digest(data) == plan["engine"][src], "Helper changed.")
        with (path.parent / name).open("xb") as f:
            f.write(data)


def source_patch(original, updated):
    """Keep CRLF bytes and mark partial last lines so Git can apply and reverse the patch."""
    lines = []
    for name in sorted(inventory(updated)):
        prev = original / name
        diff = difflib.diff_bytes(difflib.unified_diff,
            prev.read_bytes().splitlines(True) if prev.exists() else [],
            (updated / name).read_bytes().splitlines(True),
            ("a/" + name).encode() if prev.exists() else b"/dev/null", ("b/" + name).encode())
        for line in diff:
            lines.append(line if line.endswith(b"\n") else line + b"\n\\ No newline at end of file\n")
    return b"".join(lines)


def staged(tree, plan):
    records = []
    for row in plan["records"]:
        cwd = tree / row["directory"]
        cwd.mkdir(parents=True, exist_ok=True)
        args = [s.replace("$ROOT", str(tree)) for s in row["recorded"]]
        rebuilt = intake._compile(tree, tree, dict(directory=row["directory"], file=str(tree/row["file"]),
                                                    arguments=args), row["number"])
        require(all(rebuilt[0][k] == row[k] for k in ("file","output","normalized","recorded","directory")),
                "The relocated target differs from the reviewed build.")
        records.append(rebuilt)
    return records


def preprocess(tree, recipe, system):
    row, options, name = recipe
    cwd = tree / row["directory"]
    raw = intake._invoke([*project.compiler(system), *options, "-E", name], cwd)
    lines = {}
    file, line = None, 0
    for text in raw.decode().splitlines():
        mark = re.fullmatch(r'#\s*(\d+)\s+"([^"]+)"(?:\s+\d+)*\s*', text)
        if mark:
            line = int(mark[1])
            token = mark[2]
            path = (cwd / token).resolve()
            file = path.relative_to(tree).as_posix() if path.is_relative_to(tree) else None
            if token == row["file"]:
                file = token
            continue
        if file and Path(file).name != "exact.h" and text.strip():
            key = (file, line)
            lines[key] = (lines.get(key, "")+" "+text.strip()).strip()
        line += 1
    return lines


def active_check(plan, tree, records, target_name, system, mask, native):
    selected = target_name == plan["target"]
    results = {}
    for i in intake._units(plan["links"][target_name], plan["archives"]):
        lines = preprocess(tree, records[i-1], system)
        key = (system, i)
        if not mask:
            native[key] = lines
        base = native[key]
        if selected and records[i-1][0]["file"] == plan["consumer"]:
            units = [dict(site, id=k) for k,site in enumerate(plan["sites"], 1)]
            chosen = [k for k in range(1,len(units)+1) if mask >> (k-1) & 1]
            project.prove(dict(path=plan["consumer"], sites=units, selected=chosen), base, lines)
        else:
            require(base == lines, "Changing the selected target affected another unit.")
        if system == "qnx":
            for site in plan["sites"]:
                if site["provider"] == i:
                    a,b = site["provider_edge"]["body_lines"]
                    for n in range(a,b+1):
                        pos = site["provider_file"],n
                        require(lines.get(pos) == native["linux",i].get(pos),
                                "Provider differs on QNX. Review its conditional branches.")
                    require((site["provider_file"], a) in lines, "Missing provider.")
                if site["unit"] == i:
                    # A matching origin and call alone can hide a target-only
                    # reassignment, alias escape or different conditional arm.
                    host = native["linux", i]
                    first = min(x["declaration"]["line"] for x in site["binding_chain"])
                    last = site["line"]
                    positions = {(site["file"], first), (site["file"], last)}
                    require(all(host.get(pos) for pos in positions),
                            "Missing consumer declaration or call.")
                    def region(mapping):
                        return {k:v for k,v in mapping.items()
                                if k[0] == site["file"] and first <= k[1] <= last}
                    require(region(base) == region(host),
                            "Consumer differs on QNX. Inspect branches, uses and declarations.")
        results[i] = digest(pack(sorted(lines.items())))
    return results


def compile_set(plan, original, base, jobs):
    payload = base / "payload"
    payload.mkdir()
    native, receipts, programs = {}, {}, {}
    for tag, mask, neighbor, trace in jobs:
        tree = base / ("tree"+tag)
        materialize(original, tree, plan, mask, trace)
        records = staged(tree, plan)
        name = plan["sibling" if neighbor else "target"]
        receipts[tag] = dict(target=name, mask=mask, trace=trace, source=inventory(tree), builds={})
        for system in ("linux", "qnx"):
            dest = base / (system+tag)
            dest.mkdir()
            proof = {} if trace else active_check(plan,tree,records,name,system,mask,native)
            record = intake._build(tree, records, plan["archives"], plan["links"][name], dest, system)
            file = dest / ("host-program" if system=="linux" else "qnx-program")
            if system=="qnx":
                file = Path(shutil.copy(file, payload / tag))
            programs[system, tag] = file
            receipts[tag]["builds"][system] = dict(build=record, active=proof, sha256=digest(file.read_bytes()))
    return receipts, programs


def check_phase(folder, jobs, batches, receipts, values, plan):
    """Reconcile saved bytes with this live invocation before any score can be used."""
    tags = {job[0] for job in jobs}
    require(len(tags) == len(jobs) and tags == set(receipts), "Incomplete linked builds.")
    expected = {"guest.log", "guest.serial", "guest.txt", "payload.json", "builds.json", "runs.json"}
    require((folder/"guest.txt").read_bytes() == b"QNX 8.0.0 x86pc\n" and
            (folder/"builds.json").read_bytes() == pack(receipts) and
            (folder/"runs.json").read_bytes() == pack(values), "Changed target, build or execution record.")
    aliases = read(folder/"payload.json")
    require(type(aliases) is dict and set(aliases) == tags | set(batches) and
            all(type(v) is str and re.fullmatch(r"p\d+v\d+", v) for v in aliases.values()) and
            len(set(aliases.values())) == len(aliases), "Incomplete or duplicate guest payload.")
    prefixes = set()
    for label, rows in batches.items():
        expected.add(label + ".json")
        require((folder/(label+".json")).read_bytes() == pack(rows), "The saved contract changed.")
        stdin = digest("".join(row["input"]+"\n" for row in rows).encode())
        for tag, mask, neighbor, trace in jobs:
            trial = receipts[tag]
            require(trial["mask"] == mask and trial["trace"] is trace and
                    trial["target"] == plan["sibling" if neighbor else "target"] and
                    set(trial["builds"]) == {"linux","qnx"}, "Changed trial or missing system.")
            for system, binary in (("linux","host_binary_sha256"), ("qnx","qnx_binary_sha256")):
                build = trial["builds"][system]
                code = build["build"]["exit"]
                require(type(code) is int and code == 0 and build["build"][binary] == build["sha256"],
                        "Failed build or binary mismatch.")
                key = system+"-"+label+"-"+tag
                prefixes.add(key)
                expected.update({key+".out", key+".err"})
                entry = values.get(key)
                require(entry and entry["binary"] == build["sha256"] and entry["input"] == stdin and
                        type(entry["exit"]) is int and entry["exit"] == 0 and
                        entry["stdout"] == digest((folder/(key+".out")).read_bytes()) and
                        entry["stderr"] == digest((folder/(key+".err")).read_bytes()),
                        "Missing result or changed program, input, exit code or output.")
    require(set(values) == prefixes and {p.name for p in folder.iterdir()} == expected and
            all(p.is_file() and not p.is_symlink() for p in folder.iterdir()),
            "Missing or unexpected phase records.")


def execute(args, folder, jobs, original, plan, batches):
    """One fresh guest per stage. Requests are plain stdin text, not shell fragments."""
    folder.mkdir()
    with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
        base = Path(tmp)
        receipts, programs = compile_set(plan, original, base, jobs)
        save(folder / "builds.json", receipts)
        raw = {}
        for name, rows in batches.items():
            raw[name] = "".join(row["input"]+"\n" for row in rows).encode()
            (base/"payload"/name).write_bytes(raw[name])
            save(folder / (name+".json"), rows)
        values = {}
        def measure(system, guest=None, alias=None):
            for tag, mask, neighbor, trace in jobs:
                file = programs[system, tag]
                check = receipts[tag]["builds"][system]["sha256"]
                require(digest(file.read_bytes())==check, "Binary changed.")
                for label, rows in batches.items():
                    if guest:
                        out = target.capture(guest, "./"+alias[tag]+" < "+alias[label]+" 2> err")
                        guest("test -f err")
                        err = target.capture(guest, "cat err")
                    else:
                        proc = subprocess.run([file], input=raw[label], cwd=file.parent,
                                              env={"LC_ALL":"C","TZ":"UTC0"},
                                              capture_output=True, timeout=45, check=True)
                        out, err = proc.stdout, proc.stderr
                    prefix = system+"-"+label+"-"+tag
                    (folder / (prefix+".out")).write_bytes(out)
                    (folder / (prefix+".err")).write_bytes(err)
                    events = set()
                    if trace:
                        text = err.decode()
                        require(not TRACE.sub("", text), "Unexpected diagnostic.")
                        events = {int(m[0]) for m in TRACE.findall(text)}
                        require(events == {i for i in range(len(plan["sites"])) if mask>>i&1},
                                "Missing or extra traced call.")
                    else:
                        require(not err, "Unexpected application diagnostic.")
                    lines = out.split(b"\n")
                    require(len(lines)==len(rows)+1 and not lines[-1], "Output must have one LF per row.")
                    wrong = [i for i,(v,row) in enumerate(zip(lines,rows),1)
                             if v != row["expected"].encode()] if not neighbor else None
                    values[prefix] = dict(exit=0, wrong=wrong, calls=sorted(events),
                        binary=check, input=digest(raw[label]), stdout=digest(out), stderr=digest(err))
        measure("linux")
        yield base/"payload", folder, measure
        save(folder/"runs.json", values)
        check_phase(folder, jobs, batches, receipts, values, plan)
    return values, receipts


def choose(scores, n):
    """All binary masks are measured. Never accept an untested deletion."""
    require(type(n) is int and 1 <= n <= 6 and all(type(k) is int for k in scores)
            and set(scores) == set(range(1 << n)), "Missing production mask.")
    require(all(type(wrong) is list and all(type(i) is int and i > 0 for i in wrong)
                and wrong == sorted(set(wrong)) for wrong in scores.values()),
            "Each mask requires a complete list of distinct failed row numbers.")
    passing = [m for m, wrong in scores.items() if not wrong]
    if not passing:
        return None
    return min(passing, key=lambda x:(x.bit_count(),x))


def scores(runs, masks, label):
    return {i:sorted(set().union(*(runs[f"{s}-{label}-a{i}"]["wrong"] for s in ("linux","qnx"))))
            for i in masks}


def evaluate(args, stage):
    plan = assess(args)
    save(stage/"profile.json", plan)
    original = stage/"original"
    snapshot(args.root.resolve(), original, plan)
    selection = contracts(args.selection)
    n = len(plan["sites"])
    masks = list(range(1<<n))
    before = digest(pack(plan))
    def stable():
        require(digest(pack(assess(args))) == before and inventory(original) == plan["files"]
                and contracts(args.selection) == selection, "Source, engine or configuration changed.")
    def production(ms):
        return [("a"+str(i),i,False,False) for i in ms]
    search, builds = yield from execute(args, stage/"search", production(masks), original, plan, {"select":selection})
    errors = scores(search, masks, "select")
    w = choose(errors, n)
    decision = dict(target=plan["target"], configuration=args.configuration, profile=before,
                    winner=w, search=errors, search_sha256=digest(pack(inventory(stage/"search"))),
                    confirmation_digest=args.confirm_sha256)
    if not w:
        stable()
        return dict(decision, status="KEEP" if w == 0 else "REVIEW", exported=False)
    require(not search["linux-select-a0"]["wrong"], "The original Linux program violates the contract.")
    lock = dict(decision)
    save(stage/"selection-lock.json", lock)
    stable()
    require(digest(intake._small(args.confirmation).read_bytes()) == args.confirm_sha256,
            "Confirmation contract differs from its independently retained digest.")
    confirmed = contracts(args.confirmation)
    overlap = separation(selection, confirmed)
    removals = [w ^ (1 << j) for j in range(n) if w >> j & 1]
    ms = sorted({0,w,*removals})
    jobs = production(ms)+[("t",w,False,True),("b0",0,True,False),("b1",w,True,False)]
    runs, repeat = yield from execute(args, stage/"confirm", jobs, original, plan, {"select":selection,"hold":confirmed})
    require(all(repeat["a"+str(i)] == builds["a"+str(i)] for i in ms), "Unstable source or binary.")
    require(all(runs[k] == v for k,v in search.items() if k in runs), "Unstable search result.")
    hold = scores(runs, ms, "hold")
    require(not runs["linux-hold-a0"]["wrong"], "Original Linux program failed confirmation.")
    for system in ("linux","qnx"):
        for batch in ("select", "hold"):
            def output(tag):
                return runs[system+"-"+batch+"-"+tag]["stdout"]
            require(output("b0")==output("b1"), "Neighboring target changed. Export denied.")
            require(output("t")==output("a"+str(w)), "Trace differs from production. Export denied.")
    proof = dict(decision, confirmation=hold, removals=removals, sibling_preserved=True,
                 separation=overlap, confirmation_phase_sha256=digest(pack(inventory(stage/"confirm"))),
                 lock=digest(pack(lock)), guest="QNX 8.0.0 x86pc")
    stable()
    require(digest(intake._small(args.confirmation).read_bytes()) == args.confirm_sha256
            and read(args.confirmation)==confirmed and digest(pack(inventory(stage/"search")))==lock["search_sha256"]
            and (stage/"selection-lock.json").read_bytes()==pack(lock), "Selection changed after locking.")
    if hold[w] or not hold[0] or not all(errors[i] and hold[i] for i in removals):
        return dict(proof, status="REVIEW", exported=False)
    output = stage/"export"
    materialize(original, output, plan, w)
    require(inventory(output)==builds["a"+str(w)]["source"], "Export differs from measured source.")
    patch = source_patch(original, output)
    (stage/"changes.patch").write_bytes(patch)
    return dict(proof, status="ACCEPT", exported=True, files=inventory(output), patch_sha256=digest(patch))


def check_delivery(stage, profile, decision):
    """Recheck the live batch after other profiles have finished, before publication."""
    original = stage / "original"
    require(digest(pack(profile)) == decision["profile"] and
            (stage/"profile.json").read_bytes() == pack(profile) and
            inventory(original) == profile["files"] and
            digest(pack(inventory(stage/"search"))) == decision["search_sha256"],
            "The reviewed source, build profile or search changed during the batch.")
    if "confirmation" in decision:
        require(digest((stage/"selection-lock.json").read_bytes()) == decision["lock"] and
                digest(pack(inventory(stage/"confirm"))) == decision["confirmation_phase_sha256"],
                "Changed confirmation or selection lock.")
    output = stage / "export"
    patch = stage / "changes.patch"
    if decision["status"] == "ACCEPT":
        require("confirmation" in decision and decision["exported"] and
                inventory(output) == decision["files"] and digest(patch.read_bytes()) == decision["patch_sha256"]
                and patch.read_bytes() == source_patch(original, output),
                "The delivery differs from the measured source or patch.")
    else:
        require(not decision["exported"] and not output.exists() and not patch.exists(),
                "A declined run cannot export a source or patch.")


def host_preview(args):
    """Link both host targets before and after every proposed edit, without running either."""
    root = args.root.resolve()
    intake._output(args.out, root)
    plan = assess(args)
    pin = digest(pack(plan))
    mask = (1 << len(plan["sites"])) - 1
    native, builds = {}, {}
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        stage = Path(tmp).resolve() / "preview"
        stage.mkdir()
        original, trial = stage / "original", stage / "trial"
        snapshot(root, original, plan)
        materialize(original, trial, plan, mask)
        for tree, bits in ((original, 0), (trial, mask)):
            records = staged(tree, plan)
            builds[tree.name] = {}
            for name in (plan["target"], plan["sibling"]):
                active = active_check(plan, tree, records, name, "linux", bits, native)
                with tempfile.TemporaryDirectory() as dest:
                    build = intake._build(tree, records, plan["archives"], plan["links"][name], Path(dest))
                builds[tree.name][name] = dict(active=active, build=build)
        before, after = inventory(original), inventory(trial)
        modified = sorted(k for k in after if before.get(k) != after[k])
        patch = source_patch(original, trial)
        save(stage / "profile.json", plan)
        save(stage / "builds.json", builds)
        (stage / "changes.patch").write_bytes(patch)
        result = dict(status="HOST_PREVIEW", execution="UNMEASURED", approval_issued=False,
                      exported=False, target=plan["target"], sibling=plan["sibling"],
                      sibling_active_source_unchanged=True, configuration=plan["configuration"],
                      profile_sha256=pin, patch_sha256=digest(patch), changed_files=modified,
                      preview_mask=mask, calls=len(plan["sites"]),
                      next="Review the all-sites trial. Use --preview-sha256 with the profile digest "
                           "for measured selection. The winning subset may differ.")
        save(stage / "preview.json", result)
        require(before == plan["files"] and digest(pack(assess(args))) == pin,
                "Source or configuration changed during preview. Review it again.")
        save(stage / "manifest.json", inventory(stage))
        publish(stage, args.out)
    print("HOST_PREVIEW", args.out, "|", len(plan["sites"]), "calls | no application executed")
    print("Reviewed profile for measurement: --preview-sha256", pin)
    return 0


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--base", type=Path, help="required for Make logs without directory markers")
    p.add_argument("--configuration", help="Make profile name or expected CMake build type")
    for name in ("selection", "confirmation", "lock", "disk"):
        p.add_argument("--"+name, type=Path)
    p.add_argument("--confirm-sha256")
    p.add_argument("--preview-sha256", help="require the reviewed host profile before measuring")
    spec = p.add_mutually_exclusive_group(required=True)
    spec.add_argument("--cmake", type=Path)
    spec.add_argument("--make-log",type=Path)
    p.set_defaults(database=None,link=None)
    p.add_argument("--extra", action="append", default=[], help="reviewed build template or notice, root-relative")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--execute-reviewed", action="store_true",
                      help="run reviewed C programs on Linux and isolated QNX guests")
    mode.add_argument("--host-preview", action="store_true",
                      help="compile and link both Linux targets without executing applications or starting a guest")
    a = p.parse_args(argv)
    measurement = (a.selection, a.confirmation, a.lock, a.disk, a.confirm_sha256)
    if a.host_preview and any(v is not None for v in (*measurement, a.preview_sha256)):
        p.error("Use contracts, profile digests and guest options only with --execute-reviewed.")
    if a.execute_reviewed and not all(measurement):
        p.error("Execution requires --selection, --confirmation, --lock, --disk and --confirm-sha256.")
    require(a.root.is_dir() and not a.root.is_symlink(), "Choose a regular project directory.")
    root = a.root.resolve()
    if a.cmake:
        build = root / intake._inside(root, root, str(a.cmake.absolute()), "dir")
        if a.base is None:
            a.base = build
        if a.configuration is None:
            a.configuration = cmake_configuration(build)
    else:
        if a.base is None:
            a.base, _ = intake._make_frame(root, intake._small(a.make_log).read_text(encoding="utf-8"))
        require(a.base and a.configuration,
                "Name the Make --configuration and supply --base or a complete make -C log.")
    return a


def run_profiles(args):
    """Batch up to four configurations. Each keeps its own decision and program digests."""
    from contextlib import ExitStack
    import fcntl
    require(1 <= len(args) <= 4, "Choose one to four reviewed profiles.")
    require(len({p.disk.resolve() for p in args}) == len({p.lock.resolve() for p in args}) == 1,
            "Use one licensed disk and one shared guest lock for the batch.")
    roots = {p.root.resolve() for p in args}
    require(len({p.out.resolve() for p in args}) == len(args), "Use separate output folders.")
    for a in args:
        root = a.root.resolve()
        require(not any(a.out.resolve().is_relative_to(r) or a.lock.resolve().is_relative_to(r)
                        for r in roots), "Use outputs and a lock outside the sources.")
        intake._output(a.out, root)
        require(a.lock.parent.is_dir() and not a.lock.is_symlink() and
                not a.lock.resolve().is_relative_to(root) and
                not a.lock.resolve().is_relative_to(a.out.resolve()) and
                (not a.lock.exists() or a.lock.is_file() and not a.lock.stat().st_size),
                "Use a dedicated empty guest lock outside the input and output.")
        require(re.fullmatch(r"[0-9a-f]{64}", a.confirm_sha256), "Expected lowercase confirmation SHA-256.")
    with ExitStack() as stack:
        states, results = [], {}
        for i, conf in enumerate(args):
            work = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=conf.out.parent)))/"work"
            work.mkdir()
            states.append((i, conf, work, evaluate(conf,work)))
        while states:
            waiting = []
            for i, conf, work, routine in states:
                try:
                    request = next(routine)
                except StopIteration as done:
                    results[i] = conf, work, done.value
                else:
                    waiting.append(((i,conf,work,routine), request))
            if not waiting:
                break
            with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
                shared = Path(tmp)/"payload"
                shared.mkdir()
                mappings = []
                for (i,_,_,_), (payload,folder,_) in waiting:
                    aliases = {p.name:f"p{i}v{j}" for j,p in enumerate(sorted(payload.iterdir()))}
                    for name, alias in aliases.items():
                        shutil.copy(payload/name, shared/alias)
                    save(folder/"payload.json", aliases)
                    mappings.append(aliases)
                hashes = inventory(shared)
                with args[0].lock.open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    with target.target(args[0].disk, shared, shared.parent/"guest.log") as guest:
                        identity = guest("uname -srm").strip()
                        require(identity == b"QNX 8.0.0 x86pc", "Unexpected guest.")
                        for ((_,_,_,_), (payload,folder,measure)), alias in zip(waiting,mappings):
                            (folder/"guest.txt").write_bytes(identity+b"\n")
                            measure("qnx", guest, alias)
                        for name,expected in hashes.items():
                            actual = guest("openssl dgst -sha256 "+name).split()[-1].decode()
                            require(expected == actual, "Guest payload changed.")
                for _,(_,folder,_) in waiting:
                    for ext in ("log","serial"):
                        shutil.copy(shared.parent / ("guest."+ext), folder)
            states = [s for s,_ in waiting]
        codes = []
        for i in sorted(results):
            conf,work,decision = results[i]
            check_delivery(work, assess(conf), decision)
            save(work/"decision.json", decision)
            seal = inventory(work)
            save(work/"manifest.json", seal)
            publish(work, conf.out)
            print(decision["status"], conf.out, "manifest", digest(pack(seal)))
            codes.append({"ACCEPT":0,"KEEP":10,"REVIEW":13}[decision["status"]])
        return codes


def main(argv=None):
    try:
        args = parse(argv)
        return host_preview(args) if args.host_preview else run_profiles([args])[0]
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("REVIEW:", exc, file=sys.stderr)
        return 13


if __name__ == "__main__":
    raise SystemExit(main())
