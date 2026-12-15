"""Rebuild a verified archive delivery and check its effect on a QNX receiver."""
import argparse
import json
from fractions import Fraction
from pathlib import Path
import re
import shutil
import statistics
import struct
import subprocess
import tempfile
from prepare import ROOT, prepare, sha, write
from portlab.discover import verify
from portlab.inspection import inspect
from portlab.field import pack
from portlab.target import digest
from portlab.target import capture, target

QCC = ["qcc", "-Vgcc_ntox86_64", "-D_QNX_SOURCE"]
FLAGS = ["-std=c11", "-O2", "-D_XOPEN_SOURCE=700"]
UNITS = (("src/archive.c", ["-Iinclude", "-Ivendor/cJSON", "-Ivendor/parson"]),
         ("vendor/cJSON/cJSON.c", []), ("vendor/parson/parson.c", []),
         ("src/serial.c", ["-Iinclude"]))
VARIANTS = ("native", "trial")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def files(folder):
    result = {}
    for path in folder.rglob("*"):
        require(not path.is_symlink(), "Unexpected link")
        if path.is_file():
            result[path.relative_to(folder).as_posix()] = sha(path)
    return result


def expected(entry):
    if entry["group"] == "invalid":
        require(entry["input"].startswith("bad-archive-"), "Unexpected invalid control")
        return "INVALID"
    a, b, c, key = entry["input"].split("|")
    words = []
    for token in (a, b, c):
        x = Fraction(token)
        word = int.from_bytes(struct.pack(">d", float(x)), "big")
        # Compare exact distances, including tie parity, for this normal-only profile.
        def rank(bits):
            number, = struct.unpack(">d", bits.to_bytes(8, "big"))
            return abs(Fraction(number) - x), bits % 2
        require(min((word-1, word, word+1), key=rank) == word, "Rounding disagreement")
        words.append("%016x" % word)
    return " ".join(["MATCH" if "".join(words) == key else "CHANGED", *words])


def certified(args, scratch):
    # Validate the actual handoff as well as the historical approval.
    inspect(args.record, args.pin)
    data, parent = verify(args.record, args.pin)
    require(data["status"] == "ACCEPT" and not data["legacy"] and
            data["winner"] == 7 and data["selection"] == args.selection_pin
            and parent["status"] == "PROPOSED" and parent["winner"] == 7,
            "Expected the confirmed three-site archive patch and both pins")
    regenerated = scratch/"frozen"
    require(prepare(regenerated, args.seed) == args.freeze, "Freeze digest mismatch")
    def rows(name):
        return json.loads((regenerated/(name+".json")).read_bytes())
    require(data["rows"] == rows("confirm") and parent["rows"] == rows("search"),
            "The frozen cohorts do not belong to this delivery")
    require(files(args.record/"record/original") == files(regenerated/"archive") ==
            files(ROOT/"examples/archive/record/original"), "Unreviewed archive")
    return data, rows("receive")


def build(args, data, path, which, platform):
    mask = which * 7
    arm = data["builds"]["a%d" % mask]["arms"][platform]
    src = args.record / ("approved" if which else "record/original")
    shutil.copytree(src, path)
    require(digest(pack(files(path))) == data["builds"]["a%d" % mask]["tree_sha256"],
            "Copied source differs from the reviewed application")
    prefix = QCC if platform == "qnx" else ["clang-17"]
    commands, objects = [], []
    for i, (unit, includes) in enumerate(UNITS):
        obj = "obj-%d.o" % i
        objects.append(obj)
        commands.append(prefix + FLAGS + includes + (["-I."] if which and i else [])
                        + ["-c", unit, "-o", obj])
    commands.append(prefix + objects + ["-lm", "-o", "application"])
    require(commands == [o["command"] for o in arm["objects"]] + [arm["link"]],
            "This driver only accepts the reviewed four-unit archive recipe")
    for cmd in commands:
        subprocess.run(cmd, cwd=path, check=True, timeout=90)
    binary = path/"application"
    require(sha(binary) == arm["binary_sha256"], "Clean build differs from delivery")
    return binary


def lines(path):
    content = path.read_bytes()
    require(content.endswith(b"\n") and b"\r" not in content, "Incomplete output")
    return content[:-1].decode("ascii").split("\n")


def decisions(out, rows):
    answers = [expected(row) for row in rows]
    require(len(rows) == 120 and answers == [row["expected"] for row in rows],
            "Independent reference failure")
    records = lines(out/"ipc")
    require(len(records) == 246, "Wrong receiver length")
    table, result = [], []
    for i in range(2):
        require(lines(out/("linux%d" % i)) == answers, "Linux regression")
        a, *body = records[123*i:123*i+123]
        head = re.fullmatch(r"BEGIN %d ([1-9]\d*) ([1-9]\d*)" % i, a)
        require(head and head[1] != head[2], "Missing distinct process IDs")
        require(body[-2:] == ["TRUNCATED EINVAL", "EMPTY ETIMEDOUT"], "Missing IPC control")
        cli = lines(out/("ref%d" % i))
        require(len(cli) == 120 and body[:-2] == ["%d %s" % pair for pair in enumerate(cli)],
                "Receiver differs from clean application output")
        errors = []
        for j, (ref, observed) in enumerate(zip(answers, cli)):
            if j >= 104 or i:
                require(observed == ref, "A control or selected result failed")
            if j < 112:
                state, *words = observed.split(" ")
                require(len(words) == 3 and re.fullmatch("[a-f0-9]{48}", "".join(words))
                        and all(len(w) == 16 for w in words), "Malformed output word")
                snapshot = rows[j]["input"].split("|")[-1]
                require(state == ("MATCH" if "".join(words) == snapshot else "CHANGED"),
                        "Wrong snapshot comparison")
            errors.append(observed.split()[0] != ref.split()[0])
        table.append(cli)
        result.append(sum(errors))
    require(result[0] > result[1] == 0, "No verified decision improvement")
    return dict(native_errors=result[0], trial_errors=result[1], improved=result[0],
                unchanged=120-result[0], worse=0, unmeasured=0, alerts_preserved=8,
                invalid_preserved=8, linux=[120,120], rows=[
                    dict(id=j, expected=ref, native=table[0][j], trial=table[1][j],
                         corrected=ref.split()[0] != table[0][j].split()[0])
                    for j, ref in enumerate(answers)])


def cost(out):
    raw = lines(out/"timing")
    require(re.fullmatch(r"CLOCK \d+ \d+", raw[0]), "Missing clock")
    samples = []
    for line in raw[1:]:
        if line.startswith(("PAGES ", "ASINFO ", "UNAVAILABLE ", "BEFORE_EOF ")):
            continue
        m = re.fullmatch(r"RUN (-?\d+) ([01]) ([1-9]\d*) -?\d+ 0 120", line)
        require(m, "Incomplete timing")
        samples.append(tuple(map(int, m.groups())))
    order = [(-1,0),(-1,1)] + [(r,(r+i)%2) for r in range(18) for i in (0,1)]
    require([s[:2] for s in samples] == order+[(-2,0),(-2,1)], "Wrong timing sequence")
    t = {(r,i): n for r,i,n in samples}
    ratios = [t[r,1]/t[r,0] for r in range(18)]
    return dict(clock=raw[0], paired_ratios=ratios, median=statistics.median(ratios),
                low=min(ratios), high=max(ratios), AB=statistics.median(ratios[::2]),
                BA=statistics.median(ratios[1::2]),
                median_ns=[statistics.median(t[r,i] for r in range(18)) for i in range(2)])


def run(args):
    import fcntl
    require(args.lock.is_file(), "Supply the existing shared guest lock")
    out = args.out
    out.mkdir()
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        data, rows = certified(args, scratch)
        payload = scratch/"payload"
        payload.mkdir()
        inputs = "".join(r["input"]+"\n" for r in rows).encode("ascii")
        (payload/"inputs").write_bytes(inputs)
        write(out/"cohort.json", rows)
        builds = {}
        for i, variant in enumerate(VARIANTS):
            for os in ("linux", "qnx"):
                binary = build(args, data, scratch/(os+variant), i, os)
                builds[os+variant] = dict(sha256=sha(binary), bytes=binary.stat().st_size)
                if os == "linux":
                    result = subprocess.run([str(binary)], cwd=binary.parent, input=inputs,
                                            capture_output=True, timeout=30, check=True)
                    require(not result.stderr, "Linux stderr")
                    (out/("linux%d"%i)).write_bytes(result.stdout)
                else:
                    shutil.copy(binary, payload/variant)
        for name in ("batch","receiver"):
            code = ROOT/"guide/qnx-cost"/(name+".c")
            subprocess.run(QCC+FLAGS+["-Wall","-Wextra",str(code),"-o",str(payload/name)],
                           check=True, timeout=60)
        write(out/"builds.json", dict(builds=builds, transfer=files(payload)))
        with args.lock.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with target(args.disk, payload, out/"guest.log") as execute:
                (out/"identity").write_bytes(execute("uname -srm"))
                for i, variant in enumerate(VARIANTS):
                    require(not execute("./%s < inputs > ref%d" % (variant,i)), "QNX stderr")
                    (out/("ref%d"%i)).write_bytes(capture(execute,"cat ref%d"%i))
                for cmd, name in (("receiver","ipc"), ("batch","timing")):
                    require(not execute("./"+cmd+" > "+name), "Unexpected guest output")
                    (out/name).write_bytes(capture(execute,"cat "+name))
                for name, value in files(payload).items():
                    require(execute("openssl dgst -sha256 "+name).split()[-1].decode() == value,
                            "Guest input changed")
        require(lines(out/"identity") == ["QNX 8.0.0 x86pc"], "Target identity")
        decision = decisions(out, rows)
        summary = dict(selection=args.selection_pin, confirmation=args.pin, seed=args.seed,
                       frozen=args.freeze, measurements=files(out), cost=cost(out),
                       decisions=decision, status="RECEIVER_CHECKED")
        write(out/"summary.json",summary)
        print("Receiver decision errors: %d -> %d of 120" %
              (decision["native_errors"],decision["trial_errors"]))
        print("Summary SHA-256", sha(out/"summary.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("record","disk","lock","out"):
        parser.add_argument("--"+opt, type=Path, required=True)
    for opt in ("pin","selection-pin","freeze"):
        parser.add_argument("--"+opt, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--execute-reviewed", action="store_true", required=True)
    run(parser.parse_args())
