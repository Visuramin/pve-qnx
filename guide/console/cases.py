"""Generate frozen decimal transcript pairs without executing the tested reader."""
import argparse
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import random
import struct

def build(kind,stage,seed,known=None):
    n=24 if stage==0 else 48
    rng=random.Random(seed)
    y=kind=='yajl'
    tail="memory leaks:\t0\n" if y else 'Type some JSON > '
    rows=[]
    for i in range(n):
        with localcontext() as ctx:
            ctx.prec=120
            # Exercise the two sides of binary and decimal rounding boundaries.
            if known:
                line=known['display'][i]['input']
            else:
                a=Decimal(2*rng.randrange(1<<52,1<<53)+1)/(1<<rng.randrange(16,21))
                b=str(rng.randrange(10**12,10**13))+'e+'+str(rng.randrange(10,52))
                if y:
                    half=Decimal(rng.randrange(100000,900000))+Decimal('0.5')
                    b=format(half+Decimal((-1)**i)/(1<<rng.randrange(34,42)),'f')
                pair=['-'*(i%2)+format(a,'f'),'-'*int(i%3==0)+b]
                if i%2:pair.reverse()
                line='['+','.join(pair)+']'
        values=[float(Fraction(x)) for x in line[1:-1].split(',')]
        words=[struct.pack('>d',v).hex() for v in values]
        if y:
            text="array open '['\n"+''.join('double: %.6g\n'%v for v in values)+"array close ']'\n"
        else:
            text=tail+"JSON Array of 2 elements:\n"+''.join('  JSON Real: %.6f\n'%v for v in values)
        rows.append(dict(input=line,stdout=text,words=words))
    neg=[]
    for i in range(8):
        k=str(10+stage*10+i)
        if y:
            source='['+k+(',}' if stage else ',]')
            msg="parse error: unallowed token at this point in JSON text\n"
            txt="array open '['\ninteger: "+k+'\n'+tail
        else:
            source='['+k+(',}' if stage else ',]')
            msg="json error on line 1: unexpected token near '"+source[-1]+"'\n"
            txt=tail+tail
        neg.append(dict(input=source,stdout=txt,stderr=msg,exit=0))
    return dict(policy='terminal6-v1',argv=['-m'] if y else [],rows=rows,tail=tail,negative=neg)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=['yajl','jansson'])
    p.add_argument('out',type=Path)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--known',type=Path,help='Optional historic wide01 and wide02 directory')
    a=p.parse_args()
    a.out.mkdir()
    seal={}
    for stage,phase in enumerate(['select','confirm']):
        known=json.loads((a.known/('wide0'+str(stage+1))/'data.json').read_bytes()) if a.known else None
        data=build(a.kind,stage,a.seed+stage,known)
        payload=(json.dumps(data,indent=2,sort_keys=True)+'\n').encode()
        (a.out/(phase+'.json')).write_bytes(payload)
        seal[phase]=hashlib.sha256(payload).hexdigest()
    print(json.dumps(seal))
