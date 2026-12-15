"""Offline verification for the recorded TinyExpr study. No compiler or SDK needed."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from decimal import Decimal
from fractions import Fraction

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from generate import freeze
PIN = "59882a818cf35165508d458b1028b219e42abe035049438639938d54c0022f8d"


def need(ok,why):
    if not ok:
        raise ValueError(why)


def validate_reference(row):
    if row['kind']=='invalid':
        return
    v=Fraction(Decimal(row['literal']))
    w=int(row['word'],16)
    def rational(n):
        return Fraction.from_float(struct.unpack('>d',n.to_bytes(8,'big'))[0])
    # Nearest integer boundary inputs stay well inside positive normal binary64.
    best=min((w-1,w,w+1),key=lambda u:(abs(rational(u)-v),u%2))
    need(best==w and abs(v-round(v))<Fraction(1,1000),'Unexpected decimal or rounding.')
    need(str(round(v))==row['digits'] and 1000 <= int(row['digits']) < 100000,'Wrong text.')
    expected=rational(w)>=row['limit'] if row['op']=='>=' else rational(w)<=row['limit']
    need(row['decision']==int(expected),'Wrong reference comparison.')


def check(path):
    raw=path.read_bytes().replace(b'\r\n',b'\n')
    need(hashlib.sha256(raw).hexdigest()==PIN,'Measurement file changed. Use the matching checkout.')
    rec=json.loads(raw)
    for name,expected in rec['code'].items():
        data=(HERE.parents[1]/name).read_bytes().replace(b'\r\n',b'\n')
        need(hashlib.sha256(data).hexdigest()==expected,'Source mismatch in '+name)
    result={}
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'cohorts'
        freeze(p)
        for stage in ('choose','verify','relay'):
            src=(p/(stage+'.json')).read_bytes().replace(b'\r\n',b'\n')
            need(hashlib.sha256(src).hexdigest()==rec['cases'][stage],'Input set changed.')
            rows=json.loads(src)
            for r in rows:
                validate_reference(r)
            result[stage]=rows
            for platform in ('linux','qnx'):
                data=rec['observations'][stage][platform]
                arms='an' if stage=='relay' else 'abcmn'
                need(set(data)==set(arms),'Missing variant.')
                for a in arms:
                    samples=data[a]
                    need(len(samples)==len(rows),'Incomplete sample.')
                    counts=dict(word=0,text=0,hidden=0,false_positive=0,false_negative=0,
                                rows=len(rows),controls=0,invalid=0)
                    for row,got in zip(rows,samples):
                        w,t,decision=got
                        if row['kind']=='invalid':
                            need(got==data['a'][row['id']] and decision is None and
                                 w.startswith('ERR ') and t=='Error at position '+w[4:],
                                 'Wrong parse error.')
                            counts['invalid']+=1
                            continue
                        actual=struct.unpack('>d',bytes.fromhex(w))[0]
                        pred=actual>=row['limit'] if row['op']=='>=' else actual<=row['limit']
                        need(decision==int(pred),'Word and ordinary expression disagree.')
                        bad_word=w!=row['word']
                        bad_text=t!=row['digits']
                        counts['word']+=bad_word
                        counts['text']+=bad_text
                        counts['hidden']+=bad_word and not bad_text
                        counts['false_positive']+=decision>row['decision']
                        counts['false_negative']+=decision<row['decision']
                        counts['controls']+=row['kind']=='control' and (bad_word or bad_text or decision!=row['decision'])
                    need(counts==rec['counts'][stage][platform+'/'+a],'Incorrect total.')
                    if a=='n':
                        need(not any(counts[k] for k in ('word','text','false_positive','false_negative','controls')),
                             'Recorded proposal does not pass.')
                    if a=='m':
                        need(samples==data['n'],'Manual control differs.')
                if stage=='relay' and platform=='qnx':
                    for a in arms:
                        need(rec['receiver'][a]==[[i,w if flag is not None else '0'*16,
                                                  flag if flag is not None else -1]
                                                for i,(w,t,flag) in enumerate(data[a])],
                             'Receiver ID, word or decision differs.')
    return rec,result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--row',type=int,default=1,help='Zero-based case within the selected set.')
    parser.add_argument('--set',choices=['choose','verify','relay'],default='verify')
    parser.add_argument('--out',type=Path,help='Write a new offline comparison in HTML.')
    args=parser.parse_args()
    try:
        rec,inputs=check(HERE/'record.json')
        rows=inputs[args.set]
        need(0<=args.row<len(rows),f'Choose a row from 0 to {len(rows)-1}.')
        r=rows[args.row]
        print('Recorded TinyExpr study | offline replay | no guest or new approval')
        print(args.set,args.row,r['literal'], r['op']+' '+str(r['limit']) if r['kind']!='invalid' else 'invalid')
        if args.set=='relay':
            print('Linux shows the calculator expression only. QNX also verified the receiver reply.')
        for sysname in ('linux','qnx'):
            for a,title in [('a','Original'),('n','Span edit')]:
                w,t,d=rec['observations'][args.set][sysname][a][args.row]
                print(sysname,title,'|',w,'|',t,'|',d if d is not None else 'invalid')
        for stage in inputs:
            x=rec['counts'][stage]['qnx/a']
            y=rec['counts'][stage]['qnx/n']
            print(stage,'| QNX edge decisions wrong',
                  x['false_negative']+x['false_positive'],'->',y['false_negative']+y['false_positive'],
                  'of',x['rows']-16)
        if args.out:
            body=(HERE/'compare.html').read_text(encoding='utf8')
            values=json.dumps([inputs,rec['observations'],args.set,args.row],separators=(',',':')).replace('<','\\u003c')
            with args.out.open('x',encoding='utf8') as f:
                f.write(body.replace('/*ROWS*/null',values))
            print('Open',args.out)
    except FileExistsError:
        parser.exit(2,'The file already exists. Use a new output filename.\n')
    except (OSError,ValueError,KeyError,IndexError) as exc:
        parser.exit(2,'Review needed: '+str(exc)+'\n')


if __name__=='__main__':
    main()
