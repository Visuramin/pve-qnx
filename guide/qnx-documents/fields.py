"""Offline field check for the bundled upstream CLI outputs. No compiled code is run."""
import json
from pathlib import Path
from referee import require, typed, exact

def verify(path):
    record=json.loads(path.read_bytes())
    all_words=set()
    for stage in ('selection','confirmation'):
        rows=record[stage]['rows']
        tokens=set()
        totals={}
        for system in ['linux-a0','linux-a1','qnx-a0','qnx-a1']:
            good=wrong=fields=0
            for r in rows:
                src,original_values=typed(r['input'])
                result,values=typed(r[system])
                require(len(original_values)==len(values)==5,'Missing fields')
                good+=src==result
                fields+=len(values)
                wrong+=sum(exact(x)!=exact(y) for x,y in zip(original_values,values))
                tokens.update(map(exact,original_values))
            totals[system]=dict(documents=len(rows),matching=good,fields=fields,incorrect=wrong)
        require(totals==record[stage]['totals'],'Recomputed values disagree')
        require(not all_words.intersection(tokens),'Repeated real value across stages')
        all_words.update(tokens)
        print(stage,len(tokens),'distinct real values',json.dumps(totals,sort_keys=True))

if __name__=='__main__':
    verify(Path(__file__).with_name('nested.json'))
