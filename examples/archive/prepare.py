"""Materialize the pinned sources and line contracts. No builds or downloads."""
from pathlib import Path
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
import shutil
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from qualification.cases import word


def save(p, data):
    p.write_bytes((json.dumps(data, indent=2, sort_keys=True)+"\n").encode())


def decimal(channel, index, seed):
    h = sha256(f"pve11/{seed}/{channel}/{index}".encode()).digest()
    places = 2 + h[6] % 11
    digits = str(1 + int.from_bytes(h[:6], "big") % 99999999999999).zfill(places+1)
    return ("-" if h[7] & 1 else "") + digits[:-places] + "." + digits[-places:]


def encode(text):
    d = Decimal(text)
    ref = float(Fraction(d)) if d else (-0.0 if d.is_signed() else 0.0)
    bits = struct.pack(">d", ref).hex()
    if bits != f"{word(text):016x}":
        raise ValueError("References disagree for "+text)
    return bits


def triplet(values, group, change=False):
    words = [encode(t) for t in values]
    key = "".join(words)
    if change:
        key = f"{int(key,16) ^ 0x200:048x}"
    return {"input": "|".join([*values, key]), "group": group,
            "expected": ("CHANGED" if change else "MATCH")+" "+" ".join(words)}


def cases(seed):
    base = [triplet([str(i)+".25", "-4.125", "0.5"], "exact") for i in range(8)]
    base += [triplet(["1.25", "0.0", str(i)+".75"], "changed", True) for i in range(8)]
    malformed = ["bad", "1|2", "1|2|3|0"] + [
        s+"|"+"0"*48 for s in ("false|2|3", "1|null|3", "1|2|oops", "1|2|inf", "1|2|1e999")]
    base += [dict(group="invalid", input=s, expected="INVALID") for s in malformed]
    n = 96 if seed == "qualification" else 12
    held = [triplet([decimal(c, i, seed) for c in ("A","B","C")], seed) for i in range(n)]
    return base, held


def inventory(root):
    return {p.relative_to(root).as_posix():sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def unit(file, inc=(), definitions=()):
    return dict(file=file, directory=".", arguments=["clang-17","-std=c11","-O2",
        *["-I"+p for p in inc], *["-D"+p for p in definitions], "-c",file])


def contract(root, db, selected, title, rows):
    return dict(version=1, title=title, root=root.name, files=inventory(root),
                database=db, link_order=[i["file"] for i in db], libraries=["m"],
                selected=selected, rows=rows)


def prepare(dest):
    dest.mkdir()
    app=dest/"archive"
    for key in ("src","include"):
        shutil.copytree(HERE/key,app/key)
    for name in ("cJSON","parson"):
        shutil.copytree(ROOT/"decimal/upstream"/name,app/"vendor"/name)
    shutil.copyfile(ROOT/"LICENSE",app/"LICENSE")
    sources=["vendor/cJSON/cJSON.c","vendor/parson/parson.c","src/serial.c"]
    db=[unit("src/archive.c",["include","vendor/cJSON","vendor/parson"]),
        unit(sources[0]),unit(sources[1]),unit(sources[2],["include"])]
    controls,held=cases("qualification")
    full={name:[1] for name in sources}
    for key,choice,title,rows in [
        ("full", full, "Reconcile all three channels", controls+held),
        ("partial",{name:[1] for name in sources[:2]}, "Change both JSON readers only",controls+held),
        ("controls",full,"Exact and changed archives", controls),
        ("development",full,"Development subset",cases("development")[1])]:
        save(dest/(key+".json"),contract(app,db,choice,title,rows))
    variant=db[:-1]+[unit(sources[2],["include"],["CHOOSE_AT_RUNTIME=1"])]
    save(dest/"ambiguous.json",contract(app,variant,full,"Mutable pointer control",controls))
    save(dest/"compile_commands.json",db)
    third=dest/"tomlc17"
    shutil.copytree(ROOT/"qualification/upstream/tomlc17",third)
    original=[unit("simple/simple.c"),unit("src/tomlc17.c")]
    save(dest/"upstream.json",contract(third,original,{"src/tomlc17.c":[1]},
         "Unmodified tomlc17 simple project",[]))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
