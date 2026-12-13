"""Explain a rejected selection. This read-only tool cannot issue a new decision."""
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from referee import review, values, check, read, sha


def diagnose(selection, rejected, corpus, pin):
    check(sha(selection/'lock.json')==pin, 'Unrecognized pin.')
    check(not (rejected/'lock.json').exists(), 'A confirmation is present. Use replay.py.')
    receipt=read(selection/'lock.json')
    check(receipt['status']=='PROPOSED' and receipt['scope']=='selection','Need a search first.')
    check(sha(corpus/'sealed.json')==receipt['identity']['sealed'],'Different corpus.')
    sealed=read(corpus/'sealed.json')
    check(read(rejected/'environment.json')['prepared']==receipt['identity'],'Different build.')
    check(sha(rejected/'data.json')==sealed['reserve'] and
          sha(selection/'data.json')==sealed['selection'],'Input changed.')
    initial=review(selection)
    check(initial['winner']==receipt['winner'],'Lock does not match selection.')
    a=values(read(selection/'data.json'))
    b=values(read(rejected/'data.json'))
    overlap={k:len(a[k]&b[k]) for k in a}
    check(not any(v for k,v in overlap.items() if k!='signs'),'Reused values.')
    # Inspect each arm without selecting a replacement for the failed candidate.
    result=review(rejected)
    locked=receipt['winner']
    details=result['observations']['qnx'][locked]
    check(details['error_rows'] or details['read_mismatches'],'No QNX display failure under this lock.')
    i=details['error_rows'][0] if details['error_rows'] else None
    witness={}
    if i is not None:
        row=read(rejected/'data.json')['display'][i]
        parts=(rejected/f'qnx-a{locked}.stdout').read_text().split('Type some JSON > ')
        witness=dict(row=i,input=row['input'],expected=row['printed'],actual=parts[i+1])
    return dict(schema_version=1,status='REVIEW',kind='OFFLINE_RECHECK',selected=locked,
                reason='The locked candidate did not reproduce the required QNX display.',
                initial=initial['display'],observed=result['display'],diagnostic_mask_scores_only=True,
                locked_qnx_observations=details,example=witness,ipc_only=result['ipc'],
                selection_pin=pin,raw_runs=sha(rejected/'runs.json'),shared=overlap,
                approval_issued=False,usable_for_export=False)


if __name__=='__main__':
    if len(sys.argv)!=5:
        raise SystemExit('Usage: diagnose.py SELECTION REJECTED CORPUS SELECTION_SHA256')
    print(json.dumps(diagnose(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4]),indent=2))
