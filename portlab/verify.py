"""Recalculate conclusions from small host and target records."""
from datetime import date
from itertools import zip_longest
import json
import re
from pathlib import Path
from statistics import median
import sys
from pve import compare,require
from .target import digest
from .fixture import relay
from .model import learn_render
from .trial import freeze,ROOT,model_at
from .buffer import check_buffer

def verify(rec):
    manifest=json.loads((rec/"manifest.json").read_bytes())
    files={p.relative_to(rec).as_posix():digest(p.read_bytes()) for p in rec.rglob("*") if p.is_file() and p!=rec/"manifest.json"}
    require(files==manifest,"evidence file list or SHA-256 mismatch")
    fixture=json.loads((rec/"fixture.json").read_bytes())
    source,relay_contract,relay_expected=relay(fixture["seed"])
    require(fixture["source_sha256"]==digest(source.encode()) and fixture["engine"]==freeze(),"fixture or generator differs")
    require((rec/"relay.expected").read_text()==relay_expected,"fixture oracle differs")
    counts={n:compare(rec/"linux",rec/n)["different_cases"] for n in ("qnx","alias","nocal","notx","full")}
    require(counts["qnx"]==11 and counts["full"]==0,"unresolved measured parsing cases")
    render=learn_render(rec/"linux",rec/"qnx")
    check_buffer(rec/"linux",rec/"qnx")
    # Application contracts. The relay values are recomputed by Python's datetime.
    golden={
      "frame_log":["drop required=5","drop required=5","send AX:17","send B:0","drop required=8","send CELL:256"],
      "service_log":["bus-7 depot ordinal=59","bus-8 on-call ordinal=61","archive depot ordinal=364","legacy on-call ordinal=0","reject month=0","reject month=0","reject month=2"],
      "shift_window":["start-reject stop-reject start=07:45 stop=17:30:00","start-ok stop-ok start=06:30 stop=18:45:20",
                      "start-reject stop-reject start=07:45 stop=17:30:00","start-reject stop-reject start=07:45 stop=17:30:00"],
      "export_log":["2024-02-29 00:00:00 weekday=4 event=inspection","2015-03-05 00:00:00 weekday=4 event=restart",
                    "2000-01-01 00:00:00 weekday=6 event=inventory","rejected"],"relay":relay_expected.splitlines()}
    apps={}
    for name,want in golden.items():
        require((rec/"linux"/(name+".out")).read_text().splitlines()==want,name+" Linux contract mismatch")
        row={"rows":len(want)}
        for mode in ("native","generated","manual"):
            lines=(rec/"qnx"/(name+"-"+mode+".out")).read_text().splitlines()
            require(len(lines)==len(want),name+" unexpected number of rows")
            row[mode]=sum(a==b for a,b in zip(lines,want))
            if mode!="native":require(row[mode]==len(want),name+" "+mode+" failed its output contract")
        apps[name]=row
    sys.path.insert(0,str(ROOT/"calendar"))
    from verify import inputs,expected,EDGE_INPUTS
    sweep=digest("".join(expected(x)+"\n" for x in inputs()).encode())
    sweeps=json.loads((rec/"sweeps.json").read_bytes())
    civil_site=json.loads((rec/"civil-site.json").read_bytes())
    require(civil_site["source_sha256"]==digest((ROOT/"calendar/civil.c").read_bytes()) and
            [s["decision"] for s in civil_site["sites"]]==["ADAPT"],"maintenance caller evidence differs")
    require(sweeps["old"]=={"rows":148800,"sha256":"19ef5de1da21211907a71599399b6b1dfec380445713603699e69220e7c3202c"},"original sweep differs from historical raw baseline")
    for name in ("civil","legacy","utc"):
        require(sweeps[name]=={"rows":148800,"sha256":sweep},name+" sweep disagrees with the Gregorian oracle")
        require((rec/(name+".edges")).read_text().splitlines()==[expected(x) for x in EDGE_INPUTS],name+" edge mismatch")
    require((rec/"guard.txt").read_text().strip()=="review=1 same=1","native fallback failed")
    by_mode=[[] for _ in range(3)];pairs=set()
    for s in (rec/"cycles.txt").read_text().splitlines():
        batch,mode,n,cycles,hz=map(int,s.split())
        require(0<=batch<9 and 0<=mode<3 and n==20000 and cycles>0 and hz>0 and (batch,mode) not in pairs,"invalid timing record")
        pairs.add((batch,mode));by_mode[mode].append(cycles*1e9/hz/n)
    require(len(pairs)==27,"incomplete cycle counter trial")
    sites=json.loads((rec/"sites.json").read_bytes());build=json.loads((rec/"build.json").read_bytes())
    contracts=json.loads((ROOT/"apps/contracts.json").read_bytes())|{"relay":relay_contract}
    require(set(build)==set(sites)==set(contracts)==set(apps),"incomplete application build or site list")
    model=model_at(rec)
    for name in apps:
        blob=source.encode() if name=="relay" else (ROOT/"apps"/(name+".c")).read_bytes()
        require(sites[name]["source_sha256"]==digest(blob),"application source differs: "+name)
        elf=build[name]["aarch64_elf"]
        require(elf is None or re.fullmatch("[a-f0-9]{64}",elf),"invalid cross-build digest")
        expected_calls=[(caller,entry) for caller,entries in contracts[name]["callers"].items() for entry in entries]
        seen=[]
        for site in sites[name]["sites"]:
            api,fmt=site["api"],site["format"]
            seen.append((site["function"],api+" "+fmt))
            require(1<=site["line"]<=len(blob.splitlines()) and api.encode() in blob.splitlines()[site["line"]-1],
                    "source decision references the wrong line")
            if api=="strptime":
                spec=model["formats"][fmt]
                active=bool(spec["changed_queries"])
                reason={k:spec[k] for k in ("expand","calendar","rollback")}
                reason["queries"]=spec["changed_queries"]
            else:
                replacement=model["render" if api=="strftime" else "buffer"][fmt]
                active=replacement!=fmt
                reason={"measured_output_format":replacement}
            require(site["decision"]==("ADAPT" if active else "KEEP") and site["reason"]==reason,
                    "source decision disagrees with the measured model")
        require(sorted(seen)==sorted(expected_calls),"source decision list disagrees with the caller contract")
    return {"different_cases":counts,"formatting_observations":len(render)*3,"applications":apps,
            "calendar_rows":148800,"calendar_edges":len(EDGE_INPUTS),"calendar_sha256":sweep,
            "call_sites":{k:sum(s["decision"]==k for a in sites.values() for s in a["sites"]) for k in ("ADAPT","KEEP")},
            "linked_aarch64":sum(bool(v["aarch64_elf"]) for v in build.values()),
            "guest_ns_per_call":{k:{"median":round(median(v),1),"min":round(min(v),1),"max":round(max(v),1)}
                                 for k,v in zip(("native","generated","manual"),by_mode)}}

def display(r):
    c=r["different_cases"]
    print("QNX 8.0.0 x86-64 | controlled C-locale experiment")
    print(f"Different strptime cases / 40: native={c['qnx']}  alias-only={c['alias']}  full={c['full']}")
    print(f"Remove calendar repair: {c['nocal']} differ. Remove failure rollback: {c['notx']} differ.")
    print(f"strftime: {r['formatting_observations']} matching observations")
    print("snprintf: 6 matching length and full-buffer observations")
    print("Application    rows   native   generated   manual")
    for k,v in r["applications"].items():
        print(f"{k:12} {v['rows']:5} {v['native']:8} {v['generated']:11} {v['manual']:8}")
    print("Calendar: 148800/148800 exact, 17/17 edges | generated and manual")
    print(f"Source decisions: {r['call_sites']} | AArch64 cross-linked: {r['linked_aarch64']} (build only)")
    print("QNX ClockCycles median ns/call:",{k:v["median"] for k,v in r["guest_ns_per_call"].items()})
