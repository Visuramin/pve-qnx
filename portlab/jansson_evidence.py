"""Recompute per-document acceptance from raw program streams."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
import hashlib
import json
import struct

from qualification.cases import word

HERE = Path(__file__).resolve().parents[1] / "guide" / "jansson"
PLAN = HERE / "qualification.json"
ROUTES = ("file", "string", "buffer")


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
    for exe in appn appc bitsn bitsc; do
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
""".replace("NROWS",str(len(rows)))


def parse_transcript(raw, count):
    result = {}
    for segment in raw.decode("utf-8").split("@@END\n")[:-1]:
        heading, sep, body = segment.partition("\n")
        fields = heading.split()
        if not sep or len(fields)!=4 or fields[0]!="@@RUN" or fields[2] not in ("appn","appc","bitsn","bitsc"):
            raise ValueError("Unexpected process record header")
        idx, rc = int(fields[1]), int(fields[3])
        key = (idx, fields[2])
        stdout, marker, stderr = body.partition("\n@@ERR\n")
        if not marker or key in result or not 0 <= idx < count or not stderr.endswith("\n"):
            raise ValueError("Missing, duplicate or malformed process record")
        result[key] = (rc, stdout, stderr[:-1])
    if not raw.endswith(b"@@END\n") or len(result) != count * 4:
        raise ValueError("Incomplete process record set")
    return result


def finite_json(text):
    def unique(entries):
        obj = dict(entries)
        if len(obj)!=len(entries):
            raise ValueError("duplicate JSON key")
        return obj
    doc = json.loads(text, parse_float=Decimal, object_pairs_hook=unique)
    if not isinstance(doc,dict) or set(doc) != {"v","tail"} or not isinstance(doc["v"],Decimal):
        raise ValueError("Expected the original real-valued JSON object")
    tail = doc["tail"]
    if tail != ["end",17,True,None] or type(tail[1]) is not int or type(tail[2]) is not bool:
        raise ValueError("The fields following the number changed")
    return f"{word(str(doc['v'])):016x}"


def cli_observation(row):
    rc, stdout, stderr = row
    if rc == 0 and not stderr:
        return ("OK", finite_json(stdout))
    if rc == 1 and not stdout and stderr.strip():
        lines = stderr.splitlines()
        if len(lines) != 2 or len(lines[0].split()) != 3 or not all(x.isdigit() for x in lines[0].split()):
            raise ValueError("Invalid upstream parse diagnostic")
        if "real number overflow" in lines[1]:
            return ("OVERFLOW", None)
        syntax = ("token", "expected", "invalid")
        return ("SYNTAX" if any(word in lines[1] for word in syntax) else "OTHER", None)
    raise ValueError("Unexpected upstream process exit status or output")


def api_observations(row):
    rc, stdout, stderr = row
    if rc != 0 or stderr:
        raise ValueError("Measurement process failed")
    lines = iter(stdout.splitlines())
    observed = {}
    for route in ROUTES:
        line = next(lines,"").split()
        if line[:2] != ["LOAD",route] or len(line)<4:
            raise ValueError("Missing or misordered library path")
        if line[2]=="ERROR":
            if len(line)<6 or line[3] not in ("OVERFLOW","SYNTAX","OTHER") or not line[4].isdigit():
                raise ValueError("Malformed library diagnostic")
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
        for i,(policy,_,want) in enumerate(rows):
            cli=cli_observation(parsed[i,"app"+kind])
            api=api_observations(parsed[i,"bits"+kind])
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
