"""Compare date observations produced by the PVE probes on Linux and QNX 8."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
TM = ("tm_sec", "tm_min", "tm_hour", "tm_mday", "tm_mon", "tm_year",
      "tm_wday", "tm_yday", "tm_isdst")
ERRORS = ("EAGAIN", "EWOULDBLOCK", "EDOM", "EILSEQ", "EINVAL", "EOVERFLOW",
          "ERANGE", "ENOSYS", "EDEADLK", "EDEADLOCK", "EBADMSG", "EIO",
          "EINTR", "EOPNOTSUPP")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_file(path):
    require(path.is_file() and not path.is_symlink(), f"expected a regular file: {path.name}")
    with path.open("rb") as stream:
        data = stream.read(65537)
    require(len(data) <= 65536, f"input exceeds 64 KiB: {path.name}")
    return data


def query_table():
    lines = read_file(ROOT / "probes" / "queries.inc").decode("ascii").splitlines()
    require(lines[0] == "static const struct query queries[]={" and lines[-1] == "};",
            "unrecognized query table")
    queries = []
    for line in lines[1:-1]:
        row = re.fullmatch(r'\{"([a-zA-Z0-9:/-]+)","([%a-zA-Z :/-]+)",0\},?', line)
        require(row is not None, "unrecognized query")
        queries.append(row.groups())
    require(len(queries) == 40 and len(set(queries)) == 40, "query coverage")
    return queries


def platform(raw, target):
    lines = raw.decode("ascii").splitlines()
    require(len(lines) == 4 and lines[0] == "PVE100_FACTS_V2", "platform facts header")
    os_fields = lines[1].split()
    require(len(os_fields) == 6 and os_fields[0] == "OS", "platform record")
    _, system, version, machine, macro, arch = os_fields
    require(arch == "x86_64", "this comparison supports x86-64")
    if target:
        require(system == "QNX" and macro == "1" and re.fullmatch(r"8\.0(?:\.\d+)*", version),
                "expected QNX 8.0 target facts")
    else:
        require(system == "Linux" and macro == "0", "expected Linux reference facts")
    domain = lines[2].split()
    require(domain[0] == "DOMAIN" and list(map(int, domain[1:])) ==
            [-(2**63), 2**63-1, -(2**63), 2**63-1, 8, 64, 32, 64], "unexpected integer domain")
    codes = lines[3].split()
    require(codes[0] == "ERRNO" and len(codes) == len(ERRORS)+1, "errno table")
    numbers = [int(code) for code in codes[1:]]
    require(all(0 < n <= 32767 for n in numbers), "errno range")
    return {"system":system, "release":version, "machine":machine, "arch":arch}, dict(zip(ERRORS,numbers))


def read_observations(directory, target, queries):
    facts = read_file(directory / "facts.stdout")
    raw = read_file(directory / "observer.stdout")
    info, errors = platform(facts, target)
    lines = raw.decode("ascii").splitlines()
    require(len(lines) == 2 * len(queries), "expected 80 probe rows")
    cases = []
    for index, (data, _) in enumerate(queries):
        seeds = []
        for seed in (0, 1):
            values = list(map(int, lines[2*index + seed].split()))
            require(len(values) == 14 and values[:3] == [index,seed,0], "row order or width")
            offset, error = values[3:5]
            require(-1 <= offset <= len(data), "consumed offset out of bounds")
            require(0 <= error <= 32767 and all(-(2**31) <= n < 2**31 for n in values[5:]), "row range")
            error_names = [key for key, number in errors.items() if number == error]
            require(error == 0 or error_names, "errno missing from measured table")
            seeds.append({"consumed":offset if offset != -1 else "FAIL",
                          "errno":"|".join(error_names) if error else "ZERO", **dict(zip(TM,values[5:]))})
        cases.append(seeds)
    info["sha256"] = {"facts.stdout": hashlib.sha256(facts).hexdigest(),
                      "observer.stdout": hashlib.sha256(raw).hexdigest()}
    return info, cases


def compare(source, target):
    queries = query_table()
    source_info, source_rows = read_observations(source, False, queries)
    target_info, target_rows = read_observations(target, True, queries)
    differences = []
    for i, (data, fmt) in enumerate(queries):
        seeds = []
        for seed, (before, after) in enumerate(zip(source_rows[i], target_rows[i])):
            changes = {name: [value, after[name]] for name, value in before.items() if value != after[name]}
            if changes:
                seeds.append({"seed": "EDOM" if seed else "ZERO", "fields": changes})
        if seeds:
            differences.append({"query": i, "input": data, "format": fmt, "seeds": seeds})
    return {"source":source_info, "target":target_info, "cases":len(queries), "target_rows":2*len(queries),
            "different_cases":len(differences), "differences":differences,
            "decision":"REVIEW" if differences else "MATCHED_OBSERVATIONS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="fresh Linux observations")
    parser.add_argument("--target", type=Path, help="fresh QNX observations")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if bool(args.source) != bool(args.target):
        parser.error("supply both --source and --target")
    try:
        if args.source is None:
            source, target = ROOT/"example/linux", ROOT/"example/qnx"
            pins = json.loads(read_file(ROOT/"example/sha256.json"))
            for directory in (source, target):
                for name in ("facts.stdout", "observer.stdout"):
                    require(hashlib.sha256(read_file(directory/name)).hexdigest() == pins[directory.name][name],
                            "recorded example digest mismatch")
        else:
            source, target = args.source, args.target
        report = compare(source, target)
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        print(f"Invalid capture: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report,indent=2))
    else:
        t = report["target"]
        print(("Recorded example" if args.source is None else "Capture comparison") +
              f" | Linux -> QNX {t['release']} {t['arch']}")
        print(f"{report['decision']} | {report['different_cases']}/{report['cases']} cases differ "
              f"({report['target_rows']} target rows)")
        for d in report["differences"]:
            for seed in d["seeds"]:
                fields = ", ".join(f"{k} {a} -> {b}" for k,(a,b) in seed["fields"].items())
                print(f"{d['query']:2d} {d['format']:12} {d['input']:16} {seed['seed']:4} {fields}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
