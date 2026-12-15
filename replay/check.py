"""Replay the pinned YAJL measurements locally with Python 3.11+."""
import argparse
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PINS = {
    "regression": "3c14640e6bb386b665e88d33a0437f74b021af8c7c84c5c27f14cbda4c0fcff9",
    "select": "06f963c8b92c9b06ea3631d1f0c0b6dd07e692d296b09219de6a2b188ae448e2",
    "confirm": "dd8209815c5ca108ed8827108de223cf95d029615f4d65e0cfcb365750b3a598",
    "runs": "04211284c71efb374d44f1f838d487ad39b04bc5fc551d39b4b9d964928c5b59",
}
LABELS = {"a0": "Original", "a1": "Reader only", "a8": "Display only", "a9": "Both edits"}


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def load(name):
    raw = (HERE / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == PINS[name], f"{name}.json differs from its pinned copy")
    return json.loads(raw)


def reference(token):
    """Independent arithmetic for the finite, normal magnitudes in these arrays."""
    x = Fraction(token)
    magnitude = abs(x)
    require(2**16 <= magnitude < 2**38, "Number outside replay profile")
    exponent = magnitude.numerator.bit_length() - magnitude.denominator.bit_length()
    if magnitude < 1 << exponent:
        exponent -= 1
    scale = 1 << (52 - exponent)
    # Fraction rounds ties to the even integer, without parsing to a native float.
    significand = round(magnitude * scale)
    bits = ((x < 0) << 63) + ((exponent + 1022) << 52) + significand
    with localcontext() as ctx:
        ctx.prec = 80  # This power-of-two denominator needs at most 36 decimal places.
        value = Decimal(-significand if x < 0 else significand) / Decimal(scale)
        step = Decimal(1).scaleb(value.adjusted() - 5)
        six = value.quantize(step, rounding=ROUND_HALF_EVEN)
        power = six.adjusted()
        if power >= 6:
            text = f"{six.scaleb(-power).normalize():f}e+{power:02d}"
        else:
            text = f"{six.normalize():f}"
    return text, f"{bits:016x}"


def line(left, right):
    return f"array open '['\ndouble: {left}\ndouble: {right}\narray close ']'\n"


def expected(contract, size):
    rows, tokens = [], []
    require(len(contract["rows"]) == size, "Incomplete input set")
    for entry in contract["rows"]:
        pair = json.loads(entry["input"], parse_float=str, parse_int=str)
        require(len(pair) == 2, "Expected pairs")
        tokens.extend(pair)
        (a, x), (b, y) = map(reference, pair)
        require(entry["stdout"] == line(a, b) and entry["words"] == [x, y],
                "Numerical reference disagrees with the recorded contract")
        rows.append([a, b, x, y])
    return rows, (set(tokens), {word for row in rows for word in row[2:]})


def frame(exit, stdout, stderr):
    return f"{exit} {len(stdout)} {len(stderr)}\n{stdout}{stderr}".encode("ascii")


def verify_phase(sheet, size):
    contract = sheet["contract"]
    packed = (json.dumps(contract, sort_keys=True, indent=2) + "\n").encode("ascii")
    require(sha256(packed).hexdigest() == sheet["contract_sha256"], "Input digest mismatch")
    target, identities = expected(contract, size)
    errors = sheet["error_responses"]
    require(len(errors) == len(contract["negative"]) == 8, "Missing malformed input")
    for observed, record in zip(errors, contract["negative"]):
        goal = {k: record[k] for k in ("exit", "stdout", "stderr")}
        require(observed == goal, "Malformed input changed its error response")
    suffix = b"".join(frame(**response) for response in errors)
    result = {}
    for system in ("qnx", "linux"):
        result[system] = {}
        for n in range(12):
            key = f"a{n}"
            ref = sheet["streams"][system][key]
            rows = sheet["measurements"][ref["sample"]]
            require(len(rows) == size, f"Incomplete {system} sample for {key}")
            # The two programs had identical stdout, exit and malformed responses.
            # Reconstitute both streams to check that sharing against both digests.
            out = "".join(line(r[0], r[1]) for r in rows) + contract["tail"]
            trace = "".join(f"@pve6 {word}\n" for r in rows for word in r[2:])
            for channel, err in (("normal", ""), ("traced", trace)):
                digest = sha256(frame(0, out, err) + suffix).hexdigest()
                require(digest == ref[channel + "_sha256"], f"Mismatch in {system} {key} {channel}")
            words = {i for i, (a, b) in enumerate(zip(rows, target), 1) if a[2:] == b[2:]}
            text = {i for i, (a, b) in enumerate(zip(rows, target), 1) if a[:2] == b[:2]}
            result[system][key] = (words, text, words & text)
    return result, identities


def select(index, result, total):
    candidates = []
    builds = index["builds"]
    for n in range(12):
        key = f"a{n}"
        rec = builds[key]
        if any(len(result[system][key][2]) != total for system in ("qnx", "linux")):
            continue
        size = rec["file_bytes"]
        if 2 * size <= 3 * builds["a0"]["file_bytes"]:
            edits = sum(method != 0 for method in rec["choice"])
            candidates.append((edits, rec["executable_section_bytes"], size, n))
    require(candidates, "No eligible candidate")
    return f"a{min(candidates)[3]}"


def show_row(sheet, number, text_only):
    idx = number - 1
    entry = sheet["contract"]["rows"][idx]
    print(f"Array {number} of 48  |  QNX confirmation")
    for column, token in enumerate(json.loads(entry["input"], parse_float=str), 1):
        print(f"\nInput {column}  {token}")
        end = "" if text_only else "   Binary64 word"
        print(f"{'Build':<19}{'Printed':>14}{end}")
        for name, label in LABELS.items():
            ref = sheet["streams"]["qnx"][name]
            row = sheet["measurements"][ref["sample"]][idx]
            end = "" if text_only else f"   {row[column+1]}"
            print(f"{name} {label:<16}{row[column-1]:>14}{end}")
        if not text_only:
            text, word = reference(token)
            print(f"{'Reference':<19}{text:>14}   {word}")


def show_summary(result, all_rows):
    summary = result["qnx"]
    print("Confirmation  |  48 arrays, two values per array\n")
    print("QNX build              Words     Text     Both")
    for key in (summary if all_rows else LABELS):
        label = key + " " + LABELS.get(key, "")
        w, t, both = map(len, summary[key])
        print(f"{label:<21}{w:>7}{t:>9}{both:>9}")
    words, text, both = summary["a0"]
    print(f"\nText alone misses {len(text - words)} arrays with a value mismatch.")
    print(f"Linux  |  {len(result['linux']['a0'][2])}/48 original, "
          f"{len(result['linux']['a9'][2])}/48 with both edits")
    print("Malformed inputs  |  8/8 expected responses preserved")


def verify_controller(index, regression, base):
    """Check a new controller against its own run. Never change the original pins."""
    files = regression["source_sha256"]
    require(files.keys() == index["source_sha256"].keys(), "Controller file list changed")
    for name, digest in files.items():
        raw = (base / name).read_bytes().replace(b"\r\n", b"\n")
        require(sha256(raw).hexdigest() == digest,
                f"Source mismatch in {name}. Keep your edits and use a clean checkout of this revision.")
    phases = regression["phases"]
    selection, confirmation = (phases[p]["decision"] for p in ("select", "confirm"))
    require(selection["status"] == "PROPOSED" and confirmation["status"] == "ACCEPT"
            and confirmation["selection"] == selection["review"]
            and confirmation["review"] != index["decision"]["review"]
            and selection["winner"] == confirmation["winner"] == index["decision"]["winner"]
            and confirmation["export"] == index["decision"]["export"]
            and phases["select"]["builds"] == phases["confirm"]["builds"],
            "Regression and measured delivery disagree")
    rerun = regression["clean_guest"]
    require(rerun["guest"] == regression["target"] == "QNX 8.0.0 x86pc"
            and rerun["binary"] == index["builds"]["a9"]["qnx_binaries"][0],
            "Unexpected rebuilt program or guest")
    for phase in ("select", "confirm"):
        sheet = load(phase)
        expected = {}
        for system, arms in sheet["streams"].items():
            for key, stream in arms.items():
                expected[f"{system}-{key}.raw"] = stream["normal_sha256"]
                expected[f"{system}-t{key[1:]}.raw"] = stream["traced_sha256"]
        require(len(expected) == 48 and expected == phases[phase]["raw"]
                and sheet["contract_sha256"] == phases[phase]["input"]
                and rerun[phase]["sha256"] == expected["qnx-a9.raw"],
                f"Regression capture differs in {phase}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    detail = cli.add_mutually_exclusive_group()
    detail.add_argument("--row", metavar="N", type=int, help="inspect confirmation array 1 to 48")
    detail.add_argument("--negative", metavar="N", type=int, help="inspect malformed input 1 to 8")
    detail.add_argument("--all", action="store_true", help="list all 12 candidates")
    cli.add_argument("--text-only", action="store_true", help="hide words in the row display")
    cli.add_argument("--source", action="store_true", help="also check local controller files")
    args = cli.parse_args()
    if args.text_only and args.row is None:
        cli.error("--text-only requires --row")
    if args.row is not None and not 1 <= args.row <= 48:
        cli.error("--row must be between 1 and 48")
    if args.negative is not None and not 1 <= args.negative <= 8:
        cli.error("--negative must be between 1 and 8")
    index = load("runs")
    if args.source:
        verify_controller(index, load("regression"), HERE.parent)
    initial, ids = verify_phase(load("select"), 24)
    proposal = select(index, initial, 24)
    sheet = load("confirm")
    result, final_ids = verify_phase(sheet, 48)
    require(all(a.isdisjoint(b) for a, b in zip(ids, final_ids)), "Reused input or word")
    require(select(index, result, 48) == proposal, "Confirmation selected another candidate")
    decision = index["decision"]
    require(decision["status"] == "ACCEPT" and decision["winner"] == proposal and
            decision["export"] == index["builds"][proposal]["source_sha256"],
            "Winner and recorded delivery disagree")
    print("PVE  |  Offline replay  |  YAJL 2.1.0")
    print("QNX OS 8.0.0  |  x86-64 QEMU  |  Recorded measurements\n")
    if args.row:
        show_row(sheet, args.row, args.text_only)
    elif args.negative:
        i = args.negative - 1
        record = sheet["error_responses"][i]
        print(f"Malformed input {i+1}  |  {sheet['contract']['negative'][i]['input']}")
        print(f"Exit code  {record['exit']}\nstdout\n{record['stdout']}stderr\n{record['stderr']}")
        print("Both streams and the exit code match the expected response.")
    else:
        show_summary(result, args.all)
    if args.source:
        print("Controller regression  |  96 recorded streams match the measured revision")
        print(f"Source files checked  |  {len(index['source_sha256'])}")
    print(f"\nOffline check passed  |  {proposal}  |  No guest started")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
        sys.exit(f"Replay stopped. {exc}")
