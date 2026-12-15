"""Stage a separate, reviewed TinyExpr trial for long decimal literals."""
import argparse
import difflib
import json
from pathlib import Path
import subprocess
import tempfile

from . import span
from .build import ROOT
from .discover import publish
from .target import digest


# Bind the arithmetic and the license independently of the caller's review.
SUPPORT = {
    "directed.h": ("guide/cformat/profiles/directed.h",
                   "3258b8f679dea295e9cba20ef1839e75ddae80b8db05a91396a2a737bf9a16b8"),
    "exact.h": ("qualification/exact.h",
                "661d0ad6b89fc1ffbe67ea83dbd2e38e04400eea925151efca0a1a99213b2ca1"),
    "PVE-LICENSE": ("LICENSE",
                    "2af7fbe61f8058effb04caaa5e5c70876f9519964849f19b56867fb65d32d837"),
}

PREAMBLE = b"""/* Altered by PVE for the long decimal trial. The lexer owns the cursor.
   Requires C locale, binary64 nearest-even and masked floating exceptions.
   Keep the original accumulated value for hex or unsupported spans.
   Existing exception flags, including intermediate overflow, remain visible. */
#include "directed.h"
static double pve_literal(const char *first, const char *last, double original) {
    int saved = errno;
    uint64_t bits;
    if (first < last && fegetround() == FE_TONEAREST &&
        !strcmp(localeconv()->decimal_point, ".") &&
        pve_directed_word(first, last, FE_TONEAREST, &bits))
        memcpy(&original, &bits, sizeof bits);
    errno = saved;
    return original;
}
#line 1 "tinyexpr.c"
"""


def support():
    files = {}
    for name, (relative, expected) in SUPPORT.items():
        path = ROOT / relative
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing regular support file: " + relative)
        files[name] = path.read_bytes()
        if digest(files[name]) != expected:
            raise ValueError("Restore the reviewed support file: " + relative)
    return files


def candidate(folder):
    upstream = span._input(folder)
    _, _, previous = span.candidate(folder)
    site = previous["site"]
    raw = upstream["tinyexpr.c"]
    i = site["offset"]
    name = site["variable"]
    line = f"{name} = pve_literal({site['start']}, {site['end']}, {name});\n    "
    patched = PREAMBLE + raw[:i] + line.encode("ascii") + raw[i:]
    files = {**upstream, **support(), "tinyexpr.c": patched}
    diff = "".join(difflib.unified_diff(
        raw.decode().splitlines(True), patched.decode().splitlines(True),
        "a/tinyexpr.c", "b/tinyexpr.c"))
    record = dict(
        status="PREVIEW", profile="long-decimal-nearest-v1", approval_issued=False,
        revision=span.REVISION, inputs=span.PINS, site=site, change=digest(diff.encode()),
        outputs={key: digest(value) for key, value in files.items()},
        scope="C locale, nearest-even, exceptions masked. Check the input line length. "
              "An unsupported span keeps the original value. No status repair.")
    record["review"] = digest(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
    return files, diff, record


def stage(folder, out, review):
    if out.is_symlink() or out.exists() or not out.parent.is_dir():
        raise ValueError("Choose an unused destination under an existing directory.")
    if folder.resolve() in out.resolve().parents:
        raise ValueError("Choose a destination outside the source folder.")
    files, diff, record = candidate(folder)
    if record["review"] != review:
        raise ValueError("Preview this profile again and check its full review digest.")
    payload = {**files, "source.patch": diff.encode(),
               "preview.json": (json.dumps(record, indent=2) + "\n").encode()}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        delivery = Path(tmp) / "trial"
        delivery.mkdir()
        for name, data in payload.items():
            (delivery / name).write_bytes(data)
        if {p.name: p.read_bytes() for p in delivery.iterdir()} != payload:
            raise ValueError("Incomplete staged copy. Check the disk and try a new location.")
        support()
        span._input(folder)
        publish(delivery, out)
    return dict(status="STAGED", review=review, approval_issued=False,
                next="Build this trial separately. Check the values and decisions before use.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("preview").add_argument("folder", type=Path)
    write = modes.add_parser("stage")
    write.add_argument("folder", type=Path)
    write.add_argument("out", type=Path)
    write.add_argument("--review", required=True)
    args = parser.parse_args()
    try:
        if args.mode == "preview":
            _, diff, receipt = candidate(args.folder)
            print(diff)
        else:
            receipt = stage(args.folder, args.out, args.review)
        print(json.dumps(receipt, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(13, f"REVIEW — {exc}\nNo trial was published. Check the inputs and preview again.\n")


if __name__ == "__main__":
    main()
