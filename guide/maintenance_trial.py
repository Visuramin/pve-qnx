"""Repeat the prepared date repair comparison in two clean QNX guests per arm."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT / "calendar"))
from adapt import EXPLICIT, SHORT, generate
from portlab.build import compile_c
from portlab.target import capture, target
from pve import compare
from verify import EDGE_INPUTS, expected

STEPS = ("build-probes", "detect", "build-apps", "verify")
CALENDAR = ROOT / "calendar"
ENV = os.environ | {"LC_ALL": "C", "TZ": "UTC0"}


def stage(step, out, disk, method):
    host = out / "linux"
    guest = out / "qnx"
    probes = out / "probes"
    apps = out / "apps"
    if step == "build-probes":
        out.mkdir()
        for path in (host, guest, probes, apps):
            path.mkdir()
        for name in ("facts", "observer"):
            sources = [ROOT / "probes" / (name + ".c")]
            compile_c(host / name, sources)
            (host / (name + ".stdout")).write_bytes(subprocess.check_output([host / name], env=ENV))
            compile_c(probes / name, sources, "qnx")
    elif step == "detect":
        with target(disk, probes, out / "probes.log") as run:
            for name in ("facts", "observer"):
                (guest / (name + ".stdout")).write_bytes(capture(run, "./" + name))
        count = compare(host, guest)["different_cases"]
        if count != 11:
            raise ValueError(f"Unreviewed profile with {count} mismatches")
        print("DETECTED", time.monotonic(), count, flush=True)
    elif step == "build-apps":
        weak = out / "weak.c"
        with weak.open("xb") as f:
            f.write((CALENDAR / "civil.c").read_bytes().replace(EXPLICIT, SHORT))
        selected = CALENDAR / "manual.c"
        if method == "generated":
            selected = out / "generated.c"
            generate(host, guest, CALENDAR / "civil.c", selected)
        for name, source in (("native", CALENDAR / "civil.c"), ("alias", weak), ("fixed", selected)):
            sources = [source, CALENDAR / "dispatch.c"]
            compile_c(host / name, sources)
            compile_c(apps / name, sources, "qnx")
    else:
        oracle = [expected(s) for s in EDGE_INPUTS]
        scores = {}
        with target(disk, apps, out / "apps.log") as run:
            for name in ("native", "alias", "fixed"):
                linux = subprocess.check_output([host / name, *EDGE_INPUTS], env=ENV)
                qnx = capture(run, "./" + name + " " + shlex.join(EDGE_INPUTS))
                for path, data in ((host, linux), (guest, qnx)):
                    (path / (name + ".out")).write_bytes(data)
                if linux.decode().splitlines() != oracle:
                    raise ValueError("Linux output differs from the independent calendar reference")
                scores[name] = sum(a == b for a, b in zip(oracle, qnx.decode().splitlines(), strict=True))
        if scores != {"native": 13, "alias": 13, "fixed": 17}:
            raise ValueError(f"Unreviewed QNX result {scores}")
        print("QUALIFIED", time.monotonic(), scores, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disk", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--method", required=True, choices=("handwritten", "generated"))
    parser.add_argument("--stage", default="all", choices=("all", *STEPS))
    args = parser.parse_args()
    try:
        for step in STEPS if args.stage == "all" else (args.stage,):
            stage(step, args.out, args.disk, args.method)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit("REVIEW | " + str(error))
