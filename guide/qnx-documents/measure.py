"""Rebuild the nested example, compare a second strategy, time and check messages."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import shutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from portlab import discovery_build as build
from portlab.contract import typed, word
from portlab.discover import verify
from portlab.discovery_io import protocol, parse
from portlab.field import pack, require
from portlab.target import digest, capture, target


def summarize(raw):
    lines=raw.decode().splitlines()
    clock=int(lines.pop(0).split()[1])
    entries=[list(map(int,line.split())) for line in lines]
    values=[e for e in entries if e[0]==1]
    require(len(values)==36 and all(x[-1]>0 for x in values),'Expected 18 complete pairs.')
    pairs=[]
    for i in range(18):
        a,b=values[i*2:i*2+2]
        require(a[1:3]==[i,i%2] and b[1:3]==[i,1-i%2] and a[3]==b[3],'Ordering mismatch.')
        native,fixed=(a,b) if i%2==0 else (b,a)
        pairs.append(dict(native_ns=native[-1],trial_ns=fixed[-1],ratio=fixed[-1]/native[-1],
                          processes=native[3]))
    ratios=[p['ratio'] for p in pairs]
    med=statistics.median
    wins=sum(r<1 for r in ratios)
    blocks=[med(ratios[i:i+6]) for i in (0,6,12)]
    return dict(clock_resolution_ns=clock,pairs=pairs,ratios_median=med(ratios),
                separate_medians_ratio=med(p['trial_ns'] for p in pairs)/med(p['native_ns'] for p in pairs),
                smallest_ticks=min(x[-1] for x in values)/max(clock,1),
                blocks=blocks,beats_native=wins,speed_gate=wins>=15 and max(blocks)<=.95,
                absolute_delta_ns=med(p['trial_ns']-p['native_ns'] for p in pairs),
                mad=med(abs(x-med(ratios)) for x in ratios),maximum=max(ratios),
                p10_p90=statistics.quantiles(ratios,n=10,method='inclusive')[::8])


def words(line):
    buf=[]
    typed(line,buf)
    require(len(buf)==5,'Use the five-field nested example only.')
    return list(map(word,buf))


def inspect_ipc(raw,rows,expected):
    lines=raw.decode().splitlines()
    pid=lines[0].split()
    require(pid[0]=='PIDS' and len(set(pid[1:]))==3,'Missing three distinct processes.')
    frames=[line.split() for line in lines if line.startswith('FRAME ')]
    controls=[line for line in lines if line.startswith('CONTROL ')]
    require(len(controls)==10 and len(frames)==2*len(expected) and lines[-1].endswith(' TIMEOUT')
            and lines[-2].startswith('CLOSED '),'Missing IPC controls.')
    seq=[0,0]; diff=[0,0]
    for _,arm,index,changed,*values in frames:
        s=int(arm); i=int(index)
        require(seq[s]==i and words(rows[s][i]['stdout'])==values and
                int(changed)==int(values!=expected[i]),'IPC frame, order or decision mismatch.')
        seq[s]+=1
        diff[s]+=int(changed)
    require(seq==[len(expected)]*2 and lines[-1].split()[1:5]==list(map(str,seq+diff)),
            'Wrong IPC result count.')
    return dict(rows_per_sender=seq,changed=diff,controls=len(controls),close=lines[-2],timeout=True)


def run(args):
    data,_=verify(args.record,args.pin)
    require(data['io']==dict(input='stdin',output='stdout',argv=['--env'],kind='json-tree')
            and len(data['rows'])==24 and data['status']=='PROPOSED' and data['winner']==1,
            'Use the reviewed, nested selection fixture only.')
    root=args.out.resolve()
    root.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        scratch=Path(tmp)
        payload=scratch/'payload'
        payload.mkdir()
        cases=data['rows']
        refs=[words(r['expected']) for r in cases]
        arrays=[data['parsed'][key]['qnx'] for key in ('a0','a1')]
        payload.joinpath('expected').write_text(str(len(cases))+'\n'+''.join(' '.join(a)+'\n' for a in refs))
        driver,inputs=protocol(data['io'],cases)
        for name,raw in [('inputs',inputs),('work',inputs),('driver',driver)]:
            (payload/name).write_bytes(raw)
        summary={'selection':args.pin,'builds':{},'strategies':{},'recipes':[]}
        def call(cmd,folder):
            summary['recipes'].append(cmd)
            subprocess.run(cmd,cwd=folder,timeout=90,check=True)

        for arm in ('linux','qnx'):
            dest=payload if arm=='qnx' else scratch/'host'
            dest.mkdir(exist_ok=True)
            for key,name in [('a0','native'),('a1','fixed'),('a1','wider')]:
                tree=scratch/(arm+name)
                units,inventory,_=build.tree(args.record/'record/original',data['build'],data['files'],
                                             data['sites'],int(key[1:]),dest=tree)
                if name=='wider':
                    shutil.copyfile(HERE/'wider.h',tree/'exact.h')
                recipe,link=build.commands(arm,units,data['build'])
                for cmd in recipe+[link]:
                    call(cmd,tree)
                exe=dest/name
                shutil.copyfile(tree/'application',exe)
                exe.chmod(0o755)
                sha=digest(exe.read_bytes())
                if name!='wider':
                    require(sha==data['builds'][key]['arms'][arm]['binary_sha256'],'Binary reproduction failed.')
                summary['builds'][arm+'-'+name]={'sha256':sha,'size':exe.stat().st_size}
                if arm=='linux':
                    (dest/'driver').write_bytes(driver)
                    (dest/'inputs').write_bytes(inputs)
                    result=subprocess.run(['/bin/sh','driver',name],cwd=dest,check=True,timeout=90,capture_output=True)
                    require(not result.stderr,'Unexpected Linux diagnostic.')
                    (root/('linux-'+name+'.txt')).write_bytes(result.stdout)
                    observed=parse(result.stdout,data['io'],cases,1,False)
                    if name!='wider':
                        require(observed==data['parsed'][key][arm],'Linux output changed.')
                    summary['strategies']['linux-'+name]=sum(x['correct'] for x in observed)
        for j in (0,1):
            require(all('\n' not in row['stdout'] for row in arrays[j]), 'Expected undelimited CLI output.')
            (payload/('ref'+str(j))).write_text(''.join(row['stdout']+'\n' for row in arrays[j]))
        for src,dst in [('receiver.c','messages'),('paired.c','paired')]:
            shutil.copyfile(HERE/src,scratch/src)
            shutil.copyfile(ROOT/'qualification/exact.h',scratch/'exact.h')
            call(['qcc','-Vgcc_ntox86_64','-D_QNX_SOURCE','-std=c11','-O2',src,'-lm','-o','payload/'+dst],scratch)
        summary['payload']={p.name:digest(p.read_bytes()) for p in payload.iterdir()}
        (root/'before.json').write_bytes(pack(summary))
        with target(args.disk,payload,root/'guest.log') as guest:
            summary['target']=guest('uname -srm').decode().strip()
            for key,name in [('a0','native'),('a1','fixed'),('a1','wider')]:
                raw=capture(guest,'sh driver '+name)
                (root/('qnx-'+name+'.txt')).write_bytes(raw)
                parsed=parse(raw,data['io'],cases,1,False)
                if name!='wider':
                    require(parsed==data['parsed'][key]['qnx'],'QNX output changed.')
                    targetfile='original' if name=='native' else 'restored'
                    guest("""while IFS= read -r line; do case "$line" in '{'*) printf '%s\\n' "$line";; esac; done < result > """+targetfile)
                    require(guest('openssl dgst -sha256 '+targetfile).decode().split()[-1]==
                            summary['payload']['ref'+key[1:]],'CLI output extraction failed.')
                summary['strategies']['qnx-'+name]=sum(x['correct'] for x in parsed)
            for k in range(2):
                raw=capture(guest,'./messages')
                (root/('frames'+str(k)+'.txt')).write_bytes(raw)
                summary['ipc'+str(k)]=inspect_ipc(raw,arrays,refs)
            (root/'before_timer.json').write_bytes(pack(summary))
            raw=capture(guest,'JSON_REAL_PRECISION=17 HASHSEED=1 ./paired')
            (root/'timing.txt').write_bytes(raw)
            summary['performance']=summarize(raw)
            names=sorted(summary['payload'])
            hashes=guest('openssl dgst -sha256 '+' '.join(names)).decode().splitlines()
            require([x.split()[-1] for x in hashes]==[summary['payload'][k] for k in names],'Changed payload.')
        (root/'review.json').write_bytes(pack(summary))
        print(summary['strategies'],summary['ipc0'],summary['performance']['ratios_median'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record',type=Path)
    parser.add_argument('pin')
    parser.add_argument('disk',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--execute-reviewed',required=True,action='store_true')
    run(parser.parse_args())
