"""Compare the supplied sample outputs with an exact rational reference."""
from fractions import Fraction
import json
from pathlib import Path
import struct
import sys

CASES = Path(__file__).with_name("cases.txt").read_text().splitlines()
LIMIT = Fraction("384.941")


def reference(line):
    number, _, suffix = line.partition(" ")
    if suffix != "mm":
        return "INVALID", None
    decimal = Fraction(number)
    try:
        value = float(decimal)
    except OverflowError:
        return "INVALID", None
    if not decimal and number.startswith("-"):
        value = -0.0
    status = "LOW" if decimal < -LIMIT else "HIGH" if decimal > LIMIT else "IN"
    return status, struct.pack(">d", value).hex()


def read(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        decision, word, end, error = line.split()
        if decision not in {"IN", "HIGH", "LOW", "INVALID"} or len(word) != 16:
            raise ValueError("Unexpected reading format")
        int(word, 16)
        rows.append((decision, word, int(end), int(error)))
    if len(rows) != len(CASES):
        raise ValueError("Incomplete reading capture")
    return rows


def compare(native, trial):
    summary = {}
    for name, rows in (("original", native), ("trial", trial)):
        decisions, words, invalid = [], [], []
        for line, (decision, bits, end, error) in zip(CASES, rows):
            expected, word = reference(line)
            if expected == "INVALID":
                if decision != expected:
                    invalid.append(line)
                continue
            if decision != expected or end != len(line) - 3 or error:
                decisions.append(line)
            if word != bits:
                words.append(line)
        summary[name] = {"incorrect_classes": decisions, "incorrect_words": words,
                         "accepted_invalid_inputs": invalid}
    summary["changed_end_or_errno"] = [line for line, a, b in zip(CASES, native, trial) if a[2:] != b[2:]]
    return summary


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: python3 check.py ORIGINAL_OUTPUT TRIAL_OUTPUT")
    result = compare(read(sys.argv[1]), read(sys.argv[2]))
    print(json.dumps(result, indent=2))
    if (result["changed_end_or_errno"] or result["original"]["accepted_invalid_inputs"]
            or any(result["trial"].values())):
        sys.exit(1)
