"""Standalone, offline inspection of the verified search and confirmation records."""
import json
from pathlib import Path


def write(path, data, lock=None):
    """Write a read-only view. Do not use the page as an authorization or export token."""
    if data.get("io", {}).get("kind") == "json-tree":
        from .contract import typed
        data = dict(data, expected_tree=[typed(row["expected"]) if not row.get("exit",0) else None
                                         for row in data["rows"]])
    def portable(obj):
        if isinstance(obj,dict):
            return {k:portable(v) for k,v in obj.items()}
        if isinstance(obj,list):
            return [portable(v) for v in obj]
        return str(obj) if type(obj) is int and abs(obj)>=2**53 else obj
    payload = json.dumps(portable([data, lock]), allow_nan=False, ensure_ascii=True, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(_PAGE.replace("%%DATA%%", payload))


_PAGE = r'''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>PVE · Conversion evidence</title>
<style>
:root{--ink:#172d37;--paper:#f2f4f2;--edge:#d4dedb;--muted:#52676d;--green:#006451;--warm:#9a351c;--mono:Consolas,"Liberation Mono",monospace}
*{box-sizing:border-box;min-width:0}
body{margin:0;font:16px/1.5 "Segoe UI",Arial,sans-serif;color:var(--ink);background:var(--paper);overflow-wrap:anywhere}
header{background:#132e39;color:white;position:sticky;top:0;z-index:2}
html{scroll-padding-top:106px}
#origin{font-size:13px}
#linux{font-size:14px;font-weight:600;color:#3f555a}
#intact{color:#436069;font-size:14px}
#scopeLabel{margin-top:8px;font-size:14px;color:#405d65}
#traceFile{width:100%}
#sourceControls label,#compareControls label{flex:1}
.side{font:14px/1.55 var(--mono);display:grid;grid-template-columns:1fr 1fr;gap:1px;background:#39545d;color:#eaf3f6;border-radius:7px;overflow:hidden}
.side div{white-space:pre-wrap;background:#142e39;padding:2px 9px;tab-size:3}
.side .added{background:#115247;color:#c5ffee}
.side .removed{background:#612d25;color:#ffdbcf}
.side .barline{grid-column:1/-1;background:#27424a;color:#c6e9e1;padding-block:9px}
.side .line{display:inline-block;min-width:4em;color:#bfd5d8}
.side .hint{padding:9px;background:#27424a;font-weight:bold}
#fileChoice{min-width:0;width:100%}
.compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.compare>div:first-child{grid-column:1/-1}
.compare code{font-size:15px}
.compareCanvas{border-left:4px solid #04715e;padding-left:14px}
a{color:#13584e}
#rawStream code{white-space:pre-wrap}
.hold{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
@media(max-width:580px){
.bar .brand{font-size:18px}
.bar .version{font-size:12px}
.bar #origin{font-size:13px}
html{scroll-padding-top:157px}
.compare{grid-template-columns:1fr}
.side{font-size:13px}
.side .line{display:block;min-width:0}
#sourceControls,#compareControls{grid-template-columns:1fr}
#traceLabel{grid-column:1/-1}
}
main,.bar,footer{max-width:1250px;padding:0 4%;margin:auto}
.bar,.row,.spread,.tools,nav{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.bar,.spread{justify-content:space-between}
.bar{padding-block:17px}
.brand{display:flex;align-items:center;gap:12px;font-size:21px;font-weight:700;letter-spacing:.04em}
.version{border-left:1px solid #59767e;padding-left:14px;font-size:13px;font-weight:500;color:#deebeb}
.mono,code,pre,.label,.signal,small{font:14px/1.52 var(--mono)}
code,pre{white-space:pre-wrap;display:block;user-select:all;margin:0;tab-size:3}
small{color:var(--muted)}
.label{font-weight:bold;font-size:13px;letter-spacing:.05em;text-transform:uppercase;color:var(--muted)}
#origin{color:#b8e9dd}
#trust{margin:18px 0 0;padding:12px 18px;border:1px solid #d8a964;color:#703b0d;background:#fff1d3}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(28px,3.5vw,45px);line-height:1.13;letter-spacing:-.035em}
h2{font-size:24px;line-height:1.2;letter-spacing:-.02em}
h3{font-size:18px}
.lead{padding:31px 0 21px}
.lead .label{margin-bottom:8px}
.lead p{color:#465c64;margin-top:10px}
.signal,.tag{border-radius:5px;padding:4px 9px;display:inline-block;font-weight:700}
.signal{font-size:17px;padding:8px 16px;letter-spacing:.035em}
.ok{color:var(--green);background:#d6f3e8}
.no{color:var(--warm);background:#ffebe3}
.neutral{color:#224968;background:#e4edf5}
.tag{font-size:13px}
.card,details{background:white;border:1px solid var(--edge);border-radius:10px}
.card{padding:22px}
.hero{display:grid;grid-template-columns:1.45fr 1fr;gap:26px;align-items:center}
.chart{border-right:1px solid var(--edge);padding-right:26px;display:grid;gap:15px}
.chart strong{font:700 27px/1 var(--mono);letter-spacing:-.05em}
.strip{height:17px;display:flex;gap:1px;border-radius:3px;overflow:hidden;margin-top:8px;background:#dae5e2}
.strip span{flex:1;background:#227967}
.strip span.miss{background:repeating-linear-gradient(120deg,#c24a29 0 4px,#eb987b 4px 7px)}
.strip span.repaired{background:#3aaf90}
.stat{font-weight:700;font-size:27px;line-height:1.15}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.stats p{color:var(--muted);font-size:14px}
.note{font-size:14px;color:var(--muted);margin:8px 0 0}
.verdict{font-weight:600;margin:12px 0 14px}
button,input,select{border:1px solid #9db0b3;border-radius:6px;padding:10px 13px;background:white;color:var(--ink);font:inherit;font-size:15px;max-width:100%}
button,summary{cursor:pointer;font-weight:600}
button:hover,summary:hover{background-color:#edf5f3}
button:disabled{cursor:default;opacity:.5}
button.primary{background:#105c50;color:white;border-color:#105c50}
button.primary:hover{background:#11483e}
button.mini{padding:5px 10px;font-size:14px}
:focus-visible{outline:3px solid #c97809;outline-offset:3px}
nav{margin:20px 0;gap:4px;border-bottom:1px solid #aabdbc}
nav button{background:transparent;border:0;border-bottom:3px solid transparent;border-radius:0;padding:14px 18px}
nav button[aria-pressed=true]{border-color:#006753;color:var(--green);background:#e0eeea}
.panel{margin-bottom:24px}
.panel>p,.panel>div,.panel>details,.panel>h3{margin-top:14px}
.panel>h3{margin-top:24px}
.panel>.spread:first-child{margin-top:0}
.tools label{display:grid;gap:4px;color:var(--muted);font-size:14px;flex:1}
.tools label:first-child{flex:2}
.tools{align-items:end}
table{width:100%;border-collapse:collapse;table-layout:fixed}
th,td{text-align:left;vertical-align:top;padding:12px;border-bottom:1px solid var(--edge)}
th{font-size:14px;background:#eff4f2;color:#3a545d}
td{font-size:15px}
tbody tr:last-child td{border:0}
.num{text-align:right;font-family:var(--mono)}
.table{border-radius:9px;background:white;border:1px solid var(--edge)}
#results th:nth-child(1){width:16%}
#results th:nth-child(2){width:29%}
#results th:nth-child(5){width:12%}
summary{padding:14px;border-radius:10px}
details+details{margin-top:9px}
.inset{padding:0 16px 16px}
.stack{display:grid;gap:12px}
.pair,.triplet{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.triplet{grid-template-columns:repeat(3,minmax(0,1fr))}
.block{background:#f2f6f5;border-radius:6px;padding:11px}
.block .label{margin:0 0 5px}
.detail td{background:#f2f6f5;padding:12px}
.detail .block{background:white}
.diff{background:#142e39;color:#e2edef;padding:16px;border-radius:7px}
.diff span{display:block}
.plus{color:#8bf5c7}
.minus{color:#ffb49c}
mark{background:#f9ddab;color:#552e0b}
.loud{font-size:17px;font-weight:bold}
#flash{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:#14333d;color:white;border-radius:5px;padding:10px 14px}
#flash:empty{display:none}
footer{color:var(--muted);font-size:14px;padding-bottom:28px}
[hidden]{display:none!important}
@media(max-width:900px){
.hero{grid-template-columns:1fr;gap:15px}.chart{padding-right:0;padding-bottom:14px;border-right:0;border-bottom:1px solid var(--edge)}
nav{gap:2px}nav button{padding:12px}
.tools label,.tools label:first-child{flex:1 1 160px}
table,tbody,tr,td{display:block;width:100%}
thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(100%);white-space:nowrap}
td{border:0;padding:4px 14px}
td[data-label]:before{display:block;content:attr(data-label);font-size:13px;font-weight:600;color:var(--muted);margin:0 0 3px}
tr{padding-block:8px;border-bottom:1px solid var(--edge)}
tr:last-child{border-bottom:0}
.pair,.triplet{grid-template-columns:1fr}
}
@media(max-width:580px){
main,.bar,footer{padding-inline:15px}
.bar{gap:6px;padding-block:12px}
.lead{padding:21px 0 16px}
.lead .row{gap:6px}
.card{padding:15px}
.chart strong{font-size:21px}
.stats{gap:8px}
.stat{font-size:23px}
nav{display:grid;grid-template-columns:1fr 1fr;gap:3px;margin:16px 0}
nav button{padding:9px 6px}
.signal{font-size:15px;padding:5px 9px}
.tools{display:grid;grid-template-columns:1fr 1fr}
.tools label:first-child,.tools button{grid-column:1/-1}
h2{font-size:22px}
}
@media print{button,.tools,nav{display:none}.panel[hidden]{display:block!important}.card,details{break-inside:avoid}}
</style></head>
<body>
<header><div class="bar">
<div class="brand"><svg viewBox="0 0 34 34" width="31" height="31" aria-hidden="true"><path fill="#67dbb5" d="M2 3h18v6H2zm0 11h30v6H2zm0 11h18v6H2z"/><path fill="#fff" d="M25 3h7v6h-7zm0 22h7v6h-7z"/></svg>PVE<span class="version">V15 VIEWER</span></div>
<div class="mono" id="origin"></div></div></header>
<main>
<div id="trust" hidden></div>
<section class="lead"><div class="label" id="project"></div>
<div class="spread"><h1>QNX decimal conversion</h1><span id="status" class="signal"></span></div>
<p id="reason"></p><div id="scopeLabel"></div></section>
<section class="card hero" aria-label="QNX application outcomes">
<div class="chart" id="chart"></div>
<div><div class="stats" id="stats"></div><div class="verdict" id="summary"></div>
<button class="primary" id="first">Inspect first difference</button></div>
</section>
<nav aria-label="Evidence sections">
<button aria-controls="cases" aria-pressed="true">Results</button>
<button aria-controls="sites" aria-pressed="false">Calls</button>
<button aria-controls="search" aria-pressed="false">Candidates</button>
<button aria-controls="source" aria-pressed="false">Source changes</button>
<button aria-controls="receipts" aria-pressed="false">Build records</button>
<button aria-controls="scope" aria-pressed="false">Scope &amp; rollback</button>
</nav>
<section class="panel" id="cases">
<div class="spread"><h2>Application results</h2><span class="mono" id="count" aria-live="polite"></span></div>
<div class="tools">
<label>Search inputs and outputs<input type="search" id="term" autocomplete="off" placeholder="Input text, numeric word or row number"></label>
<label>Outcome<select id="filter"><option value="all">All rows</option><option value="native">Original failed</option><option value="fixed">Corrected</option><option value="remaining">Still failing</option><option value="new">New failure</option><option value="host">Linux failed</option></select></label>
<label>Group<select id="group"><option value="">All groups</option></select></label>
<label>Order<select id="sort"><option value="row">Row number</option><option value="wrong">Original errors first</option><option value="remaining">Remaining errors first</option><option value="input">Input A–Z</option><option value="reverse">Last row first</option></select></label>
<label id="traceLabel">QNX trace file<select id="traceFile"><option value="">All files</option></select></label>
<button id="reset">Reset filters</button>
</div>
<div class="table"><table id="results"><thead><tr><th>Row / outcome</th><th>Input</th><th>QNX original</th><th id="trialHeader">QNX patch</th><th>Evidence</th></tr></thead><tbody id="rows"></tbody></table></div>
<p id="empty" hidden>No results match. Clear the filters to see every input.</p>
<div class="spread"><button id="prev">Previous</button><span id="pages" class="mono"></span><button id="next">Next</button></div>
</section>
<section class="panel" id="sites" hidden><h2>Call bindings and use</h2></section>
<section class="panel" id="search" hidden><h2>Candidate comparison</h2></section>
<section class="panel" id="source" hidden><h2>Changes to the source tree</h2></section>
<section class="panel" id="receipts" hidden><h2>Build and capture records</h2></section>
<section class="panel" id="scope" hidden><h2>Decision limits and rollback</h2></section>
</main>
<footer>Offline evidence · QNX 8.0.0 x86pc in QEMU · No physical target measured</footer>
<div role="status" id="flash"></div>
<script id="payload" type="application/json">%%DATA%%</script>
<script>
"use strict";
const by=id=>document.getElementById(id);
const [d,parentRun]=JSON.parse(by("payload").textContent),base=parentRun||d;
const n=d.rows.length,w=d.winner??0,trial=d.parsed["a"+w],orig=d.parsed.a0;
const selected=(set,i)=>!!(BigInt(set.winner??0)&(1n<<BigInt(i)));
const active=d.sites.filter((s,i)=>selected(d,i));
const siteNo=i=>"S"+String(i+1).padStart(2,"0");
const baseline=orig.qnx.filter(r=>!r.correct).length, failed=trial.qnx.filter(r=>!r.correct).length;
const counts=(a,b)=>a+" / "+b;
const format=n=>Number(n).toLocaleString("en-US");
function node(tag,text,cls){
  const x=document.createElement(tag);
  if(text!==undefined)x.textContent=text;
  if(cls)x.className=cls;
  return x;
}
function add(parent,tag,text,cls){const x=node(tag,text,cls); parent.append(x); return x;}
function button(parent,label,fn,cls="mini"){
  const x=add(parent,"button",label,cls);x.addEventListener("click",fn);return x;
}
function field(parent,key,value){
  const block=add(parent,"div",undefined,"block");
  add(block,"div",key,"label");return add(block,"code",value);
}
function fold(host,title,open=false){
  const box=add(host,"details");box.open=open;add(box,"summary",title);
  return add(box,"div",undefined,"inset stack");
}
function flag(host,text,style){return add(host,"span",text,"tag "+style)}
let toast;
function copy(host,text){
  button(host,"Copy",async()=>{
    let message="Copied";
    try{await navigator.clipboard.writeText(text)}
    catch{
      const box=add(host,"textarea");box.value=text;box.select();
      if(!document.execCommand("copy")){by("flash").textContent="Press Ctrl+C to copy the selected text";return}
      box.remove();
    }
    by("flash").textContent=message;clearTimeout(toast);
    toast=setTimeout(()=>{by("flash").textContent=""},1500);
  },"mini copy");
}
function linkPanel(id){
  for(const b of document.querySelectorAll("nav button")){
    const show=b.getAttribute("aria-controls")===id;
    b.setAttribute("aria-pressed",String(show));by(b.getAttribute("aria-controls")).hidden=!show;
  }
}
for(const b of document.querySelectorAll("nav button"))b.onclick=()=>linkPanel(b.getAttribute("aria-controls"));
const fresh=d.origin==="fresh";
by("origin").textContent=(fresh?"FRESH MEASUREMENT":d.legacy?"V12 REPLAY":(d.origin||"RECORDED CAPTURE").toUpperCase())+
    "  /  "+(parentRun?"CONFIRMATION":"SELECTION")+"  /  "+d.status;
by("scopeLabel").textContent=(fresh?"Measured in this run. ":"Offline record. No new target run or source export. ")+
  n+" "+(parentRun?"confirmation":"selection")+" inputs · "+base.table.length+" selection trials · Original sources preserved."+
  (d.legacy?" Historical V12 rules. No separate confirmation of each removal.":d.historical?" Historical V13 policy. Replay cannot create an export.":"")+
  (d.status==="PROPOSED"?" Confirmation is still required.":"");
if((d.origin||"").includes("untrusted")){
  by("trust").hidden=false;
  by("trust").textContent="Untrusted replay · Consistency check only. Verify the seal independently before using a patch.";
}
by("project").textContent=d.build.title+"  /  "+(parentRun?"confirmation":"selection")+"  /  QNX 8.0.0 · x86-64 QEMU";
by("status").textContent=d.status;
by("status").classList.add(["ACCEPT","KEEP"].includes(d.status)?"ok":d.status==="REJECT"?"no":"neutral");
by("reason").textContent=d.reason;
const label=w?(d.status==="ACCEPT"?"Selected patch":"Candidate patch"):"Original retained";
by("trialHeader").textContent=w?"QNX patch":"QNX unchanged";
for(const [title,rows,missing,id] of [["Original",orig.qnx,baseline,"before"],[label,trial.qnx,failed,"after"]]){
  const group=add(by("chart"),"div"),top=add(group,"div",undefined,"spread");
  add(top,"span",title+" matches");add(top,"strong",counts(n-missing,n)).id=id;
  const strip=add(group,"div",undefined,"strip");strip.setAttribute("aria-hidden","true");
  for(const [i,r] of rows.entries())add(strip,"span",undefined,!r.correct?"miss":!orig.qnx[i].correct?"repaired":"");
}
const hostErrors=rows=>rows.filter(r=>!r.correct).length;
add(by("chart"),"div","Linux matches   "+(n-hostErrors(orig.linux))+" → "+counts(n-hostErrors(trial.linux),n)).id="linux";
const corrected=trial.qnx.filter((r,i)=>r.correct&&!orig.qnx[i].correct).length;
for(const [title,value] of [["QNX corrected",corrected],["Errors left",failed],["Calls edited",active.length]]){
  const box=add(by("stats"),"div");add(box,"div",value,"stat");add(box,"p",title);
}
by("summary").textContent=w?"Trial "+w+" · "+active.map(s=>s.caller).join(", "):d.status==="KEEP"?"The original meets the contract.":"No approved change. Showing the original.";
const first=orig.qnx.findIndex((r,i)=>!r.correct||!orig.linux[i].correct||!trial.qnx[i].correct||!trial.linux[i].correct);
by("first").textContent=first<0?"Inspect first result":"Inspect first difference";
by("first").disabled=!n;
by("first").onclick=()=>openRow(Math.max(0,first));
const groups=[...new Set(d.rows.map(r=>r.group))];
for(const [i,g] of groups.entries())add(by("group"),"option",g).value=String(i);
const match={
  all:i=>true,native:i=>!orig.qnx[i].correct,
  fixed:i=>!orig.qnx[i].correct&&trial.qnx[i].correct,
  remaining:i=>!trial.qnx[i].correct,new:i=>orig.qnx[i].correct&&!trial.qnx[i].correct,
  host:i=>!orig.linux[i].correct||!trial.linux[i].correct
};
const trace=d.parsed["t"+d.probe].qnx;
for(const path of new Set(d.sites.map(s=>s.path)))add(by("traceFile"),"option",path).value=path;
function binary(word){
  const cell=new DataView(new ArrayBuffer(8));cell.setBigUint64(0,BigInt("0x"+word));
  return cell.getFloat64(0);
}
const pretty=value=>Object.is(value,-0)?"−0":String(value);
function readable(text,i){
  const words=new Set(trace[i].events.flatMap(e=>[e[2],e[3]]));
  return String(text).replace(/\b[0-9a-f]{16}\b/g,word=>
    (words.has(word)||d.io.kind==="json-real-array")?pretty(binary(word)):word);
}
function display(row,i){
  return d.io.kind==="json-tree"?row[d.io.output==="file"?"file":"stdout"]:readable(row.value,i);
}
function treeDifferences(host,i){
  if(!d.expected_tree?.[i])return;
  const flatten=(raw)=>{
    const map=new Map();
    function visit(value,path){
      if(Array.isArray(value)){
        map.set(path,"array · "+value.length);
        value.forEach((item,j)=>visit(item,path+"["+j+"]"));
      }else if(value?.object){
        map.set(path,"object · "+value.object.length);
        for(const [key,item] of value.object)visit(item,path+"["+JSON.stringify(key)+"]");
      }else if(value?.real)map.set(path,"real "+pretty(binary(value.real))+" · "+value.real);
      else if(value?.integer)map.set(path,"integer "+value.integer);
      else map.set(path,JSON.stringify(value));
    }
    try{visit(JSON.parse(raw),"$")}catch{map.set("$","No typed document")}
    return map;
  };
  const cols=["Expected","QNX original","QNX comparison","Linux original","Linux comparison"];
  const maps=[d.expected_tree[i],orig.qnx[i].value,trial.qnx[i].value,orig.linux[i].value,trial.linux[i].value].map(flatten);
  const paths=[...new Set(maps.flatMap(m=>[...m.keys()]))];
  const changed=paths.filter(path=>maps.some(m=>m.get(path)!==maps[0].get(path)));
  add(host,"strong",changed.length+(changed.length===1?" typed JSON path differs":" typed JSON paths differ")+
      " across the original and comparison builds.");
  for(const [j,path] of changed.entries()){
    const section=fold(host,"Field "+path,j===0);
    const grid=add(section,"div",undefined,"compare");
    maps.forEach((m,k)=>field(grid,cols[k],m.get(path)??"Missing"));
  }
}
function summaryGrid(host,i){
  treeDifferences(host,i);
  const grid=add(host,"div",undefined,"compare");
  for(const [label,value] of [["Expected",readable(d.rows[i].expected,i)],["QNX original",display(orig.qnx[i],i)],
    ["QNX comparison",display(trial.qnx[i],i)],["Linux original",display(orig.linux[i],i)],["Linux comparison",display(trial.linux[i],i)]]){
      field(grid,label,value);
  }
  for(const [site,hit,from,to] of trace[i].events){
    if(from===to)continue;
    const a=binary(from),b=binary(to);
    const note=add(host,"div",undefined,"compareCanvas");
    add(note,"strong",siteNo(site)+" · "+pretty(a)+" → "+pretty(b));
    add(note,"p","Absolute change "+pretty(Math.abs(b-a))+" · diagnostic trace t"+d.probe+
       (hit?" · exact conversion eligible":" · native fallback"));
  }
}
function stream(host,name,row){
  const item=add(host,"div",undefined,"block");
  flag(item,row.correct?"PASS":"FAIL",row.correct?"ok":"no");add(item,"strong"," "+name);
  add(item,"code",JSON.stringify(row.value));
  add(item,"code","exit "+row.exit+"  ·  stderr "+JSON.stringify(row.stderr));
  add(item,"code","stdout "+JSON.stringify(row.stdout));
  if(row.file||d.io.output==="file")add(item,"code","file "+JSON.stringify(row.file));
  const channel=d.io.output==="file"?row.file:row.stdout;
  const bytes=Array.from(new TextEncoder().encode(channel),v=>v.toString(16).padStart(2,"0")).join(" ");
  field(fold(item,"Output bytes · UTF-8"),"Hexadecimal",bytes||"(empty)");
}
function events(host,run,index){
  const label="t"+run.probe;
  for(const sys of ["qnx","linux"]){
    const logs=run.parsed[label][sys][index].events;
    const panel=fold(host,sys.toUpperCase()+" trace · "+logs.length+" conversion(s)",sys==="qnx");
    if(!logs.length)add(panel,"p","No registered call was reached.");
    for(const [j,hit,a,b,extent,err] of logs){
      const s=run.sites[j],box=add(panel,"div",undefined,"stack");
      add(box,"strong",siteNo(j)+" · "+s.caller+" / "+s.path+" · line "+s.line);
      add(box,"span",(hit?(BigInt(run.probe)&(1n<<BigInt(j))?"Exact path":"Eligible · unedited"):"Native fallback")+" · "+extent+" bytes consumed · errno "+err);
      const xor=BigInt("0x"+a)^BigInt("0x"+b);
      add(box,"code",a+" → "+b+"  /  XOR "+xor.toString(16).padStart(16,"0"));
      if(xor){
        const marked=add(box,"code");marked.append("Changed bits (LSB = 0) ");
        add(marked,"mark",Array.from({length:64},(_,i)=>i).filter(i=>(xor>>BigInt(i))&1n).join(", "));
      }
    }
  }
}
function detail(host,i){
  const row=d.rows[i],box=add(host,"div",undefined,"stack");
  const heading=add(box,"div",undefined,"spread");
  add(heading,"h3","Row "+(i+1)+" · "+row.group);
  button(heading,"View call sites",()=>{linkPanel("sites");by("sites").scrollIntoView()});
  summaryGrid(box,i);
  const pair=add(box,"div",undefined,"pair");
  const input=field(pair,"Input",row.input);
  copy(input.parentElement,row.input);
  const expect=field(pair,"Expected",JSON.stringify(row.expected));copy(expect.parentElement,row.expected);
  add(expect.parentElement,"code","exit "+(row.exit??0)+"  ·  stderr "+JSON.stringify(row.stderr||""));
  if(d.io.output==="file")add(expect.parentElement,"code","stdout "+JSON.stringify(row.stdout||""));
  const raw=fold(box,"Production streams · values, exit codes and bytes");
  for(const k of ["qnx","linux"]){
    const g=add(raw,"div",undefined,"pair");
    stream(g,k.toUpperCase()+" original",orig[k][i]);stream(g,k.toUpperCase()+" · "+label,trial[k][i]);
  }
  add(box,"p","Trace t"+d.probe+" is a separate diagnostic build. The exact path requires nearest rounding and a dot radix. The trace does not report a per-call rounding mode.","note");
  field(fold(box,"Raw row record · index "+i),"Production and diagnostic observations",
      JSON.stringify(Object.fromEntries(["a0","a"+w,"t"+d.probe].map(k=>[k,{qnx:d.parsed[k].qnx[i],linux:d.parsed[k].linux[i]}])),null,2));
  events(box,d,i);
}
function cell(tr,label,text){
  const td=add(tr,"td",text);td.dataset.label=label;return td;
}
let pageNo=0;
const pageSize=16;
function filtered(){
  const term=by("term").value.toLowerCase(),group=by("group").value,path=by("traceFile").value;
  return d.rows.map((_,i)=>i).filter(i=>{
    const r=d.rows[i];
    return (!path||trace[i].events.some(e=>d.sites[e[0]].path===path))&&(!group||groups[Number(group)]===r.group)&&match[by("filter").value](i)&&
      [String(i+1),r.group,r.input,r.expected,display(orig.qnx[i],i),display(trial.qnx[i],i),display(orig.linux[i],i),
        display(trial.linux[i],i),orig.qnx[i].value,trial.qnx[i].value,orig.linux[i].value,trial.linux[i].value]
        .some(x=>String(x).toLowerCase().includes(term));
  }).sort(({row:(i,j)=>i-j,reverse:(i,j)=>j-i,input:(i,j)=>d.rows[i].input.localeCompare(d.rows[j].input),
    wrong:(i,j)=>Number(match.native(j))-Number(match.native(i)),
    remaining:(i,j)=>Number(match.remaining(j))-Number(match.remaining(i))})[by("sort").value]);
}
function render(){
  const list=filtered(),host=by("rows");host.replaceChildren();
  by("count").textContent=counts(list.length,n)+" rows";
  by("empty").hidden=!!list.length;
  by("prev").disabled=!pageNo;by("next").disabled=(pageNo+1)*pageSize>=list.length;
  by("pages").textContent=list.length?"Page "+(pageNo+1)+" / "+Math.ceil(list.length/pageSize):"0 results";
  for(const i of list.slice(pageNo*pageSize,(pageNo+1)*pageSize)){
    const tr=add(host,"tr");tr.dataset.index=i;
    const result=cell(tr,"Row / outcome");
    add(result,"strong","#"+(i+1)+" ");
    flag(result,match.fixed(i)?"Corrected":match.new(i)?"Regression":match.remaining(i)?"Mismatch":"Match",match.remaining(i)?"no":"ok");
    add(result,"small"," "+d.rows[i].group);
    add(cell(tr,"Input"),"code",d.rows[i].input);
    add(cell(tr,"QNX original"),"code",display(orig.qnx[i],i));
    add(cell(tr,by("trialHeader").textContent),"code",display(trial.qnx[i],i));
    const extra=add(host,"tr",undefined,"detail");extra.hidden=true;extra.id="detail-"+i;
    const td=add(extra,"td");td.colSpan=5;
    const buttonNode=button(cell(tr,"Evidence"),"Inspect",()=>{
      if(!td.childNodes.length)detail(td,i);
      extra.hidden=!extra.hidden;buttonNode.textContent=extra.hidden?"Inspect":"Close";
      buttonNode.setAttribute("aria-expanded",String(!extra.hidden));
    },"mini inspect");
    buttonNode.id="inspect-"+i;
    buttonNode.setAttribute("aria-controls",extra.id);buttonNode.setAttribute("aria-expanded","false");
    buttonNode.setAttribute("aria-label","Inspect row "+(i+1));
  }
}
function reset(){
  by("term").value="";by("filter").value="all";by("group").value="";by("sort").value="row";by("traceFile").value="";pageNo=0;
}
function openRow(i){
  linkPanel("cases");reset();pageNo=Math.floor(i/pageSize);render();
  const b=by("inspect-"+i);b.focus();b.click();b.scrollIntoView({block:"start"});
}
by("sort").onchange=by("traceFile").onchange=by("term").oninput=by("filter").onchange=by("group").onchange=()=>{pageNo=0;render()};
by("reset").onclick=()=>{reset();render()};
for(const [id,delta] of [["next",1],["prev",-1]])by(id).onclick=()=>{pageNo+=delta;render();by("cases").scrollIntoView()};
render();
function calls(){
  const root=by("sites");
  add(root,"p",d.files.length+" translation units · "+Object.keys(d.build.files).length+" source-tree files · "+
    d.sites.length+" eligible calls · "+active.length+" selected edits.");
  add(root,"p","Site numbers start at 01. Each call belongs to one translation unit. Counts come from the separate QNX trace t"+d.probe+".");
  for(const [i,s] of d.sites.entries()){
    const box=add(root,"div",undefined,"card stack site");
    const title=add(box,"div",undefined,"spread");
    add(title,"h3",siteNo(i)+" · "+s.caller+" → "+s.token);
    flag(title,selected(d,i)?"Selected":"Unchanged",selected(d,i)?"ok":"neutral");
    const f=d.files.find(v=>v.path===s.path),local=f.sites[s.local-1];
    add(box,"code",s.path+" · "+s.line+":"+s.column+" · bytes ["+local.offset+", "+local.end+")");
    add(box,"span",s.kind+" · "+local.type+" · "+local.reason);
    if(local.binding_chain?.length)field(box,"Declaration chain",[s.token,...local.binding_chain.map(c=>c.initializer)].join(" → "));
    const observed=d.parsed["t"+d.probe].qnx.flatMap(r=>r.events).filter(e=>e[0]===i);
    const changed=observed.filter(e=>e[2]!==e[3]).length;
    const stats=add(box,"div",undefined,"triplet");
    field(stats,"Calls reached",observed.length);
    field(stats,"Exact / native fallback",observed.filter(e=>e[1]).length+" / "+observed.filter(e=>!e[1]).length);
    field(stats,"Changed words",changed);
    if(selected(d,i)&&d.patch)button(box,"See this file’s changes",()=>{linkPanel("source");by("fileChoice").value=s.path;
      by("fileChoice").onchange();by("fileChoice").focus();by("source").scrollIntoView()});
    const proof=base.proof.find(p=>p.site===i);
    if(proof){
      const witness=proof.witness;
      add(box,"p",base.parsed["a"+proof.without]?"Selection without this edit · trial "+proof.without+" failed "+counts(proof.wrong_without.length,base.rows.length)+" QNX inputs. "+witness.length+" failed where the probe also changed this value.":"Removal not measured in selection.");
      if(witness.length){
        const k=witness[0]-1;
        const receipt=fold(box,"Removal evidence · selection row "+(k+1));
        field(receipt,"Input",base.rows[k].input);
        field(receipt,"Expected",base.rows[k].expected);
        stream(receipt,"QNX without "+siteNo(i),base.parsed["a"+proof.without].qnx[k]);
        stream(receipt,"QNX selected",base.parsed["a"+base.winner].qnx[k]);
        field(receipt,"All witness rows",witness.join(", "));
      }
    }
    if(parentRun&&selected(d,i)){
      const undo=BigInt(w)^(1n<<BigInt(i)),arm=d.parsed["a"+undo],confirmation=d.proof.find(p=>p.site===i);
      if(arm){
        const rows=arm.qnx.flatMap((r,j)=>r.correct?[]:[j+1]);
        add(box,"p","Confirmation without this edit · trial "+undo+" failed "+counts(rows.length,n)+" QNX inputs.");
        if(rows.length){
          const k=(confirmation?.witness[0]||rows[0])-1;
          const panel=fold(box,"Confirmation removal · row "+(k+1));
          field(panel,"Expected",d.rows[k].expected);
          stream(panel,"QNX without "+siteNo(i),arm.qnx[k]);
          stream(panel,"QNX selected",trial.qnx[k]);
          field(panel,"Witness rows",confirmation?.witness.join(", ")||"No verified witness");
          button(panel,"Inspect row "+(k+1),()=>openRow(k));
        }
      }else add(box,"p","No separate removal run in this confirmation record.","note");
    }
    field(fold(box,"Source identity and bindings"),"Call key",s.key);
  }
  if(!d.sites.length)add(root,"p","No recorded sites.");
}
function alternatives(){
  const root=by("search");
  add(root,"p",base.scope+" · "+base.table.length+" clean variants on "+base.rows.length+" selection inputs. A matching variant ranks by edits, affected files, patch bytes and then trial number.");
  const total=2**base.sites.length;
  add(root,"p",(total-base.table.length)+" of "+format(total)+" possible subsets untested. "+
      (base.table.length===total?"Every eligible subset was measured for selection.":"The search budget limits any minimum claim to the measured trials."),"note");
  if(parentRun)add(root,"p","The separate confirmation has "+d.rows.length+" inputs. The comparison below uses selection records only.","note");
  const tools=add(root,"div",undefined,"tools");tools.id="compareControls";
  function picker(name,id){
    const container=add(tools,"label",name),select=add(container,"select");select.id=id;
    for(const row of base.table)add(select,"option","Trial "+row.mask+" · "+row.errors.qnx.length+" QNX errors").value=String(row.mask);
    return select;
  }
  const left=picker("First selection trial","leftTrial"),right=picker("Second selection trial","rightTrial");
  left.value="0";right.value=String(base.winner||base.table.at(-1).mask);
  const outcome=add(root,"div",undefined,"card stack");outcome.id="trialComparison";outcome.setAttribute("aria-live","polite");
  function compare(){
    const a=base.parsed["a"+left.value],b=base.parsed["a"+right.value];
    const changed=base.rows.flatMap((r,i)=>["linux","qnx"].some(sys=>
      JSON.stringify(a[sys][i])!==JSON.stringify(b[sys][i]))?[i]:[]);
    outcome.replaceChildren();
    add(outcome,"h3","Trial "+left.value+" → "+right.value+" · "+counts(changed.length,base.rows.length)+" outputs differ");
    if(changed.length){
      const i=changed[0];
      add(outcome,"p","First difference on selection row "+(i+1));
      const pair=add(outcome,"div",undefined,"pair");
      field(pair,"Input",base.rows[i].input);field(pair,"Expected",base.rows[i].expected);
      for(const sys of ["qnx","linux"]){
        const g=add(outcome,"div",undefined,"pair");
        stream(g,sys.toUpperCase()+" trial "+left.value,a[sys][i]);
        stream(g,sys.toUpperCase()+" trial "+right.value,b[sys][i]);
      }
      field(fold(outcome,"All different rows"),"Selection rows",changed.map(i=>i+1).join(", "));
    }
  }
  left.onchange=right.onchange=compare;compare();
  add(root,"h3","All selection trials");
  for(const row of base.table){
    const tag=row.mask===base.winner?"Chosen · "+row.verdict:row.verdict;
    const box=add(root,"details",undefined,"candidate");
    const head=add(box,"summary");
    flag(head,tag,row.verdict==="MATCH"?"ok":"no");
    head.append("  Trial "+row.mask+" · "+(row.sites.map(siteNo).join(" + ")||"Original")+" · "+row.errors.qnx.length+" QNX errors / "+row.errors.linux.length+" Linux errors");
    const g=add(box,"div",undefined,"inset stack"),stats=add(g,"div",undefined,"triplet");
    field(stats,"Edits / files / patch bytes",row.cost.slice(0,3).join(" / "));
    field(stats,"QNX rows fixed",row.fixed.length);
    field(stats,"New QNX errors",row.regressed.length);
    add(g,"p",row.verdict==="REJECT"?"An output or process result violated the contract.":row.mask===base.winner?"Lowest measured matching cost in the tested set.":"Another matching candidate ranks earlier.");
    for(const sys of ["qnx","linux"]){
      const misses=row.errors[sys];
      if(!misses.length)continue;
      const i=misses[0]-1;
      field(g,sys.toUpperCase()+" failed rows",misses.join(", "));
      field(g,"Input "+(i+1),base.rows[i].input);
      field(g,"Expected",base.rows[i].expected);
      stream(g,sys.toUpperCase()+" actual",base.parsed["a"+row.mask][sys][i]);
    }
    field(g,"Patch SHA-256",base.builds["a"+row.mask].patch_sha256);
  }
}
function source(){
  const root=by("source");
  add(root,"p",d.build.link_order.length+" compiled units · "+Object.keys(d.build.files).length+" original files · "+active.length+" changed call sites.");
  if(d.patch){
    add(root,"p","The patch adds exact.h includes and preserves source line mapping. A fresh accepted tree also supplies exact.h and PVE-LICENSE (MIT). Retain upstream notices. Changed units use a local include path. See Build records for exact flags.","note");
    const controls=add(root,"div",undefined,"tools");controls.id="sourceControls";
    const pick=add(add(controls,"label","Changed file"),"select");pick.id="fileChoice";
    add(pick,"option","All changed files").value="";
    const pieces=d.patch.split(/^--- a\//m).slice(1).map(t=>["--- a/"+t,t.split("\n")[0].replace(/\r$/,"")]);
    for(const [,path] of pieces)add(pick,"option",path).value=path;
    const style=add(add(controls,"label","Layout"),"select");style.id="layout";
    add(style,"option","Unified").value="unified";add(style,"option","Side by side").value="side";
    const holder=add(root,"div",undefined,"stack");holder.id="changes";
    function repaint(){
      holder.replaceChildren();
      for(const [piece,path] of pieces){
        if(pick.value&&path!==pick.value)continue;
        const text=piece.split("\n");
        if(style.value==="unified"){
          const diff=add(holder,"pre",undefined,"diff");
          for(const line of text)add(diff,"span",line,line.startsWith("+")?"plus":line.startsWith("-")?"minus":"");
          continue;
        }
        const side=add(holder,"div",undefined,"side");
        add(side,"div",path,"barline");
        add(side,"div","Original","hint");add(side,"div","Edited","hint");
        let left=0,right=0,minus=[],plus=[];
        function codeLine(index,line,cls){
          const item=add(side,"div",undefined,cls);
          if(line===undefined)return;
          add(item,"span",index+" ","line");item.append(line);
        }
        function flush(){
          for(let i=0;i<Math.max(minus.length,plus.length);i++){
            codeLine(i<minus.length?left++:"",minus[i],i<minus.length?"removed":"");
            codeLine(i<plus.length?right++:"",plus[i],i<plus.length?"added":"");
          }
          minus=[];plus=[];
        }
        for(const line of text.slice(2)){
          const match=line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/);
          if(match){flush();left=Number(match[1]);right=Number(match[2]);add(side,"div",line,"barline")}
          else if(line.startsWith("-"))minus.push(line.slice(1));
          else if(line.startsWith("+"))plus.push(line.slice(1));
          else if(line.startsWith(" ")){flush();codeLine(left++,line.slice(1));codeLine(right++,line.slice(1))}
          else if(line){flush();add(side,"div",line,"barline")}
        }
        flush();
      }
      if(!pieces.length)add(holder,"pre",d.patch,"diff");
    }
    pick.onchange=style.onchange=repaint;repaint();
  }else add(root,"p","No source change selected.");
  add(root,"h3","Project files");
  for(const [name,hash] of Object.entries(d.build.files)){
    const i=d.files.findIndex(f=>f.path===name),unit=d.files[i];
    const box=fold(root,name+(i>=0?" · link position "+(i+1):""));
    field(box,"Original SHA-256",hash);
    if(unit){
      const obj=d.builds.a0.arms.qnx.objects[i];
      field(box,"Project headers",obj.preprocessing.headers.join("\n")||"None reported");
      field(box,"Call decisions",unit.sites.map(s=>s.decision+" · "+s.caller+" → "+s.token+" at line "+s.line+" · "+s.reason).join("\n")||"No registered conversion.");
      for(const ref of unit.header_references)field(box,"Included reference",ref.reason||ref);
      if(unit.header_references.length||unit.sites.some(s=>s.decision!=="TRIAL"))
        add(box,"p","Resolve the active configuration and inspect the binding before retrying. Do not assume a mutable pointer still calls its initializer.");
    }
  }
}
function receipts(){
  const root=by("receipts"),from=d.builds.a0,to=d.builds["a"+w];
  const overview=add(root,"div",undefined,"triplet");
  field(overview,"Patch bytes",format(to.patch_bytes));
  for(const sys of ["linux","qnx"]){
    const a=from.arms[sys],b=to.arms[sys];
    field(overview,sys.toUpperCase()+" executable bytes",format(a.size)+" → "+format(b.size)+" ("+(b.size>=a.size?"+":"")+format(b.size-a.size)+")");
  }
  add(root,"p","Binary sizes include the linked program. Runtime, RAM and stack use require separate profiling.","note");
  const hashes=add(root,"div",undefined,"card stack");
  const seal=field(hashes,"Record seal · SHA-256",d.seal||"No seal supplied");
  if(d.seal)copy(seal.parentElement,d.seal);
  if(parentRun)field(hashes,"Selection seal",parentRun.seal);
  field(hashes,"Decision policy",d.policy);field(hashes,"Patch",d.patch_sha256);
  field(hashes,"Selected source tree",to.tree_sha256);
  field(hashes,"I/O contract",JSON.stringify(d.io));
  for(const [sys,title] of [["qnx","QNX 8.0.0 x86pc · qcc"],["linux","Linux reference · Clang 17"]]){
    const box=fold(root,title);
    field(box,"Unchanged binary",from.arms[sys].binary_sha256);
    field(box,"Comparison binary",to.arms[sys].binary_sha256);
    field(box,"Link",to.arms[sys].link.join(" "));
    for(const [i,obj] of to.arms[sys].objects.entries()){
      const g=fold(box,d.files[i].path);
      field(g,"Original command",from.arms[sys].objects[i].command.join(" "));
      field(g,"Comparison command",obj.command.join(" "));
      field(g,"Object",obj.object_sha256);
      field(g,"Active map before / after",[obj.preprocessing.active_sha256,obj.preprocessing.trial_sha256].join("\n"));
    }
  }
  const raw=fold(root,"Raw evidence identifiers");
  field(raw,"Production and trace streams",Object.keys(d.builds).flatMap(k=>["qnx","linux"].map(s=>"record/"+s+"-"+k+".txt")).join("\n"));
  field(raw,"Record metadata","record/rows.json\nrecord/io.json\nrecord/sites.json\nrecord/builds.json\nrecord/execution.json\nseal.json");
}
function scope(){
  const root=by("scope");
  if(d.overlap){
    const report=add(root,"div",undefined,"card stack");
    add(report,"h3","Selection and confirmation inputs");
    add(report,"p",d.overlap.coverage+" · "+d.overlap.integer_fields);
    for(const [name,c] of Object.entries(d.overlap.counts)){
      field(report,name,c.selection+" distinct in selection · "+c.confirmation+" in confirmation · "+c.shared+" shared");
    }
  }
  for(const [title,body] of [
    ["Decision",d.status+" · "+d.reason],
    ["Scope",base.scope+" on "+base.rows.length+" inputs. "+(parentRun?"Separate confirmation on "+n+" inputs. ":"No separate confirmation in this report. ")+"This result covers the recorded conversion sites and build profile only."],
    ["Trust","Retain an independently trusted seal. Recompute the decision with the CLI before using a patch. An offline page alone cannot authenticate a capture."],
    ["Rollback","Keep the original project. Rebuild record/original with the recorded native flags and link order. Generated trials live in separate folders. No in-place source replacement is required."]]){
      const card=add(root,"div",undefined,"card stack");add(card,"h3",title);add(card,"p",body);
  }
}
calls();alternatives();source();receipts();scope();
</script></body></html>
'''
