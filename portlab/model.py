"""Fit the smallest measured recipe independently for each literal format."""
from datetime import date
from itertools import product
from pathlib import Path
import json
from pve import query_table, read_observations, TM

PAIRS = {"%F":"%Y-%m-%d", "%D":"%m/%d/%y", "%R":"%H:%M", "%T":"%H:%M:%S"}
DATE_FORMATS = {"%F","%Y-%m-%d","%D","%m/%d/%y"}
INITIAL = dict.fromkeys(TM,0) | {"tm_isdst":-1}

def projected(row, calendar, rollback):
    v = row.copy()
    if v["consumed"] == "FAIL":
        if rollback:
            v.update(INITIAL)
    elif calendar:
        d = date(v["tm_year"]+1900, v["tm_mon"]+1, v["tm_mday"])
        v.update(tm_wday=(d.weekday()+1)%7, tm_yday=(d-date(d.year,1,1)).days)
    return v

def learn(linux, qnx):
    queries = query_table()
    lf, src = read_observations(linux,False,queries)
    tf, dst = read_observations(qnx,True,queries)
    if tf["release"] != "8.0.0":
        raise ValueError("REVIEW: target version outside the tested QNX release")
    # The Linux library defines the measured reference; its behavior must still agree.
    known = Path(__file__).resolve().parents[1]/"example/linux"
    if src != read_observations(known,False,queries)[1]:
        raise ValueError("REVIEW: reference observations changed")
    index = {q:i for i,q in enumerate(queries)}
    recipes = {}
    for fmt in dict.fromkeys(fmt for _,fmt in queries):
        ids = [i for i,(_,f) in enumerate(queries) if f == fmt]
        choices = []
        for expand, cal, tx in product((False,True),repeat=3):
            if (expand and fmt not in PAIRS) or (cal and fmt not in DATE_FORMATS):
                continue
            backend = PAIRS[fmt] if expand else fmt
            try:
                fits = all(projected(dst[index[queries[i][0],backend]][j],cal,tx) == src[i][j]
                           for i in ids for j in (0,1))
            except (ValueError,OverflowError):
                fits = False
            if fits:
                choices.append((sum((expand,cal,tx)),expand,cal,tx,backend))
        if not choices:
            raise ValueError(f"REVIEW: no measured recipe explains {fmt} under both error seeds")
        _,e,c,t,b = min(choices)
        recipes[fmt] = {"backend":b,"calendar":c,"rollback":t,"expand":e,
                        "changed_queries":[i for i in ids if src[i]!=dst[i]],
                        "known_rejections":[queries[i][0] for i in ids if src[i][0]["consumed"]=="FAIL"],
                        "evidence_rows":2*len(ids)}
    return {"source":lf,"target":tf,"formats":recipes}

def read_render(path):
    rows = {}
    for line in path.read_text(encoding="ascii").splitlines():
        i,j,n,value=line.split("|")
        key=(int(i),int(j))
        if key in rows or (value=="-" and n!="0") or (value!="-" and len(value)!=int(n)):
            raise ValueError("REVIEW: invalid strftime capture")
        rows[key]=(int(n),value)
    if set(rows)!={(i,j) for i in range(4) for j in range(3)}:
        raise ValueError("REVIEW: incomplete strftime capture")
    return rows

def learn_render(linux,qnx):
    left=read_render(linux/"render.stdout"); right=read_render(qnx/"render.stdout")
    formats=("%F","%Y-%m-%d","%T","%H:%M:%S")
    decisions={}
    for i,fmt in enumerate(formats):
        # The output API has a KEEP contract only. A changed profile needs review.
        options=[i]
        for b in options:
            if all(left[i,j]==right[b,j] for j in range(3)):
                decisions[fmt]=formats[b]
                break
        else:
            raise ValueError(f"REVIEW: no observed strftime backend for {fmt}")
    return decisions
