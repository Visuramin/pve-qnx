"""Build small, closed C applications. Every binary has a reconstructible recipe."""
import codecs
import tempfile
import re
import shutil
from pathlib import Path

from . import project as p
from .build import ROOT
from .field import pack, require
from .target import digest

from .search import MAX_CALLS

MAX_SITES = 63


def inspect(base, build):
    require('selected' not in build and 'rows' not in build, "Discovery takes no preselected calls or answers.")
    units = p.configuration(dict(build, selected={}, rows=[]))
    require(p.inventory(base) == build['files'], "Source or header changed. Import again.")
    from . import bindings
    files = []
    for unit in units:
        name = unit['path']
        detail = bindings.analyze(base/name, [base/i for i in unit['includes']], unit['defines'])
        require(detail['source_sha256'] == build['files'][name] and not detail.get('declares_strtod_body'),
                "Changed file or local strtod definition in "+name)
        files.append({**unit, 'sha256':build['files'][name], 'sites':detail['sites'],
                      'eligible':detail['eligible'], 'header_references':detail.get('header_references',[])})
    return files


def candidates(build, files):
    units = p.configuration(dict(build, selected={}, rows=[]))
    require(len(files) == len(units), "Missing translation unit.")
    sites = []
    for unit,f in zip(units,files):
        require(all(f[k] == val for k,val in unit.items()) and f['sha256']==build['files'][f['path']],
                "Inconsistent unit or compile flags.")
        for s in f['sites']:
            if s['decision']=='TRIAL':
                key = digest(pack([f['path'],f['sha256'],unit,s['offset'],s['end'],s['type'],s['token']]))
                sites.append(dict(path=f['path'], local=s['id'], line=s['line'], column=s['column'],
                                  key=key, caller=s['caller'],kind=s['kind'],token=s['token']))
    require(0 < len(sites) <= MAX_SITES,"Need 1–63 proven calls for this search. Inspect other sites manually.")
    return sites


def masks(n):
    """V12 historical schedule. Fresh discovery uses search.initial and search.expand."""
    if n<=4:
        return list(range(1<<n))
    # Above four calls, never claim an exhaustive search.
    full=(1<<n)-1
    return [0]+[1<<i for i in range(n)]+[full]+[full^(1<<i) for i in range(n)]


def trace_func(index, apply):
    # Mirror exact.h's branch without evaluating the user's arguments twice.
    return (r'''
#include <stdio.h>
static inline double pve_audit_INDEX(const char *s, char **ep) {
    char *end;
    double value = strtod(s, &end);
    if (ep) *ep = end;
    int saved = errno;
    fenv_t state;
    if (fegetenv(&state) != 0) abort();
    uint64_t before, after, fixed;
    memcpy(&before,&value,8);
    int hit = fegetround()==FE_TONEAREST && !strcmp(localeconv()->decimal_point,".")
        && pve_decimal_word(s,end,&fixed);
    if (APPLY && hit) memcpy(&value,&fixed,8);
    memcpy(&after,&value,8);
    fprintf(stderr,"@pvetrace INDEX %d %016llx %016llx %ld %d\n",hit,
        (unsigned long long)before,(unsigned long long)after,(long)(end-s),saved);
    if (fesetenv(&state) != 0) abort();
    errno=saved;
    return value;
}
''').replace('INDEX',str(index)).replace('APPLY',str(int(apply))).encode()


def render(raw,f,sites,mask,trace):
    edits={s['local']:i for i,s in enumerate(sites) if s['path']==f['path'] and (trace or mask>>i&1)}
    chosen=sorted(edits)
    data=p.reconstruct(raw,dict(f,selected=chosen))
    if not trace or not edits:
        return data,chosen
    wrappers=b''.join(trace_func(i,mask>>i&1) for i in edits.values())
    trace_bytes=raw
    for k in reversed(chosen):
        site=f['sites'][k-1]
        trace_bytes=(trace_bytes[:site['offset']]+f"pve_audit_{edits[k]}".encode()+trace_bytes[site['end']:])
    bom=3 if raw.startswith(codecs.BOM_UTF8) else 0
    prefix=b'#include "exact.h"\n'+wrappers+('#line 1 "'+f['path']+'"\n').encode()
    return raw[:bom]+prefix+trace_bytes[bom:],chosen


def tree(base,build,files,sites,mask,trace=False,dest=None):
    inventory=build['files'].copy()
    if dest:
        shutil.copytree(base,dest)
    if mask or trace:
        for name,helper in p.HELPERS.items():
            inventory[name]=digest((ROOT/helper).read_bytes())
            if dest:shutil.copyfile(ROOT/helper,dest/name)
    changes=[]; units=[]
    for f in files:
        name=f['path'];raw=(base/name).read_bytes()
        require(digest(raw)==f['sha256'],"Changed project source.")
        data,chosen=render(raw,f,sites,mask,trace)
        inventory[name]=digest(data)
        if chosen:
            if dest:(dest/name).write_bytes(data)
            changes.append(p.patch(raw,data).replace(b'--- original.c\n+++ adapted.c\n',
                           ('--- a/'+name+'\n+++ b/'+name+'\n').encode(),1))
        units.append(dict(f,selected=chosen))
    return units, inventory, b''.join(changes)


def commands(system,units,build):
    return p.commands(system+"_trial",units,build)


def compile_all(base,build,files,sites,folder,payload,host,only=None, *, steps=None):
    """Reuse identical objects only inside this transaction, never across invocations."""
    folder=folder.resolve()
    cache={}; maps={}; receipts={}; verified=set()
    jobs=masks(len(sites)) if only is None else sorted({0,only})
    if steps is None:
        steps=[(i,False) for i in jobs]+[(i,True) for i in (0,max(jobs))]
    for mask,trace in steps:
        name=('t' if trace else 'a')+str(mask)
        d=folder/name
        units,inventory,patch=tree(base,build,files,sites,mask,trace,d)
        receipt=dict(mask=mask,trace=trace,patch_sha256=digest(patch),tree_sha256=digest(pack(inventory)),
                     patch_bytes=len(patch),arms={})
        for system in ('linux','qnx'):
            recipe,link=commands(system,units,build)
            objects=[]
            for u,cmd in zip(units,recipe):
                path=u['path']
                key=(system,path,inventory[path],tuple(cmd))
                if key in cache:
                    previous,obj=cache[key]
                    shutil.copyfile(previous,d/cmd[-1])
                    require(digest((d/cmd[-1]).read_bytes())==obj['object_sha256'],"Cached object changed.")
                else:
                    check_key=(path,inventory[path])
                    if not trace and u['selected'] and check_key not in verified:
                        from . import bindings
                        # Use a separate host check with the same selected tokens.
                        chosen=[u['sites'][i-1] for i in u['selected']]
                        with tempfile.TemporaryDirectory(dir=folder) as scratch:
                            alt=Path(scratch)/'adapted.c'
                            shutil.copyfile(d/path,alt)
                            shutil.copyfile(d/'exact.h',alt.parent/'exact.h')
                            bindings.check(base/path,alt,chosen,[base/i for i in u['includes']],u['defines'])
                        verified.add(check_key)
                    if not trace:
                        active=p.active(p.invoke(cmd[:-4]+['-E',path],d),d,build['files'])
                        if not mask:
                            maps[system,path]=active
                            if system=='qnx':
                                names={'strtod','pve_exact'}|{c['name'] for s in u['sites'] for c in s.get('binding_chain',[])}
                                def refs(a):
                                    return [(k,' '.join(line.split())) for k,line in sorted(a.items())
                                            if any(re.search(r'\b'+re.escape(n)+r'\b',line) for n in names)]
                                require(refs(active)==refs(maps['linux',path]),"Host/target binding mismatch: "+path)
                                from . import bindings as resolver
                                if hasattr(resolver, 'same_producers'):
                                    require(resolver.same_producers(u,maps['linux',path],active),
                                            "Factory target disagreement: "+path)
                        proof=p.prove(u,maps[system,path],active)
                    else:
                        proof=None
                    p.invoke(cmd,d)
                    # Save objects outside the working directory; the other compiler reuses names.
                    saved=folder/('cached'+str(len(cache)))
                    shutil.copyfile(d/cmd[-1],saved)
                    obj=dict(command=cmd,source_sha256=inventory[path],object_sha256=digest(saved.read_bytes()),
                             preprocessing=proof,exit=0)
                    cache[key]=(saved,obj)
                objects.append(obj)
            p.invoke(link,d)
            exe=(host if system=='linux' else payload)/name
            shutil.copyfile(d/'application',exe)
            exe.chmod(0o755)
            receipt['arms'][system]=dict(link=link,objects=objects,binary_sha256=digest(exe.read_bytes()),
                                         size=exe.stat().st_size,exit=0)
        receipts[name]=receipt
        shutil.rmtree(d)
    return receipts
