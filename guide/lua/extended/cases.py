"""Registered workloads and independent host oracles for Lua decimal output."""
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from guide.lua.fixed import qualify as old

PLAN=json.loads(Path(__file__).with_name("plan.json").read_bytes())
check=old.check


def series():
    for spec in PLAN["known"]:
        yield "known",spec["bits"],"%+f",spec["text"]
    for i,family in enumerate("feEgG"):
        for precision in range(100):
            buf=sha256(f"{PLAN['seed']}/{family}/{precision}".encode()).digest()
            raw=int.from_bytes(buf[:8],"big")
            k=int.from_bytes(buf[8:10],"big")
            e=(k%2047,1075+k%60,1000+k%45,k%68,1700+k%347)[precision%5]
            word=f"{(raw&0x800fffffffffffff)|(e<<52):016x}"
            flags=PLAN["flags"][(precision+3*i)%len(PLAN["flags"])]
            width=PLAN["width"][(precision+5*i)%len(PLAN["width"])]
            yield "holdout",word,f"%{flags}{width or ''}.{precision}{family}",""
    for word in PLAN["boundary_words"]:
        for form in PLAN["boundary_forms"]:
            yield "boundary",word,form,""
    for word in (s["bits"] for s in PLAN["known"]):
        for form in PLAN["native_forms"]:
            yield "hex_control",word,form,""
    for word in PLAN["nonfinite"]:
        for form in PLAN["nonfinite_forms"]:
            yield "nonfinite",word,form,""
    for form in PLAN["invalid"]:
        yield "invalid","3ff0000000000000",form,""


def probe():
    rows="".join("  {"+",".join(json.dumps(s) for s in (bits,fmt,token))+"},\n"
                 for _,bits,fmt,token in series())
    return old.probe()+("""local extra11 = {
"""+rows+"""}
for i,row in ipairs(extra11) do
  local bytes=row[1]:gsub("..",function(h) return string.char(tonumber(h,16)) end)
  local n = row[3] ~= "" and assert(tonumber(row[3])) or string.unpack(">d",bytes)
  local seen=string.pack(">d",n):gsub(".",function(c) return string.format("%02x",string.byte(c)) end)
  local calls = 0
  local function read() calls=calls+1 return n end
  local ok,text=pcall(string.format,row[2],read())
  print(i,seen,row[2],calls,ok and #text or -1,ok and ("["..text.."]") or "error")
end
""").encode()


def exact(word):
    return Decimal.from_float(struct.unpack(">d",bytes.fromhex(word))[0])


def oracle(word,form):
    """Round the exact Decimal independently, then verify with Python float formatting."""
    flags,width,digits,family=re.fullmatch(r"%([-+ #0]*)([1-9]\d?)?(?:\.(\d{0,2}))?([feEgG])",form).groups()
    p=6 if digits is None else int(digits or "0")
    x=exact(word)
    check(x.is_finite(),"Decimal output requires a finite input")
    sign="-" if x.is_signed() else "+" if "+" in flags else " " if " " in flags else ""
    with localcontext() as ctx:
        ctx.prec=1400
        ctx.rounding=ROUND_HALF_EVEN
        x=x.copy_abs()
        g=family in "gG"
        exponent=x.adjusted() if x else 0
        if g: p=max(1,p)
        place=-p if family=="f" else exponent-p+int(g)
        rounded=x.quantize(Decimal(1).scaleb(place))
        e=rounded.adjusted() if rounded else 0
        scientific=family in "eE" or (g and (e < -4 or e>=p))
        fractional=p-int(g) if scientific else p-e-1 if g else p
        result=format(rounded.scaleb(-e) if scientific else rounded,f".{fractional}f")
        if g and "#" not in flags and "." in result:
            result=result.rstrip("0").rstrip(".")
        if "#" in flags and "." not in result:
            result+="."
        if scientific:
            result+=("E" if family.isupper() else "e")+f"{e:+03d}"
    padding=max(0,int(width or "0")-len(result)-len(sign))
    if "-" in flags: answer=sign+result+" "*padding
    elif "0" in flags: answer=sign+"0"*padding+result
    else: answer=" "*padding+sign+result
    check(answer==form % struct.unpack(">d",bytes.fromhex(word))[0],"Independent decimal oracles disagree")
    return answer


def equivalent_hex(word,output):
    """Default precision %a/A can have different but exactly equivalent normalizations."""
    m=re.fullmatch(r"(-?)0[xX]([a-fA-F0-9]+)(?:\.([a-fA-F0-9]*))?[pP]([+-]?\d{1,4})",output)
    if not m: return False
    sign,start,end,power=m.groups()
    end=end or ""
    value=Fraction(int(start+end,16),16**len(end))*Fraction(2)**int(power)
    expected=exact(word)
    return bool(sign)==expected.is_signed() and value==Fraction(expected.copy_abs())
