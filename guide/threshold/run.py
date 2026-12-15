"""Reproduce the TinyExpr literal/decision comparison with a local reviewed installation."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from portlab import span, console
from portlab.project import inventory
from portlab.target import target, capture, digest
from examples.archive.prepare import unit
from generate import freeze

SETS = dict(choose='f6d1a3b0759f2f21540a1cb382fa1a6c67ccde06597da40ab8708fde3ef135f6',
            verify='8ed4ca1f8f9b93efdc0a2306e30fb40bd4b69861d0526416b82d5dba9a5da17b',
            relay='76452c08a781c460734405107aa4f562b51499c16c44992f1c9bd4072aa35ae5')
ARMS = ('a','b','c','m','n')
FLAGS = ['-std=c11','-D_XOPEN_SOURCE=700','-O2']


def need(condition,message):
    if not condition:
        raise ValueError(message)


def sha(path):
    return digest(path.read_bytes())


def dump(path,obj):
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,indent=2,sort_keys=True)
        f.write('\n')


def sources(folder,work,review):
    base = work/'app'
    base.mkdir()
    upstream = span._input(folder)
    for name,data in upstream.items():
        (base/name).write_bytes(data)
    db = [unit(x) for x in ('tinyexpr.c','repl.c')]
    recipe = work/'recipe.json'
    dump(recipe,dict(root=base.name,version=1,title='TinyExpr',files=inventory(base),
                     database=db,libraries=['m'],link_order=[x['file'] for x in db]))
    _,build,files,sites=console.prepare(recipe)
    need([(s['path'],s['op']) for s in sites]==[('repl.c','emit')],'Unexpected terminal profile.')
    for i,arm in enumerate('abc'):
        console.materialize(base,work/arm,files,sites,[i])
    # Manual control. The edit location is prescribed here, not in span.candidate.
    manual=work/'m'
    shutil.copytree(base,manual)
    old=b'    s->type = TOK_NUMBER;\n    s->next = p;'
    text=upstream['tinyexpr.c']
    need(text.count(old)==1,'Manual control does not match.')
    new=b'    value = pve_finish_decimal(s->next, p, value);\n'+old
    (manual/'tinyexpr.c').write_bytes(b'/* Modified by PVE for the manual control. */\n'
                                      b'#include "exact.h"\n'+text.replace(old,new))
    shutil.copyfile(ROOT/'qualification/exact.h',manual/'exact.h')
    span.stage(base,work/'n',review)
    return {'terminal':sites,'manual':'one prescribed location',
            'automatic':json.loads((work/'n/preview.json').read_bytes()),
            'inputs':{a:inventory(work/a) for a in ARMS}}


def build(work,systems,arms):
    builds={}
    for sysname in systems:
        dest=work/sysname
        dest.mkdir()
        cc=['clang-17'] if sysname=='linux' else ['qcc','-Vgcc_ntox86_64','-D_QNX_SOURCE']
        for a in arms:
            shutil.copyfile(HERE/'words.c',work/a/'words.c')
            for prefix,source in (('r','repl.c'),('w','words.c')):
                name=prefix+a
                cmd=cc+FLAGS+[source,'tinyexpr.c','-lm','-o',name]
                subprocess.run(cmd,cwd=work/a,check=True,timeout=60)
                shutil.move(work/a/name,dest/name)
                builds[sysname+'/'+name]={'argv':cmd,'sha256':sha(dest/name),'bytes':(dest/name).stat().st_size}
            (work/a/'words.c').unlink()
        if sysname=='qnx':
            shutil.copyfile(HERE/'relay.c',work/'relay.c')
            cmd=cc+FLAGS+['relay.c','-o','relay']
            subprocess.run(cmd,cwd=work,check=True,timeout=60)
            shutil.move(work/'relay',dest/'relay')
            builds['qnx/relay']={'argv':cmd,'sha256':sha(dest/'relay')}
    return builds


def prepare(work):
    freeze(work/'cohorts')
    for phase,pin in SETS.items():
        data=work/'cohorts'/(phase+'.json')
        need(sha(data)==pin,'Different input cohort.')
        rows=json.loads(data.read_bytes())
        for prefix in ('r','w'):
            lines=[]
            for row in rows:
                x=row['literal']
                lines.append(x)
                if prefix=='r' and row['kind']!='invalid':
                    lines.append(x+row['op']+str(row['limit']))
            (work/(prefix+phase)).write_bytes(('\n'.join(lines)+'\n').encode())
    (work/'rules').write_bytes(''.join(f"{r['op'][0]} {r['limit']}\n" for r in rows).encode())


def host(cmd,folder,input_file=None):
    stdin=input_file.read_bytes() if input_file else b''
    p=subprocess.run(cmd,input=stdin,capture_output=True,cwd=folder,timeout=15,
                     env=dict(os.environ,LC_ALL='C',TZ='UTC0'))
    return p.stdout,p.stderr,p.returncode


def guest(execute,name,cmd):
    rc=execute(cmd+' > '+name+' 2> diag; rc=$?; printf "%d\\n" "$rc"')
    return capture(execute,'cat '+name),capture(execute,'cat diag'),int(rc.strip())


def compare(rows,r,w,bad):
    out,err,code=r
    need(code==0 and w[1:]==(b'',0),'Client failed.')
    need(err==b'> '*(1+out.count(b'\n')),'Bad prompt count.')
    need(bad[2]==1 and not bad[1] and bad[0]==b'Error at position 1\n','Wrong single error.')
    printed=out.decode('ascii').splitlines()
    words=w[0].decode('ascii').splitlines()
    need(len(words)==len(rows) and out.endswith(b'\n') and w[0].endswith(b'\n'),'Invalid record length.')
    observed=[]
    for row,word in zip(rows,words):
        need(printed,'Missing CLI line.')
        text=printed.pop(0)
        if row['kind']=='invalid':
            need(re.fullmatch('ERR [1-9][0-9]*',word) and text=='Error at position '+word[4:],
                 'Invalid literal was not rejected consistently.')
            observed.append([word,text,None])
        else:
            need(re.fullmatch('[0-9a-f]{16}',word) and printed and printed[0] in ['0','1'],
                 'Missing word or decision.')
            observed.append([word,text,int(printed.pop(0))])
    need(not printed,'Extra output.')
    return observed


def summarize(rows,obs):
    need(len(rows)==len(obs),'Row mismatch.')
    valid=[(r,w,t,d) for r,(w,t,d) in zip(rows,obs) if r['kind']!='invalid']
    return dict(rows=len(obs),invalid=len(obs)-len(valid),
                word=sum(w!=r['word'] for r,w,t,d in valid),
                text=sum(t!=r['digits'] for r,w,t,d in valid),
                hidden=sum(t==r['digits'] and w!=r['word'] for r,w,t,d in valid),
                false_positive=sum(d>r['decision'] for r,w,t,d in valid),
                false_negative=sum(d<r['decision'] for r,w,t,d in valid),
                controls=sum((w,t,d)!=(r['word'],r['digits'],r['decision']) for r,w,t,d in valid if r['kind']=='control'))


def choose(stats,systems):
    """M is an independent hand edit. Never offer it as a generated variant."""
    errors=('word','text','false_positive','false_negative','controls')
    allowed=[a for a in 'abcn'
             if all(not any(stats[s+'/'+a][k] for k in errors) for s in systems)]
    need(allowed,'No valid automatic strategy.')
    return min(allowed,key=lambda a:(int(a!='a'),a))


def phase_run(phase,work,out,systems,execute):
    folder=out/phase
    folder.mkdir()
    rows=json.loads((work/'cohorts'/(phase+'.json')).read_bytes())
    arms='an' if phase=='relay' else ARMS
    stats={}
    for system in systems:
        data={}
        for a in arms:
            signals=[]
            for prefix in ('r','w','bad'):
                name=prefix+a
                exe='./'+('r' if prefix=='bad' else prefix)+a
                file=prefix+phase
                if system=='qnx':
                    s=guest(execute,'o'+name,exe+(' -e .' if prefix=='bad' else ' < '+file))
                else:
                    s=host([exe,'-e','.'],work/system) if prefix=='bad' else host([exe],work/system,work/file)
                for key,val in zip(('out','err','status'),s):
                    (folder/(system+'-'+name+'.'+key)).write_bytes(val if isinstance(val,bytes) else str(val).encode())
                signals.append(s)
            obs=compare(rows,*signals)
            data[a]=obs
            stats[system+'/'+a]=summarize(rows,obs)
            if phase=='relay' and system=='qnx':
                raw=guest(execute,'log'+a,'./relay ow'+a)
                (folder/(a+'.ipc')).write_bytes(raw[0])
                (folder/(a+'.stderr')).write_bytes(raw[1])
                need(raw[1:]==(b'',0),'IPC process failed.')
                check_ipc(rows,obs,raw[0])
        dump(folder/(system+'.json'),data)
        base=data['a']
        for arm in arms:
            need(all(x==y for x,y,r in zip(base,data[arm],rows) if r['kind']!='edge'),
                 'Regression on a control.')
        if phase!='relay':
            need(data['m']==data['n'],'Manual and generated results differ.')
        score=stats[system+'/n']
        need(not any(score[k] for k in ('word','text','false_positive','false_negative','controls')),
             'Generated variant failed.')
        if phase=='verify':
            original=stats[system+'/a']
            need(original['word']>0 and original['false_positive']+original['false_negative']>0,
                 'No demonstrated improvement.')
    dump(folder/'stats.json',stats)
    print(phase,json.dumps(stats,sort_keys=True),flush=True)
    return stats


def check_ipc(rows,obs,raw):
    lines=raw.decode('ascii').splitlines()
    need(len(rows)==len(obs)==112 and len(lines)==2*len(rows)+3,'IPC length.')
    timers=[x.split() for x in lines if x.startswith('RT ')]
    clock=[x.split() for x in lines if x.startswith('CLOCK ')]
    need(len(clock)==1 and len(clock[0])==6 and clock[0][3]=='PIDS' and
         all(x.isdigit() for x in clock[0][1:3]+clock[0][4:]) and
         clock[0][-1]!=clock[0][-2] and
         len(timers)==112 and all(x[:2]==['RT',str(i)] and len(x)==3 and x[-1].isdigit()
                                  for i,x in enumerate(timers)), 'Missing timing or process.')
    need(lines[-2:]==['SHORT DUPLICATE ORDER STATE TIMEOUT OK','CLOSED'],'Missing control status.')
    received=[x for x in lines if x.startswith('RX ')]
    need(len(received)==112,'Incomplete reply sequence.')
    for i,(r,(w,t,d)) in enumerate(zip(rows,obs)):
        need(received[i]==f"RX {i} {w if d is not None else '0'*16} {d if d is not None else -1}",
             'Receiver and expression disagree.')


@contextmanager
def controlled(disk,lock,payload,folder):
    import fcntl
    if not disk:
        yield None
        return
    with lock.open('a+b') as file:
        fcntl.flock(file,fcntl.LOCK_EX | fcntl.LOCK_NB)
        with target(disk,payload,folder/'guest.log') as execute:
            (folder/'identity').write_bytes(capture(execute,'uname -srm'))
            yield execute


def run(args):
    dest=args.out
    need(not dest.exists() and not dest.is_symlink(),'Choose a new result directory.')
    need(args.source.resolve() not in dest.resolve().parents,'Write outside the upstream source.')
    systems=['linux','qnx'] if args.execute_reviewed else ['linux']
    if args.execute_reviewed:
        need(args.disk and args.lock and args.disk.is_file() and args.lock.resolve()!=args.disk.resolve(),
             'Set the authorized raw disk and separate shared lock path.')
    else:
        need(not args.disk and not args.lock,'Use --execute-reviewed to start QNX.')
    dest.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        note=sources(args.source,work,args.review)
        dump(dest/'plan.json',note)
        prepare(work)
        builds=build(work,systems,ARMS)
        dump(dest/'builds.json',builds)
        if args.execute_reviewed:
            for src in ('rchoose','wchoose','rverify','wverify','rrelay','wrelay','rules'):
                shutil.copyfile(work/src,work/'qnx'/src)
        with controlled(args.disk,args.lock,work/'qnx',dest) as execute:
            for phase in SETS:
                result=phase_run(phase,work,dest,systems,execute)
                if phase=='choose':
                    selected=choose(result,systems)
                    dump(dest/'choice.json',dict(method=selected,study='ST1',sha256=sha(dest/phase/'stats.json'),
                                                  review=args.review,approval_issued=False))
                    need(selected=='n','Another method passed. Stop before using reserved cases.')
        # Re-create the staged tree without relying on the first output or object files.
        fresh=work/'rebuild'
        fresh.mkdir()
        span.stage(args.source,fresh/'n',args.review)
        need(inventory(fresh/'n')==note['inputs']['n'],'Delivery changed.')
        check=build(fresh,systems,'n')
        need(all(builds[k]==v for k,v in check.items()),'Nonidentical clean rebuild.')
        dump(dest/'clean-builds.json',check)
        dump(dest/'completed.json',dict(systems=systems,case_hashes=SETS,review=args.review,
                                         approval_issued=False,scope='Recorded case study only'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--review',required=True)
    parser.add_argument('--disk',type=Path)
    parser.add_argument('--lock',type=Path)
    parser.add_argument('--execute-reviewed',action='store_true')
    params=parser.parse_args()
    try:
        run(params)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        parser.exit(13,f'REVIEW — {exc}\n')
