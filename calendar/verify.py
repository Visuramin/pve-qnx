"""Verify maintenance decisions against Python's Gregorian calendar (standard library)."""
import argparse
from datetime import date
from itertools import zip_longest
from pathlib import Path
import sys

EDGE_INPUTS = ("2024-02-29", "2024-03-02", "2000-02-29", "2100-02-29",
               "2399-12-31", "1999-12-31", "2400-01-01", "2024-00-01",
               "2024-13-01", "2024-01-00", "2024-02-x", "2024-2-29",
               "2015-03-05tail", "03/05/15", "09:x", "", " 2024-02-29")

def expected(value):
    try:
        d = date.fromisoformat(value)
    except ValueError:
        return value + " REJECT"
    if value != d.isoformat() or not 2000 <= d.year <= 2399:
        return value + " REJECT"
    queue = "ON_CALL" if d.weekday() >= 5 else "DESK"
    weekday = (d.weekday() + 1) % 7
    return f"{value} {queue} {weekday} {(d-date(d.year, 1, 1)).days}"

def inputs():
    for year in range(2000, 2400):
        for month in range(1, 13):
            for day in range(1, 32):
                yield f"{year:04d}-{month:02d}-{day:02d}"

def decision(line):
    if line is None or line.endswith(" REJECT"):
        return line
    return line.rsplit(" ", 2)[0]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    parser.add_argument("--edges", action="store_true")
    args = parser.parse_args()
    reference = (expected(s) for s in (EDGE_INPUTS if args.edges else inputs()))
    if args.capture is None:
        for line in reference:
            print(line)
        return 0
    rows = exact = queues = 0
    with args.capture.open(encoding="ascii") as capture:
        for actual, wanted in zip_longest((s.rstrip("\r\n") for s in capture), reference):
            rows += 1
            exact += actual == wanted
            queues += decision(actual) == decision(wanted)
    print(f"rows={rows} exact={exact} decisions={queues} wrong_decisions={rows-queues}")
    return 0 if exact == rows else 1

if __name__ == "__main__":
    sys.exit(main())
