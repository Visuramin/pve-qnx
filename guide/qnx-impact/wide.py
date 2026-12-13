"""A separate two-scale display corpus. Generate before the first wide search."""
from pathlib import Path
import hashlib
import secrets
import sys
from random import Random
import reserve


def main():
    root = Path(sys.argv[1])
    root.mkdir()
    manifest = {}
    for key,n in [('selection',24),('reserve',48),('alternate',48)]:
        seed=secrets.token_hex(24)
        rng=Random(seed+'-large')
        data=reserve.generate(seed,n)
        for i,row in enumerate(data['display']):
            # Pair one ordinary-scale midpoint with a value whose expansion
            # cannot fit in a short decimal coefficient at fixed precision.
            original=row['input'][1:-1].split(',')
            smaller=min(original,key=lambda s:abs(reserve.Fraction(s)))
            large=('-' if rng.getrandbits(1) else '')+str(rng.randrange(10**12,10**13))
            large+='e+'+str(rng.randrange(10,52))
            vals=[smaller,large] if i%2 else [large,smaller]
            row.update(input='['+','.join(vals)+']',printed=[reserve.fixed(a) for a in vals],
                       words=[f'{reserve.word(a):016x}' for a in vals])
        manifest[key]=reserve.store(root/(key+'.json'),data)
    manifest['generator']=hashlib.sha256(Path(reserve.__file__).read_bytes()).hexdigest()
    manifest['scale_extension']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    print(reserve.store(root/'sealed.json',manifest))


if __name__=='__main__':
    main()
