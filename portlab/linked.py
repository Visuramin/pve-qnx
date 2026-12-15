"""Target-specific host proofs for an external function returning a conversion pointer.

There is deliberately no executable access, persistent approval or in-place edit.
Only a freshly parsed, fully linked program can be considered for a trial.
"""
from collections import defaultdict
import codecs
import re
from . import bindings, multisite, project, project_sites as sites
from .field import require
from .numeric_trial import tree_nodes
from .target import digest


def _bounded_index(index, parameter, count):
    """Prove a bounded index without assuming the sign of an int argument."""
    def literal(expr):
        node = sites._bare(expr)
        return node.get("kind") == "IntegerLiteral" and 0 <= int(node["value"]) < count

    node = sites._bare(index)
    if literal(node):
        return True
    args = node.get("inner", [])
    if node.get("kind") == "BinaryOperator" and node.get("opcode") == "%" and len(args) == 2:
        # C permits a negative remainder for signed division. Check the
        # arithmetic type after promotions, not just the literal's spelling.
        if sites._type(node) != "unsigned int":
            return False
        left, right = map(sites._bare, args)
        if (left.get("kind") in ("CStyleCastExpr", "ImplicitCastExpr")
                and left.get("castKind") == "IntegralCast" and sites._type(left) == "unsigned int"):
            left = sites._bare(left["inner"][0])
        if right.get("kind") == "ImplicitCastExpr" and right.get("castKind") == "IntegralCast":
            right = sites._bare(right["inner"][0])
        return (bindings._ref(left) == parameter["id"] and right.get("kind") == "IntegerLiteral"
                and 0 < int(right["value"]) <= count)
    if not args or bindings._ref(sites._bare(args[0])) != parameter["id"]:
        return False
    if (node.get("kind") == "BinaryOperator" and node.get("opcode") in ("==", "!=", "<", "<=", ">", ">=")
            and len(args) == 2 and sites._bare(args[1]).get("kind") == "IntegerLiteral"):
        return count >= 2  # C comparisons yield 0 or 1.
    if node.get("kind") == "ConditionalOperator" and len(args) == 3:
        return all(literal(arm) for arm in args[1:])
    # The right operand is a nonnegative int literal smaller than count.
    # Masking by it cannot set the sign bit or any bit outside the mask.
    return (node.get("kind") == "BinaryOperator" and node.get("opcode") == "&"
            and sites._type(node) == "int" and len(args) == 2 and literal(args[1]))


def _immutable(body, parameter):
    """A const local with no intervening statements and one return use."""
    stmts = body.get("inner", [])
    if (len(stmts)!=2 or stmts[0].get("kind")!="DeclStmt" or
            len(stmts[0].get("inner",[]))!=1 or stmts[1].get("kind")!="ReturnStmt" or
            len(stmts[1].get("inner",[]))!=1):
        return []
    var=stmts[0]["inner"][0]
    if (var.get("kind")!="VarDecl" or not var.get("init") or
            len(var.get("inner",[]))!=1 or var.get("storageClass") not in (None,"static","auto")):
        return []
    init=var["inner"][0]
    expression=stmts[1]["inner"][0]
    if not sites._pointer(expression):
        return []
    result=sites._bare(expression)
    spelling=var["type"]["qualType"]
    if sites._pointer(var,const=True) and bindings._ref(result)==var["id"]:
        return [bindings._leaf(init)]
    if init.get("kind")!="InitListExpr" or not init.get("inner") or "array_filler" in init:
        return []
    values=init["inner"]
    if result.get("kind")=="ArraySubscriptExpr":
        length=re.fullmatch(r"const [A-Za-z_]\w*\[(\d+)\]",spelling)
        arr,index=result["inner"]
        if (not length or int(length[1])!=len(values) or
                not _bounded_index(index,parameter,len(values)) or
                arr.get("castKind")!="ArrayToPointerDecay" or bindings._ref(arr["inner"][0])!=var["id"]):
            return []
    elif result.get("kind")=="MemberExpr":
        if (not spelling.startswith("const struct ") or result.get("isArrow") or
                bindings._ref(result["inner"][0])!=var["id"] or len(values)!=1):
            return []
    else:
        return []
    # All slots, including those not selected, must be the same standard
    # function. A missing element, cast or unbounded index requires review.
    return [bindings._leaf(v) for v in values]


def _provider(node, raw, symbols):
    body = node["inner"][-1]
    start, end = (sites._position(body["range"][k],raw) for k in ("begin","end"))
    decl = sites._position(node["loc"],raw)
    if not start or not end or not decl:
        return
    text = raw[decl["offset"]:end["end"]]
    if (re.search(rb"#|\\\r?\n",text) or
            any(n.get("kind") in bindings._JUMPS or
                any("expansionLoc" in loc or "spellingLoc" in loc for loc in n.get("range",{}).values())
                for n in tree_nodes(node))):
        return
    try:
        leaves=_immutable(body, node["inner"][0])
        if leaves:
            total=True
        else:
            leaves, total = bindings._returns(body)
    except ValueError:
        return
    if not total or not leaves or any(bindings._ref(n) not in symbols or
                                      not sites._plain(n,raw,"strtod") for n in leaves):
        return
    origins=[sites._position(n["range"]["begin"],raw) for n in leaves]
    return dict(name=node["name"],type=sites._type(node),declaration=decl,
                flow="linked-return",initializer="strtod",origin=origins[0],origins=origins,
                body_lines=[decl["line"],end["line"]],definition_sha256=digest(text))


def summarize(ast,raw,report):
    """Use AST IDs inside a translation unit only. Preserve stable file offsets."""
    symbols, issue = multisite._symbols(ast)
    candidates = defaultdict(list)
    imports = {}
    declined = set()
    aliases={n["name"] for n in ast["inner"] if n.get("kind")=="TypedefDecl"
             and n.get("name") and sites._pointer(n)}
    for decl in ast["inner"]:
        if decl.get("id") in symbols and not decl.get("isImplicit"):
            params=[p for p in decl.get("inner",[]) if p.get("kind")=="ParmVarDecl"]
            if decl.get("variadic") or len(params)!=2 or any(p.get("isImplicit") for p in params):
                return {"blocked":"Require a complete written strtod prototype."}
    if issue or re.search(rb"(?m)^\s*#\s*(?:line\b|\d+|pragma\s+weak\b)",raw):
        return {"blocked":issue or "Directive changes mapping or binding."}
    for n in ast["inner"]:
        kind=n.get("kind")
        if kind=="FileScopeAsmDecl":
            return {"blocked":"Cannot bind a program containing file scope assembly."}
        if kind!="FunctionDecl":
            continue
        name=n.get("name")
        if not name:
            continue
        parts=n.get("inner",[])
        if n.get("storageClass")=="static":
            continue
        signature=sites._type(n)
        family=re.fullmatch(r"([A-Za-z_]\w*) \(int\)",signature)
        definition=bool(parts and parts[-1].get("kind")=="CompoundStmt")
        explicit=parts[:-1] if definition else parts
        if (not family or family[1] not in aliases or n.get("inline") or
                n.get("variadic") or n.get("mangledName",name)!=name or
                [p.get("kind") for p in explicit]!=["ParmVarDecl"] or
                sites._type(explicit[0])!="int"):
            declined.add(name)
            continue
        if definition:
            edge=_provider(n,raw,symbols)
            if not edge:
                declined.add(name)
            else:
                candidates[name].append(edge)
        else:
            imports[n["id"]]=signature
    requested=[]
    # V13 checks local dominance, all references, escape and type. Only
    # continue at the particular boundary where a declaration was missing.
    frontier={s["binding_chain"][-1]["origin"]["offset"]:s for s in report["sites"]
        if s.get("binding_chain") and s["decision"]=="REVIEW"
        and s["reason"] in ("External, shadowed or callback binding. Review all producers.",
                s["binding_chain"][-1]["initializer"]+
                ": Need an earlier private producer definition with a complete prototype in this file.")
        and len(s["binding_chain"][-1]["origins"])==1}
    for fn in ast["inner"]:
        if fn.get("kind")!="FunctionDecl" or "includedFrom" in fn.get("loc",{}):
            continue
        for call in tree_nodes(fn):
            if call.get("kind")!="CallExpr" or not sites._pointer(call):
                continue
            ref=multisite._direct(call)
            key=bindings._ref(ref)
            if key not in imports:
                continue
            begin=ref["range"]["begin"]
            name=ref["referencedDecl"]["name"]
            if not sites._plain(ref,raw,name):
                continue
            pos=begin["offset"]
            for site in report["sites"]:
                if (pos not in frontier or not site.get("binding_chain") or
                        site["reason"]!=frontier[pos]["reason"] or
                        site["binding_chain"][-1]["origins"]!=frontier[pos]["binding_chain"][-1]["origins"]):
                    continue
                requested.append(dict(site=site["id"],name=name,signature=imports[key]))
    return dict(definitions=dict(candidates),requests=requested,declined=sorted(declined))


def resolve(units,indexes,target):
    """Bind only within an explicit link including archive members, never the global database."""
    result=dict(target=target,units=indexes,sites=[],execution="UNMEASURED",
                approval_issued=False,usable_for_export=False)
    by_id={u["number"]:u for u in units}
    if len(set(indexes))!=len(indexes) or len({by_id[i]["file"] for i in indexes})!=len(indexes):
        return dict(result,reason="Repeated unit or configuration. Inspect a unique target.")
    defs=defaultdict(list)
    blocked=set()
    for i in indexes:
        summary=by_id[i]["link_summary"]
        if "blocked" in summary:
            return dict(result,reason=summary["blocked"])
        blocked.update(summary["declined"])
        for name,edges in summary["definitions"].items():
            defs[name].extend((i,e) for e in edges)
    for i in indexes:
        unit=by_id[i]
        for request in unit["link_summary"]["requests"]:
            site=unit["sites"][request["site"]-1]
            name=request["name"]
            if name in blocked or len(defs[name])!=1:
                continue
            provider,edge=defs[name][0]
            if provider==i or edge["type"]!=request["signature"]:
                continue
            result["sites"].append(dict(site,decision="TRIAL",targets=["strtod"],
                proof="unique strong provider in selected target",reason="Host only. Confirm active branches and output on target.",
                file=unit["file"],unit=i,provider=provider,provider_file=by_id[provider]["file"],
                provider_sha256=by_id[provider]["sha256"],consumer_sha256=unit["sha256"],
                provider_edge=edge))
    if not result["sites"]:
        declined = sorted({r["name"] for i in indexes for r in by_id[i]["link_summary"]["requests"]})
        result["reason"] = ("Review " + ", ".join(declined) +
            ". Require one matching provider, complete returns and, for tables, bounded indexes "
            "with every slot bound to strtod." if declined else
            "No proven consumer. Inspect the local pointer, its initializers and all uses.")
    return result


def trial_bytes(raw,name,selected):
    """Construct an in-memory trial after live inspection. No files or approval are created."""
    require(selected and re.fullmatch(r"[A-Za-z0-9_ .()+/-]+",name),"Select reviewed calls in one C source.")
    cursor=3 if raw.startswith(codecs.BOM_UTF8) else 0
    prefix=('/* PVE adaptation: selected decimal conversion. */\n#include "exact.h"\n#line 1 "' + name + '"\n').encode()
    chunks=[raw[:cursor],prefix]
    h=digest(raw)
    for site in selected:
        project.location(raw,site,site["token"])
        require(site["consumer_sha256"]==h and site["file"]==name and site["decision"]=="TRIAL"
                and site["targets"]==["strtod"] and site["offset"]>=cursor,
                "Stale, overlapping or unsupported linked call.")
        chunks.extend([raw[cursor:site["offset"]],b"pve_exact"])
        cursor=site["end"]
    return b"".join(chunks)+raw[cursor:]
