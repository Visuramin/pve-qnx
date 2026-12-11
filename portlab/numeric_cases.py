"""Public data, a fixed selection set, and fresh tests of the selected code."""
from decimal import Decimal,localcontext
from fractions import Fraction
import hashlib,json,random,struct
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]/"decimal"
def midpoint_values(exponents):
    with localcontext() as ctx:
        ctx.prec=160
        for exponent in exponents:
            base=Decimal(2)**exponent
            unit=Decimal(2)**(exponent-52)
            for index in (0,1):
                middle=base+(Decimal(index)+Decimal("0.5"))*unit
                for delta in (-1,0,1):
                    yield format(middle+delta*Decimal(10)**(-67),"f")

def selection():
    values=["0","-0","1","-1","0.1","-0.1","123.456","1.2345678901234567","9007199254740993",
            "1e-12","-1.25e+18","2.2250738585072014","10000000000000003","123456789.987654321"]
    rng=random.Random(8163)
    values += [f"{rng.randrange(1,10**16)}e-{rng.randrange(1,20)}" for _ in range(72)]
    return values+list(midpoint_values([-2,0,2,9]))

def cases(seed):
    events=json.loads((HERE/"catalog.json").read_bytes())["events"]
    rows=[("selection",s) for s in selection()]
    rows += [("catalog",v) for event in events for v in event["values"]]
    rng=random.Random(seed)
    rows += [("holdout",f"{'-' if i%2 else ''}{rng.randrange(1,10**16)}e-{rng.randrange(0,23)}") for i in range(128)]
    rows += [("holdout",s) for s in midpoint_values([-4,-1,3,7])]
    return rows

def bits_of(token):
    """Round an exact rational to binary64 using integer division and ties to even."""
    num=Fraction(token)
    sign=(1<<63) if token.startswith("-") else 0
    if not num:return sign
    n,d=abs(num.numerator),num.denominator
    e=n.bit_length()-d.bit_length()
    if (n < (d<<e)) if e>=0 else ((n<<-e)<d):e-=1
    if not -1022<=e<=1023:raise ValueError("Oracle expects normal finite numbers")
    shift=52-e
    q,rem=divmod(n<<max(0,shift),d<<max(0,-shift))
    denominator=d<<max(0,-shift)
    if rem*2>denominator or (rem*2==denominator and q%2):q+=1
    if q==1<<53:q>>=1;e+=1
    return sign+((e+1023)<<52)+q-(1<<52)

def write_header(rows,directory):
    data=["#include <stdint.h>","static const struct sample { const char *text; uint64_t bits; } samples[]={"]
    for _,s in rows:
        bits=bits_of(s)
        if int.from_bytes(struct.pack(">d",float(s)),"big")!=bits:raise ValueError("reference disagreement")
        data.append("    {"+json.dumps(s)+",UINT64_C(0x%016x)},"%bits)
    data+=["};","#define COUNT ((unsigned)(sizeof(samples)/sizeof(samples[0])))"]
    (directory/"samples.h").write_text("\n".join(data)+"\n")
