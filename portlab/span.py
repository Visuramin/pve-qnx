"""Find a decimal reader's successful cursor update. Only reviewed sources can be staged."""
import argparse
import difflib
import json
from pathlib import Path
import re
import tempfile
from .build import ROOT
from .multisite import _ast
from .numeric_trial import tree_nodes
from .source_review import compiler_flags
from .target import digest

# The allowlist fixes grammar and byte identity. It contains no edit coordinates.
REVISION = "ba2e32bbcc2d1e644a7e132d24c2f542821cabe0"
PINS = {
    "tinyexpr.c": "d98452135db9fbd7c233b23e66103450d785df5251067799ddf3cc6bbd96611a",
    "tinyexpr.h": "6644032507c078167a7ec6e134b6f5bd2147f4d96d955923285dac8c6feb16d8",
    "repl.c": "6944c8a3b00a09761fa216cf4b9c6d310a762d38b1dd57dd62e707ece68dd0d2",
    "LICENSE": "aceec33bbb71b99e691681f24fb92f61de7ac6240ca81075863c58ad76d882c9",
}
IDENT = rb'[a-zA-Z_]\w*'


def _bytes(n, data):
    a, b = (n["range"][k] for k in ("begin", "end"))
    if any('offset' not in x or 'includedFrom' in x or 'expansionLoc' in x for x in (a,b)):
        return b""
    return data[a["offset"]:b["offset"] + b["tokLen"]]


def _refs(n):
    return [x["referencedDecl"]["id"] for x in tree_nodes(n)
            if x.get("kind") == "DeclRefExpr" and "referencedDecl" in x]


def _site(fn, data):
    # A local const char * starts at the cursor, advances, then commits before return.
    # The declaration identities, not matching names alone, connect both ends.
    if fn.get('storageClass') != 'static' or not fn['type']['qualType'].startswith('double ('):
        return
    kids = fn.get('inner', [])
    parms = [x for x in kids if x.get('kind') == 'ParmVarDecl']
    if len(parms) != 1 or not kids or kids[-1]['kind'] != 'CompoundStmt':
        return
    body = kids[-1].get('inner', [])
    if len(body) < 4:
        return
    assign, ret = body[-2:]
    if assign.get('opcode') != '=' or ret['kind'] != 'ReturnStmt':
        return
    if any(n.get('kind') in ('GotoStmt','IndirectGotoStmt','GCCAsmStmt','LabelStmt')
           for n in tree_nodes(fn)):
        return
    lhs, rhs = assign['inner']
    if lhs.get('kind') != 'MemberExpr' or not lhs.get('isArrow'):
        return
    member = _bytes(lhs, data)
    cursor = _bytes(rhs, data)
    if not re.fullmatch(IDENT + rb'->' + IDENT, member) or not re.fullmatch(IDENT, cursor):
        return
    var = _bytes(ret['inner'][0], data)
    if not re.fullmatch(IDENT, var) or _refs(lhs) != [parms[0]['id']]:
        return
    loc = {x['name']: x for stmt in body[:-2] if stmt['kind'] == 'DeclStmt'
           for x in stmt.get('inner',[]) if x['kind'] == 'VarDecl' and 'name' in x}
    ptr, val = loc.get(cursor.decode()), loc.get(var.decode())
    if not ptr or not val or ptr['type']['qualType'] != 'const char *' or val['type']['qualType'] != 'double':
        return
    if _refs(rhs) != [ptr['id']] or _refs(ret) != [val['id']]:
        return
    refs = [x for x in tree_nodes(fn) if x.get('kind') == 'MemberExpr'
            and x.get('referencedMemberDecl') == lhs.get('referencedMemberDecl')]
    if len(refs) != 2 or refs[-1]['id'] != lhs['id'] or refs[0] not in list(tree_nodes(ptr)):
        return
    if _bytes(refs[0], data) != member or _refs(refs[0]) != [parms[0]['id']]:
        return
    if not any(x.get('opcode')=='++' and _refs(x)==[ptr['id']] for x in tree_nodes(fn)):
        return
    start = assign['range']['begin']['offset']
    return dict(function=fn['name'], start=member.decode(), end=cursor.decode(),
                variable=var.decode(), offset=start, line=data.count(b'\n',0,start)+1)


def inspect(path):
    if path.is_symlink() or not path.is_file() or path.suffix != '.c':
        raise ValueError('Choose a regular C file.')
    data = path.read_bytes()
    tree = _ast(path.resolve(), compiler_flags([], []))
    sites = [s for f in tree['inner'] if f.get('kind')=='FunctionDecl'
             and _bytes(f,data) and (s := _site(f,data))]
    return {'status':'REVIEW', 'source':digest(data), 'sites':sites,
            'reason':'Structural hints only. Confirm the token grammar, cursor lifetime and rounding contract.'}


def _input(folder):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Use a regular directory with the four reviewed upstream files.')
    result = {}
    for name, expected in PINS.items():
        path = folder/name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Missing regular upstream file: '+name)
        data = path.read_bytes()
        if digest(data)!=expected:
            raise ValueError('Unexpected bytes in '+name+'. Use the pinned checkout with LF line endings.')
        result[name] = data
    return result


def candidate(folder):
    data = _input(folder)
    raw = data['tinyexpr.c']
    with tempfile.TemporaryDirectory() as tmp:
        for name, b in data.items():
            (Path(tmp)/name).write_bytes(b)
        result = inspect(Path(tmp)/'tinyexpr.c')
    if len(result['sites'])!=1 or result['source']!=digest(raw):
        raise ValueError('Expected one reviewed successful cursor update.')
    site = result['sites'][0]
    i, v = site['offset'], site['variable']
    if not raw[i:].startswith((site['start']+' = '+site['end']+';').encode()):
        raise ValueError('Cursor range changed.')
    # Preserve failure paths, hex tokens, the native cursor and the original evaluation.
    step = f"{v} = pve_finish_decimal({site['start']}, {site['end']}, {v});\n    ".encode()
    patched = (b'/* Altered by PVE: round the accepted decimal span once more. */\n'
               b'#include "exact.h"\n#line 1 "tinyexpr.c"\n'+raw[:i]+step+raw[i:])
    helpers = {n:(ROOT/p).read_bytes() for n,p in
               [('exact.h','qualification/exact.h'), ('PVE-LICENSE','LICENSE')]}
    outputs = {**data, **helpers, 'tinyexpr.c':patched}
    patch = ''.join(difflib.unified_diff(raw.decode().splitlines(True),patched.decode().splitlines(True),
                                        'a/tinyexpr.c','b/tinyexpr.c'))
    note = dict(status='PREVIEW',revision=REVISION,inputs=PINS,site=site,
                outputs={k:digest(v) for k,v in outputs.items()},
                change=digest(patch.encode()),approval_issued=False)
    note['review'] = digest(json.dumps(note,sort_keys=True,separators=(',',':')).encode())
    return outputs, patch, note


def stage(folder, out, review):
    from .discover import publish
    if out.is_symlink() or out.exists() or not out.parent.is_dir():
        raise ValueError('Choose an unused destination under an existing directory.')
    if folder.resolve() in out.resolve().parents:
        raise ValueError('Keep the output outside the input folder.')
    files, patch, note = candidate(folder)
    if note['review'] != review:
        raise ValueError('Review the current diff and supply its exact digest.')
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        delivery = Path(tmp)/'trial'
        delivery.mkdir()
        for name, content in files.items():
            (delivery/name).write_bytes(content)
        (delivery/'source.patch').write_bytes(patch.encode())
        (delivery/'preview.json').write_text(json.dumps(note,indent=2)+'\n',encoding='utf8')
        _input(folder)  # Revalidate all four hashes immediately before publishing the new directory.
        publish(delivery,out)
    return dict(status='STAGED',review=review,approval_issued=False,
                next='Compile the copy and evaluate it on your own data before use.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest='action',required=True)
    modes.add_parser('inspect',help='Look for a cursor pattern. Never edit.').add_argument('file',type=Path)
    modes.add_parser('preview',help='Show a diff for the reviewed TinyExpr checkout.').add_argument('folder',type=Path)
    apply=modes.add_parser('stage',help='Write a separate trial after reviewing its hash.')
    apply.add_argument('folder',type=Path)
    apply.add_argument('out',type=Path)
    apply.add_argument('--review',required=True)
    args=parser.parse_args()
    try:
        if args.action=='inspect':
            result=inspect(args.file)
        elif args.action=='preview':
            _,patch,result=candidate(args.folder)
            print(patch)
        else:
            result=stage(args.folder,args.out,args.review)
        print(json.dumps(result,indent=2))
    except (OSError,ValueError) as exc:
        parser.exit(13,'REVIEW — '+str(exc)+'\n')


if __name__=='__main__':
    main()
