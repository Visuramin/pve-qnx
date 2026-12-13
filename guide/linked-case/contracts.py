"""Prepare the training example's line contracts, never run user code."""
from argparse import ArgumentParser
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import random
import struct


def sample(n, seed):
    rng = random.Random(seed)

    def token():
        sign = "-" if rng.randrange(2) else ""
        integer = str(rng.randrange(10**6, 10**12))
        fraction = str(rng.randrange(10**8, 10**9))
        return sign + integer + "." + fraction + "e" + str(rng.randrange(-32, 33))

    return [token()+"|"+token() for _ in range(n)] + ["bad|"+token() for _ in range(n//6)]


def contract(configuration, inputs):
    """Reference for recorder only. C locale, finite generated values, round to nearest."""
    tag = {"Debug": 11, "Release": 21}[configuration]

    def bits(text):
        return struct.pack(">d", float(Fraction(Decimal(text)))).hex()

    for line in inputs:
        a,b = line.split("|")
        response = "REJECT 4" if a == "bad" else f"STORE {bits(a)} {bits(b)} {len(a)} {len(b)} 4"
        yield {"input":line, "expected":f"{tag} {response}"}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("configuration", choices=("Debug", "Release"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir()
    for name,n,seed in [("selection",24,151494), ("confirmation",48,150967)]:
        rows = list(contract(args.configuration, sample(n,seed)))
        raw = (json.dumps(rows,indent=2)+"\n").encode()
        (args.output/(name+".json")).write_bytes(raw)
        print(name,sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
