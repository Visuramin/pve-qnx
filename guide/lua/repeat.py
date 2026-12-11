"""Rebuild the pinned Lua CLI and verify the eight published Linux and QNX observations."""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from portlab.target import capture, target

ARCHIVE_SHA256 = "4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae"


def run(archive, disk, out):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Select the original Lua 5.4.8 archive from lua.org.")
    out.mkdir()
    with tempfile.TemporaryDirectory(dir="/var/tmp") as directory:
        work = Path(directory)
        with tarfile.open(archive) as bundle:
            bundle.extractall(work, filter="data")
        src = work / "lua-5.4.8" / "src"
        units = sorted(p.name for p in src.glob("*.c") if p.name != "luac.c")
        payload = work / "payload"
        payload.mkdir()
        shutil.copyfile(HERE / "cases.lua", payload / "cases")
        for compiler, executable in ((["clang-17"], work / "lua"),
                                     (["qcc", "-Vgcc_ntox86_64"], payload / "lua")):
            subprocess.run([*compiler, "-std=c11", "-O2", *units, "-lm", "-o", executable], cwd=src, check=True)
        linux = subprocess.check_output([work / "lua", payload / "cases"], env=os.environ | {"LC_ALL": "C"})
        with target(disk, payload, out / "guest.log") as execute:
            qnx = capture(execute, "./lua cases")
        for name, data in (("linux", linux), ("qnx", qnx)):
            (out / (name + ".txt")).write_bytes(data)
            if data != (HERE / ("lua-" + name + ".txt")).read_bytes():
                raise ValueError(name + " changed. Inspect the retained raw output.")
            for row in data.decode("ascii").splitlines():
                token, word, fixed = row.split("\t")
                value = float.fromhex(token) if "0x" in token else float(token)
                print(name, token, "word_match", word == struct.pack(">d", value).hex(),
                      "fixed_match", fixed == format(value, ".6f"))
    print("Published observations reproduced. Lua source requires review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "disk", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.archive, args.disk, args.out)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit("REVIEW | " + str(error))
