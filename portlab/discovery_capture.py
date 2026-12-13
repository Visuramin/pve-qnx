"""Record a fresh experiment, without accepting any results."""
from pathlib import Path
import os
import shutil
import tempfile
import time
import sys

from . import project as p, discovery_build as b
from .field import require, pack, read
from .target import digest
from .discovery_measure import measure, errors
from . import search, limits
from .contract import separation
from .discovery_io import protocol

ENGINE=(*p.ENGINE,'portlab/limits.py','portlab/partitions.py','portlab/bindings.py','portlab/discovery_capture.py','portlab/discovery_build.py',
        'portlab/discovery_io.py','portlab/discovery_measure.py','portlab/build.py',
        'portlab/search.py','portlab/contract.py','portlab/discovery_proof.py','portlab/discover.py')


def engine():
    return {f:digest((p.ROOT/f).read_bytes()) for f in ENGINE}


def inputs(path):
    build=read(path)
    require(type(build) is dict and set(build)==p.PLAN-{'selected','rows'},'Build file must omit selected and rows.')
    if type(build['database']) is str:
        build['database']=read(path.parent/p.path_ok(build['database']))
    return path.parent/p.path_ok(build['root']),build


def prepare(base,build,io,rows):
    protocol(io,rows)
    files=b.inspect(base,build)
    sites=b.candidates(build,files)
    limits.capacity(build,len(sites),rows)
    return files, sites


def record(stage,base,build,io,rows,disk,locked=None):
    start=time.monotonic()
    rec=stage/'record'
    rec.mkdir()
    files,sites=prepare(base,build,io,rows)
    only=None
    if locked:
        require(locked['files']==files and locked['sites']==sites and locked['build']==build and
                locked['io']==io,'Locked configuration or classification changed.')
        require(locked.get('engine')==engine(),'Analysis or execution tools changed. Repeat discovery.')
        separation(io['kind'], locked['rows'], rows)
        only=locked['winner']
        require(type(only) is int and only>0,'Expected a locked proposal.')
        require(not {x['input'] for x in rows}.intersection(x['input'] for x in locked['rows']),
                'Confirmation cannot reuse search inputs.')
    shutil.copytree(base,rec/'original')
    require(p.inventory(rec/'original')==build['files'],'Snapshot changed during inspection.')
    for key,obj in dict(build=build,io=io,rows=rows,files=files,sites=sites,engine=engine()).items():
        (rec/(key+'.json')).write_bytes(pack(obj))
    clock={'analysis_s':time.monotonic()-start}
    n=len(sites)
    jobs=search.seed(n) if only is None else search.confirmation(only)
    probe=only or (1<<n)-1
    traces=[0,probe]
    builds={}; scores={}; runs={}; order=[]; waves=[]
    while jobs or traces:
        step={'masks':jobs,'probes':traces}
        mark={}
        print(n, 'sites. Wave',len(waves)+1,':',len(jobs),'clean variants and',len(traces),
              'trace builds per platform.',file=sys.stderr,flush=True)
        with tempfile.TemporaryDirectory(dir='/var/tmp') as name:
            folders=[Path(name)/x for x in ('work','payload','host')]
            for d in folders:d.mkdir()
            then=time.monotonic()
            steps=[(i,False) for i in sorted({0,*jobs})]+[(i,True) for i in traces]
            batch=b.compile_all(rec/'original',build,files,sites,*folders,steps=steps)
            if 0 not in jobs:
                require(batch.pop('a0')==builds['a0'],'Baseline changed across rounds.')
                for d in folders[1:]:(d/'a0').unlink()
            mark['build_s']=time.monotonic()-then
            seq,out,parsed=measure(rec,stage,folders[2],folders[1],disk,batch,rows,io,n,mark,wave=len(waves))
        step['order']=seq
        waves.append(step)
        order.extend(seq); builds.update(batch); runs.update(out)
        clock['wave'+str(len(waves))]=mark
        for i in seq:
            scores[i]=tuple(errors(parsed['a'+str(i)][k]) for k in ('linux','qnx'))
        if only is not None or not jobs:
            break
        if len(waves)==1:
            active=parsed['t'+str(probe)]['qnx']
        jobs=search.advance(sites,builds,scores,active,len(waves))
        traces=[]
        if not jobs:
            winner=search.pick(sites,builds,scores)
            if winner and 't'+str(winner) not in builds:
                traces=[winner]
    (rec/'builds.json').write_bytes(pack(builds))
    (rec/'execution.json').write_bytes(pack(dict(order=order,runs=runs,waves=waves)))
    clock['total_s']=time.monotonic()-start
    (stage/'time.json').write_bytes(pack(clock))
    require(p.inventory(base)==build['files'] and p.inventory(rec/'original')==build['files'],
            'Source changed while collecting measurements.')
    return rec
