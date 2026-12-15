"""Freeze three archive cohorts without choosing edits or running the program."""
from pathlib import Path
from fractions import Fraction
from hashlib import sha256
import argparse
import json
import sys
import struct

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from examples.archive.prepare import decimal, triplet, cases
from examples.discovery.materialize import example


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open("x", encoding="utf8", newline="\n") as file:
        json.dump(data, file, sort_keys=True, indent=2)
        file.write("\n")


def sets(rows):
    lines, tokens, values, words = set(), set(), set(), set()
    for row in rows:
        line = row["input"]
        if line in lines or len(line) > 250:
            raise ValueError("Repeated or oversized archive input")
        lines.add(line)
        if row["expected"] == "INVALID":
            continue
        for token in line.split("|")[:3]:
            tokens.add(token)
            value = Fraction(token)
            values.add(value)
            word = struct.pack(">d", float(value)).hex()
            words.add(word)
    return lines, tokens, values, words


def prepare(dest, seed):
    dest.mkdir()
    # Only use the archive's four-unit build metadata. No repair hints.
    example(dest)
    controls, historic = cases("qualification")
    seen = sets(controls + historic + cases("development")[1])
    manifest = {"seed": seed, "cohorts": {}, "historical_exclusions": [120, 12],
                "dimensions": ["line", "spelling", "rational", "binary64"]}
    for phase, n in (("search", 48), ("confirm", 72), ("receive", 104)):
        tag = "pve-decision/%s/%s" % (seed, phase)
        rows = [triplet([decimal(ch, i, tag) for ch in "ABC"], phase) for i in range(n)]
        if phase == "receive":
            # Exact controls deliberately differ from the saved snapshot.
            rows += [triplet([str(2000 + 3*i + j) + ".625" for j in range(3)],
                             "retain-alert", True) for i in range(8)]
            rows += [dict(group="invalid", input="bad-archive-%s-%d" % (seed, i),
                          expected="INVALID") for i in range(8)]
        keys = sets(rows)
        for a, b in zip(seen, keys):
            if a & b:
                raise ValueError("Input or numeric overlap with an earlier cohort")
            a.update(b)
        p = dest / (phase + ".json")
        write(p, rows)
        manifest["cohorts"][phase] = dict(sha256=sha(p), count=len(rows),
                                           distinct=[len(v) for v in keys])
    # Keep the original example's legacy data out of the search configuration.
    (dest/"archive-cases.json").unlink()
    write(dest/"freeze.json", manifest)
    return sha(dest/"freeze.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--seed", required=True, type=int)
    args = parser.parse_args()
    print(prepare(args.dest, args.seed))
