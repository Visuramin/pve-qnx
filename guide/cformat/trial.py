"""Fresh local C formatting measurement or offline review. Run from the PVE root."""
import argparse
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from capture import Session, check, digest, hashes, originals, save
from sites import inspect, overlay
from vectors import generated, vectors, words

SELECTION = "pve-v12-selection"
APPS = {
    "cat": (["toml_cat.c", "toml.c"], []),
    "j": (["strconv.c"], ["-DHAVE_CONFIG_H"]),
}


def engine():
    return {f.relative_to(ROOT).as_posix(): digest(f.read_bytes()) for f in sorted([
        *HERE.glob("*.py"), *HERE.glob("*.c"), *HERE.glob("*.h"),
        ROOT/"guide/lua/extended/lua_decimal_format.h", ROOT/"portlab/target.py",
        ROOT/"portlab/jansson.py", ROOT/"qualification/upstream.json",
        ROOT/"guide/jansson/qualification.json", ROOT/"LICENSE",
    ])}


def measure(work, record, archive, disk, seed, stage):
    holdout = stage == "validation"
    data = vectors(seed, words(vectors(SELECTION)) if holdout else ())
    save(record/"inputs.json", {"stage": stage, "seed": seed, **data})
    src = originals(work, archive)
    t = Session(work, record)
    for name, raw in generated(data).items():
        (record/name).write_bytes(raw)
    shutil.copyfile(record/"input", t.payload/"input")
    for key, (units, flags) in APPS.items():
        scan = inspect(src, units, flags)
        save(record/(key+"-sites.json"), scan)
        count = len(scan["proposals"])
        check(1 <= count <= 3 and not scan["review"], "Review format sites before building")
        for mask in range(1 << count):
            for trace in ([False, True] if mask in (0, (1 << count)-1) else [False]):
                name = key+str(mask)+("t" if trace else "")
                staged = overlay(src, work/name, record/(name+".patch"), scan, mask, trace)
                if key == "j":
                    shutil.copyfile(HERE/"dtostr.c", staged/"dtostr.c")
                    shutil.copyfile(record/"cases.h", staged/"cases.h")
                    t.build(name, staged, ["dtostr.c", *units], extra=flags)
                else:
                    t.build(name, staged, units, ["input"], flags)
    probe = work/"abi"
    probe.mkdir()
    for file in [HERE/"probe.c", HERE/"cformat.h", ROOT/"guide/lua/extended/lua_decimal_format.h",
                 record/"samples.h"]:
        shutil.copyfile(file, probe/file.name)
    for i, extra in enumerate(([], ["-DCANDIDATE"])):
        t.build("abi"+str(i), probe, ["probe.c"], extra=extra)
    save(record/"engine.json", engine())
    t.run(disk)
    check(engine() == json.loads((record/"engine.json").read_bytes()), "Engine changed during measurement")
    files = hashes(record)
    save(record/"manifest.json", files)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", type=Path, help="Re-evaluate a capture offline. Produces no source tree.")
    p.add_argument("--out", type=Path, help="New local capture directory")
    p.add_argument("--archive", type=Path, help="Pinned Jansson 2.14 archive")
    p.add_argument("--disk", type=Path, help="Existing raw QNX 8.0.0 x86pc image")
    p.add_argument("--allow-run", action="store_true", help="I reviewed these pinned sources and permit local builds and guest execution.")
    p.add_argument("--validation-of", type=Path, help="Selection capture to lock before generating new input")
    p.add_argument("--repeat", type=Path, help="Repeat the input seed of a saved validation")
    a = p.parse_args()
    if a.record:
        check(not any([a.out, a.disk, a.archive, a.allow_run, a.validation_of, a.repeat]),
              "Offline review cannot be combined with a fresh capture")
        record = a.record
    else:
        check(a.allow_run and a.out and a.archive and a.disk, "Fresh runs need --allow-run, --archive, --disk and --out")
        record = a.out.resolve()
        check(not record.is_relative_to(ROOT), "Store evidence outside the source root")
        check(not a.repeat or a.validation_of, "Repeat requires the selection capture")
        record.mkdir()
        stage, seed = "selection", SELECTION
        if a.validation_of:
            from review import review
            report = review(a.validation_of)
            check(report["stage"] == "selection" and report["passed"], "Selection did not pass")
            lock = {"engine": engine(), "selection": digest((a.validation_of/"manifest.json").read_bytes()),
                    "decision": report}
            save(record/"lock.json", lock)
            stage = "validation"
            if a.repeat:
                check(json.loads((a.repeat/"lock.json").read_bytes()) == lock and review(a.repeat)["passed"],
                      "Repeat must use the original lock and a complete record")
                seed = json.loads((a.repeat/"inputs.json").read_bytes())["seed"]
            else:
                seed = subprocess.check_output([sys.executable, "-I", "-c",
                    "import secrets;print(secrets.token_hex(24))"], text=True, timeout=10).strip()
        with tempfile.TemporaryDirectory(prefix="cf-", dir=record.parent) as tmp:
            measure(Path(tmp), record, a.archive, a.disk, seed, stage)
    from review import review
    report = review(record)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as exc:
        print("REVIEW:", exc, file=sys.stderr)
        sys.exit(2)

