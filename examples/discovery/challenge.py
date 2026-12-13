"""Controlled repair search and nested upstream Jansson documents. No sites in input plans."""
from pathlib import Path
import argparse
import json
import random
import struct
import sys
from decimal import Decimal, localcontext
from fractions import Fraction

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from examples.discovery.materialize import upstream, unit, write
from portlab.field import pack
from qualification.cases import word


def token(rng, midpoint):
    value = rng.randrange(0x4010000000000000, 0x4100000000000000)
    if midpoint:
        def real(w):
            return Decimal.from_float(struct.unpack('>d', w.to_bytes(8, 'big'))[0])
        with localcontext() as c:
            c.prec = 128
            return str((real(value)+real(value+1))/2)
    return str(rng.randrange(10**13,10**14))+'e-'+str(rng.randrange(3,11))


def data(seed, count, document=False):
    rng = random.Random(seed)
    result = []
    for i in range(count):
        values = [token(rng,(i+j)%2==0) for j in range(4 if document else 1)]
        for t in values:
            if int.from_bytes(struct.pack('>d',float(Fraction(t))), 'big') != word(t):
                raise ValueError("Reference disagreement")
        if document:
            a,b,c,d = values
            line = '{"unit":"mV","active":true,"samples":['+a+',-'+b+',{"scale":'+c+'}],"ref":'+a+',"meta":[null,3,'+d+']}'
            result.append(dict(input=line, expected=line, group="nested-real-document"))
        else:
            line=values[0]+'|'+format(word(values[0]),'016x')
            result.append(dict(input=line, expected="OK", group="roundtrip-and-native-agreement"))
    return result


def controlled(dest,n,seed):
    # Multiple independent reading paths must agree with a binary snapshot.
    # The adjacent audit path must *also* agree with a platform-local atof reader.
    # Other sites read only exact calibration data. This is a controlled study.
    name='sample'+str(n)
    sub=dest/name
    sub.mkdir()
    order=list(range(n))
    random.Random(seed).shuffle(order)
    need=4 if n==5 else 3
    tests=[]
    declarations=[]
    db=[unit('main.c')]
    for i,k in enumerate(order):
        fun='channel'+str(i)
        path=fun+'.c'
        (sub/path).write_text('#include <stdlib.h>\ndouble '+fun+'(const char *input) {\n    return strtod(input, (char **)0);\n}\n')
        db.append(unit(path))
        declarations.append('extern double '+fun+'(const char *);')
        if k<need:
            tests.append('    ok &= bits('+fun+'(line)) == stored;')
        elif k==need:
            tests.append('    ok &= bits('+fun+'(line)) == bits((atof)(line));')
        else:
            tests.append('    ok &= '+fun+'("1.5") == 1.5;')
    (sub/'main.c').write_text('''#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
'''+'\n'.join(declarations)+'''
static uint64_t bits(double value) {
    uint64_t b;
    memcpy(&b,&value,sizeof b);
    return b;
}
int main(void) {
    char line[512];
    if (!fgets(line,sizeof line,stdin)) return 2;
    char *p = strchr(line,'|');
    if (!p) return 3;
    *p++ = 0;
    uint64_t stored = strtoull(p,NULL,16);
    int ok = 1;
'''+'\n'.join(tests)+'''
    puts(ok ? "OK" : "DIFF");
    return 0;
}
''')
    write(dest,sub,db,data(seed+1,8),"text",[])


def make(dest,archive):
    dest.mkdir()
    for n in (5,6,9,11):
        controlled(dest,n,810213+19*n)
    if archive:
        upstream(dest,archive)
        (dest/'documents-io.json').write_bytes(pack(dict(input='stdin', output='stdout',
                                                         kind='json-tree',argv=['--env'])))
        (dest/'documents-cases.json').write_bytes(pack(data(732712524,24,True)))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    make(args.folder,args.archive)
