"""Freeze two decimal workloads. This generator never reads program outputs."""
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from hashlib import sha256
from struct import pack
import sys, json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from qualification.cases import word


def binary(text):
    rational = Fraction(Decimal(text))
    expected = -0.0 if not rational and text.startswith("-") else float(rational)
    result = pack(">d", expected).hex()
    if result != f"{word(text):016x}":
        raise ValueError("Independent oracles disagree for " + text)
    return result


def token(channel, index):
    value = int.from_bytes(sha256(f"pve-10/{channel}/{index}".encode()).digest()[:8], "big")
    places = 3 + index % 9
    digits = str(1 + value % 99999999999999).zfill(places + 1)
    return ("-" if value & 1 else "") + digits[:-places] + "." + digits[-places:]


def pair(left, right, group):
    a, b = Decimal(left), Decimal(right)
    trend = "UP" if b > a else "DOWN" if b < a else "EVEN"
    return dict(group=group, input=f"{left},{right}",
                expected=f"{trend} {binary(left)} {binary(right)}")


def contracts():
    exact = [pair(a,b,"control") for a,b in [
        ("1.25","1.25"),("2","4"),("-0.0","0.0"),("7.5","2.25"),
        ("-4.25","-4.5"),("2.0","-2.0"),("8.125","8.25"),("-1","1")]]
    holdout = [pair(token("start",i),token("finish",i),"holdout") for i in range(96)]
    bad = [dict(group="invalid", input=x,expected="INVALID") for x in
           ("1,",",2","3","bad,2","1,z","1,2x","2,3,4","nan,2","4,inf","1e999,1","4,-1e999","1e+,2")]
    def spec(title, source, ids, rows):
        return dict(title=title,source_sha256=sha256(source.read_bytes()).hexdigest(),
                    selected=ids,defines=[],rows=rows)
    source=HERE/"pairs.c"
    yield "pairs",spec("Paired readings", source,[1,2],exact+holdout+bad)
    yield "partial",spec("First column only", source,[1],exact+holdout+bad)
    yield "exact",spec("Exact controls", source,[1,2],exact+bad)
    readings=[]
    for i in range(48):
        text=token("offset",i)
        value=Decimal(text)
        status="LOW" if value<Decimal("-384.941") else "HIGH" if value>Decimal("384.941") else "IN"
        readings.append(dict(group="holdout",input=text+" mm",
                             expected=f"{status} {binary(text)} {len(text)} 0"))
    yield "offsets",spec("New offsets", HERE.parent/"reading/reading.c", [1],readings)


if __name__ == "__main__":
    out=Path(sys.argv[1])
    out.mkdir()
    for name, spec in contracts():
        (out/(name+".json")).write_bytes((json.dumps(spec,indent=2)+"\n").encode())
