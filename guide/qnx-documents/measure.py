"""Rebuild the nested example, compare a second strategy, time and check messages."""
import argparse
import json
import os
from pathlib import Path
import re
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
    lines=raw.decode('ascii').split('\n')
    require(lines[-1]=='' and re.fullmatch(r'CLOCK [1-9][0-9]{0,8}',lines[0]),
            'Expected the clock resolution and a complete timing record.')
    clock=int(lines[0].split()[1])
    entries=[list(map(int,line.split())) for line in lines[1:-1]]
    require(all(len(e)==5 and 0<e[4]<2**64 for e in entries),'Invalid process timing.')
    # Replay the calibration in paired.c before reading any timed pairs.
    loops=24
    offset=0
    while True:
        warm=entries[offset:offset+2]
        require(loops<=384 and [x[:4] for x in warm]==[[0,-1,arm,loops] for arm in (0,1)],
                'Missing or inconsistent warmup.')
        offset+=2
        if min(x[4] for x in warm)>=150*clock:
            break
        loops*=2
    values=entries[offset:]
    require(len(values)==36,'Expected 18 complete pairs.')
    pairs=[]
    for i in range(18):
        a,b=values[i*2:i*2+2]
        require(a[:4]==[1,i,i%2,loops] and b[:4]==[1,i,1-i%2,loops],
                'Timing order or calibrated workload changed.')
        native,fixed=(a,b) if i%2==0 else (b,a)
        pairs.append(dict(native_ns=native[-1],trial_ns=fixed[-1],ratio=fixed[-1]/native[-1],
                          processes=native[3]))
    ratios=[p['ratio'] for p in pairs]
    med=statistics.median
    wins=sum(r<1 for r in ratios)
    blocks=[med(ratios[i:i+6]) for i in (0,6,12)]
    return dict(clock_resolution_ns=clock,pairs=pairs,ratios_median=med(ratios),
                separate_medians_ratio=med(p['trial_ns'] for p in pairs)/med(p['native_ns'] for p in pairs),
                smallest_ticks=min(x[-1] for x in values)/clock,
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
    require(raw.endswith(b'\n'),'Incomplete receiver output.')
    lines=raw.decode('ascii').split('\n')[:-1]
    count=len(expected)
    require(2<=count<=128 and len(rows)==2 and all(len(r)==count for r in rows)
            and len(lines)==3+2*(count+5),'Wrong receiver record count.')
    pid=lines[0].split()
    require(len(pid)==4 and pid[0]=='PIDS' and len(set(pid[1:]))==3 and
            all(re.fullmatch('[1-9][0-9]*',p) for p in pid[1:]),'Missing three distinct processes.')
    # receiver.c, QNX 8 x86-64. The two senders may interleave. Each must
    # submit its five invalid messages between the first and second rows.
    # Short, long, duplicate, out of range, nonfinite. Use guest errno values.
    refusals=[(4,22),(56,22),(48,237),(48,34),(48,33)]
    seq=[0,0]; diff=[0,0]; controls=[0,0]
    for line in lines[1:-2]:
        parts=line.split()
        if parts[:1]==['CONTROL']:
            require(len(parts)==4 and parts[1] in pid[2:],'Unknown control sender.')
            s=pid[2:].index(parts[1])
            k=controls[s]
            require(seq[s]==1 and k<len(refusals) and parts[2:]==list(map(str,refusals[k])),
                    'Wrong IPC control, length, order or error code.')
            controls[s]+=1
            continue
        require(len(parts)==9 and parts[0]=='FRAME' and parts[1] in ('0','1'),'Invalid IPC frame.')
        _,arm,index,changed,*values=parts
        s=int(arm); i=seq[s]
        require(i<count and index==str(i) and (not i or controls[s]==len(refusals))
                and words(rows[s][i]['stdout'])==values and changed==str(int(values!=expected[i])),
                'IPC frame, order or decision mismatch.')
        seq[s]+=1
        diff[s]+=int(changed)
    require(seq==[count,count] and controls==[len(refusals)]*2 and
            re.fullmatch(r'CLOSED [1-9][0-9]*',lines[-2]) and
            lines[-1].split()==['COMPLETE',*map(str,seq+diff),'TIMEOUT'],
            'Missing IPC controls, closure or complete result counts.')
    return dict(rows_per_sender=seq,changed=diff,controls=sum(controls),close=lines[-2],timeout=True)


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
