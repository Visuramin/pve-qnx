"""Optional Linux audit with system MPFR. Run from the source root as a module."""
import argparse,ctypes as ct,ctypes.util,json,random,subprocess,tempfile
from pathlib import Path
from .cases import word,edges
class Number(ct.Structure):
    _fields_=[("prec",ct.c_long),("sign",ct.c_int),("exp",ct.c_long),("limbs",ct.POINTER(ct.c_ulong))]

def run(seed,count):
    lib=ct.CDLL(ctypes.util.find_library("mpfr") or "libmpfr.so.6")
    ptr=ct.POINTER(Number)
    for n,args,r in [("mpfr_init2",[ptr,ct.c_long],None),("mpfr_clear",[ptr],None),
                     ("mpfr_set_str",[ptr,ct.c_char_p,ct.c_int,ct.c_int],ct.c_int),("mpfr_get_d",[ptr,ct.c_int],ct.c_double),
                     ("mpfr_get_version",[],ct.c_char_p)]:
        f=getattr(lib,n);f.argtypes=args;f.restype=r
    rng=random.Random(seed);q=Path(__file__).resolve().parent
    strings=[s for _,s,p,policy in edges() if s==p and policy=="exact"]
    for i in range(count):
        size=rng.choice([1,8,17,32,80,160,700])
        mant=str(rng.randrange(1,10))+"."+''.join(str(rng.randrange(10)) for _ in range(size))
        strings.append(("-" if i%2 else "")+mant+"e"+str(rng.randint(-350,330)))
    number=Number();lib.mpfr_init2(ct.byref(number),16384)
    errors=[];import struct
    try:
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);driver=d/"wrap.c";so=d/"wrap.so"
            driver.write_text('#include "exact.h"\nuint64_t convert(const char *s){double v=pve_exact(s,NULL);uint64_t w;memcpy(&w,&v,8);return w;}\n')
            subprocess.run(["clang-17","-std=c11","-O2","-fPIC","-shared","-I"+str(q),str(driver),"-lm","-o",str(so)],check=True)
            wrapper=ct.CDLL(str(so));wrapper.convert.argtypes=[ct.c_char_p];wrapper.convert.restype=ct.c_uint64
            for s in strings:
                token=s.strip().encode()
                if lib.mpfr_set_str(ct.byref(number),token,10,0)!=0:raise ValueError("MPFR input")
                ref=int.from_bytes(struct.pack(">d",lib.mpfr_get_d(ct.byref(number),0)),"big")
                if ref!=word(s) or wrapper.convert(s.encode())!=ref: errors.append(s)
    finally:lib.mpfr_clear(ct.byref(number))
    report={"seed":seed,"random_cases":count,"total":len(strings),"mpfr":lib.mpfr_get_version().decode(),"precision":16384,
            "platform":"Linux","mismatches":len(errors),"first_mismatch":next(iter(errors),None)}
    print(json.dumps(report,indent=2));return bool(errors)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--seed",default="release-rc3")
    p.add_argument("--count",type=int,default=4096);a=p.parse_args()
    raise SystemExit(run(a.seed,a.count))
