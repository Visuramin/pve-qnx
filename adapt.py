"""Generate the reviewed maintenance-date call-site repair for the measured target."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from pve import query_table, read_file, read_observations

SOURCE_SHA = "41ba5f34e854d5decaa07795b23dcbc091c6617361713671fb955ad5d17a2f1c"
PROFILE = {
    "source": "42cda303e098f016e9ed2702c2e3c352d4fdce2d7e20742b4913d8b1445de2a9",
    "target": "2155c173245f150ff91aa1b10d530d4d8cb2c399982660e8c7d5dbb1b8bbf771",
}
EXPLICIT = b'strptime(input, "%Y-%m-%d", &parsed)'
SHORT = b'strptime(input, "%F", &parsed)'
STORE = b"    *result = parsed;"
REPAIR = b"""    /* 2000-01-01 was Saturday (6). Use civil days, independent of timezone. */
    int ordinal = parsed.tm_mday - 1;
    for (int month = 0; month < parsed.tm_mon; ++month)
        ordinal += month_days[month];
    int prior = year - 1;
    const int leaps_before_2000 = 1999 / 4 - 1999 / 100 + 1999 / 400;
    int leap_days = prior / 4 - prior / 100 + prior / 400 - leaps_before_2000;
    parsed.tm_yday = ordinal;
    parsed.tm_wday = (6 + 365 * (year - 2000) + leap_days + ordinal) % 7;
"""

def generate(source, target, unit, output):
    queries = query_table()
    for role, directory in (("source", source), ("target", target)):
        info, rows = read_observations(directory, role == "target", queries)
        if role == "target" and info["release"] != "8.0.0":
            raise ValueError("unreviewed QNX version")
        observations = json.dumps([queries, rows], sort_keys=True, separators=(",", ":"))
        if hashlib.sha256(observations.encode("ascii")).hexdigest() != PROFILE[role]:
            raise ValueError(f"unrecognized {role} capture; retain the original")

    raw = read_file(unit)
    canonical = raw.replace(SHORT, EXPLICIT, 1)
    if hashlib.sha256(canonical).hexdigest() != SOURCE_SHA:
        raise ValueError("unreviewed translation unit or input contract")
    candidate = canonical.replace(STORE, REPAIR + b"\n" + STORE, 1)
    # Publish only a complete file; an existing destination is never replaced.
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as staged:
            temp = Path(staged.name)
            staged.write(candidate)
        os.link(temp, output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return hashlib.sha256(candidate).hexdigest()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="measured Linux capture")
    parser.add_argument("--target", type=Path, required=True, help="measured QNX capture")
    parser.add_argument("--input", type=Path, required=True, help="reviewed C translation unit")
    parser.add_argument("--out", type=Path, required=True, help="new C file")
    args = parser.parse_args()
    try:
        digest = generate(args.source, args.target, args.input, args.out)
    except (OSError, ValueError, IndexError, KeyError, TypeError) as error:
        print(f"REVIEW | {error}", file=sys.stderr)
        return 2
    print(f"CANDIDATE | civil date | sha256={digest}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
