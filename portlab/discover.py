"""CLI for bounded call discovery. Inspection and replay never execute the application."""
import argparse
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import project as p, discovery_build as b
from . import search, limits
from .field import pack, read, require
from .target import digest
from .discovery_capture import inputs, prepare, record
from .discovery_proof import readback, decide

CODES={'PLAN':0,'ACCEPT':0,'KEEP':10,'PROPOSED':11,'REJECT':12,'REVIEW':13,'ENVIRONMENT':14}


def add_cli(cmds):
    for name,help in [('discover','find edits from build + behavior, no preselection'),
                      ('confirm','rebuild a locked proposal with independent data'),
                      ('proof','recompute a measured decision offline, without exporting code')]:
        parser=cmds.add_parser(name,help=help,description=help)
        if name=='discover':
            parser.add_argument('--build',type=Path,required=True,help='portable C11 build JSON, no rows or selected')
            parser.add_argument('--io',type=Path,required=True,help='reviewed stream, arguments and comparison')
            parser.add_argument('--plan',action='store_true',help='only analyze and show all proposed token edits')
        else:
            src=parser.add_mutually_exclusive_group(required=True)
            src.add_argument('--record',type=Path,help='the complete discovery or confirmation folder')
            if name=='proof':
                src.add_argument('--example',action='store_true',help='use the bundled application evidence offline')
            parser.add_argument('--expect-sha256',required=name=='confirm',help='independently retained seal digest')
        if name!='proof':
            parser.add_argument('--cases',type=Path,required=True,help='independently checked JSON case array')
            parser.add_argument('--disk',type=Path,help='local licensed QNX OS 8 x86-64 raw image')
            parser.add_argument('--execute-reviewed',action='store_true',
                help='run trusted code and arguments on Linux and a disposable guest, up to 128 unique clean variants + 3 probes each')
        parser.add_argument('--out',type=Path,required=True,help='new directory, outside sources and previous results')


def decision_id():
    return digest((p.ROOT/'portlab/discovery_proof.py').read_bytes())


def analyze(stage,parent=None):
    data=readback(stage/'record',parent)
    result=decide(data,parent)
    choice=result['winner']
    patch=b''
    if choice:
        _,_,patch=b.tree(stage/'record/original',data['build'],data['files'],data['sites'],choice)
    policy=data['engine']['portlab/discovery_proof.py'] if data.get('v14') else (
        '67a2960b6d08daadad8b4bcdc1629f158a00d5e7c97bc0b996797a8fc150f4ce' if data.get('legacy') else
        '398ca4661278349a4f0431256870524b42fab9a203490aa1b3b21108a65c4114' if data.get('historical') else decision_id())
    result.update(patch_sha256=digest(patch),policy=policy,selection=parent['seal'] if parent else None)
    return dict(data,**result,patch=patch.decode('utf-8')),result


def seal(stage,parent=None):
    data,result=analyze(stage,parent)
    (stage/'decision.json').write_bytes(pack(result))
    (stage/'proposal.patch').write_bytes(data['patch'].encode())
    manifest=dict(record=limits.inventory(stage/'record'),decision=digest(pack(result)),
                  patch=result['patch_sha256'],selection=result['selection'])
    (stage/'seal.json').write_bytes(pack(manifest))
    return digest(pack(manifest))


def verify(folder,expected=None,nested=False):
    require(not folder.is_symlink() and folder.is_dir(),'Select a complete discovery or confirmation folder.')
    for name in ['decision.json','seal.json','proposal.patch']:
        require((folder/name).is_file() and not (folder/name).is_symlink(),'Missing regular '+name)
    raw=(folder/'seal.json').read_bytes()
    require(not expected or expected==digest(raw),'The evidence seal differs from the retained digest.')
    manifest=read(folder/'seal.json')
    require(manifest['record']==limits.inventory(folder/'record'),'Record inventory changed.')
    parent=None
    if manifest['selection']:
        require(not nested and len(manifest['selection'])==64,'Bad selection link.')
        parent,unused=verify(folder/'selection',manifest['selection'],True)
    data,result=analyze(folder,parent)
    require((folder/'decision.json').read_bytes()==pack(result) and
            (folder/'proposal.patch').read_bytes()==data['patch'].encode() and
            raw==pack(dict(record=manifest['record'],decision=digest(pack(result)),
                           patch=result['patch_sha256'],selection=result['selection'])),
            'Decision or patch cannot be reconstructed.')
    if data.get('legacy'):
        require(digest(raw) in {
            'a9fa9e60aba08030d0e73b3f313d1dcc479a3efa4d12fed948f132d632228741',
            'c9b1371d309a82704e0d5229e3640602e3e59660b1a8d1c506fff78ca836df38'
        },'Only the pinned V12 example can be replayed under historical rules.')
    data['seal']=digest(raw)
    return data,parent


def copy_search(folder,stage,pin):
    require(len(pin)==64,'Retain the original independent SHA-256 before confirmation.')
    original,parent=verify(folder,pin)
    require(parent is None and original['status']=='PROPOSED','Only a complete search proposal can be confirmed.')
    require(not any(original.get(k) for k in ('legacy','historical','v14')),
            'Replay only. Repeat discovery under the current policy.')
    dest=stage/'selection'
    dest.mkdir()
    for name in ('decision.json','proposal.patch','seal.json'):shutil.copyfile(folder/name,dest/name)
    shutil.copytree(folder/'record',dest/'record')
    return verify(dest,pin)[0]


def publish(stage,dest):
    # Never replace even an empty directory created concurrently.
    if os.name=='nt':
        stage.rename(dest)
    elif sys.platform.startswith('linux'):
        fn=getattr(ctypes.CDLL(None,use_errno=True),'renameat2',None)
        require(fn is not None,'Atomic no-replace directory rename is unavailable.')
        if fn(-100,os.fsencode(stage),-100,os.fsencode(dest),1)!=0:
            e=ctypes.get_errno()
            raise OSError(e,os.strerror(e))
    else:
        raise ValueError('Use Linux or Windows for atomic report delivery.')


def emit(result):
    from .inspection import envelope
    stage=("confirm" if result.get("selection") else "search") if result.get("origin")=="fresh" else (
        "proof" if result.get("origin") else "plan" if result.get("status")=="PLAN" else "stopped")
    print(json.dumps(dict(**envelope(result,stage),**{k:result[k] for k in ('status','reason','winner','seal','inputs','calls',
          'next') if k in result}),ensure_ascii=False))
    return CODES[result['status']]


def run(a):
    try:
        if a.mode=='proof' and a.example:
            with tempfile.TemporaryDirectory() as temp:
                a.record=restore_example(Path(temp)/'capture')
                return execute(a)
        return execute(a)
    except (FileNotFoundError,PermissionError) as exc:
        status='ENVIRONMENT' if a.mode!='proof' and getattr(exc,'filename',None) in (
            'clang-17','qcc','qemu-img','qemu-system-x86_64') else 'REVIEW'
        return emit(dict(status=status,reason=str(exc),next='Check paths and permissions. Choose a fresh --out.'))
    except (OSError,ValueError,KeyError,IndexError,OverflowError,TypeError,AttributeError,RuntimeError,
            subprocess.SubprocessError) as exc:
        return emit(dict(status='REVIEW',reason=str(exc),next='Check the build, reference and evidence. No new approval.'))


def restore_example(dest):
    root=p.ROOT/'examples'
    shutil.copytree(root/'discovery/capture',dest)
    for folder in [dest,dest/'selection']:
        shutil.copytree(root/'archive/record/original',folder/'record/original')
    return dest


def execute(a):
    dest=a.out.absolute()
    require(dest.parent.is_dir() and not dest.exists() and not any(x.is_symlink() for x in [dest,*dest.parents]),
            'Choose a new destination under an existing regular folder.')
    if a.mode=='discover':
        base,build=inputs(a.build)
        io=read(a.io)
        source=base
    else:
        source=a.record
    require(source.is_dir() and source.resolve()!=dest.resolve() and source.resolve() not in dest.resolve().parents,
            'Keep results outside the project and evidence folders.')
    plan=getattr(a,'plan',False)
    if a.mode!='proof' and not plan:
        require(a.execute_reviewed,'Use --plan first. Run only trusted sources with --execute-reviewed and --disk.')
        missing=[x for x in ['qcc','clang-17','qemu-img','qemu-system-x86_64'] if not shutil.which(x)]
        if not a.disk or not a.disk.is_file():missing.append('QNX raw image')
        if sys.platform!='linux' or platform.machine()!='x86_64':missing.append('Linux x86-64 host')
        if missing:return emit(dict(status='ENVIRONMENT',reason='Missing: '+', '.join(missing),
                              next='Check the SDP environment, disk and PATH. Use proof for offline replay.'))
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage=Path(temp)/'ready'
        stage.mkdir()
        lock=None
        if a.mode=='proof':
            data,lock=verify(a.record,a.expect_sha256)
            data['origin']='pinned replay' if a.expect_sha256 else 'untrusted replay, consistency only'
            (stage/'decision.json').write_bytes((a.record/'decision.json').read_bytes())
            (stage/'proposal.patch').write_bytes(data['patch'].encode())
        else:
            if a.mode=='confirm':
                lock=copy_search(a.record,stage,a.expect_sha256)
                base=stage/'selection/record/original'
                build,io=lock['build'],lock['io']
            rows=read(a.cases)
            if plan:
                require(not a.execute_reviewed,'Use --plan by itself.')
                files,sites=prepare(base,build,io,rows)
                _,_,preview=b.tree(base,build,files,sites,(1<<len(sites))-1)
                (stage/'preview.patch').write_bytes(preview)
                (stage/'plan.json').write_bytes(pack(dict(schema=1,files=files,sites=sites,
                    capacity=limits.capacity(build,len(sites),rows),masks=search.seed(len(sites)),maximum_variants=search.LIMIT,calls=len(sites),inputs=len(rows),status='PLAN')))
                require(p.inventory(base)==build['files'],'Original changed.')
                publish(stage,dest)
                return emit(dict(status='PLAN',calls=len(sites),inputs=len(rows),
                                 reason='Review preview.patch. No program executed.',next='Review --execute-reviewed and --disk.'))
            record(stage,base,build,io,rows,a.disk,lock)
            pin=seal(stage,lock)
            data,lock=verify(stage,pin)
            data['origin']='fresh'
            if data['status']=='ACCEPT':
                _,inventory,_=b.tree(base,build,data['files'],data['sites'],data['winner'],dest=stage/'approved')
                require(p.inventory(stage/'approved')==inventory and
                        digest(pack(inventory))==data['builds']['a'+str(data['winner'])]['tree_sha256'],
                        'The final trial differs from the measured sources.')
        from . import discovery_ui
        discovery_ui.write(stage/'evidence.html',data,lock)
        if a.mode!='proof':
            require(p.inventory(base)==build['files'],'Source changed before publication.')
            verify(stage,data['seal'])
            if lock:verify(a.record,a.expect_sha256)
        publish(stage,dest)
        data['next']='Inspect evidence.html and decision.json.'
        if data['status']=='PROPOSED':
            data['next']=f"confirm --record {dest} --expect-sha256 {data['seal']} --cases NEW.json --disk IMAGE --execute-reviewed --out CHECK"
        return emit(data)
