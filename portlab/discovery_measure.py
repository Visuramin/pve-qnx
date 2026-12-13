"""Execute only explicitly reviewed builds. Preserve raw per-case streams."""
import contextlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from .field import pack, require
from .target import capture, digest, target
from .partitions import run_chunks, receipt
from .discovery_io import protocol, parse

SYSTEMS=('linux','qnx')


def next_job(pending, results):
    # After the singles, probe combinations likely to fix the most actual
    # remaining rows first. Never discard a call based on a lone trial.
    # Follow-up waves contain only new masks. Their membership already
    # reflects the earlier observations. Replay the same local order.
    if 0 not in results:
        return min(pending, key=lambda i: (i.bit_count(), i))
    base=set(results[0])
    def priority(i):
        gain=set()
        for j,errors in results.items():
            if j&i==j:gain.update(base-set(errors))
        return (int(i.bit_count()!=1),-len(gain),i.bit_count(),i)
    return min(pending,key=priority)


def errors(rows):
    return [i+1 for i,x in enumerate(rows) if not x['correct']]


def measure(rec,stage,host,payload,disk,builds,rows,io,n,clock, *, wave=0):
    driver,inputs=protocol(io,rows)
    for folder in (host,payload,rec):
        (folder/'driver').write_bytes(driver)
        (folder/'inputs').write_bytes(inputs)
    runs={}
    start=time.monotonic()
    parsed={}
    def store(arm,name,out):
        sha=builds[name]['arms'][arm]['binary_sha256']
        (rec/(arm+'-'+name+'.txt')).write_bytes(out)
        runs.setdefault(name,{})[arm]=receipt(sha,out,inputs,driver,rows)
        parsed.setdefault(name,{})[arm]=parse(out,io,rows,n,name.startswith('t'))
        return errors(parsed[name][arm])
    for name,build in builds.items():
        require(digest((host/name).read_bytes())==build['arms']['linux']['binary_sha256'],
                "Host binary changed before launch.")
        def local(args):
            out=subprocess.run(['/bin/sh','driver',name,*args],cwd=host,check=True,timeout=120,capture_output=True,
                               env={'LC_ALL':'C','TZ':'UTC0','PATH':'/usr/bin:/bin'})
            require(not out.stderr,"Unexpected driver diagnostic.")
            return out.stdout
        store('linux',name,run_chunks(local,rows))
    clock['linux_s']=time.monotonic()-start
    start=time.monotonic()
    for name,b in builds.items():
        require(digest((payload/name).read_bytes())==b['arms']['qnx']['binary_sha256'],"Target binary mismatch.")
    order=[]
    pending={x['mask'] for x in builds.values() if not x['trace']}
    results={}
    log='guest.log' if wave==0 else f'guest{wave}.log'
    # The transfer disk uses short names. Only transport aliases change.
    names={name:(name if len(name)<=8 else "z"+str(i)) for i,name in enumerate(sorted(builds))}
    for name,alias in names.items():
        if alias!=name:
            (payload/name).rename(payload/alias)
    with contextlib.redirect_stdout(sys.stderr),target(disk,payload,stage/log) as guest:
        clock['boot_and_transfer_s']=time.monotonic()-start
        (rec/'identity.txt').write_bytes(guest("uname -srm").strip()+b'\n')
        require((rec/'identity.txt').read_bytes()==b'QNX 8.0.0 x86pc\n','Unexpected guest identity.')
        def get(name):
            command='sh driver '+names[name]
            return store('qnx',name,run_chunks(lambda args:capture(guest,' '.join([command,*args])),rows))
        while pending:
            i=next_job(pending,results)
            pending.remove(i)
            results[i]=get('a'+str(i))
            order.append(i)
            print('Measured',len(order),'of',len(order)+len(pending),'builds, mask',i,
                  'QNX discrepancies',len(results[i]),file=sys.stderr,flush=True)
        for name in builds:
            if name[0]=='t':get(name)
        # The target helper checks all payload digests during transfer. Check
        # again after the batch to bind the entire execution to those bytes.
        names=sorted([*names.values(),'inputs','driver'])
        hashes=[]
        for offset in range(0,len(names),20):
            hashes.extend(guest("openssl dgst -sha256 "+" ".join(names[offset:offset+20])).decode().splitlines())
        require([line.split()[-1] for line in hashes]==[digest((payload/k).read_bytes()) for k in names],
                "Payload changed during target execution.")
    clock['guest_including_boot_s']=time.monotonic()-start
    return order,runs,parsed
