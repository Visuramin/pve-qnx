"""Inspect one configured C translation unit before proposing a decimal call-site trial."""
import json
from pathlib import Path
import re
import subprocess

from .numeric_trial import tree_nodes
from .target import digest


def review(reason, **details):
    return {"decision": "REVIEW", "reason": reason, **details}


def standard_signature(declaration):
    spelling = declaration.get("type", {}).get("qualType", "")
    # Preserve identifier boundaries. A typedef called "constchar" can name a
    # writable byte, whereas "const char" is the required read-only input.
    normalized = re.sub(r"\b(?:__restrict__|__restrict|restrict)\b", "", spelling)
    return re.fullmatch(r"double\s*\(\s*const\s+char\s*\*\s*,\s*char\s*\*\s*\*\s*\)", normalized) is not None


def written_prototype(declaration):
    """Clang may assign its builtin type to a written, unprototyped strtod()."""
    if declaration.get("isImplicit"):
        return True
    params = [n for n in declaration.get("inner", []) if n.get("kind") == "ParmVarDecl"]
    return (not declaration.get("variadic") and len(params) == 2
            and not any(p.get("isImplicit") for p in params))


def compiler_flags(includes, defines):
    return ["-std=c11", "-D_XOPEN_SOURCE=700", *["-I"+str(Path(p).resolve()) for p in includes],
            *["-D"+v for v in defines]]


def inspect_source(path, *, includes=(), defines=()):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.suffix != ".c":
        return review("Select a regular C translation unit.")
    if any(not Path(folder).is_dir() for folder in includes):
        return review("An include directory does not exist.")
    if any(not re.fullmatch(r"[A-Za-z_]\w*(?:=[A-Za-z0-9_]+)?", value, re.ASCII) for value in defines):
        return review("Use a macro name or NAME=value with an identifier or integer value.")
    raw = path.read_bytes()
    flags = compiler_flags(includes, defines)
    result = subprocess.run(["clang-17", *flags, "-Xclang", "-ast-dump=json", "-fsyntax-only",
                             str(path.resolve())], capture_output=True, timeout=45)
    if result.returncode:
        lines = result.stderr.decode(errors="replace").splitlines()
        diagnostic = next((line for line in lines if "error:" in line), "Clang did not produce a translation unit.")
        return review("Check the build configuration and include directories.", diagnostic=diagnostic)
    tree = json.loads(result.stdout)
    for f in tree["inner"]:
        if f.get("kind") == "FunctionDecl" and f.get("name") == "strtod":
            if f.get("storageClass") == "static" or any(
                n.get("kind") == "AsmLabelAttr" for n in f.get("inner", [])
            ):
                return review("A redirected or internal strtod symbol needs manual tracing.")
            if any(n.get("kind") == "CompoundStmt" for n in f.get("inner", [])):
                return review("The translation unit defines its own strtod.")
            if not standard_signature(f):
                return review("The declared strtod type differs from the standard two-argument conversion.")
            if not written_prototype(f):
                return review("Include the complete strtod prototype. Compiler-supplied arguments are insufficient.")
    refs, calls = set(), []
    for function in tree["inner"]:
        if function.get("loc", {}).get("includedFrom"):
            if any(node.get("referencedDecl", {}).get("name") == "strtod" for node in tree_nodes(function)):
                return review("An included file also references strtod. Inspect its conversion separately.")
            continue
        if function.get("kind") == "VarDecl":
            if any(n.get("referencedDecl", {}).get("name") == "strtod" for n in tree_nodes(function)):
                return review("A file-scope strtod reference needs manual tracing.")
        if function.get("kind") != "FunctionDecl":
            continue
        body = next((n for n in function.get("inner", []) if n.get("kind") == "CompoundStmt"), None)
        if body is None:
            continue
        for node in tree_nodes(body):
            if node.get("kind") == "FunctionDecl" and node.get("name") == "strtod":
                return review("A block-scope declaration of strtod needs manual tracing.")
            decl = node.get("referencedDecl", {})
            if node.get("kind") == "DeclRefExpr" and decl.get("name") == "strtod":
                refs.add(node["id"])
            if node.get("kind") != "CallExpr":
                continue
            callee, *args = node["inner"]
            # Parentheses and the normal function-to-pointer decay retain a direct call.
            while callee["kind"] in ("ParenExpr", "ImplicitCastExpr") and len(callee.get("inner", [])) == 1:
                callee = callee["inner"][0]
            callee_decl = callee.get("referencedDecl", {})
            if callee["kind"] != "DeclRefExpr" or callee_decl.get("name") != "strtod":
                continue
            if callee_decl.get("kind") != "FunctionDecl" or node["type"]["qualType"] != "double" or len(args) != 2:
                return review("The call does not have the standard strtod signature.")
            if not standard_signature(callee_decl):
                return review("The referenced strtod type differs from the standard conversion.")
            calls.append((function["name"], callee))
    if not refs:
        return review("No direct strtod reference in this source under the selected build configuration.", calls=0)
    if refs != {ref["id"] for _, ref in calls}:
        return review("An indirect or address-taken strtod reference needs manual tracing.", calls=len(calls))
    if len(calls) != 1:
        return review("Multiple conversion sites require independent qualification.", calls=len(calls))
    caller, ref = calls[0]
    begin, end = ref["range"]["begin"], ref["range"]["end"]
    if any("offset" not in pos or "includedFrom" in pos for pos in (begin, end)):
        return review("The callee comes from a macro or included source; inspect its expansion.", calls=1)
    start, stop = begin["offset"], end["offset"] + end["tokLen"]
    if raw[start:stop] != b"strtod" or path.read_bytes() != raw:
        return review("The source bytes could not be bound to the Clang call site.")
    return {"decision": "TRIAL", "site": {"offset": start, "end": stop, "caller": caller,
                "line": raw.count(b"\n", 0, start) + 1, "source_sha256": digest(raw),
                "return": "double", "end_position_argument": True}}
