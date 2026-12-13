"""Read-only local CI entry point. Pass a record folder and your retained SHA-256."""
from pathlib import Path
import argparse
import sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
from portlab.discover import verify,emit

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record',type=Path)
    parser.add_argument('pin')
    a=parser.parse_args()
    try:
        if len(a.pin)!=64:raise ValueError("Provide the independently retained seal digest.")
        data,_=verify(a.record,a.pin)
        data['origin']='pinned replay'
        sys.exit(emit(data))
    except (KeyError,OSError,TypeError,ValueError,RuntimeError,IndexError,AttributeError,OverflowError) as e:
        sys.exit(emit(dict(status='REVIEW',reason=str(e))))
