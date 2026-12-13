"""Rebuild each decision from the contract, byte edits and captured streams."""
import re
from . import project as p, discovery_build as b
from .field import pack, read, require
from .discovery_capture import engine
from .discovery_measure import SYSTEMS, next_job, errors
from .discovery_io import protocol, parse
from .target import digest
from . import search, limits
from .partitions import receipt
from .contract import separation


def sha(s):
    return type(s) is str and re.fullmatch('[a-f0-9]{64}',s)


def selected(n,i):
    return [j for j in range(n) if i>>j&1]


def check_receipt(arm,commands,link,inventory,trace,original,units):
    require(arm['link']==link and arm['exit']==0 and type(arm['size']) is int and arm['size']>0 and
            sha(arm['binary_sha256']) and len(arm['objects'])==len(commands),'Link or executable evidence is incomplete.')
    for o,cmd,u,old in zip(arm['objects'],commands,units,original['objects']):
        require(o['command']==cmd and o['exit']==0 and o['source_sha256']==inventory[u['path']]
                and sha(o['object_sha256']),'Inconsistent object receipt.')
        proof=o['preprocessing']
        if trace and u['selected']:
            require(proof is None,'Unexpected probe recipe.')
            continue
        require(sha(proof['trial_sha256']) and sha(proof['active_sha256']) and
                proof['active_sha256']==old['preprocessing']['active_sha256'] and
                (proof['active_sha256']!=proof['trial_sha256'])==bool(u['selected']) and
                all(h in inventory for h in proof['headers']),'Preprocessing proof mismatch.')
        if not u['selected']:require(old==o,'Unchanged translation unit differs.')


def readback(rec,locked=None):
    def get(name):return read(rec/(name+'.json'))
    base=rec/'original'
    build,io,rows,files,sites,builds,execution=[get(k) for k in ('build','io','rows','files','sites','builds','execution')]
    measured=get('engine')
    legacy=digest(pack(measured))=='5cf94758a02753062ee3d6bac4195c20215dc87a96dabd14ece6811130dc537b'
    historical=digest(pack(measured))=='ac54fc13d6662b5ce059042a5b68bdc3b35fa836854af2a5ac1c4fc5cd91a83d'
    v14=digest(pack(measured))=='196fafab6468afad5cb531eed0cfa9434c4fcc9088989755850d7db6e1bef3cd'
    require((legacy or historical or v14 or measured==engine()) and (rec/'identity.txt').read_bytes()==b'QNX 8.0.0 x86pc\n',
            'Unknown measurement engine or guest.')
    require(set(build)==p.PLAN-{'selected','rows'} and p.inventory(base)==build['files']
            and b.candidates(build,files)==sites,'Source, build or call identity mismatch.')
    for f in files:
        raw=(base/f['path']).read_bytes()
        require([s['id'] for s in f['sites']]==list(range(1,len(f['sites'])+1)) and
                f['eligible']==[s['id'] for s in f['sites'] if s['decision']=='TRIAL'],'Duplicate or missing call.')
        for s in f['sites']:
            if s['decision']=='TRIAL':
                require(0<=s['offset']<s['end']<=len(raw) and raw[s['offset']:s['end']]==s['token'].encode() and
                        raw[:s['offset']].count(b'\n')+1==s['line'],'Call location mismatch.')
    n=len(sites)
    overlap=None
    if locked:
        require(locked['status']=='PROPOSED' and locked['build']==build and locked['io']==io and
                locked['files']==files and locked['sites']==sites and locked['engine']==measured and
                not {r['input'] for r in locked['rows']}.intersection(r['input'] for r in rows),
                'Expected unchanged selection and separate confirmation data.')
        if not legacy: overlap=separation(io['kind'],locked['rows'],rows,historical)
    if legacy:
        masks=[0,locked['winner']] if locked else b.masks(n)
        waves=[dict(masks=masks,probes=[0,max(masks)],order=execution['order'])]
    else:
        waves=execution['waves']
        require(type(waves) is list and 1<=len(waves)<=search.ROUNDS+1, 'Unexpected wave count.')
    jobs=set()
    for w in waves:
        for prefix,key in [('a','masks'),('t','probes')]:
            for i in w[key]:
                name=prefix+str(i)
                require(type(i) is int and 0<=i<(1<<n) and name not in jobs,'Duplicate or invalid job.')
                jobs.add(name)
    require(len(jobs)<=search.LIMIT+3,'Unexpected search size.')
    require(jobs==set(builds)==set(execution['runs']),'Missing or extra candidate.')
    expected={'identity.txt','driver','inputs',*(k+'.json' for k in
          ('engine','build','io','rows','files','sites','builds','execution')),
          *('original/'+k for k in build['files']),*(s+'-'+j+'.txt' for s in SYSTEMS for j in jobs)}
    require(set(limits.inventory(rec))==expected,'Unexpected or missing evidence file.')
    driver,inputs=protocol(io,rows)
    require((rec/'driver').read_bytes()==driver and (rec/'inputs').read_bytes()==inputs,'Input or command changed.')
    parsed={}
    for name in sorted(jobs):
        mask=int(name[1:])
        trace=name.startswith('t')
        units,inventory,patch=b.tree(base,build,files,sites,mask,trace)
        ent=builds[name]
        require(ent['mask']==mask and ent['trace'] is trace and ent['patch_sha256']==digest(patch)
                and ent['patch_bytes']==len(patch) and ent['tree_sha256']==digest(pack(inventory)) and
                set(ent['arms'])==set(SYSTEMS)==set(execution['runs'][name]),'Patch, tree or arm mismatch.')
        if locked and (not trace or name in locked['builds']):
            require(locked['builds'][name]==ent,'Fresh production build differs from the locked build.')
        parsed[name]={}
        for sys in SYSTEMS:
            arm=ent['arms'][sys]
            commands,link=b.commands(sys,units,build)
            check_receipt(arm,commands,link,inventory,trace,builds['a0']['arms'][sys],units)
            raw=(rec/(sys+'-'+name+'.txt')).read_bytes()
            require(execution['runs'][name][sys]==receipt(arm['binary_sha256'],raw,inputs,driver,rows),'Stream receipt differs.')
            parsed[name][sys]=parse(raw,io,rows,n,trace)
    order=execution['order']
    expected=masks if legacy else search.confirmation(locked['winner']) if locked else (search.initial(n) if historical else search.seed(n))
    probe=max(expected)
    probes=[0,probe]
    scores={}
    require(order==[m for w in waves for m in w['order']],'Inconsistent order across rounds.')
    for wave,w in enumerate(waves,1):
        require((expected or probes) and w['masks']==expected and w['probes']==probes,
                'Unexpected adaptive candidates or witness probes.')
        pending=set(expected)
        results={}
        for i in w['order']:
            require(type(i) is int and i in pending and next_job(pending,results)==i,'Wrong search order.')
            pending.remove(i)
            scores[i]=tuple(errors(parsed['a'+str(i)][k]) for k in SYSTEMS)
            results[i]=scores[i][1]
        require(not pending,'Search did not finish.')
        schedule=search.expand if historical else search.replay_v14 if v14 else search.advance
        expected=[] if legacy or locked or not expected else schedule(
            sites,builds,scores,parsed['t'+str(probe)]['qnx'],wave)
        probes=[]
        if not expected and not legacy and not locked:
            winner=search.pick(sites,builds,scores)
            if winner and winner!=probe:
                probes=[winner]
                probe=winner
    require(not expected and not probes,'Missing adaptive wave or final trace.')
    for sys in SYSTEMS:
        for i in {m for w in waves for m in w['probes']}:
            for clean,dbg in zip(parsed['a'+str(i)][sys],parsed['t'+str(i)][sys]):
                require(dict(dbg,events=[])==clean,'Instrumentation changed a result.')
            for a,z in zip(parsed['t0'][sys],parsed['t'+str(i)][sys]):
                def signature(e):return [e[:3]+e[4:] for e in e]
                require(signature(a['events'])==signature(z['events']),'Trace paths, errno or consumed extents differ.')
                for site,hit,before,after,length,err in z['events']:
                    if not hit or not i>>site&1:
                        require(before==after,'Unexpected conversion path.')
    return dict(build=build,io=io,rows=rows,files=files,sites=sites,builds=builds,order=order,parsed=parsed,
                probe=probe,legacy=legacy,historical=historical,v14=v14,engine=measured,overlap=overlap,waves=waves)


def decide(data,locked=None):
    sites,parsed,order,builds=data['sites'],data['parsed'],data['order'],data['builds']
    n=len(sites)
    table=[]
    lookup={}
    for i in order:
        name='a'+str(i)
        failures={sys:errors(parsed[name][sys]) for sys in SYSTEMS}
        ids=selected(n,i)
        cost=[len(ids),len(set(sites[j]['path'] for j in ids)),builds[name]['patch_bytes'],i]
        entry=dict(mask=i,sites=ids,cost=cost,errors=failures,
                   verdict='REJECT' if any(failures.values()) else 'MATCH')
        table.append(entry)
        lookup[i]=entry
    original=lookup[0]['errors']
    for item in table:
        item['fixed']=sorted(set(original['qnx'])-set(item['errors']['qnx']))
        item['regressed']=sorted(set(item['errors']['qnx'])-set(original['qnx']))
    good=[x for x in table if x['verdict']=='MATCH']
    chosen=min(good,key=lambda e:e['cost'])['mask'] if good else None
    proof=[]
    status='REVIEW'
    reason='Investigate the Linux baseline and reference.'
    ambiguous=any(f['header_references'] or any(s['decision']!='TRIAL' for s in f['sites']) for f in data['files'])
    if not original['linux']:
        if locked:
            chosen=locked['winner']
            if lookup[chosen]['verdict']!='MATCH':
                status,reason='REJECT','The locked patch failed confirmation.'
            elif not original['qnx']:
                reason='Confirmation did not reproduce a baseline discrepancy.'
            else:
                status,reason='ACCEPT','Independent cases passed on both systems with unchanged production builds.'
        elif chosen==0:
            status,reason='KEEP','The unchanged application met this contract.'
        elif chosen is None:
            status,reason='REJECT','No tested variant met the contract on both systems.'
        else:
            status,reason='PROPOSED','Lock this candidate. Confirm on separate, independently checked cases.'
        if chosen and status in ('PROPOSED','ACCEPT'):
            if ambiguous:
                status,reason='REVIEW','Resolve remaining call or header ambiguities before approving changes.'
            probe=data['probe']
            for j in selected(n,chosen):
                undo=chosen^(1<<j)
                wrong=lookup.get(undo,{}).get('errors',{}).get('qnx',[])
                live=[]
                for k,row in enumerate(parsed['t'+str(probe)]['qnx'],1):
                    if any(e[0]==j and e[1] and e[2]!=e[3] for e in row['events']):live.append(k)
                witness=sorted(set(live)&set(wrong))
                proof.append(dict(site=j,without=undo,changes=live,wrong_without=wrong,witness=witness))
                if not witness and not (locked and data.get('legacy') and live):
                    status,reason='REVIEW','Missing a changed target conversion or clean removal witness.'
    decision=dict(schema=1,status=status,reason=reason,winner=chosen,table=table,proof=proof,
                scope=('confirmation' if locked else 'exhaustive on search cases' if n<=4 else 'bounded search'),
                calls=n,inputs=len(data['rows']))

    if not data.get('legacy'):
        if locked and status=='ACCEPT' and data['overlap']['coverage']!='complete real fields':
            decision.update(status='REVIEW',reason='Unclassified input. Verify the numeric independence contract.')
        if not locked and chosen is None and len(order)<1<<n and status=='REJECT':
            decision.update(status='REVIEW',reason='Bounded search ended without a match. Other subsets remain untested.')
        decision.update(schema=2,overlap=data['overlap'],trace=data['probe'],waves=len(data['waves']),
                        explored=len(order),space=1<<n,unmeasured=(1<<n)-len(order),
                        scope=('confirmation with individual deletions' if locked else
                               'exhaustive on search cases' if len(order)==1<<n else 'bounded search'))
    return decision
