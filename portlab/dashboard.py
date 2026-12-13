"""Write a standalone, offline inspection page from verified records."""
import json
from .numeric_trial import LIBS,read,observed
from .numeric_cases import cases,bits_of,HERE


def jansson_panel(record):
    """Keep this independent qualification and its identity separate from the main run."""
    from .jansson import replay
    from .jansson_evidence import corpus, parse_transcript, cli_observation, api_observations
    from .target import digest

    result = replay(record)
    if result["decision"] != "ACCEPT":
        raise ValueError("Jansson qualification requires review.")
    manifest = (record / "manifest.json").read_bytes()
    if digest(manifest) != result["manifest_sha256"]:
        raise ValueError("Jansson manifest changed during report creation.")
    hashes = json.loads(manifest)["files"]
    cases = corpus()
    rows = []
    for policy, document, want in cases:
        token = document if policy == "syntax" else json.loads(document, parse_float=str)["v"]
        reference = want if policy == "finite" else policy.upper()
        rows.append({"input": token, "reference": reference, "kind": policy})
    for platform in ("qnx", "linux"):
        raw = (record / (platform + ".txt")).read_bytes()
        if digest(raw) != hashes[platform + ".txt"]:
            raise ValueError("Jansson transcript changed during report creation.")
        processes = parse_transcript(raw, len(cases))
        for i, (_, document, _) in enumerate(cases):
            rows[i][platform] = {}
            for suffix, arm in (("n", "native"), ("c", "candidate")):
                cli = cli_observation(processes[i, "app" + suffix], document)
                api = api_observations(processes[i, "bits" + suffix], document)
                rows[i][platform][arm] = {"cli": cli, **api}
    return {"rows": rows, "manifest": result["manifest_sha256"], "upstream": result["upstream"]}


def write_page(out,record,report,qualification=None,qrec=None,formatting=None,*,jansson_record=None):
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
    payload = {"traces":traces, "summary":report, "qualified":extra, "formatting":formatting}
    if jansson_record is not None:
        payload["jansson"] = jansson_panel(jansson_record)
    data=json.dumps(payload,separators=(",",":")).replace("<","\\u003c")
    with out.open("x",encoding="utf-8") as f:f.write(doc.replace("/*EVIDENCE*/null",data))
