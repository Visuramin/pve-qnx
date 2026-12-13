"""Prepare an offline, reviewed upstream C11 source tree. No downloads or builds."""
from pathlib import Path
import argparse, sys, shutil, tarfile
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
from portlab.field import require, pack, digest
from portlab.project import inventory
from examples.discovery.materialize import upstream,unit

YAJL="3fb73364a5a30efe615046d07e6db9d09fd2b41c763c5f7d3bfb121cd5c5ac5a"

def prepare(kind,archive,dest):
    dest.mkdir()
    if kind=='yajl':
        require(digest(archive.read_bytes())==YAJL,'Supply the reviewed YAJL 2.1.0 source archive.')
        base=dest/'parser'
        with tarfile.open(archive) as tf:
            for m in tf:
                if not m.isfile(): continue
                rel=Path(m.name).relative_to('yajl-2.1.0')
                if '..' in rel.parts: raise ValueError('Unexpected path.')
                if str(rel) in ('COPYING','test/parsing/yajl_test.c') or (
                        rel.parts[0]=='src' and rel.suffix in ('.c','.h','.cmake')):
                    dst=base/rel
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    dst.write_bytes(tf.extractfile(m).read())
        public=base/'include/yajl'
        public.mkdir(parents=True)
        for h in (base/'src/api').glob('*.h'):
            shutil.copy(h,public/h.name)
        v=(base/'src/api/yajl_version.h.cmake').read_text()
        for field,n in zip(('MAJOR','MINOR','MICRO'),'210'):
            v=v.replace('$'+'{YAJL_'+field+'}',n)
        (public/'yajl_version.h').write_text(v)
        db=[unit(p.relative_to(base).as_posix(),['include'],['YAJL_BUILD'] if p.parent.name=='src' else [])
            for p in sorted(base.rglob('*.c'))]
    else:
        upstream(dest,archive)
        base=dest/'documents'
        (base/'json_process.c').rename(dest/'alternate.c')
        with tarfile.open(archive) as tf:
            member,=[m for m in tf if m.isfile() and m.name.endswith('/examples/simple_parse.c')]
            (base/'simple_parse.c').write_bytes(tf.extractfile(member).read())
        db=[unit(p.relative_to(base).as_posix(),['src'],['HAVE_CONFIG_H']) for p in sorted(base.rglob('*.c'))]
    meta=dict(root=base.name,version=1,title=kind,files=inventory(base),
              database=db,libraries=['m'],link_order=[u['file'] for u in db])
    (dest/'build.json').write_bytes(pack(meta))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=['yajl','jansson'])
    p.add_argument('archive',type=Path)
    p.add_argument('dest',type=Path)
    a=p.parse_args()
    prepare(a.kind,a.archive,a.dest)
