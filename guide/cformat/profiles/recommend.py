"""Conservative read-only suggestion for one reviewed C file. Never run the input."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "guide/cformat")]
from sites import inspect


def recommend(path):
    path = path.resolve(strict=True)
    if not path.is_file() or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.c", path.name):
        raise ValueError("Choose a reviewed C file with a simple basename in a dedicated project directory")
    result = inspect(path.parent, [path.name])
    proposals = []
    review = result["review"]
    collision = re.search(rb'\bpve_(?:d_|directed_)', path.read_bytes())
    for site in result["proposals"]:
        if site["api"] != "snprintf" or collision:
            review.append(dict(site, reason="Stream or possible helper collision. Inspect manually"))
            continue
        proposals.append(dict(site, suggested_callee="pve_directed_snprintf",
                              header="guide/cformat/profiles/directed_format.h",
                              prerequisites=["C locale", "finite binary64", "masked exceptions",
                                             "width and precision <=99", "capacity <=1024",
                                             "retain native errno and FE", "check header and symbol collisions"]))
    return dict(schema_version=1, decision="PLAN" if proposals and not review else "REVIEW",
                origin="SOURCE_REVIEW", approval_issued=False, usable_for_export=False,
                policy="C11 single literal decimal snprintf with direct typed callee",
                sources=result["sources"], flags=result["flags"], toolchains=result["toolchains"],
                proposals=proposals, review=review, selection=None, validation=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reviewed-file", type=Path, required=True,
                     help="File in an isolated, reviewed C project using C11 and local includes")
    args = cli.parse_args()
    try:
        out = recommend(args.reviewed_file)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        out = dict(schema_version=1, decision="REVIEW", origin="SOURCE_REVIEW",
                   approval_issued=False, usable_for_export=False,
                   error=str(exc), remedy="Check the project with clang-17 and load the qcc environment")
    print(json.dumps(out, indent=2))
    return 0 if out["decision"] == "PLAN" else 13


if __name__ == "__main__":
    raise SystemExit(main())
