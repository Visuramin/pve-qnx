"""Offline, standard-library review of clean archive timings, memory and messaging."""
import argparse
import base64
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import statistics as stats
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVE = ROOT/"examples/archive/record"
ARMS = ("native", "trial")
SYSTEMS = ("linux", "qnx")

def check(condition, message):
    if not condition:
        raise ValueError(message)

def sha(p):
    return sha256(p.read_bytes()).hexdigest()

def describe(values):
    middle = stats.median(values)
    res = dict(min=min(values), median=middle, max=max(values),
               mad=stats.median(abs(x-middle) for x in values))
    if len(values) >= 10:
        cuts = stats.quantiles(values, n=10, method="inclusive")
        res.update(p10=cuts[0], p90=cuts[-1])
    return res

def compare(original, adapted):
    check(original and len(original)==len(adapted), "Incomplete pairs")
    check(all(math.isfinite(x) and x > 0 for x in (*original,*adapted)), "Invalid time")
    ratios = [b/a for a,b in zip(original, adapted)]
    diffs = [b-a for a,b in zip(original, adapted)]
    return dict(pairs=len(ratios), raw_original=original, raw_adapted=adapted,
                original=describe(original), adapted=describe(adapted),
                delta=describe(diffs), raw_ratios=ratios, ratio=describe(ratios),
                lower=sum(x<1 for x in ratios),
                paired_median_overhead_pct=100*(stats.median(ratios)-1),
                ratio_of_separate_medians_overhead_pct=100*(stats.median(adapted)/stats.median(original)-1))

def historical(raw, previous):
    """V10: 18 ordered trios, each containing seven batches of 390*8 calls."""
    values = {}
    order = []
    key = None
    for line in raw.splitlines():
        if line.startswith("ROW "):
            _, index, name = line.split()
            key = int(index), name
            check(key not in values, "Reused historical row")
            values[key] = []
            order.append(key)
        else:
            i, calls, cycles, hz = map(int,line.split())
            check(key and i==len(values[key]) and calls==3120 and cycles>0 and hz>0,
                  "Broken timebase, call count or batch order")
            values[key].append(cycles*1e9/(calls*hz))
    v10 = previous["v10"]
    check(len(order)==54 and all(len(row)==7 for row in values.values()), "Incomplete V10 session")
    check(order==[(i,k) for i,names in enumerate(v10["schedule"]) for k in names], "Schedule changed")
    cost = {v:[stats.median(values[i,v]) for i in range(18)] for v in ("native","prior","scratch")}
    check({k:stats.median(t) for k,t in cost.items()}==v10["ns_per_input"], "Separate base medians differ")
    retained = compare(cost["native"],cost["prior"])
    check(retained["ratio"]["median"]==v10["native_comparison"], "Historical paired median changed")
    scratch = compare(cost["prior"],cost["scratch"])
    blocks = [stats.median(scratch["raw_ratios"][i:i+6]) for i in (0,6,12)]
    check(scratch["lower"]==v10["wins"] and blocks==v10["block_median_ratio"], "Historical rejection changed")
    check(scratch["raw_ratios"]==v10["paired_new_over_prior"], "Historical paired times changed")
    return dict(source="Historical V10, nanoseconds per input. No new cJSON run.",
                retained_vs_native=retained, rejected_vs_retained=scratch, block_median_ratio=blocks,
                wins={v:previous[v]["wins"] for v in ("v8","v9","v10")}, controls=v10["correctness"],
                admit=v10["admit"], thresholds="15/18 lower timings and all three block medians <=0.95 with zero errors")

def timings(raw, platform):
    rows = []
    memory = [dict(),dict()]
    res = None
    for line in raw.splitlines():
        kind,*parts = line.split()
        if kind=="CLOCK":
            sec, ns = map(int, parts)
            check(res is None and sec*10**9+ns>0, "Invalid clock")
            res = sec*10**9+ns
            continue
        if kind=="RUN":
            r, arm, elapsed, peak, exit_code, count = map(int, parts)
            check(count==120 and exit_code==0 and elapsed>0 and peak>=0, "Incomplete run")
            rows.append((r,arm,elapsed,peak))
            continue
        i = int(parts[0])
        check(i in (0,1), "Unknown arm")
        key = kind
        if kind=="LINUX" and platform=="linux":
            _,name,kb,unit = parts
            check(unit=="kB", "Unexpected Linux memory unit")
            item = int(kb)*1024
            key = name.removesuffix(":")
        elif kind=="ASINFO" and platform=="qnx":
            _,rc,rss,used,private,shared = map(int,parts)
            check(rc==0 and rss>0,"QNX process sample unavailable")
            item = dict(rss=rss,as_used=used,private=private,shared=shared)
        elif kind=="PAGES" and platform=="qnx":
            _,n,total,present,stack,stack_present = map(int,parts)
            check(0<n<512 and 0<stack_present<=stack<=total and present<=total,"Incomplete memory map")
            item = dict(segments=n,total=total,present=present,stack=stack,stack_present=stack_present)
        elif kind=="BEFORE_EOF":
            item = int(parts[1])
            check(item>0,"Input processing not observed")
        else:
            raise ValueError("Unsupported or missing sample: "+kind)
        check(key not in memory[i], "Duplicate memory field")
        memory[i][key] = item
    order = [(-1,0),(-1,1)] + [(i,(i+j)%2) for i in range(18) for j in (0,1)] + [(-2,0),(-2,1)]
    check([(r,arm) for r,arm,*_ in rows]==order and res,"Unbalanced or incomplete session")
    required = {"BEFORE_EOF"} | ({"ASINFO","PAGES"} if platform=="qnx" else
                                {"VmRSS","VmHWM","VmStk","VmSize","stack_Rss"})
    check(all(set(m)==required for m in memory), "Missing memory field")
    series = [[row[2] for row in rows if row[0]>=0 and row[1]==i] for i in (0,1)]
    elapsed = compare(*series)
    peaks = [[row[3] for row in rows if row[0]>=0 and row[1]==i] for i in (0,1)]
    return dict(clock_resolution_ns=res, elapsed_ns=elapsed, warmup_ns=[row[2] for row in rows[:2]],
                sampled_bytes=dict(zip(ARMS,memory)), raw_wait4_maxrss=dict(zip(ARMS,peaks)),
                observed_linux_wait4_kib=([describe(p) for p in peaks] if platform=="linux" else None),
                median_delta_within_50ms=elapsed["delta"]["median"]<=50_000_000)

def ipc(raw, originals, expected):
    data = raw.splitlines()
    count = len(expected)
    check(len(data)==2*(count+3), "Receiver row count")
    receipt = {}
    for i,arm in enumerate(ARMS):
        pos=i*(count+3)
        first, variant, pid, child = data[pos].split()
        check(first=="BEGIN" and int(variant)==i and int(pid)>0 and int(child)>0 and pid!=child,
              "Missing sender or receiver")
        lines=data[pos+1:pos+count+1]
        check(lines==[f"{j} {v}" for j,v in enumerate(originals[arm])], "IPC word, decision or order changed")
        check(data[pos+count+1:pos+count+3]==["TRUNCATED EINVAL","EMPTY ETIMEDOUT"], "Missing negative control")
        labels=[v.split()[1] for v in lines]
        errors=[j for j,v in enumerate(labels) if v!=expected[j].split()[0]]
        receipt[arm]=dict(receiver=int(pid), sender=int(child), messages=count, transported=count,
                          states=dict(Counter(labels)), wrong_decisions=errors, controls=2)
    return receipt

def observe_tokens(raw,rows,actual):
    headers = raw.splitlines()[:5]
    check(headers[4]=="LOCALE C" and "nearest=1 decimal=." in headers[2], "Locale or rounding changed")
    observations = {}
    for line in raw.splitlines()[5:]:
        if line.startswith("SHORT "):
            _,row,col=line.split()
            check(len(rows[int(row)]["input"].split("|"))==int(col)+1,"Unexpected short token")
            continue
        prefix,i,j,bits,end,err,finite=line.split()
        key = int(i),int(j)
        check(prefix=="OBS" and key not in observations, "Malformed libc receipt")
        observations[key]=bits,int(end),int(err),int(finite)
    wrong = []
    checked = 0
    for i,row in enumerate(rows):
        if row["expected"]=="INVALID":
            continue
        wanted = []
        tokens = row["input"].split("|")
        for j,t in enumerate(tokens[:3]):
            bits,end,err,finite=observations[i,j]
            check(end==len(t) and not err and finite and bits==actual[i].split()[j+1],
                  "Standalone strtod does not explain original application word")
            ref=struct.pack(">d",float(Fraction(t))).hex()
            if ref != bits:
                wrong.append(dict(row=i,column=j,text=t,actual=bits,expected=ref))
            wanted.append(ref)
            checked += 1
        decision="MATCH" if "".join(wanted)==tokens[3] else "CHANGED"
        check(decision+" "+" ".join(wanted)==row["expected"], "Expected contract disagrees with Fraction")
    check(checked==336, "Incomplete finite archive")
    return dict(headers=headers,finite_fields=checked,original_words_reproduced=checked,
                wrong_words=len(wrong),by_channel=[sum(v["column"]==j for v in wrong) for j in range(3)],
                differences=wrong)

def points(raw):
    samples = [list(map(int,line.split()[1:])) for line in raw.splitlines() if line.startswith("POINT ")]
    check(len(samples)==len(raw.splitlines()) and all(len(s)==6 and s[2]>0 and s[3]>0 for s in samples),
          "Incomplete process samples")
    check([(r[0],r[1]) for r in samples]==[(i,n) for i in (0,1) for n in range(0,121,12)], "Lost milestone")
    return {arm:dict(samples=11,largest_observed_rss_bytes=max(r[2] for r in samples if r[0]==i),
                     largest_observed_mapped_stack_bytes=max(r[3] for r in samples if r[0]==i))
            for i,arm in enumerate(ARMS)}

def replay_serial(serial, commands, outputs):
    """Validate command echo, status, data and command digest in order."""
    frames = re.findall(r"^BEGIN([a-f0-9]{16})\n(.*?)\nEND\1 (\d+)$",serial,re.M|re.S)
    check(len(frames)>=len(commands)>0, "Not enough serial commands")
    check(len({f[0] for f in frames})==len(frames), "Repeated serial ID")
    data=[]
    for receipt,(tag,body,rc) in zip(commands,frames[-len(commands):]):
        expected="BEGIN"+tag+"; cd /data/pve && export LC_ALL=C TZ=UTC0 && "+receipt["command"]+"; rc=$?;"
        check(expected in serial and rc=="0", "Missing or failed serial command")
        check(sha256(body.encode("ascii")).hexdigest()==receipt["stdout_sha256"], "Serial body digest changed")
        if receipt["command"]=="base64 result":
            data.append(base64.b64decode("".join(body.split()), validate=True))
    check(data==outputs, "Serial bytes changed")

def verified(folder, results):
    rec=json.loads((folder/"observations.json").read_bytes())
    check(rec.get("completed") and rec["guest"]=="QNX 8.0.0 x86pc","Unfinished or wrong guest")
    check(rec["observer"]==sha(HERE/"observe.py") and rec["target"]==sha(ROOT/"portlab/target.py"),
          "Recorder or target changed")
    serial=(folder/"guest.serial").read_bytes().replace(b"\r",b"").decode(errors="replace")
    names=set(rec["records"])
    check(names=={p.name for p in folder.iterdir() if p.name!="observations.json"}, "Record inventory changed")
    for name in names:
        check(rec["records"][name]==sha(folder/name), "Digest mismatch "+name)
    check(all(c.get("exit")==0 for c in rec["calls"]+rec.get("qnx_commands",rec.get("qnx",[]))),
          "Nonzero command exit")
    for name,value in rec["payload"].items():
        check(f"SHA2-256({name})= {value}\n" in serial,"Missing transfer receipt "+name)
    for arm in ARMS:
        check(rec["payload"][arm]==rec["builds"]["qnx_"+arm]["sha256"], "Executable mismatch")
    check(rec["payload"]["inputs"]==sha(ARCHIVE/"inputs"), "Wrong input data")
    check(re.findall(r"^SHA2-256\(result\)= ([0-9a-f]{64})$",serial,re.M)==[sha(folder/name) for name in results],
          "Guest output digest sequence changed")
    ends=re.findall(r"^END([a-f0-9]{16}) (\d+)$",serial,re.M)
    check(ends and all(rc=="0" for tag,rc in ends) and
          [tag for tag,rc in ends]==re.findall(r"^BEGIN([a-f0-9]{16})$",serial,re.M),
          "Serial session incomplete or failed")
    replay_serial(serial,rec.get("qnx_commands",rec.get("qnx",[])),[(folder/f).read_bytes() for f in results])
    return rec

def review(run, supplement):
    main=verified(run,["qnx_native.txt","qnx_trial.txt","qnx-batch.txt","qnx-receiver.txt"])
    extra=verified(supplement,["qnx-context.txt","qnx-sample.txt","qnx-native.txt","qnx-trial.txt"])
    check(extra["previous"]==sha(run/"observations.json") and extra["source"]==sha(HERE/"supplement.py"),
          "Unrelated supplement")
    check(main["contract"]==sha(ARCHIVE/"contract.json") and main["source_patch"]==sha(ARCHIVE/"project.patch"),
          "Evidence contract changed")
    for name,receipt in main["probes"].items():
        osname,base=name.split("_")
        check(receipt["source"]==sha(HERE/(base+".c")), "Probe source changed")
        if osname=="qnx":
            check(main["payload"][base]==receipt["binary"], "Probe executable changed")
    for name,receipt in extra["diagnostics"].items():
        src="footprint" if name=="sample" else "context"
        check(receipt["source"]==sha(HERE/(src+".c")), "Supplement source changed")
        if name!="host":
            check(extra["payload"][name]==receipt["binary"], "Supplement executable changed")
    rows=json.loads((ARCHIVE/"contract.json").read_bytes())["rows"]
    check(len(rows)==120 and [r["input"] for r in rows]==(ARCHIVE/"inputs").read_text().splitlines(),
          "Wrong workload")
    expected=[r["expected"] for r in rows]
    observations = {}
    direct = {}
    for osname in SYSTEMS:
        direct[osname]={}
        for arm in ARMS:
            name = osname+"_"+arm
            file = name+".txt"
            arm_info=main["builds"][name]
            root = ARCHIVE/("original" if arm=="native" else "trial")
            check(arm_info["files"]=={p.relative_to(root).as_posix():sha(p) for p in root.rglob("*") if p.is_file()},
                  "Archive source changed")
            check((run/file).read_bytes()==(ARCHIVE/file).read_bytes(),"Historical regression "+name)
            raw=(run/file).read_text().splitlines()
            check(len(raw)==len(rows) and (name=="qnx_native" or raw==expected), "Wrong application output")
            direct[osname][arm]=raw
            if osname=="qnx":
                check(main["payload"][arm]==extra["payload"][arm] and
                      raw==(supplement/("qnx-"+arm+".txt")).read_text().splitlines(), "Changed at memory sample")
            sections={s.split()[0]:int(s.split()[1]) for s in (run/(name+".sections")).read_text().splitlines()
                      if s.split() and s.split()[0] in (".text",".data",".rodata",".bss")}
            check(len(sections)==4,"Missing executable sections")
            frames=[(int(line.split("\t")[1]),line.split("\t")[0])
                    for entry in arm_info["frames"] for line in entry["frames"]]
            err=[i for i,v in enumerate(raw) if v!=expected[i]]
            observations[name]=dict(correct=120-len(err),errors=err,sha256=arm_info["sha256"],
                file_bytes=arm_info["bytes"],sections=sections,largest_single_compiler_frame=max(frames),
                all_estimate_objects_equal=all(x["object_match"] for x in arm_info["frames"]),
                historical_binary_match=arm_info["historical_match"])
    metrics={p:timings((run/(p+"-batch.txt")).read_text(),p) for p in SYSTEMS}
    for platform in metrics:
        a,b=[observations[platform+"_"+v]["file_bytes"] for v in ARMS]
        metrics[platform]["file_growth_bytes"]=b-a
        metrics[platform]["file_growth_pct"]=100*(b/a-1)
    transport=ipc((run/"qnx-receiver.txt").read_text(),direct["qnx"],expected)
    calls={p:observe_tokens((supplement/(p+"-context.txt")).read_text(),rows,direct[p]["native"]) for p in SYSTEMS}
    memory=points((supplement/"qnx-sample.txt").read_text())
    qnx=metrics["qnx"]
    def delta(key):
        return memory["trial"][key]-memory["native"][key]
    screen=dict(file_growth_below_32kib=qnx["file_growth_bytes"]<=32768,
                sampled_rss_growth_below_1mib=delta("largest_observed_rss_bytes")<=1048576,
                sampled_stack_growth_below_64kib=delta("largest_observed_mapped_stack_bytes")<=65536,
                median_delta_below_50ms=qnx["median_delta_within_50ms"])
    stages = dict(main["timings"])
    commands = main["calls"]
    stages["application_compile_s_within_build"] = sum(commands[o["index"]]["seconds"]
        for m in main["builds"].values() for o in m["objects"])
    stages["application_link_s_within_build"] = sum(commands[m["index"]]["seconds"] for m in main["builds"].values())
    stages["supplement_total_separate_s"] = extra["total_s"]
    stages["supplement_boot_transfer_within_total_s"] = extra["boot_and_transfer_s"]
    return dict(stages=stages,measurements=metrics,archive=observations,ipc=transport,
                direct_strtod=calls,process_samples=memory,qnx_peak="UNMEASURED",budget=screen,
                source="Retained archive, historical inputs, fresh clean binaries. No optimization claim.")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    parser.add_argument("supplement",type=Path)
    print(json.dumps(review(**vars(parser.parse_args())), indent=2,sort_keys=True))
