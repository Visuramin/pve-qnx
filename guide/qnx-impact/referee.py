"""Portable read-only calculation. No compiler, emulator or PVE modules needed."""
from pathlib import Path
from fractions import Fraction
from hashlib import sha256
import json
import re
import struct
import sys


def read(p):
    return json.loads(p.read_bytes())


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def words(text):
    vals=json.loads(text,parse_float=Fraction)
    check(all(type(x) is Fraction for x in vals),'Expected only real numbers.')
    return [struct.pack('>d',float(x)).hex() for x in vals]


def values(data):
    texts=[row['input'] for k in ('ipc','display') for row in data[k]]
    tokens=[t for s in texts for t in s[1:-1].split(',')]
    return dict(inputs=set(texts),tokens=set(tokens),fractions=set(map(Fraction,tokens)),
                words={w for s in texts for w in words(s)},signs={t[0]=='-' for t in tokens})


def matrix(items):
    return dict(true_change=items.count((True,True)),false_alarm=items.count((False,True)),
                missed_change=items.count((True,False)),correct_quiet=items.count((False,False)))


def consumer(root,rows):
    count=len(rows)
    prior=[r['previous'] for r in rows]
    truth=[r['changed'] for r in rows]
    check(set(truth)=={False,True},'Require both classes.')
    for i,row in enumerate(rows):
        orig=words(row['input'])
        flips=[int(a,16)^int(b,16) for a,b in zip(orig,prior[i])]
        check(len(flips)==len(orig)==len(prior[i])==5 and
              flips==[int(row['word_changed']==j) for j in range(5)]
              and bool(sum(flips))==truth[i],'Incorrect previous snapshot.')
    lines=(root/'qnx-receiver.stdout').read_text().splitlines()
    check(lines[0].startswith('PIDS ') and lines[3]=='BOTH_READY','Sender barrier missing.')
    pids=lines[0].split()[1:]
    check(len(pids)==len(set(pids))==3,'Expected three distinct active processes.')
    seq=[0,0]
    decisions=[[],[]]
    controls=[[],[]]
    pairs=[]
    check(sum(s.startswith('FRAME ') for s in lines)==2*count,'Lost frames.')
    check(lines[-2].startswith('CLOSED ') and len(lines)==8+2*count+12-2,'Unexpected protocol.')
    for s in (0,1):
        raw=(root/f'qnx-j{s}.stdout').read_text().splitlines()
        host=(root/f'linux-j{s}.stdout').read_text().splitlines()
        check(len(raw)==len(host)==count,'Missing CLI output.')
        check([words(t) for t in host]==[words(r['input']) for r in rows],'Linux changed.')
        pairs.append([words(t) for t in raw])
        check(lines[-4+s]==f'RECONNECTED {pids[s+1]} EXIT 0','Sender did not finish.')
    for line in lines[1:-4]:
        if line=='BOTH_READY':
            check(seq==[1,1],'Barrier failure.')
        elif line.startswith('CONTROL '):
            _,pid,n,err=line.split()
            controls[pids[1:].index(pid)].append([int(n),int(err)])
        else:
            tag,s,i,notify,*actual=line.split()
            arm=int(s)
            ix=int(i)
            check(tag=='FRAME' and ix==seq[arm] and actual==pairs[arm][ix] and
                  notify==str(int(actual!=prior[ix])),'Wrong frame order, value or decision.')
            seq[arm]+=1
            decisions[arm].append(notify=='1')
    check(all(len(c)==6 for c in controls) and controls[0]==controls[1],'Lost negative controls.')
    check(lines[-1].split()==['COMPLETE',*map(str,seq),*map(str,map(sum,decisions)),'TIMEOUT'],
          'Incomplete or miscounted receiver summary.')
    precise=[words(r['input']) for r in rows]
    results=dict(native=matrix(list(zip(truth,decisions[0]))),exact=matrix(list(zip(truth,decisions[1]))),
                 all_quiet=matrix([(i,False) for i in truth]),all_alert=matrix([(i,True) for i in truth]),
                 controls_per_sender=controls,rows=count,pids=pids,
                 native_wrong_values=sum(a!=b for a,b in zip(pairs[0],precise)),
                 exact_wrong_values=sum(a!=b for a,b in zip(pairs[1],precise)))
    results['success']=not results['exact_wrong_values'] and decisions[1]==truth
    return results


def review(root,selection=None):
    data=read(root/'data.json')
    env=read(root/'environment.json')
    check(env['system']=='QNX 8.0.0 x86pc','Wrong guest.')
    source=read(root/'sites.json')
    check(sha(root/'sites.json')==env['prepared']['sites'] and sha(root/'trees.json')==env['prepared']['trees'],
          'Source snapshot changed.')
    builds=read(root/'builds.json')
    check({k:v['binary'] for k,v in builds.items()}==env['prepared']['binaries'],'Different builds.')
    for name,b in builds['qnx']['binary'].items():
        check(env['payload'][name]==b['sha256'],'Wrong payload.')
    for name,b in source['helpers'].items():
        if name=='consumer.c':
            check(b==env['prepared']['helpers'][name],'Wrong consumer.')
    runs=read(root/'runs.json')
    expected={(sysname,key) for sysname,b in builds.items() for key in b['binary']}
    expected|={(sysname,'a'+str(m)+'bad') for sysname in builds for m in range(4)}
    check(len(expected)==len(runs),'Missing runs.')
    for run in runs:
        sysname,key=run['platform'],run['name']
        expected.remove((sysname,key))
        check(run['exit']==0,'Failed child.')
        for suffix in ('stdout','stderr'):
            path=root/f'{sysname}-{key}.{suffix}'
            check(sha(path)==run[suffix],'Raw output changed.')
            if suffix=='stderr' and key[0] in 'ajrt' and not key.startswith('t') and not key.endswith('bad'):
                check(not path.read_bytes(),'Unexpected stderr.')
    overlap={}
    if selection:
        first=values(read(selection/'data.json'))
        for key,s in values(data).items():
            overlap[key]=dict(selection=len(first[key]),reserve=len(s),shared=len(first[key]&s))
            check(key=='signs' or not overlap[key]['shared'],'Overlapping '+key)
    docs=data['display']
    bits=[w for row in docs for w in words(row['input'])]
    check(bits==[w for row in docs for w in row['words']],'Reference bit disagreement.')
    rendered=[format(struct.unpack('>d',bytes.fromhex(x))[0],'.6f') for x in bits]
    check(rendered==[t for row in docs for t in row['printed']],'Reference text disagreement.')
    prompt='Type some JSON > '
    template='JSON Array of 2 elements:\n  JSON Real: {}\n  JSON Real: {}\n'
    required=[template.format(*r['printed']) for r in docs]
    results={}
    detail={}
    diagnostics=(root/'linux-a0bad.stderr').read_text()
    check(diagnostics.startswith('json error on line 1:'),'Missing rejection diagnostic.')
    for platform in ('linux','qnx'):
        results[platform]=[]
        detail[platform]={}
        for mask in range(4):
            def raw(key,stream='stdout'):
                return (root/f'{platform}-{key}.{stream}').read_text()
            name='a'+str(mask)
            check(raw(name+'bad')==prompt*2 and raw(name+'bad','stderr')==diagnostics,
                  'Invalid document was not rejected with the original diagnosis.')
            output=raw(name)
            trace='t'+str(mask)
            check(raw(trace)==output,'Instrumented run diverged.')
            rows=output.split(prompt)
            check(len(rows)==len(required)+2 and not rows[0] and not rows[-1],'Missing output.')
            errors=[i for i,(a,b) in enumerate(zip(rows[1:-1],required)) if a!=b]
            log=raw(trace,'stderr').splitlines()
            check(len(log)==2*len(bits),'Trace count mismatch.')
            before=[]; after=[]; emitted=[]
            for i in range(len(required)):
                for j in (0,1):
                    a=log[i*4+j].split()
                    b=log[i*4+j+2].split()
                    check(a[:3]==['@pvetrace','0','1'] and b==['@output',a[4],'1'],'Trace linkage.')
                    before.append(a[3]); after.append(a[4]); emitted.append(b[1])
            results[platform].append(len(docs)-len(errors))
            detail[platform][mask]=dict(error_rows=errors,read_mismatches=sum(a!=b for a,b in zip(after,bits)),
                                        changed_positions=[i for i,(a,b) in enumerate(zip(before,after)) if a!=b])
    legal=[m for m in range(4) if all(results[k][m]==len(docs) and
           detail[k][m]['read_mismatches']==0 for k in results)]
    winner=min(legal,key=lambda m:(m.bit_count(),m)) if legal else None
    if selection:
        check(winner==read(selection/'lock.json')['winner'],'Original winner did not qualify.')
    witnesses={}
    if winner:
        for i in range(2):
            if winner>>i & 1:
                missing=winner^(1<<i)
                weakened=detail['qnx'][missing]
                errors=weakened['error_rows']
                if i==0:
                    changed=set(x//2 for x in detail['qnx'][winner]['changed_positions'])
                    errors=[x for x in errors if x in changed]
                check(errors,'Missing withdrawal witness.')
                j=errors[0]
                witnesses[i]=dict(without=missing,errors=errors,row=j,input=docs[j]['input'],
                    expected=required[j],actual=(root/f'qnx-a{missing}.stdout').read_text().split(prompt)[j+1])
        check(all(t['binary'][f'a{winner}']['size']<=1.5*t['binary']['a0']['size'] for t in builds.values()),
              'Candidate too large.')
    ipc=consumer(root,data['ipc'])
    tiny={}
    if 'tiny' in builds['qnx']['binary']:
        for platform in builds:
            tiny[platform]=(root/(platform+'-tiny.stdout')).read_text().splitlines()
    status=('PROPOSED' if not selection else 'MEASURED') if winner and ipc['success'] else 'REVIEW'
    return dict(status=status,winner=winner,display=results,observations=detail,witnesses=witnesses,
                display_count=len(docs),ipc=ipc,overlap=overlap,tiny=tiny,approval_issued=False)


if __name__=='__main__':
    result=review(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
    print(json.dumps(result,sort_keys=True,indent=2))
