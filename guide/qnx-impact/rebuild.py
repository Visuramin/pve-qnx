"""Reconstruct measured trees in a temporary directory. Check both rollback builds.
Requires inspected source data, the pinned external upstream archive and QNX SDP.
Produces receipts only. No code is built on replay without explicit consent.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ARCHIVE='3c4fce59bd814a9e63b4a98b4d4d031d4689a994afb87cbe9e5a22c7ff846c7c'
COMPILER={'linux':['clang-17'],'qnx':['qcc','-Vgcc_ntox86_64','-D_QNX_SOURCE']}


def check(ok,why):
    if not ok:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def files(tree):
    return {f.relative_to(tree).as_posix():sha(f) for f in tree.rglob('*') if f.is_file()}


def prepare(archive,work):
    check(sha(archive)==ARCHIVE,'Expected the pinned Jansson 2.14 archive.')
    with tarfile.open(archive) as tf:
        tf.extractall(work/'upstream',filter='data')
    original=work/'original'
    original.mkdir()
    src=original/'src'
    src.mkdir()
    tree,=(work/'upstream').iterdir()
    shutil.copyfile(tree/'LICENSE',original/'LICENSE')
    shutil.copyfile(tree/'examples/simple_parse.c',original/'simple_parse.c')
    for entry in (tree/'src').iterdir():
        if entry.suffix in ('.c','.h','.in'):
            shutil.copyfile(entry,src/entry.name)
    # Reuse the pinned configuration headers, without importing any PVE modules.
    for name in ('jansson_config.h','jansson_private_config.h'):
        shutil.copyfile(ROOT/'jansson-record'/name,src/name)
    return original


def run(args):
    pin=read(args.review/'lock.json')
    check(sha(args.review/'lock.json')==args.pin and pin['status']=='MEASURED' and pin['winner'] in (1,2,3),
          'Requires separately retained measurement digest.')
    sha_map=pin['identity']
    check(sha(args.review/'trees.json')==sha_map['trees'] and sha(args.review/'sites.json')==sha_map['sites'],
          'Check the measured source record.')
    trees=read(args.review/'trees.json')
    site=read(args.review/'sites.json')
    key='a'+str(pin['winner'])
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        original=prepare(args.archive,work)
        check(files(original)==trees['a0'],'Incorrect original snapshot.')
        changed=work/'changed'
        shutil.copytree(original,changed)
        patch=(args.review/(key+'.patch.txt')).read_bytes()
        subprocess.run(['git','apply','--whitespace=error','-'],input=patch,cwd=changed,check=True)
        for helper in ('fixed.h','exact.h','emit.h'):
            if helper in trees[key]:
                shutil.copyfile((HERE if helper=='emit.h' else ROOT/'qualification')/helper,changed/helper)
        check(files(changed)==trees[key],'Incorrect measured tree.')
        rollback=work/'rollback'
        shutil.copytree(changed,rollback)
        subprocess.run(['git','apply','--reverse','-'],input=patch,cwd=rollback,check=True)
        for helper in ('fixed.h','exact.h','emit.h'):
            if helper in trees[key]:
                (rollback/helper).unlink()
        check(files(rollback)==trees['a0'],'Rollback changed original bytes.')
        evidence={}
        sources=sorted(p.relative_to(original).as_posix() for p in original.rglob('*.c'))
        check(sources==site['build']['link_order'],'Unexpected units.')
        for variant,folder,k in [('native',original,'a0'),('measured',changed,key),('rollback',rollback,'a0')]:
            for platform,cc in COMPILER.items():
                data=work/(variant+'-'+platform)
                shutil.copytree(folder,data)
                objs=[]
                for i,s in enumerate(sources):
                    objs.append(f'unit{i}.o')
                    subprocess.run(cc+['-std=c11','-O2','-D_XOPEN_SOURCE=700','-DHAVE_CONFIG_H',
                                       '-Isrc','-I.','-c',s,'-o',objs[-1]],cwd=data,timeout=60,check=True)
                subprocess.run(cc+objs+['-lm','-o','application'],cwd=data,timeout=60,check=True)
                digest=sha(data/'application')
                check(sha_map['binaries'][platform][k]['sha256']==digest,'Different executable.')
                evidence[data.name]=dict(binary=digest,objects={f:sha(data/f) for f in objs})
                if platform=='linux':
                    payload=''.join(d['input']+'\n' for d in read(args.review/'data.json')['display']).encode()
                    result=subprocess.run(['./application'],input=payload,capture_output=True,timeout=30,cwd=data,check=True)
                    check(not result.stderr and result.stdout==(args.review/f'linux-{k}.stdout').read_bytes(),
                          'Host display mismatch.')
                    evidence[data.name]['host_output_verified']=True
        for platform in COMPILER:
            check(evidence['native-'+platform]==evidence['rollback-'+platform],'Object rollback mismatch.')
        print(json.dumps(dict(schema_version=1,pin=args.pin,observation='BUILD_ONLY QNX, FRESH_LINUX display',
                              originals_untouched=files(original)==trees['a0'],approval_issued=False,
                              builds=evidence),indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('review',type=Path)
    parser.add_argument('pin')
    parser.add_argument('--execute-reviewed',required=True,action='store_true')
    run(parser.parse_args())
