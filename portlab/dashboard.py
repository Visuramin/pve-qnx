"""Write a standalone, offline inspection page from verified records."""
from pathlib import Path
import json
from .numeric_trial import LIBS,read,observed
from .numeric_cases import cases,bits_of,HERE

def write_page(out,record,report,qualification=None,qrec=None,formatting=None):
    trial=read(record/"trial.json")
    rows=cases(trial["seed"])
    events=[e["event"]+" / "+field for e in read(HERE/"catalog.json")["events"] for field in read(HERE/"catalog.json")["fields"]]
    ci=iter(events)
    provenance=[next(ci) if group=="catalog" else group for group,_ in rows]
    traces={}
    for lib,(_,_,c) in LIBS.items():
        variants=[observed(record/(c+k),rows) for k in ("-linux.txt","native.txt","wide.txt","cand.txt")]
        traces[lib]=[[group,token,provenance[i],f"{bits_of(token):016x}",
                      *[f"{v[i][1]:016x}" if v[i][0] else "parse failed" for v in variants]]
                     for i,(group,token) in enumerate(rows)]
    extra=None
    if qualification:
        from qualification.cases import config_rows,word
        seed=read(qrec/"trial.json")["seed"]
        tables={}
        for lib,tag,suffix,patch in [("tomlc99","t","","toml.patch"),("tomlc17","m","-independent","modern.patch")]:
            configs=config_rows(seed+suffix)
            before=observed(qrec/("qnx-"+tag+"old.txt"),configs)
            after=observed(qrec/("qnx-"+tag+"new.txt"),configs)
            tables[lib]={"diff":(qrec/patch).read_text(encoding="utf-8"),
                         "rows":[[t,f"{word(t.replace('_','')):016x}",f"{a[1]:016x}",f"{b[1]:016x}"] for t,a,b in zip(configs,before,after)]}
        extra={"review":qualification,"tables":tables}
    doc=(HERE/"dashboard.html").read_text(encoding="utf-8")
    data=json.dumps({"traces":traces,"summary":report,"qualified":extra,"formatting":formatting},separators=(",",":")).replace("<","\\u003c")
    with out.open("x",encoding="utf-8") as f:f.write(doc.replace("/*EVIDENCE*/null",data))
