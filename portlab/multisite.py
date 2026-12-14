"""Inspect direct decimal calls and stage a selected, host-only source trial."""
import codecs
import json
from pathlib import Path
import re
import shutil
import tempfile

from .build import ROOT
from .numeric_trial import save, tree_nodes
from .preview import clang, patch
from .source_review import compiler_flags, standard_signature, written_prototype
from .target import digest


def _ast(path, flags):
    return json.loads(clang(flags, "-Werror=incompatible-pointer-types",
                            "-Werror=incompatible-pointer-types-discards-qualifiers",
                            "-Xclang", "-ast-dump=json", "-fsyntax-only", str(path)))


def _direct(node):
    """Only grouping parentheses and ordinary function decay preserve identity."""
    callee = node["inner"][0]
    while (callee.get("kind") == "ParenExpr" or
           callee.get("kind") == "ImplicitCastExpr" and callee.get("castKind") in
           ("FunctionToPointerDecay", "BuiltinFnToFnPtr")):
        callee = callee["inner"][0]
    return callee


def _symbols(tree):
    declarations = set()
    for node in tree_nodes(tree):
        name = node.get("name", "")
        if name.startswith(("pve_", "PVE_")):
            return set(), f"The reserved helper name {name} is already declared. Review the original source."
        if node.get("kind") != "FunctionDecl" or name != "strtod":
            continue
        parts = {n["kind"] for n in node.get("inner", [])}
        if (node.get("storageClass") == "static" or "CompoundStmt" in parts or
                parts.intersection({"AsmLabelAttr", "AliasAttr", "WeakRefAttr", "WeakAttr"})):
            return set(), "A local implementation or redirected strtod symbol needs manual tracing."
        if not standard_signature(node):
            return set(), "The standard strtod type cannot be established from this declaration."
        if not written_prototype(node):
            return set(), "Include the complete strtod prototype. Compiler-supplied arguments are insufficient."
        declarations.add(node["id"])
    top = {node.get("id") for node in tree["inner"]}
    if not declarations.issubset(top):
        return set(), "A block-scope strtod declaration needs manual tracing."
    return declarations, None


def _inactive(node, index):
    kind = node.get("kind")
    if kind == "CallExpr" and index and _direct(node).get("referencedDecl", {}).get("name") in (
            "__builtin_constant_p", "__builtin_object_size"):
        return "Compiler queries can have unevaluated arguments."
    if kind in ("GenericSelectionExpr", "ChooseExpr"):
        return "Selection expressions can contain unevaluated branches."
    if not index or kind not in ("IfStmt", "ConditionalOperator", "WhileStmt", "ForStmt", "BinaryOperator"):
        return None
    if kind == "ForStmt" and index < 3:
        return None
    first = node["inner"][2 if kind == "ForStmt" else 0]
    negate = False
    while first.get("kind") == "ParenExpr" or (first.get("kind") == "UnaryOperator" and first.get("opcode")=="!"):
        negate ^= first.get("opcode") == "!"
        first = first["inner"][0]
    if first.get("kind") != "IntegerLiteral":
        return None
    truth = (first["value"] != "0") ^ negate
    if kind == "ForStmt" and truth:
        return None
    if kind == "BinaryOperator":
        if node.get("opcode") != ("||" if truth else "&&"):
            return None
    elif index == (1 if truth else 2):
        return None
    return "A constant condition skips this branch."


def _classify(tree, raw):
    declarations, issue = _symbols(tree)
    sites, headers = [], []

    def visit(node, caller=None, blocked=None, call=None):
        kind = node.get("kind")
        if kind == "FunctionDecl":
            caller = node.get("name")
        if kind == "CallExpr":
            call = node
        elif kind == "DeclRefExpr":
            decl = node["referencedDecl"]
            begin = node["range"]["begin"]
            loc = begin.get("expansionLoc", begin)
            offset = loc.get("offset")
            end = offset + loc["tokLen"] if offset is not None else None
            if decl.get("name") != "strtod":
                # A macro named strtod may dispatch to an unrelated function.
                if (not call or _direct(call) is not node or "expansionLoc" not in begin
                        or "includedFrom" in loc or offset is None or raw[offset:end] != b"strtod"):
                    return
            if "includedFrom" in loc:
                headers.append({"caller": caller, "decision": "REVIEW",
                                "reason": "A reference in an included file is outside the editable unit."})
                return
            reason = issue or blocked
            if "expansionLoc" in begin or "spellingLoc" in begin:
                reason = "Macro expansion. Review the definition and its other uses."
            elif not caller or not call or _direct(call) is not node:
                reason = "Address-taken, indirect or explicitly cast reference. Trace it manually."
            elif node.get("nonOdrUseReason") == "unevaluated":
                reason = "The expression is unevaluated."
            elif not reason and (decl.get("id") not in declarations or decl.get("kind") != "FunctionDecl"
                                 or not standard_signature(decl) or len(call["inner"]) != 3
                                 or call["type"]["qualType"] != "double"):
                reason = "A shadowed name or incompatible function type needs review."
            elif offset is None or begin != node["range"]["end"] or raw[offset:end] != b"strtod":
                reason = "Cannot bind the complete callee token to the source bytes."
            sites.append({"caller": caller or "<file scope>", "offset": offset, "end": end,
                          "line": raw.count(b"\n", 0, offset) + 1 if offset is not None else None,
                          "decision": "REVIEW" if reason else "TRIAL",
                          "reason": reason or "Direct double strtod(const char *, char **). Measure rounding on target."})
        for index, child in enumerate(node.get("inner", [])):
            visit(child, caller, blocked or _inactive(node, index), call)

    visit(tree)
    sites.sort(key=lambda s: s["offset"] if s["offset"] is not None else len(raw))
    for i, site in enumerate(sites, 1):
        site["id"] = i
    eligible = [s["id"] for s in sites if s["decision"] == "TRIAL"]
    detail = (sites or headers or [{}])[0].get("reason")
    return {"source_sha256": digest(raw), "sites": sites, "header_references": headers,
            "decision": "TRIAL" if eligible else "REVIEW", "eligible": eligible,
            "reason": (f"{len(eligible)} direct site(s) eligible for a host trial." if eligible else
                       issue or detail or "No eligible direct strtod call in this build configuration.")}


def _inspect(path, includes, defines):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.suffix != ".c":
        raise ValueError("Select a regular C translation unit.")
    if any(not Path(folder).is_dir() for folder in includes):
        raise ValueError("An include directory does not exist.")
    if any(not re.fullmatch(r"[A-Za-z_]\w*(?:=[A-Za-z0-9_]+)?", d, re.ASCII)
           or d.startswith(("PVE_", "pve_")) for d in defines):
        raise ValueError("Use NAME or NAME=value macros. PVE_ and pve_ are reserved.")
    source = path.resolve()
    if not re.fullmatch(r"[A-Za-z0-9_. +()-]+", source.name):
        raise ValueError("Choose a simple ASCII source name for the #line directive.")
    raw = source.read_bytes()
    flags = compiler_flags(includes, defines)
    original = [*flags, f"-fmacro-prefix-map={source}={source.name}"]
    if re.search(rb"(?m)^\s*#\s*(?:line\b|\d+)", raw):
        raise ValueError("An existing #line directive needs manual source mapping.")
    report = _classify(_ast(source, original), raw)
    # exact.h includes system headers. Moving those ahead of an active feature
    # switch can silently change a system prototype in otherwise identical C.
    if report["eligible"]:
        active = _active(source, original)
        if re.search(rb"(?m)^#\s*(?:define|undef)\s+_(?:[A-Z0-9_]*SOURCE(?:_EXTENDED)?|FILE_OFFSET_BITS|TIME_BITS|FORTIFY_SOURCE|REENTRANT|THREAD_SAFE|ISOC\w+)\b", active):
            reason = "A feature-test macro can change system declarations after header insertion. Review header order."
            for site in report["sites"]:
                if site["decision"] == "TRIAL":
                    site.update(decision="REVIEW", reason=reason)
            report.update(eligible=[], decision="REVIEW", reason=reason)
    if path.is_symlink() or path.resolve() != source or source.read_bytes() != raw:
        raise ValueError("Source changed while Clang was inspecting it. Start again.")
    return source, raw, original, [*flags, "-iquote", str(source.parent)], report


def analyze(path, includes=(), defines=()):
    """Report sites in source order for one build configuration."""
    return _inspect(path, includes, defines)[-1]


def _active(source, flags, helper=None):
    """Retain active user code, including local headers affected by new macros."""
    active = False
    lines = []
    for line in clang(flags, "-E", "-dD", str(source)).splitlines():
        marker = re.fullmatch(rb'# \d+ "(.*)"((?: \d+)*)', line)
        if marker:
            name, attrs = marker.groups()
            active = (not name.startswith(b"<") and b"3" not in attrs.split()
                      and name != helper)
        elif active and line.strip():
            lines.append(line)
    return b"\n".join(lines)


def _check_trial(source, original_flags, adapted, build_flags, offsets):
    helper = adapted.parent / "exact.h"
    # A project -I or -D must not silently change the helper's own conversion.
    args = ("-E", "-P", "-x", "c", str(helper))
    if clang(compiler_flags((), ()), *args) != clang(build_flags, *args):
        raise ValueError("Project includes or macros change exact.h. Review this configuration.")
    before = _active(source, original_flags)
    after = _active(adapted, build_flags, bytes(helper))
    if re.search(rb"\bpve_exact\b", before):
        raise ValueError("This source already uses the helper name pve_exact.")
    restored, count = re.subn(rb"\bpve_exact\b", b"strtod", after)
    if restored != before or count != len(offsets):
        raise ValueError("Preprocessing changed active source or headers beyond the selected calls.")
    tree = _ast(adapted, build_flags)
    helpers = {n["id"] for n in tree["inner"] if n.get("kind") == "FunctionDecl"
               and n.get("name") == "pve_exact" and n.get("storageClass") == "static"
               and n.get("loc", {}).get("includedFrom") and standard_signature(n)
               and any(part["kind"] == "CompoundStmt" for part in n.get("inner", []))}
    rebound = []
    for node in tree_nodes(tree):
        if node.get("kind") == "CallExpr":
            ref = _direct(node)
            if ref.get("referencedDecl", {}).get("id") in helpers:
                rebound.append(ref["range"]["begin"].get("offset"))
    if len(helpers) != 1 or None in rebound or sorted(rebound) != offsets:
        raise ValueError("The selected calls did not bind to the included pve_exact helper.")


def preview(path, out, includes=(), defines=(), selected=None):
    """Compile a subset or all eligible sites. Never run the original or trial."""
    out = Path(out)
    if out.exists() or any(p.is_symlink() for p in (out, *out.absolute().parents)) or not out.parent.is_dir():
        raise ValueError("Choose a new trial directory under an existing directory without symlinks.")
    source, raw, original, build, report = _inspect(path, includes, defines)
    chosen = report["eligible"] if selected is None else list(selected)
    if not chosen:
        raise ValueError("No eligible site selected. " + report["reason"])
    if (any(type(i) is not int or i not in report["eligible"] for i in chosen)
            or len(set(chosen)) != len(chosen)):
        raise ValueError("Choose distinct TRIAL site IDs listed by scan for this configuration.")
    chosen = sorted(chosen)
    sites = [report["sites"][i - 1] for i in chosen]
    prefix = (f'/* PVE adaptation: selected decimal conversion. */\n'
              f'#include "exact.h"\n#line 1 "{source.name}"\n').encode("ascii")
    modified = raw
    for site in reversed(sites):
        modified = modified[:site["offset"]] + b"pve_exact" + modified[site["end"]:]
    bom = len(codecs.BOM_UTF8) if raw.startswith(codecs.BOM_UTF8) else 0
    candidate = modified[:bom] + prefix + modified[bom:]
    delta = len(b"pve_exact") - len(b"strtod")
    offsets = [len(prefix) + s["offset"] + i * delta for i, s in enumerate(sites)]
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp).resolve()
        stage = work / "trial"
        stage.mkdir()
        adapted = stage / "adapted.c"
        adapted.write_bytes(candidate)
        shutil.copyfile(ROOT / "qualification/exact.h", stage / "exact.h")
        shutil.copyfile(ROOT / "LICENSE", stage / "PVE-LICENSE")
        _check_trial(source, original, adapted, build, offsets)
        clang(original, "-c", str(source), "-o", str(work / "original.o"))
        clang(build, "-c", str(adapted), "-o", str(work / "trial.o"))
        (stage / "source.patch").write_bytes(patch(raw, candidate))
        receipt = {**report, "selected": chosen, "original": source.name,
                   "host": "clang-17 compiled both objects", "target": "UNMEASURED",
                   "original_flags": original, "trial_flags": build,
                   "files": {p.name: digest(p.read_bytes()) for p in stage.iterdir()},
                   "next": "Review source.patch and measure both builds on your target."}
        save(stage / "receipt.json", receipt)
        if Path(path).is_symlink() or Path(path).resolve() != source or source.read_bytes() != raw:
            raise ValueError("Source changed during the trial. Inspect the current file again.")
        from .discover import publish
        publish(stage, out)
    return receipt
