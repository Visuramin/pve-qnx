"""Recalculate a paired display and notification study without imports from PVE.
Use the original guide directory, the sealed corpus and a separately retained pin.
"""
from pathlib import Path
import argparse
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from referee import review, read, sha, check


def verify(selection, confirmation, corpus, pin):
    sealed=read(corpus/'sealed.json')
    check(sha(HERE/'reserve.py')==sealed['generator'],'Changed reserve generator.')
    if 'scale_extension' in sealed:
        check(sha(HERE/'wide.py')==sealed['scale_extension'],'Changed scale generator.')
    check(sha(confirmation/'lock.json')==pin,'Expected a separately retained confirmation digest.')
    result={}
    for folder,phase,parent in ((selection,'selection',None),(confirmation,'reserve',selection)):
        receipt=read(folder/'lock.json')
        check(receipt['scope']==phase and receipt['approval_issued'] is False and
              receipt['usable_for_export'] is False,'Invalid measurement authority.')
        check(receipt['parent']==(sha(parent/'lock.json') if parent else None),'Wrong selection.')
        identity=receipt['identity']
        check(sha(corpus/'sealed.json')==identity['sealed'] and
              sha(folder/'data.json')==sealed[phase]==sha(corpus/(phase+'.json')),'Different inputs.')
        check(sha(folder/'runs.json')==receipt['runs'] and sha(folder/'review.json')==receipt['report'],
              'Incorrect command or report identity.')
        check(identity==read(folder/'environment.json')['prepared'],'Wrong experiment.')
        for name in ('stage.py','consumer.c','referee.py','emit.h'):
            check(identity['helpers'][name]==sha(HERE/name),'Wrong implementation.')
        if parent:
            check(identity==read(parent/'lock.json')['identity'],'Rebuilt binary or policy differs.')
        computed=review(folder,parent)
        check(json.loads(json.dumps(computed))==read(folder/'review.json'),'Recalculation failed.')
        check(computed['winner']==receipt['winner'] and computed['status']==receipt['status']
              and receipt['status']==('PROPOSED' if parent is None else 'MEASURED'),'Review required.')
        result[phase]=dict(mask=computed['winner'],display=computed['display'],
                           notifications=computed['ipc']['exact'],records=computed['ipc']['rows'])
    return dict(schema_version=1,status='OFFLINE_RECHECK',pin=pin,measurements=result,
                approval_issued=False,usable_for_export=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('selection',type=Path)
    parser.add_argument('confirmation',type=Path)
    parser.add_argument('corpus',type=Path)
    parser.add_argument('pin')
    a=parser.parse_args()
    print(json.dumps(verify(a.selection,a.confirmation,a.corpus,a.pin),indent=2))
