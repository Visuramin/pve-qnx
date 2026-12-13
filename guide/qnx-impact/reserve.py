"""Produce an independent sealed corpus before building any candidates."""
from pathlib import Path
from decimal import Decimal, localcontext
from fractions import Fraction
from random import Random
from hashlib import sha256
import json
import secrets
import sys


def store(file, obj):
    data = (json.dumps(obj, sort_keys=True, indent=2)+'\n').encode()
    with file.open('xb') as stream:
        stream.write(data)
    return sha256(data).hexdigest()


def word(text):
    # Exact integer root by binary search on ordered normal positive words.
    x = abs(Fraction(text))
    def value(j):
        e = ((j >> 52) & 2047) - 1075
        m = (j & ((1 << 52)-1)) + (1 << 52)
        return Fraction(m << max(e, 0), 1 << max(-e, 0))
    lo, hi = 1 << 52, 0x7fefffffffffffff
    assert value(lo) < x < value(hi)
    while hi-lo > 1:
        mid = (lo+hi)//2
        if value(mid) > x:
            hi = mid
        else:
            lo = mid
    gap = 2*x - value(lo) - value(hi)
    w = hi if gap > 0 or gap == 0 and lo % 2 else lo
    return w | ((1 << 63) if text[0] == '-' else 0)


def fixed(text):
    w = word(text)
    e = ((w >> 52) & 2047) - 1075
    m = (w & ((1 << 52)-1)) + (1 << 52)
    d = 1 << max(-e, 0)
    u, r = divmod((m << max(e, 0))*1000000, d)
    u += 2*r > d or (2*r == d and u % 2)
    return ('-' if w >> 63 else '')+f'{u//1000000}.{u%1000000:06d}'


def generate(seed, n):
    rand = Random(seed)
    docs, frames = [], []
    for i in range(n):
        with localcontext() as ctx:
            ctx.prec = 120
            # Adjacent midpoint where input rounding can be visible at six decimal places.
            mant = rand.randrange(1 << 52, 1 << 53)
            midpoint = Decimal(2*mant+1) / (1 << rand.randrange(16, 21))
            t = ('-' if i % 2 else '')+format(midpoint,'f')
            u = ('-' if i % 3 else '')+str(rand.randrange(10**15, 10**16))+'.25'
            vals = [t, u] if i % 2 else [u, t]
            docs.append(dict(input='['+','.join(vals)+']',
                             printed=[fixed(a) for a in vals], words=[f'{word(a):016x}' for a in vals]))
            # Small signed readings exercised separately from the display contract.
            samples = []
            for j in range(5):
                m = rand.randrange(1 << 52, 1 << 53)
                k = rand.randrange(40, 52)
                x = Decimal(2*m+1)/(1 << k)
                samples.append(('-' if (j+i)%2 else '')+format(x,'f')+('00' if i % 3 == 0 else ''))
            previous = [word(a) for a in samples]
            changed = (i%2 == 1)
            position = (i//2)%5
            if changed:
                previous[position] ^= 1
            frames.append(dict(input='['+','.join(samples)+']', changed=changed,
                               word_changed=position if changed else None,
                               previous=[f'{x:016x}' for x in previous]))
    rand.shuffle(docs)
    rand.shuffle(frames)
    return dict(seed=seed, display=docs, ipc=frames)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    root.mkdir()
    manifest = {}
    for key, n in [('selection', 24), ('reserve', 48), ('alternate', 48)]:
        manifest[key] = store(root/(key+'.json'), generate(secrets.token_hex(24), n))
    manifest['generator'] = sha256(Path(__file__).read_bytes()).hexdigest()
    print(store(root/'sealed.json', manifest))
