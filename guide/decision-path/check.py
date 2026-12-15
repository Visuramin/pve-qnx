"""Recalculate the archive case study offline. This command never issues approval."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from bridge import ROOT, cost, decisions, digest, expected, pack, prepare, require

HERE = Path(__file__).resolve().parent
PIN = "0751018a1385fd98083a448c157d08f0acb06b88a63ce2b0d0225768271ff899"


def study():
    raw = (HERE/"record.json").read_bytes().replace(b"\r\n", b"\n")
    require(digest(raw) == PIN, "Recorded archive data changed. Use a clean checkout.")
    return json.loads(raw)


def evaluate(stage, data, frozen, summary):
    entry = data[stage]
    seal, decision = entry["seal"], entry["decision"]
    original = stage == "search"
    pin = summary["selection" if original else "confirmation"]
    require(digest(pack(seal)) == pin and digest(pack(decision)) == seal["decision"]
            and seal["selection"] == (None if original else summary["selection"])
            and decision["status"] == ("PROPOSED" if original else "ACCEPT")
            and digest(data["patch"].encode()) == seal["patch"]
            and decision["winner"] == 7, "Decision and receipt disagree")
    stored = seal["record"]
    for name in ("engine", "sites"):
        key = "controller" if name == "engine" else name
        require(digest(pack(data[key])) == stored[name+".json"], "Profile mismatch")
    raw = (frozen/(stage+".json")).read_bytes()
    require(digest(raw) == stored["rows.json"], "The regenerated inputs differ")
    goal = [expected(row) for row in json.loads(raw)]
    masks = list(range(8)) if original else [0,3,5,6,7]
    counts = {}
    for mask in masks:
        for system in ("qnx","linux"):
            tag = f"{system}-a{mask}"
            rows = entry["rows"][tag]
            transcript = "".join(f"\n@pve-row {i}\n{value}\n\n@pve-err 0\n\n@pve-file\n"
                                 for i, value in enumerate(rows))
            require(len(rows) == len(goal) and digest(transcript.encode()) == stored[tag+".txt"],
                    "Invalid or incomplete capture for "+tag)
            errors = [i for i,(a,b) in enumerate(zip(rows,goal),1) if a != b]
            arm, = [x for x in decision["table"] if x["mask"] == mask]
            require(errors == arm["errors"][system], "Decision differs from the recorded rows")
            if system == "linux":
                require(not errors, "Unexpected Linux change")
            else:
                counts[mask] = len(errors)
    require([m for m in counts if not counts[m]] == [7], "Unexpected passing set")
    return counts


def replay(data):
    summary = data["summary"]
    handoff = data["handoff"]
    profiles = data["builds"]
    require(digest(pack(profiles)) == data["confirm"]["seal"]["record"]["builds.json"]
            and handoff["confirmation"] == summary["confirmation"]
            and handoff["selection"] == summary["selection"]
            and digest(pack(handoff["files"])) == profiles["a7"]["tree_sha256"]
            and handoff["patch_sha256"] == digest(data["patch"].encode()),
            "Delivery and recorded builds disagree")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        frozen = folder/"frozen"
        require(prepare(frozen, summary["seed"]) == summary["frozen"], "Wrong cohort")
        phases = [evaluate(name, data, frozen, summary) for name in ("search","confirm")]
        for name in ("identity","builds.json","ipc","linux0","linux1","ref0","ref1","timing"):
            raw = data["raw"][name].encode()
            require(digest(raw) == summary["measurements"][name], "Changed capture "+name)
            (folder/name).write_bytes(raw)
        require(data["raw"]["identity"].strip() == "QNX 8.0.0 x86pc", "Wrong target")
        rebuilt = json.loads(data["raw"]["builds.json"])
        for system in ("linux", "qnx"):
            for mask, name in (("a0","native"), ("a7","trial")):
                binary = profiles[mask]["arms"][system]["binary_sha256"]
                require(rebuilt["builds"][system+name]["sha256"] == binary,
                        "Different clean executable")
                if system == "qnx":
                    require(rebuilt["transfer"][name] == binary, "Transfer digest differs")
                if mask == "a7":
                    require(handoff["binary_sha256"][system] == binary, "Wrong delivery")
        rows = json.loads((frozen/"receive.json").read_bytes())
        inputs = "".join(row["input"]+"\n" for row in rows)
        require(digest(inputs.encode()) == rebuilt["transfer"]["inputs"], "Wrong batch")
        result = decisions(folder, rows)
        require(result == summary["decisions"] and cost(folder) == summary["cost"],
                "The recorded totals differ")
        return phases, rows, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--row", type=int, help="inspect a receiver message ID from 0 to 119")
    parser.add_argument("--out", type=Path, help="create a new offline HTML message viewer")
    args = parser.parse_args()
    if args.out and (args.out.suffix.lower() != ".html" or args.out.exists()):
        parser.error("Choose an unused .html filename. Existing files are preserved.")
    if args.row is not None and not 0 <= args.row < 120:
        parser.error("Use a zero-based message ID from 0 to 119.")
    data = study()
    phases, rows, result = replay(data)
    print("Archive | Recorded QNX 8.0.0 guest | Offline check only")
    for phase, errors in zip(("Selection (48)", "Confirmation (72)"), phases):
        print(phase, "| row mismatches by mask", " ".join(f"{k}={v}" for k,v in errors.items()))
    corrected = [x["id"] for x in result["rows"] if x["corrected"]]
    print(f"Receiver | {len(corrected)} false alarms resolved | {result['unchanged']} unchanged | {result['worse']} regressions")
    print("104 matching snapshots | 8 deliberate changes | 8 invalid inputs")
    i = corrected[0] if args.row is None else args.row
    print("Message ID", i, "|", rows[i]["group"])
    print("Input     ", rows[i]["input"])
    for name in ("native", "trial", "expected"):
        print(f"{name.capitalize():10}", result["rows"][i][name])
    print("No guest started. No new approval issued.")
    if args.out:
        cards = []
        for observed, case in zip(result["rows"], rows):
            state = observed["expected"].split()[0]
            note = {"MATCH": "Retained match", "CHANGED": "Retained alert",
                    "INVALID": "Invalid input"}[state]
            cards.append(dict(observed, input=case["input"],
                              note="False alarm resolved" if observed["corrected"] else note))
        template = (HERE/"receiver.html").read_text(encoding="utf-8")
        require(template.count("/*RECORDS*/null") == 1, "Viewer template differs")
        payload = json.dumps(cards, ensure_ascii=True).replace("<", "\\u003c")
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(template.replace("/*RECORDS*/null", payload))
        print("Open", args.out, "in a browser with JavaScript enabled.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        sys.exit(f"Archive check stopped. {exc}")
