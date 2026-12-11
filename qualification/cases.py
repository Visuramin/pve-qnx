"""Boundary inputs are distinct from decimal calibration. Raw token and expected prefix are explicit."""
from decimal import Decimal, localcontext
from fractions import Fraction
import math, random, struct

def word(token):
    """Exact nearest-even binary64, including signed zero, subnormal and overflow."""
    n=Fraction(token); sign=(1<<63) if token.strip().startswith("-") else 0
    if not n: return sign
    a,b=abs(n.numerator),n.denominator
    e=a.bit_length()-b.bit_length()
    if (a < (b<<e)) if e>=0 else ((a<<-e)<b): e-=1
    if e>1023: return sign|0x7ff0000000000000
    shift=52-max(e,-1022); den=b<<max(0,-shift)
    m,r=divmod(a<<max(0,shift),den)
    m+=2*r>den or (2*r==den and m%2==1)
    if e< -1022:return sign|m
    if m==1<<53:e+=1;m>>=1
    return sign|((e+1023)<<52)|(m-(1<<52))

def floatword(s):return int.from_bytes(struct.pack(">d",float(s)),"big")

def edges(seed=None):
    rows=[]
    def dec(group,s):rows.append((group,s,s,"exact"))
    with localcontext() as ctx:
        ctx.prec=1500
        for exponent in [-1075,-1074,-1023,-1022,-60,0,53,1023]:
            step=Decimal(2)**max(exponent-52,-1074)
            middle=Decimal(2)**exponent+step/2 if exponent>=-1022 else Decimal(2)**exponent
            for delta in (-1,0,1):
                s=format(middle+delta*step/Decimal(10)**12,"e")
                for prefix in ("","-"):dec("binary boundary",prefix+s)
        largest=(Decimal(2)-Decimal(2)**-52)*Decimal(2)**1023
        for d in (-1,0,1):dec("overflow midpoint",format(largest+Decimal(2)**970+d,"f"))
    for s in ["-0","+0","-0.000e-70","4e-324","5e-324","1e-999","-1e+999","0.1"," +384.941","-.50","+2.","1.00000000000000011102230246251565404236316680908203125","1e308"]:
        dec("lexical or range",s)
    for text,prefix in [("12.5tail","12.5"),("1e+","1"),("  -0,5","  -0"),("+",""),("abc",""),(".",""),("0x1.8p+1","0x1.8p+1"),("inf","inf"),("-INFINITY","-INFINITY"),("nan","nan")]:
        rows.append(("native grammar",text,prefix,"native" if not prefix or "x" in prefix or prefix.lower() in ("inf","-infinity","nan") else "exact"))
    for count in (79,81,300,799,801,1502):
        s="1."+"2345678901"*(count//10)+"2"*(count%10)
        rows.append(("length bound",s,s,"exact" if count+1<=800 else "native"))
    if seed is not None:
        rng=random.Random("binary-range-"+seed)
        for i in range(48):
            digits=rng.choice((2,17,60,200,740))
            coefficient=str(rng.randrange(1,10))+''.join(str(rng.randrange(10)) for _ in range(digits-1))
            dec("seeded range",("-" if i%2 else "")+coefficient[0]+"."+coefficient[1:]+"e"+str(rng.randint(-330,311)))
    return rows

def config_rows(seed):
    rng=random.Random("toml-"+seed)
    values=["384.941","0.1","+1_234.125","-0.0","1.0e+6"]
    values += [f"{rng.randrange(1,100000)}.{rng.randrange(10**9):09d}" for _ in range(64)]
    return values
