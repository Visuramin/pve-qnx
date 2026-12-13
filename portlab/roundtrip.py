"""Prepare an explicit typed JSON round-trip contract from a developer's JSON Lines file."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import secrets
import struct
import tempfile

from .contract import separation, typed, word
from .discover import publish
from .discovery_io import protocol
from .field import pack, read, require

# Match complete JSON strings before numbers. Never change numeric text inside strings.
LEX = re.compile(r'"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[Ee][-+]?\d+)?')


def positions(line):
    result=[]
    def obj(pairs):
        require(len(dict(pairs))==len(pairs),'Repeated JSON member.')
        return dict(pairs)
    class Real(str):
        pass
    def walk(node,path):
        if isinstance(node,Real):
            # An independent decimal-to-float route checks the reference.
            hx=struct.pack('>d', float(Decimal(node))).hex()
            require(hx==word(node) and Decimal(node).is_finite(),'Inconsistent reference at '+path)
            result.append(dict(pointer=path,decimal=str(node),binary64=hx))
        elif isinstance(node,list):
            for i,c in enumerate(node):walk(c,path+'/'+str(i))
        elif isinstance(node,dict):
            for key,c in node.items():
                walk(c,path+'/'+key.replace('~','~0').replace('/','~1'))
    typed(line)
    walk(json.loads(line,parse_float=Real,object_pairs_hook=obj),'')
    require(result,'Each document needs at least one real field (write 2.0 for a real).')
    return result


def variant(line,seed,index):
    """Keep shape, text, integer metadata and repeated real tokens. Vary only decimal fields."""
    replacements={}
    def replace(match):
        s=match[0]
        if s[0]=='"' or not (set(s)&set('eE.')):
            return s
        if s not in replacements:
            h=hashlib.sha256((seed+'/'+str(index)+'/'+str(len(replacements))).encode()).digest()
            digits=10**15+int.from_bytes(h[:7],'big')%(9*10**15)
            replacements[s]=('-' if s[0]=='-' else '')+str(digits)+'e-'+str(8+h[7]%10)
        return replacements[s]
    return LEX.sub(replace,line)


def write(reader,out,batch=64,generate=0,compare=None):
    require(1<=batch<=512 and 0<=generate<=4096,'Choose batches of 1..512 and at most 4096 generated documents.')
    require(reader.is_file() and 0<reader.stat().st_size<=8*1024*1024,'Choose a nonempty JSON Lines file up to 8 MiB.')
    raw=reader.read_bytes()
    lines=raw.decode('ascii').splitlines()
    require(0<len(lines)<=4096 and len(set(lines))==len(lines),'Use 1..4096 distinct JSON lines.')
    for line in lines:
        require(0<len(line)<=2048,'Use lines of 1..2048 printable bytes.')
        positions(line)
    seed=secrets.token_hex(32) if generate else None
    values=[variant(lines[i%len(lines)],seed,i) for i in range(generate)] if seed else lines
    require(len(set(values))==len(values),'Duplicate generated input.')
    rows=[dict(input=x,expected=x,group='typed-roundtrip') for x in values]
    io=dict(kind='json-tree',input='stdin',output='stdout',argv=[])
    comparisons={}
    if generate:
        comparisons['templates']=separation('json-tree',[{'input':x} for x in lines],rows)
    if compare:
        baseline=check(compare)
        comparisons['previous']=separation('json-tree',baseline,rows)
    require(out.parent.is_dir() and not out.exists(),'Choose an unused directory under an existing parent.')
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder=Path(tmp)/'contract'
        folder.mkdir()
        manifest=dict(schema=1,stage='DRAFT',semantics='preserve typed JSON excluding whitespace and object order',
                      source=hashlib.sha256(raw).hexdigest(),rows=len(rows),seed=seed,parts=[],
                      comparisons=comparisons,fields=[positions(x) for x in values])
        for start in range(0,len(rows),batch):
            chunk=rows[start:start+batch]
            protocol(io,chunk)
            name='cases-%04d.json'%len(manifest['parts'])
            data=pack(chunk)
            (folder/name).write_bytes(data)
            manifest['parts'].append(dict(name=name,start=start,count=len(chunk),
                                          sha256=hashlib.sha256(data).hexdigest()))
        (folder/'index.json').write_bytes(pack(manifest))
        require(check(folder)==rows and reader.read_bytes()==raw,'Source changed or batch mismatch.')
        publish(folder,out)
    return manifest


def check(folder):
    m=read(folder/'index.json')
    require(m['schema']==1 and m['stage']=='DRAFT','Expected a draft contract.')
    rows=[]
    for i,part in enumerate(m['parts']):
        name='cases-%04d.json'%i
        require(part['name']==name and part['start']==len(rows),'Missing or reordered batch.')
        p=folder/name
        require(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==part['sha256'],
                'Batch digest mismatch: '+name)
        chunk=read(p)
        require(len(chunk)==part['count'] and 1<=len(chunk)<=512,'Incorrect batch size.')
        protocol(dict(kind='json-tree',input='stdin',output='stdout',argv=[]),chunk)
        rows.extend(chunk)
    require(len(set(r['input'] for r in rows))==len(rows)==m['rows'] and
            all(r==dict(input=r['input'],expected=r['input'],group='typed-roundtrip') for r in rows) and
            [positions(r['input']) for r in rows]==m['fields'],'Changed, missing or repeated field.')
    return rows


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('input',type=Path,help='ASCII JSON Lines source, or a draft folder with --check')
    ap.add_argument('--out',type=Path)
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--batch',type=int,default=64)
    ap.add_argument('--generate',type=int,default=0,help='New numerical examples preserving the input shape')
    ap.add_argument('--compare-to',type=Path,help='Prior draft folder to exclude overlapping real fields')
    args=ap.parse_args()
    try:
        if args.check:
            require(not args.out and not args.generate and not args.compare_to,'Use --check alone.')
            print('DRAFT verified:',len(check(args.input)),'ordered documents. No program executed.')
        else:
            require(args.out,'Specify --out NEW_DIRECTORY.')
            m=write(args.input,args.out,args.batch,args.generate,args.compare_to)
            print('DRAFT:',m['rows'],'documents,',len(m['parts']),'batches. Inspect index.json.')
            print('Use only for typed JSON round trips. Review ranges and arguments before each run.')
            print('A single batch does not qualify the other batches.')
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,OSError) as exc:
        ap.exit(13,'REVIEW: '+str(exc)+'\n')
