"""Check recorded long-decimal cases or score a separate local run."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from long_cases import cases

HERE = Path(__file__).resolve().parent
SEED = "a755030bcebfd952bf61ab05c89a1619"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def power_cases():
    for i in range(16):
        number = int.from_bytes(sha256(f"{SEED}/{i}".encode()).digest(), "big")
        k = 17 + i if i < 8 else 260 + (i - 8) * 29 + number % 29
        sign = -1 if i & 1 else 1
        side = -1 if i & 2 else 1
        quarters = 3 if i & 4 else 1
        places = 816 + (number >> 10) % 139
        zeros = 3 + (number >> 20) % 13
        width = len(str(k))
        scale = 10 ** places
        step = scale >> (53 - k.bit_length())
        numerator = k * scale + side * quarters * (step // 4)
        token = ("-" if sign < 0 else "") + "0." + "0" * zeros + str(numerator)
        token += "e+" + str(zeros + width)
        require(Fraction(token) == sign * Fraction(numerator, scale), "Decimal scaling failed.")
        yield token, ("<=" if side * sign > 0 else ">="), sign * k


def inputs(group):
    return list(cases() if group == "boundary" else power_cases())


def batch(group):
    return "".join(f"{x}\n{x}{op}{k}\n" for x, op, k in inputs(group)).encode("ascii")


def reference(token, op, limit):
    # These cases are strictly inside a binade. Check this before rounding.
    value = Fraction(token)
    e = abs(limit).bit_length() - 1
    require(2**e <= abs(value) < 2**(e+1), "Outside this reference grid.")
    scale = 2 ** (52 - e)
    integer = round(abs(value) * scale)
    word = ((int(value < 0) << 63) | ((e + 1023) << 52)) + integer - 2**52
    stored = Fraction(integer, scale) * (-1 if value < 0 else 1)
    answer = stored <= limit if op == "<=" else stored >= limit
    # All generated readings are close enough to the integer to print that integer.
    require(abs(stored - limit) < Fraction(1, 10**10) and abs(limit) < 1000, "Unexpected print bucket.")
    return f"{word:016x}", str(limit), int(answer)


def observations(group, text, trace):
    words = trace.splitlines()
    expected = 2 * len(inputs(group))
    require(text.endswith("\n") and trace.endswith("\n") and len(text.splitlines()) == expected
            and len(words) == expected + 1 and re.fullmatch(r"PID [1-9][0-9]*", words[0]),
            "Expected one complete trace and a literal and comparison for each input.")
    values = []
    for i, line in enumerate(words[1:]):
        row = line.split()
        require(len(row) == 5 and row[:2] == [str(i), "0"] and re.fullmatch("[a-f0-9]{16}", row[2])
                and all(re.fullmatch(r"-?[0-9]+", s) for s in row[3:]), "Invalid caller trace.")
        values.append(row[2:])
    plain = text.splitlines()
    return [[*values[i], plain[i], *values[i+1], plain[i+1]] for i in range(0, expected, 2)]


def score(group, entries):
    rows = inputs(group)
    require(len(entries) == len(rows), "Wrong number of records.")
    errors = [0, 0, 0]
    for (token, op, k), entry in zip(rows, entries):
        word, err, flags, printed, branch, status, effects, decision = entry
        require(decision in ("0", "1") and branch == ("3ff0000000000000" if decision == "1"
                else "0000000000000000"), "The two callers disagree on a branch.")
        wanted = reference(token, op, k)
        for j, (observed, expected) in enumerate(zip((word, printed, int(decision)), wanted)):
            errors[j] += observed != expected
    return errors


def recorded():
    source = HERE / "long_results.json"
    raw = source.read_bytes()
    require(sha256(raw).hexdigest() == RECORD, "Restore the matching long_results.json.")
    record = json.loads(raw)
    for name, digest in record["sources"].items():
        require(sha256((HERE.parents[1] / name).read_bytes()).hexdigest() == digest,
                "Use a matching copy of " + name)
    for group in ("boundary", "power"):
        section = record[group]
        require(sha256(batch(group)).hexdigest() == section["input_sha256"], "Input set changed.")
        print(f"{group} ({len(inputs(group))} cases)    errors in value / text / decision")
        for system in ("linux", "qnx"):
            for arm in ("original", "span", "longspan"):
                print(f"  {system:6} {arm:9}", *score(group, section[system][arm]["observations"]))
    print("Offline comparison of recorded rows. No program or guest was started.")


RECORD = "c14e5ac1437af4fc0bee7271e617fbaff8c7261d54616eda78e6b82234ebeeb0"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=("boundary", "power"), default="boundary")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--score", type=Path, nargs=3, metavar=("INPUTS", "TEXT", "TRACE"))
    args = parser.parse_args()
    try:
        if args.inputs:
            sys.stdout.buffer.write(batch(args.group))
        elif args.score:
            require(args.score[0].read_bytes() == batch(args.group), "Wrong input file for this group.")
            data = observations(args.group, *(p.read_bytes().decode("ascii") for p in args.score[1:]))
            counts = score(args.group, data)
            print("Errors in value / text / decision", *counts)
            print("Checks the supplied files only. Build identity and exit status need separate checks.")
            if any(counts):
                sys.exit(1)
        else:
            recorded()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(13, f"REVIEW — {exc}\n")
