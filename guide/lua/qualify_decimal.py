"""Qualify one decimal macro use in the pinned generic Lua 5.4.8 interpreter."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from portlab.target import capture, digest, target
from qualification.cases import word

PLAN = json.loads((HERE / "decimal-plan.json").read_bytes())
ENGINE = ("guide/lua/qualify_decimal.py", "guide/lua/decimal-plan.json",
          "qualification/exact.h", "qualification/cases.py", "portlab/target.py")
ARMS = ("linux-original", "linux-adapted", "qnx-original", "qnx-adapted")
RAW = ("inputs", "identity.txt", "source.patch", "LUA-LICENSE", "build.json", "executions.json",
       *(arm + ".txt" for arm in ARMS))
# Independent of the record manifest. These identify the reviewed single-site
# transformation and the compiler argument lists with only the output paths removed.
PATCH_SHA = "1e64538953466ab0134c9633f88c4047684cb6a17869717807eba301c0c1d57e"
ADAPTED_SHA = "7cb6c4a3db64a16c505282f1a9ba3673573a1254763a0f08af4ec564390d4cc8"
LICENSE_SHA = "a2de7bf6ddfdde7b8f9d014308a8f820deff40e745754a32783433a54cece894"
COMMANDS_SHA = "cfde784631fc51f26bf7bdfd1110c68e195f6edca4b91de9389b8a21219fd43e"


def save(path, data):
    path.write_bytes((json.dumps(data, sort_keys=True, indent=2) + "\n").encode())


def cases():
    tokens = PLAN["legacy"] + PLAN["decimal"]
    for i in range(24):
        raw = hashlib.sha256(f"pve-lua-decimal-v9/{i}".encode()).digest()
        value = int.from_bytes(raw[:8], "big") % 99999999999999 + 1
        tokens.append(("-" if i % 2 else "") + str(value) + "e-7")
    rows = []
    for token in tokens + PLAN["hex"]:
        is_hex = "0x" in token.lower()
        number = float.fromhex(token) if is_hex else float(token)
        expected = struct.pack(">d", number).hex()
        if not is_hex and expected != f"{word(token):016x}":
            raise ValueError("Reference disagreement at " + token)
        rows.append(("hex" if is_hex else "decimal", token, expected))
    return rows + [("invalid", token, "nil") for token in PLAN["invalid"]]


def probe():
    values = ", ".join(json.dumps(token) for _, token, _ in cases())
    return ("""local inputs = {""" + values + """}
for i, s in ipairs(inputs) do
  local n = tonumber(s)
  if n == nil then
    print(i, "nil", "-")
  else
    local bytes = string.pack(">d", n)
    local hex = bytes:gsub(".", function(c) return string.format("%02x", string.byte(c)) end)
    print(i, hex, i <= 8 and string.format("%.6f", n) or "-")
  end
end
""").encode()


def inspect_results(data):
    rows = data.decode("ascii").splitlines()
    mismatches = []
    printed = []
    expected_rows = cases()
    if len(rows) != len(expected_rows):
        raise ValueError("Incomplete Lua capture")
    for idx, (line, (family, token, expected)) in enumerate(zip(rows, expected_rows), 1):
        number, observed, output = line.split("\t")
        if number != str(idx):
            raise ValueError("Unexpected Lua row index")
        if family == "invalid":
            if (observed, output) != ("nil", "-"):
                raise ValueError("Malformed numeral was accepted")
            continue
        if not re.fullmatch(r"[0-9a-f]{16}", observed):
            raise ValueError("Missing binary64 observation")
        if observed != expected:
            if family == "hex":
                raise ValueError("Hexadecimal control changed")
            mismatches.append({"input": token, "expected": expected, "observed": observed})
        if idx <= len(PLAN["legacy"]):
            reference = struct.unpack(">d", bytes.fromhex(expected))[0]
            if not re.fullmatch(r"-?[0-9]+\.[0-9]{6}", output):
                raise ValueError("Malformed fixed-point observation")
            if output != format(reference, ".6f"):
                printed.append(token)
        elif output != "-":
            raise ValueError("Unexpected formatted field")
    return {"decimal_mismatches": mismatches, "legacy_format_mismatches": printed}


def fingerprint(record):
    return {"engine": {name: digest((ROOT/name).read_bytes()) for name in ENGINE},
            "files": {name: digest((record/name).read_bytes()) for name in RAW}}


def check_build(record, build):
    if digest((record/"source.patch").read_bytes()) != PATCH_SHA:
        raise ValueError("Unexpected Lua conversion patch")
    if digest((record/"LUA-LICENSE").read_bytes()) != LICENSE_SHA:
        raise ValueError("Lua notice does not match the release")
    if (build["upstream"] != PLAN["archive_sha256"] or build["original"] != PLAN["lobject_sha256"]
            or build["adapted"] != ADAPTED_SHA or build["config"] != PLAN["luaconf_sha256"]
            or build["helper"] != digest((ROOT/"qualification/exact.h").read_bytes())):
        raise ValueError("Incorrect Lua source identity")
    arguments = json.dumps(build["commands"], separators=(",", ":")).encode()
    if digest(arguments) != COMMANDS_SHA:
        raise ValueError("Unexpected Lua compiler arguments")
    binaries = build["binaries"]
    if not isinstance(binaries, dict) or set(binaries) != set(ARMS):
        raise ValueError("Incomplete Lua build receipt")
    if any(not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha) for sha in binaries.values()):
        raise ValueError("Invalid Lua binary digest")
    if len(set(binaries.values())) != len(ARMS):
        raise ValueError("Distinct Lua builds require distinct program digests")


def evaluate(record):
    if fingerprint(record) != json.loads((record/"manifest.json").read_bytes()):
        raise ValueError("Lua capture or engine changed")
    if (record/"identity.txt").read_text().strip() != "QNX 8.0.0 x86pc":
        raise ValueError("Unrecognized target")
    if (record/"inputs").read_bytes() != probe():
        raise ValueError("Unexpected Lua script")
    build = json.loads((record/"build.json").read_bytes())
    check_build(record, build)
    results = {arm: inspect_results((record/(arm+".txt")).read_bytes()) for arm in ARMS}
    for arm in ARMS:
        errors = results[arm]["decimal_mismatches"]
        if bool(errors) != (arm == "qnx-original"):
            raise ValueError("Unexpected decimal results for " + arm)
    executions = json.loads((record/"executions.json").read_bytes())
    expected = {arm: {"binary": build["binaries"][arm],
                      "output": digest((record/(arm+".txt")).read_bytes())} for arm in ARMS}
    if executions != expected:
        raise ValueError("Lua execution receipts differ from the builds or recorded outputs")
    for system in ("linux", "qnx"):
        before = results[system+"-original"]["legacy_format_mismatches"]
        after = results[system+"-adapted"]["legacy_format_mismatches"]
        if not set(after).issubset(before):
            raise ValueError("A correct fixed-point output regressed")
    counts = {key: sum(row[0] == key for row in cases()) for key in ("decimal", "hex", "invalid")}
    return {"decision": "ACCEPT_DECIMAL_ONLY", "counts": counts, "arms": results}


def adapt(original, config):
    if digest(original) != PLAN["lobject_sha256"] or digest(config) != PLAN["luaconf_sha256"]:
        raise ValueError("Unexpected Lua conversion source")
    # The hexadecimal macro delegates to the decimal macro. Leave the definitions
    # alone and bind just the false branch of the checked source conditional.
    header = b'#include "lua.h"'
    decimal = b"lua_str2number(s, &endptr)"
    guard = b"""#include "exact.h"
_Static_assert(_Generic((lua_Number)0, double: 1, default: 0), "Lua double required");
"""
    patched = original.replace(header, header + b"\n/* PVE decimal conversion */\n" + guard, 1)
    return patched.replace(decimal, b"pve_exact(s, &endptr)", 1)


def qualify(archive, disk, out):
    if digest(archive.read_bytes()) != PLAN["archive_sha256"]:
        raise ValueError("Use the pinned Lua 5.4.8 archive")
    if any(p.is_symlink() for p in (out, *out.absolute().parents)):
        raise ValueError("Use a new output directory without symlinks")
    out.mkdir()
    record = out/"record"
    record.mkdir()
    with tempfile.TemporaryDirectory(dir="/var/tmp") as temp:
        work = Path(temp)
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter="data")
        src = work/"lua-5.4.8/src"
        original = (src/"lobject.c").read_bytes()
        config = (src/"luaconf.h").read_bytes()
        modified = adapt(original, config)
        delta = difflib.unified_diff(original.decode().splitlines(True), modified.decode().splitlines(True),
                                     "original/src/lobject.c", "adapted/src/lobject.c")
        (record/"source.patch").write_bytes("".join(delta).encode())
        copyright_text = (src/"lua.h").read_bytes()
        start = copyright_text.index(b"* Copyright (C) 1994-2025 Lua.org, PUC-Rio.")
        end = copyright_text.index(b"THE SOFTWARE.", start) + len(b"THE SOFTWARE.")
        (record/"LUA-LICENSE").write_bytes(copyright_text[start:end] + b"\n")
        (record/"inputs").write_bytes(probe())
        payload = work/"payload"
        payload.mkdir()
        shutil.copyfile(record/"inputs", payload/"inputs")
        unit = work/"lobject.c"
        unit.write_bytes(modified)
        shutil.copyfile(ROOT/"qualification/exact.h", work/"exact.h")
        common = sorted(p.name for p in src.glob("*.c") if p.name not in ("lobject.c", "luac.c"))
        build = {"upstream": PLAN["archive_sha256"], "original": digest(original),
                 "adapted": digest(unit.read_bytes()), "config": digest(config),
                 "helper": digest((work/"exact.h").read_bytes()), "binaries": {}, "commands": []}
        executions = {}
        for system, compiler, dest in (("linux", ["clang-17"], work), ("qnx", ["qcc", "-Vgcc_ntox86_64"], payload)):
            for name, location in (("original", "lobject.c"), ("adapted", os.path.relpath(unit, src))):
                # Run both links against identical untouched CLI and library units.
                command = [*compiler, "-std=c11", "-O2", "-I.", *common, location, "-lm", "-o", str(dest/name)]
                subprocess.run(command, cwd=src, check=True, timeout=150)
                build["commands"].append([*command[:-1], name])
                arm = system+"-"+name
                build["binaries"][arm] = digest((dest/name).read_bytes())
                if system == "linux":
                    raw = subprocess.check_output(["./"+name, "payload/inputs"], cwd=work,
                                                  env={"LC_ALL":"C", "TZ":"UTC0"}, timeout=30)
                    (record/(arm+".txt")).write_bytes(raw)
                    executions[arm] = {"binary": digest((work/name).read_bytes()), "output": digest(raw)}
        save(record/"build.json", build)
        check_build(record, build)
        with target(disk, payload, out/"guest.log") as run:
            (record/"identity.txt").write_bytes(run("uname -srm"))
            for name in ("original", "adapted"):
                binary = run("openssl dgst -sha256 "+name).split()[-1].decode("ascii")
                raw = capture(run, "./"+name+" inputs")
                (record/("qnx-"+name+".txt")).write_bytes(raw)
                executions["qnx-"+name] = {"binary": binary, "output": digest(raw)}
        save(record/"executions.json", executions)
        save(record/"manifest.json", fingerprint(record))
        result = evaluate(record)
        save(record/"decision.json", result)
        if (original != (src/"lobject.c").read_bytes() or modified != unit.read_bytes()
                or config != (src/"luaconf.h").read_bytes()
                or digest((work/"exact.h").read_bytes()) != build["helper"]):
            raise ValueError("A Lua build input changed")
        with tempfile.TemporaryDirectory(dir=out) as staging:
            overlay = Path(staging)/"overlay"
            overlay.mkdir()
            for p in (unit, work/"exact.h", record/"LUA-LICENSE", record/"decision.json"):
                shutil.copyfile(p, overlay/p.name)
            shutil.copyfile(ROOT/"LICENSE", overlay/"PVE-LICENSE")
            overlay.rename(out/"approved")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--record", type=Path)
    source.add_argument("--archive", type=Path)
    parser.add_argument("--disk", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        if args.record:
            if args.disk or args.out:
                parser.error("Use --record alone for replay")
            decision = evaluate(args.record)
            if decision != json.loads((args.record/"decision.json").read_bytes()):
                raise ValueError("Saved Lua decision differs from observations")
        else:
            if not args.out or not args.disk or sys.platform != "linux" or sys.version_info < (3,12):
                parser.error("Fresh run needs Linux, Python 3.12+, --archive, --disk and --out")
            decision = qualify(args.archive, args.disk, args.out)
        print(json.dumps(decision, indent=2))
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit("REVIEW | " + str(exc))
