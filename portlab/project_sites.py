"""A host-only project trial for direct calls and unescaped, local constant aliases."""
import codecs
from collections import Counter
from pathlib import Path
import re
import shutil
import tempfile

from . import multisite as multi
from .build import ROOT
from .numeric_trial import save, tree_nodes
from .preview import clang, patch
from .source_review import compiler_flags, standard_signature
from .target import digest


# A qualified pointer to exactly the supported prototype. Keep type checking
# separate from the proof that a value has a single possible initializer.
_PROTO = r"double\s*\(\s*\*\s*{}\s*\)\s*\(\s*const\s+char\s*\*\s*,\s*char\s*\*\s*\*\s*\)"
_SWITCH = rb"(?m)^#\s*(?:define|undef)\s+_(?:[A-Z0-9_]*SOURCE(?:_EXTENDED)?|FILE_OFFSET_BITS|TIME_BITS|FORTIFY_SOURCE|REENTRANT|THREAD_SAFE|ISOC\w+)\b"


def _type(node):
    t = node.get("type", {})
    return t.get("desugaredQualType", t.get("qualType", ""))


def _pointer(node, const=False):
    t = re.sub(r"\b(?:restrict|__restrict__|__restrict)\b", "", _type(node))
    return re.fullmatch(_PROTO.format("const" if const else r"(?:const|volatile|\s)*"), t) is not None


def _bare(node):
    while (node.get("kind") == "ParenExpr" or node.get("kind") == "ImplicitCastExpr"
           and node.get("castKind") in ("FunctionToPointerDecay", "LValueToRValue")):
        node = node["inner"][0]
    return node


def _position(loc, raw):
    loc = loc.get("expansionLoc", loc)
    start = loc.get("offset")
    if start is None or "includedFrom" in loc:
        return {}
    return {"offset": start, "end": start + loc.get("tokLen", 0),
            "line": raw.count(b"\n", 0, start) + 1, "column": start - raw.rfind(b"\n", 0, start)}


def _plain(node, raw, name):
    begin = node.get("range", {}).get("begin", {})
    pos = _position(begin, raw)
    return (pos and begin == node["range"]["end"] and "expansionLoc" not in begin
            and "spellingLoc" not in begin and re.fullmatch(r"[a-zA-Z_]\w*", name, re.ASCII)
            and raw[pos["offset"]:pos["end"]] == name.encode("ascii"))


def _proof(ref, variables, counts, symbols, raw):
    """Walk backwards along initialization edges, refusing any ambiguous use."""
    chain, visited = [], set()
    while True:
        decl = ref.get("referencedDecl", {})
        key, name = decl.get("id"), decl.get("name", "")
        if not _plain(ref, raw, name):
            return chain, "Inspect macros or complex expressions manually. A plain source token is required."
        if decl.get("kind") == "FunctionDecl":
            if name == "strtod" and key in symbols and standard_signature(decl):
                return chain, None
            return chain, "The initializer is not the standard strtod declaration. Review the actual target."
        if key not in variables or key in visited:
            return chain, "External pointer or callback. Trace every producer before adapting the call."
        visited.add(key)
        var = variables[key]
        if not _pointer(var, const=True) or var.get("storageClass") not in (None, "auto"):
            return chain, "Only an automatic, nonvolatile const conversion pointer can be selected."
        if counts[key] != 1:
            return chain, "Pointer escapes or has more than one use. Review all uses before selecting a call."
        loc = var.get("loc", {})
        if ("expansionLoc" in loc or "includedFrom" in loc or "spellingLoc" in loc
                or len(var.get("inner", [])) != 1 or not var.get("init")):
            return chain, "Inspect the pointer declaration. A single explicit local initializer is required."
        init = _bare(var["inner"][0])
        if init.get("kind") == "UnaryOperator" and init.get("opcode") == "&":
            init = _bare(init["inner"][0])
        if init.get("kind") != "DeclRefExpr":
            return chain, "Review conditional targets, casts or computed initializers manually."
        declaration = _position(loc, raw)
        origin = _position(init["range"]["begin"], raw)
        if not origin or not declaration or not declaration["offset"] < origin["offset"] < ref["range"]["begin"]["offset"]:
            return chain, "Cannot establish the pointer declaration order in this file."
        chain.append({"name": name, "type": _type(var), "declaration": declaration,
                      "initializer": init["referencedDecl"]["name"], "origin": origin})
        ref = init


def _indirect(function, raw, symbols, issue):
    nodes = list(tree_nodes(function))
    variables = {n["id"]: n for n in nodes if n.get("kind") == "VarDecl"}
    counts = Counter(n["referencedDecl"]["id"] for n in nodes if n.get("kind") == "DeclRefExpr")
    # A jump into the scope could skip an otherwise constant initializer.
    if any(n.get("kind") in ("GotoStmt", "IndirectGotoStmt", "SwitchStmt", "GCCAsmStmt",
                             "MSAsmStmt", "AddrLabelExpr") for n in nodes):
        issue = issue or "A jump, switch or assembly block needs a control-flow review."
    def visit(node, blocked=None):
        if node.get("kind") == "CallExpr" and len(node["inner"]) == 3 and _type(node) == "double":
            callee = node["inner"][0]
            ref = _bare(callee)
            decl = ref.get("referencedDecl", {})
            if decl.get("kind") != "FunctionDecl" and _pointer(callee):
                loc = ref["range"]["begin"]
                position = _position(loc, raw)
                if position:
                    name = decl.get("name") or raw[position["offset"]:position["end"]].decode(errors="replace")
                    chain, reason = _proof(ref, variables, counts, symbols, raw)
                    var = variables.get(decl.get("id"), {})
                    mentions = sorted({n["referencedDecl"]["name"] for n in tree_nodes(var)
                                       if n.get("kind") == "DeclRefExpr"
                                       and n["referencedDecl"].get("kind") == "FunctionDecl"})
                    if ref.get("kind") == "MemberExpr":
                        reason = "A member callback needs every constructor and assignment reviewed."
                    elif ref.get("kind") == "ArraySubscriptExpr":
                        reason = "A dispatch table needs the index and all reachable entries reviewed."
                    elif decl.get("kind") == "ParmVarDecl":
                        reason = "A callback parameter needs every supplying caller reviewed."
                    if ref.get("nonOdrUseReason") == "unevaluated":
                        reason = "This pointer call is unevaluated. Choose an executed conversion."
                    if "expansionLoc" in node["range"]["begin"]:
                        reason = "The call is generated by a macro. Review the definition."
                    reason = blocked or issue or reason
                    if not chain and not reason:
                        reason = "Cannot prove the local pointer binding. Trace all possible assignments."
                    yield {**position, "caller": function["name"], "kind": "indirect", "token": name,
                           "type": _type(ref), "binding_chain": chain,
                           "declaration": _position(var.get("loc", {}), raw) or None,
                           "targets": [] if reason else ["strtod"],
                           "initializer_mentions": mentions,
                           "decision": "REVIEW" if reason else "TRIAL",
                           "reason": reason or "One local const chain reaches strtod. Each pointer has one nonvolatile use."}
        for index, child in enumerate(node.get("inner", [])):
            yield from visit(child, blocked or multi._inactive(node, index))

    yield from visit(function)


def _inspect(path, includes, defines):
    source, raw, original, build, report = multi._inspect(path, includes, defines)
    tree = multi._ast(source, original)
    symbols, issue = multi._symbols(tree)
    functions = [n for n in tree["inner"] if n.get("kind") == "FunctionDecl"
                 and "includedFrom" not in n.get("loc", {})]
    # A sibling unit can also supply a custom strtod via an included definition.
    report["declares_strtod_body"] = any(f.get("kind") == "FunctionDecl" and f.get("name") == "strtod"
        and any(n.get("kind") == "CompoundStmt" for n in f.get("inner", [])) for f in tree["inner"])
    declarations = {f["id"]: _position(f.get("loc", {}), raw) for f in functions}
    refs = {}
    aliases = set()
    indirect = []
    for function in functions:
        for node in tree_nodes(function):
            if node.get("kind") == "DeclRefExpr" and node.get("referencedDecl", {}).get("name") == "strtod":
                refs[node["range"]["begin"].get("offset")] = node["referencedDecl"]
        indirect.extend(_indirect(function, raw, symbols, issue))
    if indirect and re.search(_SWITCH, multi._active(source, original)):
        for site in indirect:
            site.update(decision="REVIEW", targets=[], reason="Review header order and the active feature-test macros.")
    for site in indirect:
        if site["decision"] == "TRIAL":
            aliases.add(site["binding_chain"][-1]["origin"]["offset"])
    sites = []
    for site in report["sites"]:
        offset = site["offset"]
        if offset in aliases:
            continue  # A proven initializer is evidence for the call, never an edit site.
        decl = refs.get(offset, {})
        token = raw[offset:site["end"]].decode(errors="replace") if offset is not None else ""
        site.update(kind="direct", token=token, type=_type(decl),
                    declaration=declarations.get(decl.get("id")) or None,
                    column=offset - raw.rfind(b"\n", 0, offset) if offset is not None else None,
                    targets=["strtod"] if site["decision"] == "TRIAL" else [], binding_chain=[])
        sites.append(site)
    sites.extend(indirect)
    sites.sort(key=lambda s: s["offset"] if s["offset"] is not None else len(raw))
    for number, site in enumerate(sites, 1):
        site["id"] = number
        site["proof"] = "host-local singleton" if site["decision"] == "TRIAL" else "unproven"
    eligible = [s["id"] for s in sites if s["decision"] == "TRIAL"]
    report.update(sites=sites, eligible=eligible, decision="TRIAL" if eligible else "REVIEW",
                  reason=f"{len(eligible)} site(s) eligible for a host trial." if eligible else
                  (indirect or [report])[0]["reason"])
    if Path(path).is_symlink() or source.read_bytes() != raw:
        raise ValueError("Source changed during project inspection. Scan the project again.")
    return source, raw, original, build, report


def analyze(path, includes=(), defines=()):
    """Report host-local sites. The project must also check cross-unit linkage."""
    return _inspect(path, includes, defines)[-1]


def _check(source, original, adapted, build, sites, offsets):
    if all(s["kind"] == "direct" for s in sites):
        return multi._check_trial(source, original, adapted, build, offsets)
    helper = adapted.parent / "exact.h"
    args = ("-E", "-P", "-x", "c", str(helper))
    if clang(compiler_flags((), ()), *args) != clang(build, *args):
        raise ValueError("Project headers or defines change exact.h. Review the build configuration.")
    before = multi._active(source, original)
    after = multi._active(adapted, build, bytes(helper))
    # Restore each original spelling, unlike the direct-only check.
    tokens = iter(s["token"].encode("ascii") for s in sites)
    restored, count = re.subn(rb"\bpve_exact\b", lambda _: next(tokens, b""), after)
    if restored != before or count != len(sites) or re.search(rb"\bpve_exact\b", before):
        raise ValueError("Preprocessing changed more than the selected calls. Review the active headers.")
    tree = multi._ast(adapted, build)
    helpers = {n["id"] for n in tree["inner"] if n.get("kind") == "FunctionDecl"
               and n.get("name") == "pve_exact" and n.get("storageClass") == "static"
               and n.get("loc", {}).get("includedFrom") and standard_signature(n)
               and any(part["kind"] == "CompoundStmt" for part in n.get("inner", []))}
    rebound = []
    for n in tree_nodes(tree):
        if n.get("kind") == "CallExpr":
            ref = multi._direct(n)
            if ref.get("referencedDecl", {}).get("id") in helpers:
                rebound.append(ref["range"]["begin"].get("offset"))
    if len(helpers) != 1 or None in rebound or sorted(rebound) != offsets:
        raise ValueError("Selected project calls did not bind to the supplied conversion helper.")


def preview(path, out, includes=(), defines=(), selected=None):
    """Compile and stage an unmeasured trial. Only selected callee bytes may change."""
    out = Path(out)
    if out.exists() or not out.parent.is_dir() or any(p.is_symlink() for p in (out, *out.absolute().parents)):
        raise ValueError("Choose a new output directory without symlinks.")
    source, raw, original, build, report = _inspect(path, includes, defines)
    chosen = list(report["eligible"] if selected is None else selected)
    if not chosen or any(type(i) is not int or i not in report["eligible"] for i in chosen) or len(set(chosen)) != len(chosen):
        raise ValueError("Select distinct eligible calls in the current configuration. " + report["reason"])
    chosen.sort()
    sites = [report["sites"][i-1] for i in chosen]
    prefix = (f'/* PVE adaptation: selected decimal conversion. */\n'
              f'#include "exact.h"\n#line 1 "{source.name}"\n').encode("ascii")
    bom = len(codecs.BOM_UTF8) if raw.startswith(codecs.BOM_UTF8) else 0
    parts, cursor, offsets, delta = [raw[:bom], prefix], bom, [], len(prefix)
    for site in sites:
        start, end = site["offset"], site["end"]
        if start < cursor or raw[start:end] != site["token"].encode("ascii"):
            raise ValueError("Overlapping calls or changed source. Review the selection.")
        parts += [raw[cursor:start], b"pve_exact"]
        offsets.append(start + delta)
        delta += len(b"pve_exact") - (end - start)
        cursor = end
    with tempfile.TemporaryDirectory(dir=out.parent) as directory:
        work = Path(directory).resolve()
        stage = work / "trial"
        stage.mkdir()
        adapted = stage / "adapted.c"
        adapted.write_bytes(b"".join(parts) + raw[cursor:])
        shutil.copyfile(ROOT / "qualification/exact.h", stage / "exact.h")
        shutil.copyfile(ROOT / "LICENSE", stage / "PVE-LICENSE")
        _check(source, original, adapted, build, sites, offsets)
        clang(original, "-c", str(source), "-o", str(work / "original.o"))
        clang(build, "-c", str(adapted), "-o", str(work / "trial.o"))
        (stage / "source.patch").write_bytes(patch(raw, adapted.read_bytes()))
        receipt = {**report, "selected": chosen, "original": source.name,
                   "host": "clang-17 compiled both objects", "target": "UNMEASURED",
                   "original_flags": original, "trial_flags": build,
                   "files": {p.name: digest(p.read_bytes()) for p in stage.iterdir()},
                   "next": "Review the complete project and measure both builds on your target."}
        save(stage / "receipt.json", receipt)
        if Path(path).is_symlink() or Path(path).resolve() != source or source.read_bytes() != raw:
            raise ValueError("Source changed during the trial. Inspect the current file again.")
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        stage.rename(out)
    return receipt
