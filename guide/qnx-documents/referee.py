"""Independent offline referee for the controlled and nested exercises.
No imports from PVE, the generator or the data-sealing program. Read only.
"""
from decimal import Decimal
from pathlib import Path
from functools import lru_cache
import argparse
import hashlib
import json
import base64
import re

def require(ok,reason):
    if not ok:
        raise ValueError(reason)

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

@lru_cache(None)
def exact(t):
    x=Decimal(t)
    require(x.is_finite() and -300<x.adjusted()<300,'Normal, finite exercise values only.')
    if not x:
        return '8000000000000000' if x.is_signed() else '0000000000000000'
    a,b=x.copy_abs().as_integer_ratio()
    e=a.bit_length()-b.bit_length()
    if (a<<max(0,-e)) < (b<<max(e,0)):
        e-=1
    up=52-e
    a <<= max(0,up)
    b <<= max(0,-up)
    q,r=divmod(a,b)
    if 2*r>b or (2*r==b and q%2):
        q+=1
    bits=(int(x.is_signed())<<63)+((e+1022)<<52)+q
    return format(bits,'016x')

def typed(text):
    tokens=[]
    def real(t):
        tokens.append(t)
        return ('real',exact(t))
    def obj(pairs):
        require(len(pairs)==len(dict(pairs)),'Repeated member')
        return dict(pairs)
    return json.loads(text,parse_float=real,parse_int=lambda i:('int',i),object_pairs_hook=obj),tokens

def transcript(folder):
    encoded={}
    anomalies=[]
    for p in sorted(folder.glob('guest*.serial')):
        raw=p.read_bytes().replace(b'\r',b'')
        require(b'QNX 8.0.0 x86pc' in raw,'No guest identity')
        blocks=re.findall(rb'\nBEGIN([0-9a-f]{16})\n(.*?)\nEND\1 ([0-9]+)\n',raw,re.S)
        require(blocks and all(code==b'0' for _,_,code in blocks),'Missing or failed serial command')
        cmd=None
        for key,body,_ in blocks:
            echo=raw.split(b'\nBEGIN'+key+b'\n',1)[0].split(b'\n')[-2:]
            command=b' '.join(echo)
            m=re.search(rb'sh driver ([ta][0-9]+) > result',command)
            if m:
                cmd=m[1].decode()
            elif b'base64 result;' in command:
                require(cmd is not None and cmd not in encoded,'Unassigned or repeated stream')
                logged=b''.join(body.split())
                received=(folder/'record'/('qnx-'+cmd+'.txt')).read_bytes()
                reference=base64.b64encode(received)
                if logged==reference:
                    encoded[cmd]=base64.b64decode(logged,validate=True)
                else:
                    # QEMU's optional chardev log can echo a byte twice on a short write.
                    # Do not edit the transcript or silently claim that it was identical.
                    i=next((j for j,(a,b) in enumerate(zip(logged,reference)) if a!=b),len(reference))
                    require(i>0 and i<len(logged) and logged[i]==logged[i-1] and
                            logged[i+1:]==reference[i:],'Unresolved console discrepancy')
                    anomalies.append({'stream':cmd,'duplicate_offset':i,'basis':'socket bytes + target digest only'})
                    encoded[cmd]=received
                hx=sha(encoded[cmd]).encode()
                require(b'256(result)= '+hx in raw,'Missing result checksum')
                cmd=None
    return encoded,anomalies

def audit(folder):
    rec=folder/'record'
    cases=read(rec/'rows.json')
    decision=read(folder/'decision.json')
    builds=read(rec/'builds.json')
    files=read(folder/'seal.json')['record']
    require(files=={p.relative_to(rec).as_posix():sha(p.read_bytes()) for p in rec.rglob('*') if p.is_file()},'Inventory')
    require(sha((folder/'proposal.patch').read_bytes())==decision['patch_sha256'],'Patch')
    raw,anomalies=transcript(folder)
    require(set(raw)==set(builds),'Missing target transcript')
    require((rec/'inputs').read_text().splitlines()==[row['input'] for row in cases],'Input identity')
    identities=set()
    errors={}; production={}; cost={}; mismatch={}
    words=[]; tokens=[]; activation={}
    is_doc=read(rec/'io.json')['kind']=='json-tree'
    sites=read(rec/'sites.json')
    for row in cases:
        if is_doc:
            parsed,fields=typed(row['input'])
            require(parsed==typed(row['expected'])[0] and len(fields)==5,'Nested input contract')
        else:
            num,bits=row['input'].split('|')
            require(exact(num)==bits and row['expected']=='OK','Binary input oracle')
            fields=[num]
        tokens.extend(fields)
        words.extend(map(exact,fields))
    for name,receipt in builds.items():
        mask=receipt['mask']
        label='t' if receipt['trace'] else 'a'
        require(name==label+str(mask),'Name')
        if label=='a':
            errors[mask]={}
            cost[mask]=[mask.bit_count(),len({s['path'] for i,s in enumerate(sites) if mask>>i&1}),
                        receipt['patch_bytes'],mask]
        for system in ('linux','qnx'):
            payload=(rec/(system+'-'+name+'.txt')).read_bytes()
            evidence=receipt['arms'][system]
            require(evidence['exit']==0 and all(o['exit']==0 for o in evidence['objects']),'Build')
            if system=='qnx':
                require(raw[name]==payload,'Serial bytes')
                identities.add((name,evidence['binary_sha256']))
            lines=re.findall(r'\n@pve-row (\d+)\n(.*?)\n@pve-err (\d+)\n(.*?)\n@pve-file\n',payload.decode(),re.S)
            require(len(lines)==len(cases),'Line count')
            wrong=[]; result=[]; changed_fields=0
            for j,((number,out,status,diagnostics),row) in enumerate(zip(lines,cases)):
                require(int(number)==j and status=='0','Order or exit')
                require(label=='t' or not diagnostics,'Unexpected diagnostics')
                result.append(out)
                if is_doc:
                    inp,src=typed(row['input'])
                    actual,dst=typed(out)
                    ok=actual==inp
                    require(len(src)==len(dst),'Missing field')
                    changed_fields+=sum(exact(a)!=exact(b) for a,b in zip(src,dst))
                else:
                    ok=out=='OK\n'
                if not ok:wrong.append(j+1)
                if system=='qnx' and name=='t'+str(decision['trace']):
                    for line in diagnostics.splitlines():
                        mark,site,hit,before,after,extent,err=line.split()
                        require(mark=='@pvetrace' and int(site)<len(sites),'Trace')
                        if hit=='1' and before!=after:
                            activation.setdefault(int(site),set()).add(j+1)
            production[system,name]=result
            if label=='a':
                errors[mask][system]=wrong
                if is_doc:mismatch[system+'-'+name]=changed_fields
    all_logs=b'\n'.join(p.read_bytes().replace(b'\r',b'') for p in folder.glob('guest*.serial'))
    for name,digest in [*identities,('inputs',sha((rec/'inputs').read_bytes())),('driver',sha((rec/'driver').read_bytes()))]:
        require(all_logs.count(('256('+name+')= '+digest).encode())>=2,'Missing payload digest: '+name)
    for (system,name),out in production.items():
        if name.startswith('t'):
            require(production[system,'a'+name[1:]]==out,'Trace changed output')
    require({x['mask']:x['errors'] for x in decision['table']}==errors,'Scores')
    matches=sorted(m for m in errors if not any(errors[m].values()))
    winner=min(matches,key=cost.get)
    require(winner==decision['winner'] and winner==decision['trace'],'Winner must have its own trace')
    checks={}
    for j in range(len(sites)):
        if winner>>j&1:
            undo=winner^(1<<j)
            witness=sorted(activation[j].intersection(errors[undo]['qnx']))
            require(witness and witness==next(x['witness'] for x in decision['proof'] if x['site']==j),'Necessity')
            checks[j]=witness
    return dict(status=decision['status'],console_exceptions=anomalies,sites=len(sites),rows=len(cases),real_fields=len(words),
                distinct_words=len(set(words)),errors=errors[0],chosen_errors=errors[winner],
                cost=cost[winner],matches=matches,chosen=winner,removal_witnesses=checks,
                field_mismatches=mismatch,production=len(errors),trace=len(raw)-len(errors),
                full_grid=len(errors)==1<<len(sites),seal=sha((folder/'seal.json').read_bytes())),tokens

def compare(first,second):
    a,x=audit(first); b,y=audit(second)
    require(a['chosen']==b['chosen'] and a['status']=='PROPOSED' and b['status']=='ACCEPT','Decision')
    require(read(second/'decision.json')['selection']==a['seal'],'Lock link')
    for k,v in read(second/'record/builds.json').items():
        require(v==read(first/'record/builds.json')[k],'Build changed')
    common=[len(set(map(f,x)) & set(map(f,y))) for f in (str,Decimal,exact)]
    require(not any(common),'Overlap')
    return dict(selection=a,confirmation=b,overlap_text_decimal_binary=common)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('selection',type=Path)
    ap.add_argument('confirmation',type=Path,nargs='?')
    args=ap.parse_args()
    print(json.dumps(compare(args.selection,args.confirmation) if args.confirmation else audit(args.selection)[0],indent=2))
