"""Narrow QNX study of a pinned, reviewed Jansson CLI. No repository writes."""
import argparse
import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0,str(ROOT))
from portlab.discovery_build import inspect, candidates, render
from portlab.project import inventory, active
from portlab.target import target, digest, capture
from portlab.field import read, pack, require
from examples.discovery.materialize import upstream, unit
from referee import review

TOOLS = {'linux':['clang-17'], 'qnx':['qcc','-Vgcc_ntox86_64','-D_QNX_SOURCE']}
FLAGS = ['-std=c11','-O2','-D_XOPEN_SOURCE=700','-DHAVE_CONFIG_H','-Isrc','-I.']
TINY = {
    'LICENSE':'aceec33bbb71b99e691681f24fb92f61de7ac6240ca81075863c58ad76d882c9',
    'repl.c':'6944c8a3b00a09761fa216cf4b9c6d310a762d38b1dd57dd62e707ece68dd0d2',
    'tinyexpr.c':'d98452135db9fbd7c233b23e66103450d785df5251067799ddf3cc6bbd96611a',
    'tinyexpr.h':'6644032507c078167a7ec6e134b6f5bd2147f4d96d955923285dac8c6feb16d8',
}


def sha(file):
    return digest(file.read_bytes())


def save(file, data):
    file.write_bytes(pack(data))


def walk(node):
    yield node
    for child in node.get('inner', []):
        yield from walk(child)


def locate_output(root, files):
    """Only a standalone direct printf of one double, plain prefix and %f newline."""
    hits = []
    for u in files:
        path = u['path']
        raw = (root/path).read_bytes()
        if b'printf' not in raw:
            continue
        cmd = TOOLS['linux'] + FLAGS + ['-Xclang','-ast-dump=json','-fsyntax-only',path]
        ast = json.loads(subprocess.check_output(cmd, cwd=root, timeout=45))
        for block in walk(ast):
            if block.get('kind') != 'CompoundStmt':
                continue
            for node in block['inner']:
                if node.get('kind') != 'CallExpr' or len(node.get('inner',[])) != 3:
                    continue
                callee,fmt,arg = node['inner']
                start = node['range']['begin']
                off = start.get('offset',-1)
                if off < 0 or 'includedFrom' in start or raw[off:off+6] != b'printf':
                    continue
                refs = [e['referencedDecl'] for e in walk(callee) if e.get('kind')=='DeclRefExpr']
                lits = [e for e in walk(fmt) if e['kind']=='StringLiteral']
                if (len(refs)!=1 or refs[0].get('name')!='printf' or refs[0]['kind']!='FunctionDecl'
                    or len(lits)!=1 or arg['type']['qualType']!='double'):
                    continue
                begin = lits[0]['range']['begin'].get('offset',-1)
                end = lits[0]['range']['end']
                if begin < 0 or begin!=end.get('offset') or 'tokLen' not in end:
                    continue
                token = raw[begin:begin+end['tokLen']]
                if (re.fullmatch(rb'"[ a-zA-Z0-9:_.-]{0,64}%f\\n"',token)
                    and re.fullmatch(rb'printf\s*\(\s*',raw[off:begin])):
                    hits.append(dict(path=path,offset=off,line=raw[:off].count(b'\n')+1,
                                     format=token.decode(),type='double',command=cmd))
    require(len(hits)==1,'This study needs exactly one unambiguous print call.')
    return hits[0]


def setup(args,tmp):
    upstream(tmp,args.archive)
    base = tmp/'documents'
    with tarfile.open(args.archive) as tf:
        items = [m for m in tf if m.name.endswith('/examples/simple_parse.c') and m.isfile()]
        require(len(items)==1,'Expected one upstream example.')
        (base/'simple_parse.c').write_bytes(tf.extractfile(items[0]).read())
    (base/'json_process.c').rename(tmp/'json_process.c')
    spec = read(tmp/'documents-build.json')
    spec.update(files=inventory(base))
    spec['database'] = [unit(f.relative_to(base).as_posix(),['src'],['HAVE_CONFIG_H'])
                        for f in sorted(base.rglob('*.c'))]
    spec['link_order'] = [u['file'] for u in spec['database']]
    files = inspect(base,spec)
    readers = candidates(spec,files)
    require(len(readers)==1 and readers[0]['kind']=='direct','Unexpected decimal input sites.')
    emit = locate_output(base,files)
    require(readers[0]['path']!=emit['path'],'This two-unit study requires different units.')
    source = dict(archive=sha(args.archive),build=spec,reader=readers,emitter=emit,
                  json_process=sha(tmp/'json_process.c'),
                  helpers={p.name:sha(p) for p in (ROOT/'qualification/exact.h',
                            ROOT/'qualification/fixed.h',HERE/'emit.h',HERE/'consumer.c')})
    save(args.out/'sites.json',source)
    if args.tiny:
        for name,value in TINY.items():
            require(sha(args.tiny/name)==value,'Use unmodified pinned LF TinyExpr sources.')
    return base, source, files


def stage(args,tmp):
    base,source,files = setup(args,tmp)
    reader = source['reader'][0]['path']
    emitter = source['emitter']['path']
    point = source['emitter']['offset']
    trees = {}
    for mask in range(4):
        for trace in (False, True):
            key = ('t' if trace else 'a')+str(mask)
            dst = tmp/key
            shutil.copytree(base,dst)
            diff = []
            if trace or mask&1:
                shutil.copyfile(ROOT/'qualification/exact.h',dst/'exact.h')
                u = next(f for f in files if f['path']==reader)
                data,_ = render((base/reader).read_bytes(),u,source['reader'],mask&1,trace)
                (dst/reader).write_bytes(data)
            if trace or mask&2:
                shutil.copyfile(ROOT/'qualification/fixed.h',dst/'fixed.h')
                shutil.copyfile(HERE/'emit.h',dst/'emit.h')
                raw = (base/emitter).read_bytes()
                prefix = ('#define PVE14_TRACE\n' if trace else '')
                if not mask&2:
                    prefix += '#define PVE14_PASSTHROUGH\n'
                prefix += '#include "emit.h"\n#line 1 "'+emitter+'"\n'
                (dst/emitter).write_bytes(prefix.encode()+raw[:point]+b'pve14_line'+raw[point+6:])
            for name in [reader,emitter]:
                diff.extend(difflib.unified_diff((base/name).read_text().splitlines(True),
                            (dst/name).read_text().splitlines(True),'a/'+name,'b/'+name))
            trees[key] = inventory(dst)
            if not trace:
                (args.out/(key+'.patch.txt')).write_text(''.join(diff) or 'Unmodified.\n')
    save(args.out/'trees.json',trees)
    payload = tmp/'qnx'
    builds = {}
    for sysname,tool in TOOLS.items():
        dest = tmp/sysname
        dest.mkdir()
        calls,objects,binaries = [],{},{}
        def run(cmd,cwd):
            start=time.monotonic()
            proc=subprocess.run(cmd,cwd=cwd,timeout=60,capture_output=True)
            calls.append(dict(cmd=cmd,where=cwd.name,exit=proc.returncode,
                              stderr=proc.stderr.decode(errors='replace'),seconds=time.monotonic()-start))
            require(proc.returncode==0, str(calls[-1]))
            return proc.stdout
        def receipt(k):
            binaries[k]=dict(sha256=sha(dest/k),size=(dest/k).stat().st_size)
        def install(key,dst,cmd):
            run(cmd+['-o','application'],dst)
            shutil.copyfile(dst/'application',dest/key)
            (dest/key).chmod(0o755)
            (dst/'application').unlink()
            receipt(key)
        common = {}
        active_by_site = {}
        for k,tree in trees.items():
            dst=tmp/k
            obj=[]
            for i,path in enumerate(source['build']['link_order']):
                name='unit'+str(i)+'.o'
                obj.append(name)
                if path in common:
                    shutil.copyfile(common[path],dst/name)
                else:
                    if path in [reader,emitter]:
                        text=run(tool+FLAGS+['-E',path],dst)
                        line=source['reader'][0]['line'] if path==reader else source['emitter']['line']
                        origin=active(text,dst,tree).get((path,line),'')
                        active_by_site[k+'/'+path]=' '.join(origin.split())
                        bit=1 if path==reader else 2
                        expected=('pve_audit_0' if k[0]=='t' else 'pve_exact' if int(k[1])&bit else 'strtod') if path==reader else (
                            'pve14_line' if k[0]=='t' or int(k[1])&bit else 'printf')
                        require(re.search(r'\b'+expected+r'\s*\(',origin),str((path,line,origin,expected)))
                    run(tool+FLAGS+['-c',path,'-o',name],dst)
                    if path not in (reader,emitter):
                        common[path]=dst/name
                objects[k+'/'+name]=sha(dst/name)
            install(k,dst,tool+obj+['-lm'])
            if k in ('a0','a1'):
                shutil.copyfile(tmp/'json_process.c',dst/'json_process.c')
                unitname='unit'+str(source['build']['link_order'].index(emitter))+'.o'
                install('j'+k[-1],dst,tool+FLAGS+['json_process.c']+[f for f in obj if f!=unitname]+['-lm'])
                (dst/'json_process.c').unlink()
        if args.tiny:
            td=tmp/('tiny-'+sysname)
            td.mkdir()
            for name in TINY:
                shutil.copyfile(args.tiny/name,td/name)
            install('tiny',td,tool+['-Wall','-Wshadow','-O2','repl.c','tinyexpr.c','-lm'])
        if sysname=='qnx':
            td=tmp/'qnx-consumer'
            td.mkdir()
            shutil.copyfile(HERE/'consumer.c',td/'consumer.c')
            shutil.copyfile(ROOT/'qualification/exact.h',td/'exact.h')
            install('receiver',td,tool+FLAGS+['consumer.c','-lm'])
        builds[sysname]=dict(binary=binaries,objects=objects,active=active_by_site,
                             commands=calls,tool=run(tool+['--version'],base).decode().splitlines()[0])
    save(args.out/'builds.json',builds)
    require(builds['linux']['active']==builds['qnx']['active'],'Inactive target site.')
    require(inventory(base)==source['build']['files'],'Original tree changed.')
    return payload, builds


def experiment(args,tmp):
    data=read(args.corpus/'sealed.json')
    require(sha(HERE/'reserve.py')==data['generator'],'Different reserve generator.')
    start=time.monotonic()
    payload,builds=stage(args,tmp)
    build_time=time.monotonic()-start
    identity=dict(sites=sha(args.out/'sites.json'),trees=sha(args.out/'trees.json'),
                  binaries={k:v['binary'] for k,v in builds.items()},
                  helpers={f:sha(HERE/f) for f in ('emit.h','consumer.c','stage.py','referee.py')},
                  disk=sha(args.disk),sealed=sha(args.corpus/'sealed.json'))
    if args.stage!='selection':
        require(args.selection and args.pin and sha(args.selection/'lock.json')==args.pin,'Selection pin required.')
        lock=read(args.selection/'lock.json')
        require(lock['identity']==identity and lock['scope']=='selection' and lock['status']=='PROPOSED',
                'Rebuild changed. Start a new selection with independent data.')
    dpath=args.corpus/(args.stage+'.json')
    require(sha(dpath)==data[args.stage],'Data changed after sealing.')
    trial=read(dpath)
    if args.stage!='selection':
        require(sha(args.corpus/'selection.json')==data['selection'],'Selection input changed.')
    shutil.copyfile(dpath,args.out/'data.json')
    lines=lambda kind: ''.join(r['input']+'\n' for r in trial[kind])
    previous=str(len(trial['ipc']))+'\n'+''.join(' '.join(x['previous'])+'\n' for x in trial['ipc'])
    driver='''set -eu
export JSON_REAL_PRECISION=17 JSON_COMPACT=1 HASHSEED=1 LC_ALL=C
while IFS= read -r line; do
  printf '%s\\n' "$line" > item
  ./"$1" --env < item
  printf '\\n'
done < inputs
'''
    configured={'display':lines('display'),'inputs':lines('ipc'),'previous':previous,
                'invalid':'[}\n' if args.stage=='selection' else '[,]\n','driver':driver}
    if args.tiny:
        configured['expr']='1+2*3\n0x10+2\n1.5+2.25\n1+\nq\n'
    for dest in [tmp/'linux',payload]:
        for name, content in configured.items():
            (dest/name).write_text(content)
    (args.out/'driver.txt').write_text(driver)
    runs=[]
    def collect(guest=None):
        sysname='qnx' if guest else 'linux'
        def run(name,cmd):
            start=time.monotonic()
            if guest:
                stdout=capture(guest,cmd+' 2> errors')
                if name in ('j0','j1'):
                    guest('cp result '+('original' if name=='j0' else 'restored'))
                stderr=capture(guest,'cat errors')
                code=0 # capture raises on failed commands
            else:
                result=subprocess.run(['/bin/sh','-c',cmd],cwd=tmp/'linux',
                                      env=dict(os.environ,LC_ALL='C'),timeout=90,capture_output=True)
                stdout,stderr,code=result.stdout,result.stderr,result.returncode
            record=dict(command=cmd,name=name,platform=sysname,exit=code,
                        host_elapsed_s=time.monotonic()-start,stdout=digest(stdout),stderr=digest(stderr))
            runs.append(record)
            save(args.out/'runs.json',runs)
            for k,b in [('stdout',stdout),('stderr',stderr)]:
                (args.out/(sysname+'-'+name+'.'+k)).write_bytes(b)
            require(code==0,name+' unexpected exit')
            return stdout
        for key in ('a0','a1','a2','a3','t0','t1','t2','t3'):
            run(key,'./'+key+' < display')
            if key.startswith('a'):
                run(key+'bad','./'+key+' < invalid')
        if args.tiny:
            run('tiny','./tiny < expr')
        for key,alias in [('j0','original'),('j1','restored')]:
            raw=run(key,'sh driver '+key)
            if guest:
                # 'capture' for stderr has consumed result. Use verified CLI output directly.
                require(guest('openssl dgst -sha256 '+alias).decode().split()[-1]==digest(raw),
                        'Consumer data must be byte-identical to CLI output.')
        if guest:
            run('receiver','./receiver')
    collect()
    payload_files=inventory(payload)
    with target(args.disk,payload,args.out/'guest.log') as guest:
        osname=guest('uname -srm').decode().strip()
        save(args.out/'environment.json',dict(system=osname,payload=payload_files,build_seconds=build_time,
                                               prepared=identity,clock='host elapsed includes transfer'))
        collect(guest)
        for k,value in payload_files.items():
            require(guest('openssl dgst -sha256 '+k).decode().split()[-1]==value,'Payload changed.')
    require(sha(args.disk)==identity['disk'],'Backing image changed.')
    report=review(args.out,args.selection)
    save(args.out/'review.json',report)
    record=dict(scope=args.stage,identity=identity,report=sha(args.out/'review.json'),
                runs=sha(args.out/'runs.json'),winner=report['winner'],parent=args.pin,
                status=report['status'],approval_issued=False,usable_for_export=False,
                rule="Both platforms, all valid and invalid rows. Fewest changed calls, then mask.")
    save(args.out/'lock.json',record)
    print(record['status'],report['display'],report['ipc'],sha(args.out/'lock.json'))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('archive','disk','corpus','out'):
        ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--stage',choices=['selection','reserve','alternate'],required=True)
    ap.add_argument('--selection',type=Path)
    ap.add_argument('--pin')
    ap.add_argument('--tiny',type=Path)
    ap.add_argument('--execute-reviewed',action='store_true',required=True)
    args=ap.parse_args()
    args.out.mkdir()
    with tempfile.TemporaryDirectory(dir='/var/tmp') as work:
        experiment(args,Path(work))
