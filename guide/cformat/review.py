"""Offline numerical re-evaluation. This cannot attest provenance or export code."""
from collections import Counter
import json
import re
from decimal import Decimal

from capture import CC, FLAGS, check, digest, hashes
from vectors import bits, decimal, generated, jansson, number, vectors, words


def read(path):
    return json.loads(path.read_bytes())


def app_output(key, rows, raw):
    lines = raw.decode("ascii").splitlines(keepends=True)
    texts, lengths = [], []
    if key == "cat":
        mid = len(rows)//2
        check(len(lines) == len(rows)+4 and lines[0] == "{\n" and lines[mid+1] == "  samples = [\n"
              and lines[-2:] == ["  ],\n", "}\n"], "TOML structure or row count changed")
        for i in range(len(rows)):
            line = lines[i+1+(i >= mid)]
            prefix = f"  v{i} = " if i < mid else "    "
            check(line.startswith(prefix) and line.endswith(",\n"), "TOML field/order changed")
            texts.append(line[len(prefix):-2])
            lengths.append(len(line)-(2 if i < mid else 4))
    else:
        check(len(lines) == len(rows), "Incomplete Jansson output")
        for i, (r, line) in enumerate(zip(rows, lines)):
            m = re.fullmatch(r"(\d+) ([a-f0-9]{16}) (\d+) (\d+) (\d+) ([0-9a-f]+) \[(.+)\]\n", line)
            check(m and m[1] == str(i) and m[2] == r["word"] and m[3] == str(r["precision"])
                  and int(m[4]) == len(m[7]), "Jansson identity, precision or length mismatch")
            texts.append(m[7])
            lengths.append(int(m[4]))
    return texts, lengths


def applications(record, data, key):
    scan = read(record/(key+"-sites.json"))
    props = scan["proposals"]
    check(1 <= len(props) <= 3 and not scan["review"], "Unresolved formatting source")
    rows = data["toml" if key == "cat" else "jansson"]
    wanted = [decimal("%f", r["word"]) if key == "cat" else jansson(r["word"], r["precision"]) for r in rows]
    last = (1 << len(props))-1
    scores, costs, active = {}, {}, {}
    for mask in range(last+1):
        name = key+str(mask)
        scores[name] = {}
        selected = [s["file"] for i, s in enumerate(props) if mask & (1 << i)]
        costs[name] = [len(selected), len(set(selected)),
                       (record/(name+".patch")).stat().st_size if mask else 0, mask]
        for os in CC:
            d = record/os
            raw = (d/(name+".out")).read_bytes()
            check(not (d/(name+".err")).read_bytes(), "Unexpected diagnostics")
            texts, lengths = app_output(key, rows, raw)
            errors = [i for i, (a, b) in enumerate(zip(texts, wanted)) if a != b]
            witness = None
            if errors:
                i = errors[0]
                witness = {"index": i, "input": rows[i], "expected": wanted[i], "actual": texts[i]}
            scores[name][os] = {"matches": len(rows)-len(errors), "wrong_indices": errors, "first": witness}
            if mask not in (0, last):
                continue
            check((d/(name+"t.out")).read_bytes() == raw, "Trace changed the clean application stream")
            trace = (d/(name+"t.err")).read_text().splitlines()
            check(len(trace) == len(rows), "Incomplete execution trace")
            seen = Counter()
            for i, (event, row) in enumerate(zip(trace, rows)):
                site, route, word, length = event.split()
                check(site.isdigit() and int(site) < len(props) and word == row["word"]
                      and route == ("C" if mask else "N"), "Trace, input conversion or dispatch mismatch")
                spec = props[int(site)]["shape"]
                if key == "cat":
                    check(spec["key"] == (i < len(rows)//2) and int(length) == lengths[i],
                          "Wrong field mapping or printf return")
                elif mask:
                    check(int(length) == len(decimal("%.*g", word, precision=row["precision"] or 17)),
                          "Wrong snprintf return")
                seen[site] += 1
            check(len(seen) == len(props), "Unexecuted site")
            active[os+"-"+name] = dict(seen)
    valid = [name for name, arms in scores.items() if all(not arm["wrong_indices"] for arm in arms.values())]
    winner = min(valid, key=costs.get) if valid else None
    proven = (winner == key+str(last) and bool(scores[key+"0"]["qnx"]["wrong_indices"])
              and all(not entry["linux"]["wrong_indices"] for entry in scores.values()))
    return {"rows": len(rows), "distinct_bits": len({r["word"] for r in rows}),
            "scores": scores, "active": active, "costs": costs, "winner": winner,
            "scope": "all subsets of eligible decimal output sites on the supplied inputs",
            "passed": proven}


def abi(record, data, os):
    directory = record/os
    original, trial = [(directory/f"abi{i}.out").read_bytes().decode("ascii").splitlines()
                       for i in range(2)]
    check(all(not (directory/f"abi{i}.err").read_bytes() for i in range(2)), "Diagnostics in ABI trial")
    check(original[0] == trial[0] and original[0].startswith("ENV C . 4 8 8 "), "Unexpected target ABI")
    n = len(data["probe"])
    h = 1+n+4*len(data["reads"])
    check(len(original) == h+4 and len(trial) == h+5 and trial[h] == "SYNTHETIC comma declined"
          and original[h:] == trial[h+1:] and original[h] == "LONG 7 [1.25000]", "API control mismatch")
    check(original[1+n:h] == trial[1+n:h], "Unmodified reader changed")
    for m in range(4):
        for j in range(len(data["reads"])):
            read = original[1+n+j+m*len(data["reads"])].split()
            check(len(read) == 8 and read[:3] == ["R", str(m), str(j)] and
                  int(read[6]) == (int(read[5]) == int(original[0].split()[6])), "Reader metadata mismatch")
    groups, families, formats, errors, fallback = {}, {}, Counter(), [], Counter()
    for i, r in enumerate(data["probe"]):
        group = r["group"]
        pair = []
        for line in (original[i+1], trial[i+1]):
            head, _, tail = line.partition(" [")
            f = head.split()
            check(f[:4] == ["C", str(i), r["word"], str(r["mode"])] and len(f) == 17
                  and tail.endswith("]") and int(f[4]) == len(tail)-1, "Wrong formatter identity or length")
            pair.append((f, tail[:-1]))
        if group not in ("decimal", "edge"):
            check(pair[0] == pair[1], "Fallback behavior changed")
            if group == "hex":
                check(bits(float.fromhex(pair[1][1])) == r["word"], "Bare hex is not equivalent")
            fallback[group] += 1
            continue
        expected = decimal(r["spec"], r["word"], r["w"], r["p"])
        formats[r["spec"]] += 1
        a, b = pair
        f = b[0]
        # mask bits are ordered null, size zero, one, exact fit, one short, four.
        passed = (b[1] == expected and f[5] == f[6] and f[7] == f[8] and f[9:11] == ["63", "0"]
                  and f[11:] == [str(len(expected))]*6)
        for scope, name in ((groups, group), (families, r["spec"][-1])):
            c = scope.setdefault(name, Counter())
            c["rows"] += 1
            c["native_text"] += a[1] == expected
            c["native_numeric"] += Decimal(a[1].strip()) == Decimal(expected.strip())
            c["native_api"] += a[0][9] == "63"
            c["native_effects"] += a[0][5] != a[0][6] or a[0][7] != a[0][8] or a[0][10] != "0"
            c["trial_text"] += b[1] == expected
            c["trial_numeric"] += Decimal(b[1].strip()) == Decimal(expected.strip())
            c["trial_api_and_text"] += passed
        if not passed:
            errors.append(i)
    return {"groups": groups, "families": families, "formats": dict(formats), "fallback": fallback,
            "abi": original[0], "locale": original[-3:], "reader_rows": len(data["reads"])*4,
            "errors": errors, "passed": not errors}


def receipts(record, apps):
    builds = read(record/"build.json")
    runs = read(record/"execution.json")
    transfer = read(record/"transfer.json")
    check((record/"identity.txt").read_text().strip() == "QNX 8.0.0 x86pc", "Wrong guest identity")
    serial = (record/"qemu.serial").read_bytes()
    names = {"abi0": (["probe.c"], []), "abi1": (["probe.c"], ["-DCANDIDATE"])}
    for prefix, (units, flags) in apps.items():
        count = len(read(record/(prefix+"-sites.json"))["proposals"])
        check(1 <= count <= 3, "Invalid proposal count")
        for i in range(1 << count):
            for suffix in (["", "t"] if i in (0, (1 << count)-1) else [""]):
                names[prefix+str(i)+suffix] = ((["dtostr.c"] if prefix == "j" else [])+units, flags)
    check(set(transfer) == set(names) | {"input"} and transfer["input"] == digest((record/"input").read_bytes()),
          "Wrong transferred payload")
    check(set(builds) == set(runs) == {os+"-"+name for os in CC for name in names}, "Incomplete build")
    for os, compiler in CC.items():
        for name, (units, flags) in names.items():
            b, r = builds[os+"-"+name], runs[os+"-"+name]
            obj = [unit[:-2]+".o" for unit in units]
            commands = [[*compiler, *FLAGS, "-I.", *flags, "-c", unit, "-o", o] for unit, o in zip(units, obj)]
            commands.append([*compiler, *FLAGS, *obj, "-lm", "-o", name])
            check(set(b["objects"]) == set(obj) and commands == [c["argv"] for c in b["commands"]]
                  and all(c["rc"] == 0 for c in b["commands"]), "Missing object, wrong recipe or compiler failure")
            check(b["sha256"] == r["binary"] and r["rc"] == 0
                  and r["args"] == (["input"] if name.startswith("cat") else []), "Execution receipt mismatch")
            for suffix in ("out", "err"):
                check(digest((record/os/(name+"."+suffix)).read_bytes()) == r[suffix], "Raw output changed")
            if os == "qnx":
                check(transfer[name] == b["sha256"] and all(v.encode() in serial for v in [
                    b["sha256"], r["out"], r["err"]]), "Serial or transfer mismatch")


def review(record):
    from trial import APPS, SELECTION, engine
    files = hashes(record)
    files.pop("manifest.json", None)
    check(files == read(record/"manifest.json"), "Capture digest mismatch")
    check(read(record/"engine.json") == engine(), "Capture belongs to a different engine")
    dataset = read(record/"inputs.json")
    stage, seed = dataset.pop("stage"), dataset.pop("seed")
    check(stage in ("selection", "validation"), "Unexpected data stage")
    if stage == "validation":
        lock = read(record/"lock.json")
        check(lock["engine"] == engine() and lock["decision"]["stage"] == "selection"
              and lock["decision"]["passed"] and re.fullmatch("[a-f0-9]{48}", seed), "Missing selection lock")
        exclude = words(vectors(SELECTION))
        check(not words(dataset) & exclude, "Reused bit pattern")
    else:
        check(seed == SELECTION, "Wrong selection recipe")
        exclude = ()
    check(dataset == vectors(seed, exclude), "Changed dataset")
    for name, content in generated(dataset).items():
        check((record/name).read_bytes() == content, "Unexpected generated input")
    receipts(record, APPS)
    apps = {key: applications(record, dataset, key) for key in APPS}
    probes = {os: abi(record, dataset, os) for os in CC}
    return {"stage": stage, "applications": apps, "abi": probes,
            "passed": all(r["passed"] for r in [*apps.values(), *probes.values()])}

