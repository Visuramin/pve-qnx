"""Offline inspection of a recorded Jansson round trip. No compilation or export."""
from pathlib import Path
import sys
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from portlab.field import require,read
from portlab.target import digest
from portlab.contract import typed,word,separation
from portlab.discovery_io import parse,protocol


def score(data):
    raw=data['observed']
    rows=data['rows']
    rule=data['io']
    require(raw['identity.txt']=='QNX 8.0.0 x86pc\n','Unknown guest.')
    driver,inputs=protocol(rule,rows)
    decision=data['decision']
    require(len(data['sites'])==1 and decision['winner']==1,'Expected a single-site study.')
    result={}
    for system in ('linux','qnx'):
        arms={}
        for label in ('a0','a1','t0','t1'):
            proof=data['runs'][label][system]
            payload=raw[system+'-'+label+'.txt'].encode()
            require(proof['stdout_and_stderr']==digest(payload) and proof['input']==digest(inputs)
                    and proof['driver']==digest(driver) and proof['batch_exit']==0,'Stream receipt mismatch.')
            arms[label]=parse(payload,rule,rows,1,label.startswith('t'))
        for j in ('0','1'):
            require(arms['a'+j]==[dict(r,events=[]) for r in arms['t'+j]],'Probe altered output.')
        for entry in decision['table']:
            trial=arms['a'+str(entry['mask'])]
            failed=[i+1 for i,r in enumerate(trial) if not r['correct']]
            require(failed==entry['errors'][system],'Recorded score mismatch.')
        valid=[i for i,row in enumerate(rows) if not row.get('exit')]
        negative=[i for i,row in enumerate(rows) if row.get('exit')]
        require(valid and negative and all(r['correct'] for r in arms['a1']),'Trial lost a case.')
        def numbers(text):
            tokens=[]
            typed(text,tokens)
            return [word(t) for t in tokens]
        def summary(key):
            wrong=total=0
            for i in valid:
                a=numbers(rows[i]['input'])
                b=numbers(arms[key][i]['stdout'])
                require(len(a)==len(b),'Field count changed.')
                total+=len(a)
                wrong+=sum(x!=y for x,y in zip(a,b))
            return dict(valid_ok=sum(arms[key][i]['correct'] for i in valid),
                        rejected_ok=sum(arms[key][i]['correct'] for i in negative),fields=total,wrong_fields=wrong)
        result[system]=dict(valid=len(valid),negative=len(negative),original=summary('a0'),edited=summary('a1'))
        if system=='qnx':
            witness=[i+1 for i in valid if not arms['a0'][i]['correct'] and
                    any(hit and a!=b for _,hit,a,b,*_ in arms['t1'][i]['events'])]
            require(witness and witness==decision['proof'][0]['witness'],'Deletion witness mismatch.')
            result[system]['first_failure']=witness[0]
    return result


def review(root):
    first,last=[read(root/(x+'.json')) for x in ('selection','confirmation')]
    require(last['decision']['selection']==first['seal'] and first['decision']['status']=='PROPOSED' and
            last['decision']['status']=='ACCEPT','Mismatched phases.')
    require(first['build']==last['build'] and first['sites']==last['sites'],'Source changed.')
    for name,arms in first['runs'].items():
        for system,arm in arms.items():
            require(last['runs'][name][system]['binary']==arm['binary'],'Binary changed.')
    overlap=separation('json-tree',first['rows'],last['rows'])
    require(overlap==last['decision']['overlap'] and overlap['coverage']=='complete real fields','Unresolved overlap.')
    return dict(schema=1,status='OFFLINE_RECHECK',origin='Recorded streams only',approval_issued=False,
                usable_for_export=False,site=first['sites'][0],selection=score(first),confirmation=score(last))


if __name__=='__main__':
    print(json.dumps(review(Path(__file__).resolve().parent),indent=2))
