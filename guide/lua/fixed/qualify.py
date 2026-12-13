"""Replay or qualify a restricted fixed-point path in the Lua 5.4.8 CLI."""
import argparse
import difflib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from guide.lua import qualify_decimal as decimal
from portlab.target import capture, digest, target

OLD = decimal.HERE / "decimal-record"
PLAN = json.loads((HERE / "plan.json").read_bytes())
ENGINE = (*decimal.ENGINE, "qualification/fixed.h", "guide/lua/fixed/lua_fixed.h",
          "guide/lua/fixed/plan.json", "guide/lua/fixed/qualify.py", "guide/lua/fixed/guards.c")
SYSTEMS = ("linux", "qnx")
PROGRAMS = ("decimal", "fixed", "guards")
ARMS = tuple(f"{system}-{name}" for system in SYSTEMS for name in PROGRAMS)
FILES = ("inputs", "identity.txt", "fixed.patch", "build.json", "executions.json",
         *(arm + ".txt" for arm in ARMS))
GUARDS = b"PASS forms=20 directed=3 synthetic_radix=1 capacity=3 errno=1 tie=1\n"
V9_BUILD = "5716d7a7c33598f69f10750248e2ca0864b0fcfcc99ba254f186564fb99f9357"
PATCH_SHA = "e3e13f1f311a09e8f8d3e450ab06094d81f206e8082ba16869ee1d5b79f61513"
ADAPTED_SHA = "d10a882ae75c5194a4ecfa8b6e5dcc32d7799fd15405d6c282d946b66e99b503"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def adapt(original, config):
    check(digest(original) == PLAN["lstrlib_sha256"] and
          digest(config) == decimal.PLAN["luaconf_sha256"], "Wrong Lua source or configuration")
    header = b'#include "lua.h"'
    site = b"          nb = l_sprintf(buff, maxitem, form, (LUAI_UACNUMBER)n);"
    check(original.count(site) == original.count(header) == 1, "Unexpected format call")
    edited = original.replace(header, header + b'\n#include "lua_fixed.h"')
    guarded = (b"          nb = pve_lua_fixed(buff, (size_t)maxitem, form, n);\n"
               b"          if (nb < 0)\n  " + site)
    return edited.replace(site, guarded)


def patch(original, edited):
    return "".join(difflib.unified_diff(original.decode().splitlines(True),
                    edited.decode().splitlines(True), "original/src/lstrlib.c",
                    "adapted/src/lstrlib.c")).encode()


def series():
    for i in range(76):
        raw = bytes.fromhex(digest(f"{PLAN['holdout']}/{i}".encode()))
        exp = int.from_bytes(raw[:2], "big")
        e = (exp % 2047, 1075 + exp % 64, 1000 + exp % 48, 1139 + exp % 908)[i % 4]
        bits = (int.from_bytes(raw[2:10], "big") & 0x800fffffffffffff) | e << 52
        yield "holdout", f"{bits:016x}", f"%.{i // 4}f"
    for bits, form in PLAN["boundaries"]:
        yield "boundary", bits, form
    for bits in PLAN["native_words"]:
        for form in PLAN["native_formats"]:
            yield "native", bits, form
    for bits in PLAN["nonfinite"]:
        yield "native", bits, "%f"
    for form in PLAN["invalid_formats"]:
        yield "invalid", "3ff0000000000000", form


def probe():
    rows = "".join('  {"' + bits + '", "' + form + '"},\n' for _, bits, form in series())
    return decimal.probe() + ("""local extra = {
""" + rows + """}
for i, row in ipairs(extra) do
  local bytes = row[1]:gsub("..", function(h) return string.char(tonumber(h, 16)) end)
  local n = string.unpack(">d", bytes)
  local seen = string.pack(">d", n):gsub(".", function(c) return string.format("%02x", string.byte(c)) end)
  local ok, text = pcall(string.format, row[2], n)
  print(i, seen, row[2], ok and ("[" .. text .. "]") or "error")
end
""").encode()


def oracle(bits, form):
    """Decode binary64 directly, scale an integer ratio and apply one ties-even rounding."""
    n = int(bits, 16)
    e = (n >> 52) & 2047
    check(e != 2047, "Nonfinite input in fixed-point oracle")
    p = 6 if form == "%f" else int(form[2:-1])
    mantissa = (n & ((1 << 52) - 1)) + ((1 << 52) if e else 0)
    shift = max(e, 1) - 1075
    divisor = 1 << max(0, -shift)
    q, r = divmod((mantissa * 10**p) << max(0, shift), divisor)
    q += 2*r > divisor or (2*r == divisor and q % 2 == 1)
    text = str(q).zfill(p + 1)
    result = ("-" if n >> 63 else "") + (text[:-p] + "." + text[-p:] if p else text)
    numeric = struct.unpack(">d", bytes.fromhex(bits))[0]
    check(format(numeric, f".{p}f") == result, "Reference disagreement")
    return result


def inspect(raw, system, name):
    n = len(decimal.cases())
    rows = raw.splitlines(keepends=True)
    extras = list(series())
    check(len(rows) == n + len(extras) and raw.endswith(b"\n"), "Incomplete capture")
    legacy = b"".join(rows[:n])
    measured = decimal.inspect_results(legacy)
    check(not measured["decimal_mismatches"], "Decimal input regression")
    if name == "decimal":
        check(legacy == (OLD / (system + "-adapted.txt")).read_bytes(), "V9 baseline changed")
    expected_misses = ["5e+22", "9007199254740993.0"] if (system, name) == ("qnx", "decimal") else []
    check(measured["legacy_format_mismatches"] == expected_misses, "Wrong historical fixed output")
    for row in rows[:8]:
        _, bits, text = row.decode("ascii").removesuffix("\n").split("\t")
        if not expected_misses:
            check(text == oracle(bits, "%.6f"), "Historical oracle disagreement")
    differences = {"holdout": [], "boundary": []}
    native = []
    for i, ((group, bits, form), row) in enumerate(zip(extras, rows[n:]), 1):
        idx, seen, code, output = row.decode("ascii").removesuffix("\n").split("\t")
        check((idx, seen, code) == (str(i), bits, form), "Unexpected index, word or format")
        if group == "invalid":
            check(output == "error", "Invalid format accepted")
            continue
        check(re.fullmatch(r"\[[ -~]+\]", output), "Missing printable Lua result")
        if group == "native":
            native.append(output)
            continue
        text = output[1:-1]
        reference = oracle(bits, form)
        check(re.fullmatch(r"-?\d+(?:\.\d+)?", text), "Malformed fixed result")
        if text != reference:
            check((system, name) == ("qnx", "decimal"), "Fixed oracle mismatch")
            differences[group].append(i)
    return {"legacy_misses": expected_misses, "wrong_rows": differences}, native


def commands():
    data = (OLD / "build.json").read_bytes()
    check(digest(data) == V9_BUILD, "Unknown V9 compiler recipe")
    for command in json.loads(data)["commands"]:
        if command[-1] == "adapted":
            yield [*command[:-1], "decimal"]
            yield ["../../lstrlib.c" if x == "lstrlib.c" else x for x in command[:-1]] + ["fixed"]
            yield [*command[:command.index("lapi.c")], "../../guards.c", "-lm", "-o", "guards"]


def sources():
    return {"archive": decimal.PLAN["archive_sha256"], "luaconf.h": decimal.PLAN["luaconf_sha256"],
            "original/lobject.c": decimal.PLAN["lobject_sha256"], "lobject.c": decimal.ADAPTED_SHA,
            "original/lstrlib.c": PLAN["lstrlib_sha256"], "lstrlib.c": ADAPTED_SHA,
            **{Path(k).name: digest((ROOT / k).read_bytes()) for k in ENGINE if k.endswith((".h", ".c"))}}


def fingerprint(record):
    return {"engine": {p: digest((ROOT / p).read_bytes()) for p in ENGINE},
            "record": {p: digest((record / p).read_bytes()) for p in FILES}}


def evaluate(record):
    check(fingerprint(record) == json.loads((record / "manifest.json").read_bytes()), "Record changed")
    check((record / "identity.txt").read_bytes() == b"QNX 8.0.0 x86pc\n", "Wrong target")
    check((record / "inputs").read_bytes() == probe(), "Wrong Lua workload")
    check(digest((record / "fixed.patch").read_bytes()) == PATCH_SHA, "Wrong source patch")
    check(digest((OLD / "LUA-LICENSE").read_bytes()) == decimal.LICENSE_SHA, "Lua notice changed")
    check(digest((OLD / "source.patch").read_bytes()) == decimal.PATCH_SHA, "Decimal patch changed")
    build = json.loads((record / "build.json").read_bytes())
    check(build["sources"] == sources() and build["commands"] == list(commands()), "Wrong build")
    binaries = build["binaries"]
    check(set(binaries) == set(ARMS) and all(re.fullmatch("[0-9a-f]{64}", v)
          for v in binaries.values()) and len(set(binaries.values())) == len(ARMS), "Wrong binaries")
    receipts = json.loads((record / "executions.json").read_bytes())
    expected = {arm: {"binary": binaries[arm], "output": digest((record / (arm + ".txt")).read_bytes())}
                for arm in ARMS}
    check(receipts == expected, "Build and execution receipts disagree")
    results = {}
    for system in SYSTEMS:
        check((record / (system + "-guards.txt")).read_bytes() == GUARDS, "Guard probe failed")
        fallback = {}
        for name in ("decimal", "fixed"):
            arm = system + "-" + name
            results[arm], fallback[name] = inspect((record / (arm + ".txt")).read_bytes(), system, name)
        check(fallback["decimal"] == fallback["fixed"], "Native format changed")
    counts = {key: sum(k == key for k, _, _ in series()) for key in ("holdout", "boundary", "native", "invalid")}
    return {"decision": "ACCEPT_LUA_RESTRICTED_FIXED", "per_cli": counts,
            "legacy_per_cli": {"decimal": 39, "hex": 5, "nil": 6, "printed": 8}, "arms": results}


def replay(record):
    result = evaluate(record)
    check(result == json.loads((record / "decision.json").read_bytes()), "Saved decision differs")
    return result


def prepare(archive, record, work):
    """Extract the pinned archive into a disposable tree and stage two separate C units."""
    source = sources()
    check(digest(archive.read_bytes()) == source["archive"], "Use the Lua 5.4.8 archive")
    with tarfile.open(archive) as tar:
        tar.extractall(work, filter="data")
    src = work / "lua-5.4.8/src"
    config = (src / "luaconf.h").read_bytes()
    original = (src / "lstrlib.c").read_bytes()
    modified = adapt(original, config)
    (work / "lobject.c").write_bytes(decimal.adapt((src / "lobject.c").read_bytes(), config))
    (work / "lstrlib.c").write_bytes(modified)
    for name in ENGINE:
        if name.endswith((".h", ".c")):
            shutil.copyfile(ROOT / name, work / Path(name).name)
    (record / "fixed.patch").write_bytes(patch(original, modified))
    check(digest((record / "fixed.patch").read_bytes()) == PATCH_SHA, "Patch identity differs")
    return src, source


def verify_inputs(src, work, source):
    for name, sha in source.items():
        if name == "archive":
            continue
        path = src / Path(name).name if "/" in name or name == "luaconf.h" else work / name
        check(digest(path.read_bytes()) == sha, f"Unexpected source {name}")


def qualify(archive, disk, out):
    check(not any(p.is_symlink() for p in (out, *out.absolute().parents)), "Symlink in output path")
    out.mkdir()
    record = out / "record"
    record.mkdir()
    with tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
        work = Path(temp)
        src, source = prepare(archive, record, work)
        verify_inputs(src, work, source)
        payload = work / "payload"
        payload.mkdir()
        for folder in (record, payload):
            (folder / "inputs").write_bytes(probe())
        recipes = list(commands())
        build = {"sources": source, "commands": recipes, "binaries": {}}
        executions = {}
        for arm, recipe in zip(ARMS, recipes, strict=True):
            system, name = arm.split("-")
            dest = (work if system == "linux" else payload) / name
            subprocess.run([*recipe[:-1], str(dest)], cwd=src, check=True, timeout=180)
            build["binaries"][arm] = digest(dest.read_bytes())
            if system == "linux":
                args = [] if name == "guards" else ["payload/inputs"]
                raw = subprocess.check_output(["./" + name, *args], cwd=work,
                                              env={"LC_ALL": "C", "TZ": "UTC0"}, timeout=30)
                (record / (arm + ".txt")).write_bytes(raw)
                executions[arm] = {"binary": digest(dest.read_bytes()), "output": digest(raw)}
                if name == "guards":
                    check(raw == GUARDS, "Linux guard probe failed")
                else:
                    inspect(raw, system, name)
        decimal.save(record / "build.json", build)
        verify_inputs(src, work, source)
        with target(disk, payload, out / "guest.log") as run:
            (record / "identity.txt").write_bytes(run("uname -srm"))
            for name in PROGRAMS:
                arm = "qnx-" + name
                sha = run("openssl dgst -sha256 " + name).split()[-1].decode("ascii")
                raw = capture(run, "./" + name + ("" if name == "guards" else " inputs"))
                (record / (arm + ".txt")).write_bytes(raw)
                executions[arm] = {"binary": sha, "output": digest(raw)}
        decimal.save(record / "executions.json", executions)
        decimal.save(record / "manifest.json", fingerprint(record))
        decision = evaluate(record)
        decimal.save(record / "decision.json", decision)
        verify_inputs(src, work, source)
        with tempfile.TemporaryDirectory(dir=out) as staging:
            approved = Path(staging) / "approved"
            approved.mkdir()
            for name in ("lobject.c", "lstrlib.c", "exact.h", "fixed.h", "lua_fixed.h"):
                shutil.copyfile(work / name, approved / name)
                check(digest((approved / name).read_bytes()) == source[name], "Overlay mismatch")
            shutil.copyfile(OLD / "LUA-LICENSE", approved / "LUA-LICENSE")
            shutil.copyfile(ROOT / "LICENSE", approved / "PVE-LICENSE")
            approved.rename(out / "approved")
        return decision


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--record", type=Path)
    source.add_argument("--archive", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--disk", type=Path)
    args = parser.parse_args()
    try:
        if args.record:
            if args.disk or args.out:
                parser.error("Use --record alone for offline replay")
            result = replay(args.record)
        else:
            if not args.disk or not args.out or sys.platform != "linux" or sys.version_info < (3, 12):
                parser.error("Fresh run needs Linux, Python 3.12+, --archive, --disk and --out")
            result = qualify(args.archive, args.disk, args.out)
        print(json.dumps(result, indent=2))
    except (OSError, RuntimeError, TypeError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit("REVIEW | " + str(exc))
