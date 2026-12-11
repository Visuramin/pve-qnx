"""Check the complete host and target outputs, including the expected baseline differences."""
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
import sys
import verify

def main(run):
    good = True
    for suffix, cases in (("all", verify.inputs()), ("edges", verify.EDGE_INPUTS)):
        oracle = [verify.expected(s) for s in cases]
        for platform in ("linux", "qnx"):
            for name in ("before", "short", "after", "manual"):
                path = run/platform/f"{name}.{suffix}"
                data = path.read_bytes()
                rows = data.decode("ascii").splitlines()
                pairs = list(zip_longest(rows, oracle))
                exact = sum(a == b for a,b in pairs)
                decisions = sum(verify.decision(a) == verify.decision(b) for a,b in pairs)
                print(f"{platform:5} {name:6} {suffix:5} {exact}/{len(oracle)} exact; "
                      f"{len(pairs)-decisions} wrong decisions; sha256={sha256(data).hexdigest()}")
                complete = (len(rows) == len(oracle) and
                            all(r.split(" ",1)[0] == e.split(" ",1)[0] for r,e in zip(rows,oracle)))
                baseline_difference = platform == "qnx" and name in ("before","short")
                good &= complete and ((decisions < len(oracle)) if baseline_difference else exact == len(oracle))
    return 0 if good else 1

if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
