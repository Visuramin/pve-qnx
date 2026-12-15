"""Fixed ST1 data, intentionally near but on both sides of integer decision limits."""
from fractions import Fraction
from hashlib import sha256
import json,struct,sys
from pathlib import Path
def dump(p,x):
    p.write_text(json.dumps(x,indent=2,sort_keys=True)+'\n')
def oracle(x):
    e=x.numerator.bit_length()-x.denominator.bit_length()
    if x<2**e:e-=1
    q,r=divmod(x.numerator<<(52-e),x.denominator)
    q+=2*r>x.denominator or (2*r==x.denominator and q%2)
    return ((e+1022)<<52)+q
def freeze(path):
    path.mkdir()
    keys=[set() for _ in range(5)]
    for phase,n,base in [('choose',36,1000),('verify',72,31000),('relay',96,62000)]:
        out=[]
        for i in range(n+16):
            rand=int(sha256(f'ST1-20261215/{phase}/{i}'.encode()).hexdigest(),16)
            t=base+300*i+rand%287
            op=['<=','>='][i%2]
            k=t.bit_length()-1
            if i<n:
                order=17+(rand>>12)%5
                scale=10**(order-len(str(t)))
                step=Fraction(1,1<<(52-k))
                delta=[-7,3,4,-5,5,-4,-3,7][(i//2)%8]
                a=round((Fraction(t)+step*delta/8)*scale)
                text=str(a//scale)+'.'+str(a%scale).zfill(len(str(scale))-1)
                group='edge'
            elif i<n+8:
                text=str(t-1 if i%4<2 else t+1)+'.0'
                group='control'
            else:
                text=str(t)+['+','*','+(','/',')','+.', '*(', '+)'][i-n-8]
                group='invalid'
            row=dict(id=i,literal=text,limit=t,op=op,kind=group)
            obs=[text,t]
            if group!='invalid':
                v=Fraction(text)
                b=oracle(v)
                x=struct.unpack('>d',b.to_bytes(8,'big'))[0]
                row.update(word=f'{b:016x}',digits=str(round(v)),decision=int(x>=t if op=='>=' else x<=t))
                obs.extend([v,b,(text,op,t)])
            for r,key in enumerate(obs):
                assert key not in keys[r]
                keys[r].add(key)
            out.append(row)
        dump(path/(phase+'.json'),out)
    dump(path/'manifest.json',{f.name:sha256(f.read_bytes()).hexdigest() for f in sorted(path.glob('*.json'))})
if __name__=='__main__':freeze(Path(sys.argv[1]))
