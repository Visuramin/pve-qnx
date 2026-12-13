"""A bounded, reviewed single-record protocol for Linux and QNX."""
from fractions import Fraction
import json
import re
import struct
from .field import require
from .target import digest
from .contract import typed, pair
from .limits import BATCH, MAX_ROWS, STREAM

TRACE = re.compile(r'^@pvetrace (\d+) ([01]) ([0-9a-f]{16}) ([0-9a-f]{16}) (\d+) (-?\d+)\n',re.M)
MARK = '\n@pve-row '
ENV = 'export LC_ALL=C TZ=UTC0 JSON_REAL_PRECISION=17 HASHSEED=1\n'


def protocol(io,rows):
    require(set(io)=={'kind','input','output','argv'} and io['kind'] in ('text','json-real-array','json-tree','bytes-text','decimal-pair')
            and io['input'] in ('stdin','file') and io['output'] in ('stdout','file'),
            "Specify the comparison, channels and reviewed arguments.")
    require(type(io['argv']) is list and len(io['argv'])<=12 and all(
        isinstance(x,str) and re.fullmatch(r'[-a-zA-Z0-9_.=+]{1,96}',x) and x not in ('.','..')
        for x in io['argv']),"Use literal, portable arguments only.")
    require(type(rows) is list and 1<=len(rows)<=MAX_ROWS,"Supply 1–4096 individual cases.")
    seen=set()
    for row in rows:
        require(type(row) is dict and {'input','expected','group'}<=row.keys()<=
                {'input','expected','group','exit','stderr','stdout'} and
                type(row.get('exit',0)) is int and 0<=row.get('exit',0)<=125 and
                all(type(v) is str and len(v)<=8192 and '\0' not in v and MARK not in v and '@pvetrace' not in v
                    for k,v in row.items() if k!='exit'),"Invalid case or reserved record delimiter.")
        if io['kind']=='json-tree' and not row.get('exit',0):
            typed(row['expected'])
        if io['kind']=='decimal-pair':
            pair(row)
        val=row['input']
        require(re.fullmatch('[ -~]{1,2048}',val) and val not in seen and row['group'] and
                ('stdout' not in row or io['output']=='file'),"Use distinct printable input lines.")
        seen.add(val)
        if io['kind']=='json-real-array':
            require(re.fullmatch('[0-9a-f]{16}',row['expected']),"Expected a binary64 word.")
    # No interpolation of input data into executable commands. The optional
    # file interface uses sample and answer in the temporary working directory.
    redirect='sample' if io['input']=='stdin' else '/dev/null'
    args=' '.join(io['argv'])
    extract='test -f answer || exit 89\ncat answer\n' if io['output']=='file' else ''
    reset='rm -f answer\n' if extract else ''
    script='set -eu\n'+ENV+'''i=0
while IFS= read -r line; do
    printf '%s\\n' "$line" > sample
    '''+reset+'''rc=0
    printf '\\n@pve-row %d\\n' "$i"
    ./"$1" '''+args+' < '+redirect+''' 2> stream || rc=$?
    printf '\\n@pve-err %d\\n' "$rc"
    if test -s stream; then cat stream; fi
    printf '\\n@pve-file\\n'
    '''+extract+'''i=$((i+1))
done < inputs
test "$i" -eq '''+str(len(rows))+'\n'
    if len(rows)>BATCH:
        guard = ('    if test "$i" -lt "$first" || test "$i" -ge "$last"; then '
                 'i=$((i+1)); continue; fi\n')
        script=script.replace('i=0\n','first=$(($2 * 512))\nlast=$((first+512))\ni=0\n')
        script=script.replace('line; do\n','line; do\n'+guard)
    return script.encode(),(''.join(row['input']+'\n' for row in rows)).encode('ascii')


def jsonword(raw):
    # The CLI serializes a one-real array. Preserve -0.0 and reject
    # schema changes rather than silently accepting a numeric prefix.
    value=json.loads(raw,parse_float=str,parse_int=lambda _:None)
    require(type(value) is list and len(value)==1 and type(value[0]) is str and
            re.fullmatch(r'\s*\[\s*(-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?)\s*\]\s*',raw),
            "Expected a one-real JSON array.")
    t=value[0]
    require(len(t)<=128 and abs(int(re.split('[Ee]',t)[-1]))<=5000 if 'e' in t.lower() else len(t)<=128,
            "Output exponent outside numeric comparison range.")
    f=Fraction(t)
    return struct.pack('>d',float(f) if f else (-0.0 if t.startswith('-') else 0.0)).hex()


def parse(raw,io,rows,n,trace):
    require(len(raw)<=STREAM*((len(rows)+BATCH-1)//BATCH),"Reduce the batch size for serial transfer.")
    parts=raw.decode('utf-8').split(MARK)
    require(len(parts)==len(rows)+1 and parts[0]=='',"Missing or excess program output.")
    result=[]
    for i,(row,part) in enumerate(zip(rows,parts[1:])):
        num,body=part.split('\n',1)
        stdout,tail=body.split('\n@pve-err ')
        status,tail=tail.split('\n',1)
        stderr,file=tail.split('\n@pve-file\n')
        require(num==str(i) and status.isdigit() and 0<=int(status)<=125,"Process failure or reordered batch.")
        events=[]
        if trace:
            for site,hit,before,after,length,err in TRACE.findall(stderr):
                require(0<=int(site)<n,"Unregistered probe.")
                events.append([int(site),int(hit),before,after,int(length),int(err)])
            stderr=TRACE.sub('',stderr)
        require('@pvetrace' not in stderr and (io['output']=='file' or file==''),
                "Unexpected probe or file channel.")
        actual=stdout if io['output']=='stdout' else file
        if io['kind']=='json-real-array':
            if status=='0':
                actual=jsonword(actual)
            else:
                actual='(rejected document)'
        elif io['kind']=='decimal-pair':
            if status=='0':
                require(actual.endswith('\n') and actual.count('\n')==1,"Expected one complete pair.")
                actual=actual[:-1]
        elif io['kind']=='text':
            require(actual.endswith('\n') and '\n' not in actual[:-1],"Missing complete result line.")
            actual=actual[:-1]
        expected=row['expected']
        if io['kind']=='json-tree' and not row.get('exit',0):
            expected=typed(expected)
            actual=typed(actual) if status=='0' else '(rejected document)'
        correct=(actual==expected and int(status)==row.get('exit',0) and
                 stderr==row.get('stderr','') and (io['output']=='stdout' or stdout==row.get('stdout','')))
        result.append(dict(value=actual,exit=int(status),stderr=stderr,stdout=stdout,file=file,
                           correct=correct,events=events))
    return result
