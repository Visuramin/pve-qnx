"""Compare decimal input and terminal output strategies on a reviewed C11 target.
Only finite binary64, C locale and default nearest rounding. No shell recipes.
"""
import argparse
import codecs
import difflib
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from . import project as project
from .discovery_build import inspect, candidates
from .field import require, read, pack
from .target import digest, target, capture
from .multisite import _ast, _direct
from .source_review import compiler_flags
from .numeric_trial import tree_nodes
from .build import ROOT

EXACT='qualification/exact.h'
SMALL='qualification/console6.h'
GENERAL='guide/lua/extended/lua_decimal_format.h'
ENGINE=('portlab/console.py','portlab/project.py','portlab/discovery_build.py','portlab/target.py',
        'portlab/bindings.py','portlab/multisite.py','portlab/source_review.py','portlab/field.py',
        'portlab/numeric_trial.py','portlab/preview.py','portlab/build.py','portlab/guide.py',
        'portlab/discover.py',EXACT,SMALL,GENERAL,'LICENSE')
FORM=rb'"[ a-zA-Z0-9:_.-]{0,64}%[fg]\\n"'
SYSTEMS=('linux','qnx')
POLICY='terminal6-v1'
LIMIT=128

def sha(path):
    return digest(path.read_bytes())

def save(path,obj):
    with path.open('xb') as f:
        f.write(pack(obj))

def prepare(path):
    build=read(path)
    base=(path.parent/project.path_ok(build['root'])).resolve()
    files=inspect(base,build)
    names={Path(p).name.lower() for p in build['files']}
    require(not names.intersection({'pve-license','console6.h','lua_decimal_format.h','exact.h'}),
            'Reserved helper name. Use the original tree, not an export.')
    sites=[]
    if any(u['eligible'] for u in files):
        for entry in candidates(build,files):
            if entry['kind']!='direct':
                continue
            u=next(f for f in files if f['path']==entry['path'])
            loc=u['sites'][entry['local']-1]
            if entry['token']=='strtod':
                sites.append(dict(entry,offset=loc['offset'],end=loc['end'],op='read',
                                  methods=['native','exact']))
    for u in files:
        src=base/u['path']
        raw=src.read_bytes()
        if b'printf' not in raw: continue
        tree=_ast(src,compiler_flags([base/p for p in u['includes']],u['defines']))
        nodes=list(tree_nodes(tree))
        for item in nodes:
            if item.get('kind')!='FunctionDecl' or item.get('name')!='printf':continue
            require(item.get('storageClass')!='static' and not any(n['kind'] in
                    ('CompoundStmt','AsmLabelAttr','AliasAttr','WeakAttr') for n in item.get('inner',[])),
                    'Redirected printf needs manual review.')
        for block in nodes:
            if block.get('kind')!='CompoundStmt': continue
            for node in block.get('inner',[]):
                if node.get('kind')!='CallExpr' or len(node.get('inner',[]))!=3: continue
                ref=_direct(node).get('referencedDecl',{})
                if (ref.get('kind'),ref.get('name'))!=('FunctionDecl','printf'): continue
                _,fmt,arg=node['inner']
                literals=[f for f in tree_nodes(fmt) if f.get('kind')=='StringLiteral']
                if len(literals)!=1 or arg['type']['qualType']!='double':continue
                pos=node['range']['begin']
                span=literals[0]['range']
                if any('offset' not in x or 'includedFrom' in x for x in (pos,*span.values())):continue
                offset=pos['offset']
                start=span['begin']['offset']
                if start!=span['end']['offset']:continue
                token=raw[start:start+span['end']['tokLen']]
                if not re.fullmatch(FORM,token) or not re.fullmatch(rb'printf\s*\(\s*',raw[offset:start]):continue
                line=1+raw.count(b'\n',0,offset)
                sites.append(dict(op='emit',path=u['path'],line=line,token='printf',offset=offset,end=offset+6,
                                  key=digest(pack([u['sha256'],u['path'],offset,token.decode()])),
                                  format=token.decode(),methods=['native','general','compact']))
    require(any(s['op']=='emit' for s in sites),'No supported standalone printf("prefix%f\\n", double) or %g line.')
    require(len(set(s['key'] for s in sites))==len(sites),'Ambiguous site identity.')
    require(math.prod(len(s['methods']) for s in sites)<=LIMIT,'More than 128 method combinations. Select a smaller target.')
    return base,build,files,sites

def variants(sites):
    return [list(reversed(v)) for v in itertools.product(*(range(len(s['methods'])) for s in reversed(sites)))]

def token(s,k,trace):
    if s['op']=='read':
        return 'pve_exact' if k else 'strtod'
    return 'pve_line'+str(k) if trace or k else 'printf'

def code_bytes(raw):
    """Sum ELF64 allocated executable sections, not disk padding or sampled RAM."""
    require(raw[:6]==b'\x7fELF\x02\x01' and len(raw)>=64,'Expected a little-endian ELF64 binary.')
    start=struct.unpack_from('<Q',raw,40)[0]
    step,count=struct.unpack_from('<HH',raw,58)
    require(step==64 and count>0 and 64<=start<=len(raw)-step*count,'Missing ELF section headers.')
    total=0
    for i in range(count):
        flags,_,offset,size=struct.unpack_from('<QQQQ',raw,start+i*step+8)
        if flags & 6 == 6:
            require(offset+size<=len(raw),'Truncated executable section.')
            total+=size
    require(0<total<=len(raw),'No measured executable sections.')
    return total

def materialize(base,folder,files,sites,choice,trace=False):
    shutil.copytree(base,folder)
    selected=[]
    patches=[]
    helpers={}
    for u in files:
        name=u['path']
        ops=[(s,k) for s,k in zip(sites,choice) if s['path']==name and (k or (trace and s['op']=='emit'))]
        selected.append(dict(u,selected=bool(ops)))
        if not ops:continue
        raw=(base/name).read_bytes()
        require(digest(raw)==u['sha256'],'Source changed. Import the project again.')
        text=raw
        defs=[]
        if any(s['op']=='read' for s,k in ops):
            helpers['exact.h']=EXACT
            defs.append('#include "exact.h"')
        kinds={k for s,k in ops if s['op']=='emit'}
        if kinds:
            helpers['console6.h']=SMALL
            if 1 in kinds:
                helpers['lua_decimal_format.h']=GENERAL
                defs.append('#define PVE_GENERAL 1')
            if 2 in kinds:defs.append('#define PVE_COMPACT 1')
            if trace:defs.append('#define PVE_TRACE6 1')
            defs.append('#include "console6.h"')
        end=len(text)
        for s,k in sorted(ops,key=lambda pair:-pair[0]['offset']):
            lo,hi=s['offset'],s['end']
            require(0<=lo<hi<=end and text[lo:hi]==s['token'].encode(),'Invalid source span.')
            text=text[:lo]+token(s,k,trace).encode()+text[hi:]
            end=lo
        first=3 if raw.startswith(codecs.BOM_UTF8) else 0
        head=('\n'.join(defs)+'\n#line 1 "'+name+'"\n').encode()
        text=text[:first]+head+text[first:]
        (folder/name).write_bytes(text)
        patches.extend(difflib.unified_diff(raw.decode().splitlines(True),text.decode().splitlines(True),
                                            'a/'+name,'b/'+name))
    if helpers:helpers['PVE-LICENSE']='LICENSE'
    for name,source in helpers.items():
        shutil.copyfile(ROOT/source,folder/name)
    return selected,''.join(patches)

def compile_variants(work,out,base,build,files,sites):
    host=work/'linux'
    payload=work/'qnx'
    host.mkdir()
    payload.mkdir()
    cache={}
    table={}
    for idx,choice in enumerate(variants(sites)):
        for trace in (False,True):
            tag=('t' if trace else 'a')+str(idx)
            src=work/tag
            units,patch=materialize(base,src,files,sites,choice,trace)
            inventory=project.inventory(src,520)
            record=dict(choice=choice,tree=digest(pack(inventory)),patch=digest(patch.encode()))
            if not trace:(out/(tag+'.diff')).write_text(patch)
            for system in SYSTEMS:
                cmds,link=project.commands(system+'_trial',units,build)
                objects=[]
                for u,cmd in zip(units,cmds):
                    name=u['path']
                    obj=src/cmd[-1]
                    # No cross-invocation cache. Hash the effective source, including all headers.
                    pp=project.invoke(cmd[:-4]+['-E',name],src)
                    key=(system,tuple(cmd),digest(pp),inventory[name])
                    if key in cache:
                        previous,h=cache[key]
                        shutil.copyfile(previous,obj)
                        require(sha(obj)==h,'Changed object in current trial.')
                    else:
                        active=project.active(pp,src,inventory)
                        for site,k in zip(sites,choice):
                            if site['path']!=name:continue
                            expected=token(site,k,trace)
                            require(re.search(r'\b'+expected+r'\s*\(',active.get((name,site['line']),'')),
                                    'Target preprocessor disagrees at '+name+':'+str(site['line']))
                        project.invoke(cmd,src)
                        saved=work/('object'+str(len(cache)))
                        shutil.copyfile(obj,saved)
                        cache[key]=(saved,sha(obj))
                    objects.append(dict(argv=cmd,sha256=sha(obj),preprocessed=key[2]))
                project.invoke(link,src)
                binary=work/system/tag
                shutil.copyfile(src/'application',binary)
                binary.chmod(0o755)
                record[system]=dict(bytes=binary.stat().st_size,binary=sha(binary),objects=objects,link=link,
                                    code=code_bytes(binary.read_bytes()))
            table[tag]=record
    return table

def validate(data):
    require(set(data)=={'policy','argv','rows','tail','negative'} and data['policy']==POLICY,
            'Use a terminal6-v1 transcript with a fixed program argument list.')
    require(data['argv'] in ([],['-m']),'Only stdin or stdin with -m is supported.')
    require(isinstance(data['rows'],list) and 1<=len(data['rows'])<=128 and
            isinstance(data['negative'],list) and 1<=len(data['negative'])<=16,'Include both valid and rejected inputs.')
    for row in data['rows']:
        require(set(row)=={'input','stdout','words'} and type(row['words']) is list and row['words'] and
                all(re.fullmatch('[0-9a-f]{16}',s) and (int(s,16)>>52)&2047 !=2047 for s in row['words']),
                'Supply one finite binary64 word per observed line.')
    for row in data['negative']:
        require(set(row)=={'input','stdout','stderr','exit'} and type(row['exit']) is int and
                0<=row['exit']<126 and row['stderr'],'Specify the actual error channel and exit status.')
    rows=data['rows']+data['negative']
    require(len({r['input'] for r in rows})==len(rows) and all(r['input'] and
            not any(c in r['input'] for c in '\n\r\0') for r in rows),'Use distinct, single-line records.')
    require(len(pack(data))<=90000,'Reduce this transcript to 90 kB or less.')
    return {digest(r['input'].encode()) for r in rows}

def stage_input(payload,data):
    lines=[''.join(r['input']+'\n' for r in data['rows'])]+[r['input']+'\n' for r in data['negative']]
    for i,text in enumerate(lines):
        (payload/('in'+str(i))).write_bytes(text.encode())
    # Only fixed arguments, never source-supplied shell text.
    runner='for f in '+' '.join('in'+str(i) for i in range(len(lines)))+'; do\n'
    runner+='  "./$1" '+(' -m' if data['argv'] else '')+' < "$f" > oo 2> ee\n'
    runner+='  ret=$?\n  echo "$ret" $(wc -c < oo) $(wc -c < ee)\n  cat oo ee || exit 1\ndone\n'
    (payload/'driver').write_text(runner)

def frames(raw,count):
    result=[]
    for i in range(count):
        line,raw=raw.split(b'\n',1)
        rc,n,m=map(int,line.split())
        require(0<=n and 0<=m and n+m<=len(raw),'Incomplete target output.')
        result.append((rc,raw[:n].decode(),raw[n:n+m].decode()))
        raw=raw[n+m:]
    require(not raw,'Extra target output.')
    return result

def compare(data,plain,traced):
    rows=data['rows']
    expected=''.join(row['stdout'] for row in rows)+data['tail']
    wanted=[w for row in rows for w in row['words']]
    words=re.findall(r'^@pve6 ([a-f0-9]{16})\n',traced[0][2],re.M)
    trace_ok=traced[0][2]==''.join('@pve6 '+w+'\n' for w in words)
    exits=plain[0][0]==0 and not plain[0][2] and traced[0][:2]==plain[0][:2]
    rejects=[plain[i]==traced[i]==(row['exit'],row['stdout'],row['stderr'])
             for i,row in enumerate(data['negative'],1)]
    # Full byte equality is mandatory. Line counts localize a mismatch, never approve it.
    observed=plain[0][1].splitlines(True)
    off=wi=0
    bad=[]
    for i,row in enumerate(rows):
        size=len(row['stdout'].splitlines(True))
        text=''.join(observed[off:off+size])
        sub=words[wi:wi+len(row['words'])]
        if text!=row['stdout'] or sub!=row['words']:
            bad.append(dict(row=i,text=text,words=sub))
        off+=size
        wi+=len(row['words'])
    result=dict(correct=len(rows)-len(bad),total=len(rows),bad=bad,rejected=sum(rejects),
                negatives=len(rejects),valid_exit=exits,trace=trace_ok,transcript=plain[0][1]==expected,
                wrong_words=sum(a!=b for a,b in itertools.zip_longest(words,wanted)),
                ok=exits and all(rejects) and plain[0][1]==expected and trace_ok and words==wanted and not bad)
    # A missing measurement can look like a wrong value when slicing the trace.
    # Keep the diagnostics but never use a broken pair as evidence for an edit.
    if not (exits and trace_ok and all(rejects) and len(words)==len(wanted)
            and len(observed)==len(expected.splitlines(True))
            and plain[0][1].endswith(data['tail'])
            and plain[0][1].endswith('\n')==expected.endswith('\n')):
        result['incomplete']=True
    return result

def adjudicate(table,results,objective='file'):
    require(objective in ('file','code'),'Unknown objective.')
    rows=[]
    for key in sorted((s for s in table if s.startswith('a')),key=lambda s:int(s[1:])):
        choice=table[key]['choice']
        size=table[key]['qnx']['bytes']
        require(type(size) is int and size>0,'No valid QNX executable size.')
        ok=all(results[key][s]['ok'] is True for s in SYSTEMS)
        reason='wrong behavior' if not ok else ('exceeds ELF ceiling' if 2*size>3*table['a0']['qnx']['bytes'] else 'eligible')
        code=table[key]['qnx']['code']
        require(type(code) is int and 0<code<=size,'Missing QNX code measurement.')
        rows.append(dict(id=key,choice=choice,changes=sum(bool(k) for k in choice),
                         bytes=size,code=code,reason=reason))
    eligible=[r for r in rows if r['reason']=='eligible']
    if not eligible:return dict(status='REVIEW',reason='No verified candidate under the size limit.',options=rows)
    first=min(eligible,key=lambda r:r['changes'])
    selected=min(eligible,key=lambda r:(r['changes'],r['code'] if objective=='code' else 0,r['bytes']))
    witnesses=[]
    if results['a0']['qnx'].get('incomplete') or not results['a0']['linux']['ok']:
        return dict(status='REVIEW',reason='Check the original Linux result and QNX capture.',options=rows)
    for index,k in enumerate(selected['choice']):
        if not k:continue
        deleted=selected['choice'][:]
        deleted[index]=0
        prior=next(r['id'] for r in rows if r['choice']==deleted)
        if results[prior]['qnx'].get('incomplete'):
            return dict(status='REVIEW',reason=f'Incomplete QNX comparison for {prior}. Repeat selection.',options=rows)
        require(results[prior]['qnx']['bad'] and results[prior]['linux']['ok'],
                'Each chosen edit needs a failing QNX row when removed and a correct Linux comparison.')
        witnesses.append(dict(site=index,without=prior,first=results[prior]['qnx']['bad'][0]))
    return dict(status='PROPOSED' if selected['changes'] else 'KEEP',winner=selected['id'],
                objective=objective,ignoring_size=first['id'],options=rows,witnesses=witnesses)

def review(folder):
    manifest=read(folder/'identity.json')
    table=read(folder/'builds.json')
    data=read(folder/'data.json')
    validate(data)
    require(digest(pack(table))==manifest['table'] and sha(folder/'data.json')==manifest['data'],
            'Build or data changed.')
    require(set(table)=={prefix+str(i) for i in range(len(variants(manifest['sites']))) for prefix in ('a','t')},
            'Candidate inventory mismatch.')
    results={}
    for i,v in enumerate(variants(manifest['sites'])):
        tag='a'+str(i)
        require(sha(folder/(tag+'.diff'))==table[tag]['patch'],'Source diff changed.')
        results[tag]={}
        for osname in SYSTEMS:
            pair=[]
            for t in [tag,'t'+str(i)]:
                name=osname+'-'+t+'.raw'
                raw=(folder/name).read_bytes()
                require(table[t]['choice']==v and digest(raw)==manifest['raw'][name],'Raw stream changed.')
                pair.append(frames(raw,len(data['negative'])+1))
            results[tag][osname]=compare(data,*pair)
    return dict(verdict=adjudicate(table,results,manifest['key'].get('objective','file')),
                results=results,identity=sha(folder/'identity.json'))

def verify(folder,pin):
    require(re.fullmatch('[0-9a-f]{64}',pin or '') and sha(folder/'review.json')==pin,'Supply the trusted review SHA-256.')
    report=review(folder)
    require(pack(report)==(folder/'review.json').read_bytes(),'Recalculation changed the verdict.')
    return report

def audit_delivery(folder,pin,selection,first_pin):
    """Recompute both pinned reviews. This read-only command cannot issue approval."""
    proposal=verify(selection,first_pin)
    final=verify(folder,pin)
    a,b=(read(f/'identity.json') for f in (selection,folder))
    require(a['phase']=='select' and b['phase']=='confirm' and a['key']==b['key'] and a['table']==b['table'],
            'The two phases do not describe the same project and binaries.')
    first,last=(read(f/'data.json') for f in (selection,folder))
    require(not (validate(first)&validate(last)), 'Overlapping selection and confirmation data.')
    require(not ({w for r in first['rows'] for w in r['words']} &
                 {w for r in last['rows'] for w in r['words']}),'Overlapping binary64 words.')
    receipt=read(folder/'delivery/decision.json')
    winner=final['verdict'].get('winner')
    require(proposal['verdict']['status']==final['verdict']['status']=='PROPOSED' and
            winner==proposal['verdict']['winner'],'The original proposal was not confirmed.')
    tree=read(folder/'builds.json')[winner]['tree']
    require(receipt==dict(status='ACCEPT',selection=first_pin,review=pin,winner=winner,export=tree)
            and digest(pack(project.inventory(folder/'delivery/source',520)))==tree,
            'The delivered files or decision differ from the measured candidate.')
    return dict(status='OFFLINE_RECHECK',delivery_intact=True,winner=winner,tree=tree,approval_issued=False)

def run(a):
    from .guide import destination
    from .discover import publish
    base,build,files,sites=prepare(a.build)
    if a.mode=='preview':
        return dict(sites=sites,combinations=len(variants(sites)),policy=POLICY)
    data=read(a.data)
    inputs=validate(data)
    out=a.out.resolve()
    require(not out.is_relative_to(base) and not a.lock.resolve().is_relative_to(base),
            'Use an output folder and guest lock outside your source.')
    require(not out.exists() and not a.out.is_symlink(),'Choose a fresh output path. Previous results are read-only.')
    destination(a.out,base,*([a.selection] if a.mode=='confirm' else []))
    require(a.execute_reviewed and a.disk.is_file(),'Review this source and supply your authorized QNX image.')
    key=dict(build=digest(pack(build)),sites=sites,engine={p:sha(ROOT/p) for p in ENGINE},
             disk=sha(a.disk),argv=data['argv'],policy=POLICY,objective=a.objective)
    prior=None
    if a.mode=='confirm':
        prior=verify(a.selection,a.pin)
        old=read(a.selection/'identity.json')
        require(old['phase']=='select' and prior['verdict']['status']=='PROPOSED' and old['key']==key,
                'The project, target or proposal has changed. Select again.')
        before=read(a.selection/'data.json')
        require(not (validate(before)&inputs),'Repeated input. Reserve distinct confirmation cases.')
        require(not ({w for row in before['rows'] for w in row['words']} &
                     {w for row in data['rows'] for w in row['words']}),'Reserve distinct binary64 values.')
    out.mkdir()
    save(out/'data.json',data)
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        table=compile_variants(work,out,base,build,files,sites)
        save(out/'builds.json',table)
        if prior:
            require(old['table']==digest(pack(table)),'Build identity changed between selection and confirmation.')
        hashes={}
        def record(system,t,raw):
            name=system+'-'+t+'.raw'
            (out/name).write_bytes(raw)
            hashes[name]=digest(raw)
        for system in SYSTEMS: stage_input(work/system,data)
        for t in table:
            proc=subprocess.run(['sh','driver',t],cwd=work/'linux',env=dict(os.environ,LC_ALL='C',TZ='UTC0'),
                                timeout=30,capture_output=True,check=True)
            require(not proc.stderr,'Driver failed.')
            record('linux',t,proc.stdout)
        if a.host_only:
            return dict(status='HOST_TEST',binaries=len(table))
        import fcntl
        with a.lock.open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            with target(a.disk,work/'qnx',out/'guest.log') as guest:
                for t in table:record('qnx',t,capture(guest,'sh driver '+t))
    require(project.inventory(base)==build['files'],'Project changed during the trial.')
    save(out/'identity.json',dict(phase=a.mode,key=key,table=digest(pack(table)),sites=sites,
                                  data=sha(out/'data.json'),raw=hashes))
    report=review(out)
    save(out/'review.json',report)
    answer=report['verdict']
    result=dict(status=answer['status'],winner=answer.get('winner'),review=sha(out/'review.json'))
    if prior:
        if answer['status']!='PROPOSED' or answer['winner']!=prior['verdict']['winner']:
            result.update(status='REVIEW',reason='Held-out data did not confirm the frozen winner.')
        else:
            chosen=table[answer['winner']]
            with tempfile.TemporaryDirectory(dir=out) as tmp:
                dst=Path(tmp)/'source'
                materialize(base,dst,files,sites,chosen['choice'])
                require(digest(pack(project.inventory(dst,520)))==chosen['tree'],'Export differs from measured tree.')
                require(project.inventory(base)==build['files'],'Input changed before export.')
                require(not (out/'delivery').exists(),'Choose an empty destination.')
                result.update(status='ACCEPT',selection=a.pin,export=chosen['tree'])
                save(Path(tmp)/'decision.json',result)
                # The decision and the tree become visible in the same rename.
                publish(Path(tmp),out/'delivery')
            return result
    save(out/'decision.json',result)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_subparsers(dest='mode',required=True)
    for mode in ('preview','select','confirm','replay','verify-delivery'):
        sub=modes.add_parser(mode)
        if mode in ('replay','verify-delivery'):
            sub.add_argument('--record',type=Path,required=True)
        else:sub.add_argument('--build',type=Path,required=True)
        if mode in ('replay','confirm','verify-delivery'):sub.add_argument('--pin',required=True)
        if mode in ('confirm','verify-delivery'):sub.add_argument('--selection',type=Path,required=True)
        if mode=='verify-delivery':sub.add_argument('--selection-pin',required=True)
        if mode in ('select','confirm'):
            sub.add_argument('--objective',choices=['file','code'],default='file',
                             help='minimize QNX ELF file or executable section bytes after edit count')
            for name in ('data','out','disk','lock'):
                sub.add_argument('--'+name,type=Path,required=True)
            sub.add_argument('--execute-reviewed',action='store_true',required=True)
            if mode=='select':sub.add_argument('--host-only',action='store_true')
            else:sub.set_defaults(host_only=False)
    a=p.parse_args()
    try:
        if a.mode=='replay':
            result=dict(status='OFFLINE_RECHECK',observed=verify(a.record,a.pin)['verdict'])
        elif a.mode=='verify-delivery':
            result=audit_delivery(a.record,a.pin,a.selection,a.selection_pin)
        else:result=run(a)
        print(json.dumps(result,indent=2))
        return 13 if result.get('status')=='REVIEW' else 0
    except (ValueError,KeyError,IndexError,OSError,StopIteration,TypeError,RuntimeError,subprocess.SubprocessError) as exc:
        p.exit(13,'REVIEW: '+str(exc)+'\nNo acceptance. Check the project, input and evidence paths.\n')

if __name__=='__main__':raise SystemExit(main())
