"""Direct literal C decimal calls. Produce proposals only, never approved exports."""
import difflib
import json
import re
import shutil
import subprocess

from capture import CC, FLAGS, HERE, ROOT, check, digest, hashes, save

SIGNATURES = {"printf": "int (const char *, ...)",
              "snprintf": "int (char *, unsigned long, const char *, ...)"}
ITEM = re.compile(r"(?P<prefix>[^%]*(?:%s[^%]*)?)"
                  r"(?P<spec>%[-+ #0]*(?P<w>\*|[1-9]\d?)?"
                  r"(?:\.(?P<p>\*|\d{0,2}))?[fFeEgG])(?P<suffix>[^%]*)", re.ASCII)


def walk(node):
    yield node
    for child in node.get("inner", ()):
        yield from walk(child)


def bare(node):
    while node.get("kind") == "ImplicitCastExpr" and node["castKind"] in (
            "FunctionToPointerDecay", "NoOp", "ArrayToPointerDecay"):
        node = node["inner"][0]
    return node


def shape(api, form, types):
    """The fixed arguments were checked by clang. Require exact promoted varargs."""
    if not form.isascii() or "\0" in form or len(form) > 120:
        return None
    match = ITEM.fullmatch(form)
    if not match:
        return None
    d = match.groupdict()
    if api == "snprintf" and (d["prefix"] or d["suffix"]):
        return None
    d["key"] = "%s" in d["prefix"]
    d["width"] = d.pop("w") == "*"
    d["precision"] = d.pop("p") == "*"
    expected = (["const char *"] if d["key"] else []) + ["int"] * (d["width"] + d["precision"]) + ["double"]
    if types != expected:
        return None
    return d


def active(src, command):
    lines = {}
    text = subprocess.check_output([*command, "-E", src.name], cwd=src.parent, timeout=60)
    line, path = 0, ""
    for row in text.splitlines():
        marker = re.match(rb'^# (\d+) "([^"]*)"', row)
        if marker:
            line, path = int(marker[1]), marker[2].decode()
        else:
            if path in (src.name, "./"+src.name):
                lines.setdefault(line, []).append(row.strip().decode("utf-8", errors="replace"))
            line += 1
    return lines


def inspect(directory, units, extra=()):
    flags = [*FLAGS, "-I.", *extra]
    files = hashes(directory)
    result = {"sources": files, "units": units, "flags": flags, "toolchains": CC,
              "proposals": [], "review": []}
    config = digest(json.dumps(result, sort_keys=True).encode())
    for filename in units:
        src = directory/filename
        raw = src.read_bytes()
        check(not re.search(rb"\bpve_(?:c_|site_|format_|dec\b)", raw), "Reserved helper collision")
        tree = json.loads(subprocess.check_output(
            [*CC["linux"], *flags, "-Xclang", "-ast-dump=json", "-fsyntax-only", filename],
            cwd=directory, timeout=60))
        paths = {os: active(src, [*cmd, *flags]) for os, cmd in CC.items()}
        declarations = {n["id"]: n for n in tree["inner"] if n["kind"] == "FunctionDecl"}
        for fn in declarations.values():
            if "includedFrom" in fn.get("loc", {}):
                continue
            check(fn.get("name") not in SIGNATURES, "User supplied a formatting routine")
            for call in walk(fn):
                if call.get("kind") != "CallExpr":
                    continue
                callee, *args = call["inner"]
                ref = bare(callee).get("referencedDecl", {})
                api = ref.get("name")
                if api not in SIGNATURES:
                    continue
                dec = declarations.get(ref.get("id"), {})
                loc = call["range"]["begin"]
                start = loc.get("offset", loc.get("expansionLoc", {}).get("offset", 0))
                line = raw.count(b"\n", 0, start)+1
                site = {"file": filename, "function": fn["name"], "line": line,
                        "offset": start, "api": api, "source": files[filename], "config": config}
                index = 0 if api == "printf" else 2
                literal = bare(args[index]) if len(args) > index else {}
                try:
                    form = json.loads(literal.get("value", "null"))
                except ValueError:
                    form = None
                if literal.get("kind") != "StringLiteral" or not isinstance(form, str):
                    result["review"].append(dict(site, reason="Require a literal format"))
                    continue
                if not re.search(r"%[-+ 0#0-9.*hlL]*[aAeEfFgG]", form) and not any(
                        n["type"]["qualType"] in ("double", "long double") for n in args):
                    continue
                types = [n["type"].get("desugaredQualType", n["type"]["qualType"])
                         for n in args[index+1:]]
                parsed = shape(api, form, types)
                end = call["range"]["end"].get("offset", -1)+1
                text = raw[start:end].decode()
                site.update(form=form, types=types, end=end, text=text, signature=ref.get("type",{}).get("qualType"))
                previous = declarations.get(dec.get("previousDecl"), {})
                if (not parsed or site["signature"] != SIGNATURES[api]
                        or not previous.get("isImplicit") or dec.get("storageClass") != "extern"
                        or "includedFrom" not in dec.get("loc", {})
                        or "expansionLoc" in loc or "spellingLoc" in loc
                        or "expansionLoc" in literal.get("range", {}).get("begin", {})
                        or not text.startswith(api+"(") or "\n" in text
                        or any("expansionLoc" in n.get("range", {}).get("begin", {}) for n in walk(call))
                        or any(sum(v.count(text) for v in rows.get(line, ())) != 1 for rows in paths.values())):
                    result["review"].append(dict(site, reason="Unsupported binding, format, argument types or active line"))
                    continue
                site["id"] = digest(json.dumps(site, sort_keys=True).encode())
                site["shape"] = parsed
                result["proposals"].append(site)
    check(files == hashes(directory), "Source changed during inspection")
    return result


def wrapper(site, index, selected, trace):
    """Typed signatures keep all argument expressions intact at each call."""
    d, api = site["shape"], site["api"]
    stream = api == "printf"
    params = [] if stream else ["char *out", "size_t cap"]
    argv = [] if stream else ["out", "cap"]
    params.append("const char *form")
    argv.append("form")
    for flag, decl, arg in [("key", "const char *key", "key"), ("width", "int w", "w"),
                            ("precision", "int p", "p")]:
        if d[flag]:
            params.append(decl)
            argv.append(arg)
    params.append("double x")
    argv.append("x")
    lines = [f"static inline int pve_site_{index}({', '.join(params)}) {{",
             "    int n = -1, result;"]
    if selected:
        if stream:
            lines.append("    char out[PVE_C_BYTES];")
            fmt = json.dumps(d["prefix"]+"%s"+d["suffix"])
            call = f"printf({fmt}, " + ("key, " if d["key"] else "") + "out)"
        else:
            call = "n"
        cap = "sizeof out" if stream else "cap"
        w, p = "w" if d["width"] else "0", "p" if d["precision"] else "0"
        lines += [f'    n = pve_c_try(out, {cap}, "{d["spec"]}", {w}, {p}, x);',
                  f"    if (n >= 0) result = {call};", "    else"]
    lines.append(f"        result = {api}({', '.join(argv)});")
    if trace:
        route = "'C' : 'F'" if selected else "'C' : 'N'"
        lines += ["    int saved_errno = errno;", "    fenv_t state;", "    uint64_t bits;",
                  "    memcpy(&bits, &x, sizeof bits);", "    if (fegetenv(&state)) return -1;",
                  f'    fprintf(stderr, "{index} %c %016llx %d\\n", n >= 0 ? {route},',
                  "            (unsigned long long)bits, result);",
                  "    if (fesetenv(&state)) return -1;", "    errno = saved_errno;"]
    return "\n".join(lines+["    return result;", "}"])+"\n"


def overlay(src, out, record, report, mask, trace):
    check(hashes(src) == report["sources"], "Stale source selection")
    shutil.copytree(src, out)
    groups = {}
    for i, site in enumerate(report["proposals"]):
        if trace or mask & (1 << i):
            groups.setdefault(site["file"], []).append((i, site))
    delta = []
    for name, sites in groups.items():
        original = raw = (src/name).read_bytes()
        prelude = '/* PVE decimal output trial */\n#include "cformat.h"\n'
        for i, site in reversed(sites):
            a = site["offset"]
            check(raw[a:site["end"]].decode() == site["text"], "Incorrect source range")
            raw = raw[:a] + f"pve_site_{i}".encode() + raw[a+len(site["api"]):]
            prelude += wrapper(site, i, bool(mask & (1 << i)), trace)
        changed = (prelude + "#line 1\n").encode()+raw
        (out/name).write_bytes(changed)
        delta.extend(difflib.unified_diff(original.decode().splitlines(True),
                                          changed.decode().splitlines(True), "a/"+name, "b/"+name))
    if groups:
        for path in (HERE/"cformat.h", ROOT/"guide/lua/extended/lua_decimal_format.h", ROOT/"LICENSE"):
            dest = out/("PVE-LICENSE" if path.name=="LICENSE" else path.name)
            check(not dest.exists(), "Helper file collision")
            shutil.copyfile(path, dest)
    if delta:
        record.write_bytes("".join(delta).encode())
    return out

