"""Host binding analysis for reviewed C programs. No target or execution verdict."""
from collections import defaultdict
import codecs
from pathlib import Path
import re

from . import multisite as multi
from . import project_sites as old
from .build import ROOT
from .numeric_trial import tree_nodes
from .source_review import standard_signature

_JUMPS = {"GotoStmt", "IndirectGotoStmt", "SwitchStmt", "GCCAsmStmt", "MSAsmStmt",
          "AddrLabelExpr", "StmtExpr", "BlockExpr", "CapturedStmt"}


def _ref(node):
    return node.get("referencedDecl", {}).get("id")


def _origins(expr):
    """Allow plain names, &function and convergence of two such names."""
    expr = old._bare(expr)
    if expr.get("kind") == "ConditionalOperator":
        # The condition stays in place. Both results must be the same binding.
        return [_leaf(n) for n in expr["inner"][1:]]
    return [_leaf(expr)]


def _leaf(expr):
    node = old._bare(expr)
    if node.get("kind") == "CallExpr" and old._pointer(node):
        # Keep the original invocation and its arguments. Only the later pointer call is edited.
        node = old._bare(node["inner"][0])
        if node.get("referencedDecl", {}).get("kind") != "FunctionDecl":
            raise ValueError("A computed producer requires manual tracing.")
    if node.get("kind") == "UnaryOperator" and node.get("opcode") == "&":
        node = old._bare(node["inner"][0])
        if node.get("referencedDecl", {}).get("kind") != "FunctionDecl":
            raise ValueError("Address of a non-function.")
    if node.get("kind") != "DeclRefExpr":
        raise ValueError("Computed or cast initializer.")
    return node


def _branches(stmt, key, raw):
    """A bare declaration followed immediately by a complete assignment diamond."""
    if stmt.get("kind") != "IfStmt" or not stmt.get("hasElse") or len(stmt["inner"]) != 3:
        raise ValueError("The uninitialized pointer needs two exhaustive assignment branches.")
    names, leaves = [], []
    for arm in stmt["inner"][1:]:
        if arm.get("kind") == "CompoundStmt" and len(arm.get("inner", [])) == 1:
            arm = arm["inner"][0]
        if arm.get("kind") != "BinaryOperator" or arm.get("opcode") != "=":
            raise ValueError("Each branch must consist of one assignment.")
        lhs, rhs = arm["inner"]
        if _ref(lhs) != key or not old._plain(lhs, raw, lhs["referencedDecl"]["name"]):
            raise ValueError("The branch must assign the local pointer directly.")
        names.append(lhs["id"])
        leaves.append(_leaf(rhs))
    return names, leaves


def _calls(node, blocked=None):
    if node.get("kind") == "CallExpr" and len(node["inner"]) == 3 and old._type(node) == "double":
        callee = node["inner"][0]
        ref = old._bare(callee)
        if ref.get("referencedDecl", {}).get("kind") != "FunctionDecl" and old._pointer(callee):
            yield ref, blocked
    for index, child in enumerate(node.get("inner", [])):
        yield from _calls(child, blocked or multi._inactive(node, index))


def _returns(node):
    """Prove total return coverage in an intentionally small structured grammar."""
    kind = node.get("kind")
    parts = node.get("inner", [])
    if kind == "ReturnStmt" and len(parts) == 1:
        return _origins(parts[0]), True
    if kind == "IfStmt" and len(parts) in (2, 3):
        yes, a = _returns(parts[1])
        no, b = _returns(parts[2]) if len(parts) == 3 else ([], False)
        return yes + no, a and b
    if kind == "CompoundStmt":
        leaves, done = [], False
        for stmt in parts:
            if done:
                raise ValueError("Unreachable statements after a complete return.")
            branch, done = _returns(stmt)
            leaves.extend(branch)
        return leaves, done
    raise ValueError("Trace this producer's control flow and every returned value.")


def _producers(functions, raw, symbols):
    """Index definitions before their callers. A reference to a prototype is insufficient."""
    edges, failures = {}, {}
    for f in functions:
        key, name = f["id"], f.get("name", "")
        if "includedFrom" in f.get("loc", {}):
            continue
        parts = f.get("inner", [])
        try:
            if (f.get("storageClass") != "static" or f.get("previousDecl") or f.get("variadic")
                    or old._type(f).endswith("()") or not parts or parts[-1].get("kind") != "CompoundStmt"
                    or any(p.get("kind") != "ParmVarDecl" for p in parts[:-1])):
                raise ValueError("Need an earlier private producer definition with a complete prototype in this file.")
            start, end = (old._position(f["range"][k], raw) for k in ("begin", "end"))
            decl = old._position(f["loc"], raw)
            if (not start or not end or not decl or raw[decl["offset"]:decl["end"]] != name.encode()
                    or re.search(rb"#|\\\r?\n", raw[start["offset"]:end["end"]])
                    or any(n.get("kind") in _JUMPS or any("expansionLoc" in loc or "spellingLoc" in loc
                            for loc in n.get("range", {}).values()) for n in tree_nodes(f))):
                raise ValueError("Review the producer's directives, macros and source locations.")
            leaves, done = _returns(parts[-1])
            if not done or not leaves or len({_ref(n) for n in leaves}) != 1:
                raise ValueError("The producer may fall through or return different declarations.")
            if any(not old._plain(n, raw, n["referencedDecl"]["name"]) for n in leaves):
                raise ValueError("Every returned binding must have an unambiguous spelling.")
            child = leaves[0]
            source = _ref(child)
            if source not in symbols and source not in edges:
                raise ValueError("A return is not strtod or an already proven private producer.")
            origins = [old._position(n["range"]["begin"], raw) for n in leaves]
            edges[key] = (child, dict(name=name, type=old._type(f), declaration=decl,
                initializer=child["referencedDecl"]["name"], origin=origins[0], origins=origins,
                flow="static-return", body_lines=[start["line"], end["line"]]))
        except ValueError as error:
            failures[key] = f"{name}: {error}"
    return edges, failures


def same_producers(unit, host, target):
    """Compare entire active producer bodies, including lines with no known token."""
    for site in unit["sites"]:
        if site["decision"] != "TRIAL":
            continue
        for edge in site.get("binding_chain", ()):
            if edge.get("flow") != "static-return":
                continue
            first, last = edge["body_lines"]
            keys = [(unit["path"], i) for i in range(first, last + 1)]
            if (keys[0] not in host or keys[-1] not in host
                    or any(host.get(k) != target.get(k) for k in keys)):
                return False
    return True


def _flow(function, raw, symbols, issue, producers):
    nodes = list(tree_nodes(function))
    if any(n.get("kind") in _JUMPS for n in nodes):
        issue = issue or "Non-structured control flow, assembly or nested statements require review."
    calls = list(_calls(function))
    if not calls:
        return
    variables, following = {}, {}
    references, allowed = defaultdict(set), set()
    for node in nodes:
        kind = node.get("kind")
        if kind == "VarDecl":
            variables[node["id"]] = node
        elif kind == "DeclRefExpr":
            references[_ref(node)].add(node["id"])
        elif kind == "CompoundStmt":
            block = node.get("inner", [])
            for current, after in zip(block, block[1:]):
                if current.get("kind") == "DeclStmt" and len(current["inner"]) == 1:
                    following[current["inner"][0]["id"]] = after
    for ref, _ in calls:
        if ref.get("kind") == "DeclRefExpr" and old._plain(ref, raw, ref["referencedDecl"]["name"]):
            allowed.add(ref["id"])

    edges, failures = (dict(d) for d in producers)
    for key, var in variables.items():
        if not old._pointer(var):
            continue
        loc = var.get("loc", {})
        declaration = old._position(loc, raw)
        try:
            if (not declaration or "expansionLoc" in loc or "spellingLoc" in loc
                    or var.get("storageClass") not in (None, "auto")
                    or "volatile" in old._type(var)
                    or raw[declaration["offset"]:declaration["end"]] != var["name"].encode()):
                raise ValueError("Expected a plain nonvolatile automatic pointer declaration.")
            if old._pointer(var, const=True) and var.get("init") and len(var.get("inner", [])) == 1:
                stores, leaves = [], _origins(var["inner"][0])
            elif not var.get("inner") and not var.get("init"):
                stores, leaves = _branches(following.get(key, {}), key, raw)
            else:
                raise ValueError("Use a const initializer or a complete pair of assignments.")
            if any(not old._plain(n, raw, n["referencedDecl"]["name"]) for n in leaves):
                raise ValueError("A macro or nonlocal initializer needs review.")
            if len({_ref(n) for n in leaves}) != 1:
                raise ValueError("The two paths have different declaration identities.")
            origins = [old._position(n["range"]["begin"], raw) for n in leaves]
            if any(o["offset"] < declaration["end"] for o in origins):
                raise ValueError("Initializer order is unclear.")
            edges[key] = (leaves[0], dict(
                name=var["name"], type=old._type(var), declaration=declaration,
                initializer=leaves[0]["referencedDecl"]["name"], origin=origins[0],
                origins=origins, flow="if-else" if stores else "conditional" if len(leaves) > 1 else "initialization",
                references=len(references[key])))
            allowed.update(stores)
            allowed.update(n["id"] for n in leaves)
        except ValueError as error:
            failures[key] = str(error)

    for ref, blocked in calls:
        pos = old._position(ref["range"]["begin"], raw)
        if not pos:
            continue
        decl = ref.get("referencedDecl", {})
        token = decl.get("name") or raw[pos["offset"]:pos["end"]].decode(errors="replace")
        chain, visited, cur = [], set(), ref
        reason = blocked or issue
        if not old._plain(cur, raw, token) or ref.get("nonOdrUseReason") == "unevaluated":
            reason = reason or "Computed, member, table, macro or unevaluated call. Keep its original evaluation."
        while not reason:
            key = _ref(cur)
            if key in symbols and standard_signature(cur["referencedDecl"]):
                break
            if key not in edges or key in visited:
                reason = failures.get(key, "External, shadowed or callback binding. Review all producers.")
                break
            if key in variables and references[key] - allowed:
                reason = "Pointer escapes, is reassigned or has a use other than a plain call or copy."
                break
            visited.add(key)
            source, edge = edges[key]
            if any(o["end"] > cur["range"]["begin"]["offset"] for o in edge["origins"]):
                reason = "The call is not dominated by both initializer paths."
                break
            chain.append(edge)
            cur = source
        if not reason and not chain:
            reason = "No complete local chain."
        var = variables.get(_ref(ref), {})
        yield {**pos, "caller": function["name"], "kind": "indirect", "token": token,
               "type": old._type(ref), "binding_chain": chain,
               "declaration": old._position(var.get("loc", {}), raw) or None,
               "initializer_mentions": sorted({n["referencedDecl"]["name"] for n in tree_nodes(var)
                      if n.get("kind") == "DeclRefExpr" and n["referencedDecl"].get("kind") == "FunctionDecl"}),
               "targets": [] if reason else ["strtod"], "decision": "REVIEW" if reason else "TRIAL",
               "reason": reason or "All tested binding paths reach one declaration. Only plain callee bytes may change."}


def classify(tree, raw, report, active):
    """Combine the direct-call analysis with a closed local use graph."""
    symbols, issue = multi._symbols(tree)
    functions = [n for n in tree["inner"] if n.get("kind") == "FunctionDecl"]
    # Clang can supply the builtin prototype even for a written 'double strtod();'.
    # Check the actual parameters of every explicit declaration in the chain.
    for f in functions:
        if f["id"] in symbols and not f.get("isImplicit"):
            params = [n for n in f.get("inner", []) if n["kind"] == "ParmVarDecl"]
            if f.get("variadic") or len(params) != 2 or any(p.get("isImplicit") for p in params):
                issue = "Include the complete strtod prototype. Compiler-supplied arguments are insufficient."
                break
    report["declares_strtod_body"] = any(f.get("name") == "strtod" and any(
        n.get("kind") == "CompoundStmt" for n in f.get("inner", [])) for f in functions)
    declarations = {f["id"]: old._position(f.get("loc", {}), raw) for f in functions}
    if re.search(old._SWITCH, active):
        issue = issue or "Check feature-test macros and active header order."
    producers = _producers(functions, raw, symbols)
    indirect, refs = [], {}
    for function in functions:
        if "includedFrom" in function.get("loc", {}):
            continue
        for node in tree_nodes(function):
            if node.get("kind") == "DeclRefExpr" and node["referencedDecl"].get("name") == "strtod":
                refs[node["range"]["begin"].get("offset")] = node["referencedDecl"]
        indirect.extend(_flow(function, raw, symbols, issue, producers))
    initializers = {pos["offset"] for s in indirect if s["decision"] == "TRIAL"
                    for pos in s["binding_chain"][-1]["origins"]}
    sites = []
    for s in report["sites"]:
        start = s["offset"]
        if start in initializers:
            continue
        if issue:
            s.update(decision="REVIEW", reason=issue)
        decl = refs.get(start, {})
        sites.append({**s, "kind": "direct", "type": old._type(decl), "binding_chain": [],
                      "token": raw[start:s["end"]].decode(errors="replace") if start is not None else "",
                      "column": start - raw.rfind(b"\n", 0, start) if start is not None else None,
                      "declaration": declarations.get(decl.get("id")) or None,
                      "targets": ["strtod"] if s["decision"] == "TRIAL" else []})
    sites.extend(indirect)
    sites.sort(key=lambda s: s["offset"] if s["offset"] is not None else len(raw))
    for index, s in enumerate(sites, 1):
        proof = ("host static return" if any(e.get("flow") == "static-return" for e in s["binding_chain"])
                 else "host-local singleton")
        s.update(id=index, proof=proof if s["decision"] == "TRIAL" else "unproven")
    eligible = [s["id"] for s in sites if s["decision"] == "TRIAL"]
    return {**report, "eligible": eligible, "sites": sites, "decision": "TRIAL" if eligible else "REVIEW",
            "reason": f"{len(eligible)} host trial site(s)." if eligible else (indirect or sites or [report])[0]["reason"]}


def analyze(path, includes=(), defines=()):
    """Match project_sites.analyze. A separate target map and link check remain mandatory."""
    source, raw, original, _, report = multi._inspect(path, includes, defines)
    tree = multi._ast(source, original)
    result = classify(tree, raw, report, multi._active(source, original))
    if Path(path).is_symlink() or Path(path).resolve() != source or source.read_bytes() != raw:
        raise ValueError("Source changed during binding analysis.")
    return result


def check(path, adapted, sites, includes=(), defines=()):
    """Recheck reconstructed callee tokens and helper binding in a staged project."""
    source, raw, original, build, _ = multi._inspect(path, includes, defines)
    adapted = Path(adapted).resolve()
    helper = adapted.parent / "exact.h"
    if helper.read_bytes() != (ROOT / "qualification/exact.h").read_bytes():
        raise ValueError("Staged helper differs from the reviewed header.")
    modified = adapted.read_bytes()
    bom = len(codecs.BOM_UTF8) if raw.startswith(codecs.BOM_UTF8) else 0
    prefix = re.match(rb'/\* PVE adaptation: selected decimal conversion\. \*/\n#include "exact.h"\n#line 1 "([A-Za-z0-9_ .()+/-]+)"\n',
                      modified[bom:])
    if not prefix or not sites or Path(prefix[1].decode()).name != source.name:
        raise ValueError("Unexpected source mapping or no selected sites.")
    original[-1] = f"-fmacro-prefix-map={source}={prefix[1].decode()}"
    delta, cursor, parts, offsets = len(prefix[0]), bom, [raw[:bom], prefix[0]], []
    for s in sites:
        start, end = s["offset"], s["end"]
        if start < cursor or s["decision"] != "TRIAL" or raw[start:end] != s["token"].encode("ascii"):
            raise ValueError("Invalid selected call.")
        parts.extend([raw[cursor:start], b"pve_exact"])
        offsets.append(start + delta)
        delta += len(b"pve_exact") - (end - start)
        cursor = end
    if modified != b"".join(parts) + raw[cursor:]:
        raise ValueError("The reconstructed project includes unrelated changes.")
    old._check(source, original, adapted, build, sites, offsets)
