"""Recompute per-document acceptance from raw program streams."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
import hashlib
import json
import re
import struct

from qualification.cases import word

HERE = Path(__file__).resolve().parents[1] / "guide" / "jansson"
PLAN = HERE / "qualification.json"
ROUTES = ("file", "string", "buffer")
PROGRAMS = ("appn", "appc", "bitsn", "bitsc")


def corpus():
    plan = json.loads(PLAN.read_bytes())
    valid = list(plan["valid_numbers"])
    for i in range(24):
        seed = hashlib.sha256(f"pve-jansson-v8-qualification/{i}".encode("ascii")).digest()
        coefficient = 1 + int.from_bytes(seed[:8], "big") % 99999999999999
        valid.append(("-" if i % 2 else "") + str(coefficient) + "e-7")
    rows = []
    for kind, tokens in (("finite",valid), ("overflow",plan["overflow"]), ("syntax",plan["syntax"])):
        for token in tokens:
            number = None
            if kind != "syntax":
                number = f"{word(token):016x}"
                if number != struct.pack(">d",float(token)).hex():
                    raise ValueError("Independent reference disagreement: "+token)
            doc = token if kind == "syntax" else '{"v":'+token+',"tail":["end",17,true,null]}'
            rows.append((kind, doc, number))
    return rows


def dispatch(rows):
    # Only these frozen fixture documents are dispatched. The shell never evaluates document text.
    return """set -eu
export LC_ALL=C TZ=UTC0 JSON_REAL_PRECISION=17 HASHSEED=1
unset STRIP JSON_INDENT JSON_COMPACT JSON_ENSURE_ASCII JSON_PRESERVE_ORDER JSON_SORT_KEYS || :
i=0
while IFS= read -r doc; do
    printf '%s\\n' "$doc" > sample
    for exe in PROGRAMS; do
            case "$exe" in app*) args='--env';; *) args='sample';; esac
            rc=0
            ./"$exe" $args < sample > stdout 2> stderr || rc=$?
            printf '@@RUN %d %s %d\\n' "$i" "$exe" "$rc"
            cat stdout
            printf '\\n@@ERR\\n'
            cat stderr
            printf '\\n@@END\\n'
    done
    i=$((i+1))
done < docs
test "$i" -eq NROWS
""".replace("NROWS",str(len(rows))).replace("PROGRAMS"," ".join(PROGRAMS))


def parse_transcript(raw, count):
    result = {}
    segments = raw.decode("utf-8").split("@@END\n")
    if segments[-1] or len(segments) != count * len(PROGRAMS) + 1:
        raise ValueError("Incomplete process record set")
    for ordinal, segment in enumerate(segments[:-1]):
        heading, sep, body = segment.partition("\n")
        idx, program_index = divmod(ordinal, len(PROGRAMS))
        program = PROGRAMS[program_index]
        prefix = f"@@RUN {idx} {program} "
        if not sep or not heading.startswith(prefix) or not re.fullmatch(r"[0-9]{1,3}",heading[len(prefix):]):
            raise ValueError(f"Expected process record {idx} {program}")
        stdout, marker, stderr = body.partition("\n@@ERR\n")
        if not marker or not stderr.endswith("\n"):
            raise ValueError(f"Malformed process record {idx} {program}")
        result[idx, program] = (int(heading[len(prefix):]), stdout, stderr[:-1])
    return result


def finite_json(text):
    # The pinned program serializes one binary64 value at 17 significant digits.
    # Reject impossible output before expanding a decimal exponent into a ratio.
    def real(token):
        if len(token) > 64:
            raise ValueError("Oversized serialized JSON real")
        _, _, exponent = token.lower().partition("e")
        if exponent and abs(int(exponent)) > 324:
            raise ValueError("Invalid binary64 output exponent")
        return Decimal(token)

    def unique(entries):
        obj = dict(entries)
        if len(obj)!=len(entries):
            raise ValueError("duplicate JSON key")
        return obj
    if len(text) > 512:
        raise ValueError("Unexpected output size for a single JSON fixture")
    doc = json.loads(text, parse_float=real, object_pairs_hook=unique)
    if not isinstance(doc,dict) or set(doc) != {"v","tail"} or not isinstance(doc["v"],Decimal):
        raise ValueError("Expected the original real-valued JSON object")
    tail = doc["tail"]
    if tail != ["end",17,True,None] or type(tail[1]) is not int or type(tail[2]) is not bool:
        raise ValueError("The fields following the number changed")
    value = word(str(doc["v"]))
    if (value >> 52) & 0x7ff == 0x7ff:
        raise ValueError("Non-finite binary64 output in an accepted JSON document")
    return f"{value:016x}"


def diagnostic(document, position, message):
    """Bind a parser rejection to the offending token in this one-line fixture."""
    if message == "real number overflow" or message.startswith("real number overflow near "):
        if document is not None:
            token = document.removeprefix('{"v":').partition(",")[0]
            expected = "real number overflow"
            if len(token) <= 20:
                expected += f" near '{token}'"
            if not document.startswith('{"v":') or position != document.index(",") or message != expected:
                raise ValueError("Overflow diagnostic does not match the input token")
        return "OVERFLOW"
    # These are the four syntax controls in the registered Jansson 2.14 corpus.
    expected = {
        "[1,]": (4, "unexpected token near ']'"),
        "[01]": (2, "invalid token near '0'"),
        "[1e]": (3, "invalid token near '1e'"),
        "[NaN]": (4, "invalid token near 'NaN'"),
    }
    if expected.get(document) != (position, message):
        raise ValueError("Syntax diagnostic does not match the input token")
    return "SYNTAX"


def cli_observation(row, document=None):
    rc, stdout, stderr = row
    if rc == 0 and not stderr:
        return ("OK", finite_json(stdout))
    if rc == 1 and not stdout and stderr.strip():
        lines = stderr.splitlines()
        if len(lines) != 2 or not re.fullmatch(r"1 ([0-9]+) \1",lines[0]):
            raise ValueError("Invalid upstream parse diagnostic")
        return (diagnostic(document, int(lines[0].split()[2]), lines[1]), None)
    raise ValueError("Unexpected upstream process exit status or output")


def api_observations(row, document):
    rc, stdout, stderr = row
    if rc != 0 or stderr:
        raise ValueError("Measurement process failed")
    lines = iter(stdout.splitlines())
    observed = {}
    for route in ROUTES:
        line = next(lines,"").split(maxsplit=5)
        if line[:2] != ["LOAD",route] or len(line)<4:
            raise ValueError("Missing or misordered library path")
        if line[2]=="ERROR":
            if len(line)!=6 or not line[4].isdigit():
                raise ValueError("Malformed library diagnostic")
            if line[3] != diagnostic(document, int(line[4]), line[5]):
                raise ValueError("Library error class and diagnostic disagree")
            observed[route]=(line[3],None,None,None)
            continue
        if len(line)!=4 or line[2]!="OK" or len(line[3])!=16 or any(c not in "0123456789abcdef" for c in line[3]):
            raise ValueError("Invalid stored binary64 word")
        serialized=[]
        for method in ("STRING","FILE"):
            prefix=method+" "+route+" "
            output=next(lines,"")
            if not output.startswith(prefix):
                raise ValueError("Missing serializer output")
            serialized.append(finite_json(output[len(prefix):]))
        observed[route]=("OK",line[3],*serialized)
    if next(lines,None) is not None:
        raise ValueError("Unexpected extra library observations")
    return observed


def evaluate(raw, platform):
    rows = corpus()
    parsed = parse_transcript(raw,len(rows))
    failures, results = [], {}
    for kind,label in (("n","native"),("c","candidate")):
        stats=Counter()
        divergences=[]
        for i,(policy,document,want) in enumerate(rows):
            try:
                cli=cli_observation(parsed[i,"app"+kind], document)
                api=api_observations(parsed[i,"bits"+kind], document)
            except ValueError as exc:
                raise ValueError(f"{platform} {label} document {i}: {exc}") from exc
            expected_status={"finite":"OK","overflow":"OVERFLOW","syntax":"SYNTAX"}[policy]
            comparable_native=platform=="qnx" and kind=="n" and policy=="finite"
            for path,(status,*words) in [("cli",cli),*api.items()]:
                if status != expected_status:
                    if not (comparable_native and status=="OVERFLOW"):
                        failures.append([i,label,path,"unexpected "+status])
                    else:
                        stats[path+"_finite_reject"]+=1
                        divergences.append([i,path,"finite_rejected"])
                    continue
                if status!="OK":
                    stats[path+"_"+policy+"_rejected"]+=1
                    continue
                metrics=("roundtrip",) if path=="cli" else ("stored","dumps","dumpf")
                for measurement,value in zip(metrics,words):
                    if value == want:
                        stats[path+"_"+measurement+"_equal"]+=1
                    else:
                        stats[path+"_"+measurement+"_unequal"]+=1
                        divergences.append([i,path,measurement])
                        if not comparable_native:
                            failures.append([i,label,path,measurement+" mismatch"])
        results[label]={"counts":dict(sorted(stats.items())),"divergences":divergences}
    if platform=="qnx" and not results["native"]["divergences"]:
        failures.append(["native","no observed target divergence"])
    return {"arms":results,"failures":failures}
