"""A run has one input, one build and one ordered sequence of immutable chunks."""
from .field import require
from .target import digest
from .limits import BATCH, STREAM

def chunks(rows):
    return [rows[k:k+BATCH] for k in range(0,len(rows),BATCH)]


def run_chunks(invoke, rows):
    results=[]
    for i in range(len(chunks(rows))):
        raw=invoke([] if len(rows)<=BATCH else [str(i)])
        require(len(raw)<=STREAM, 'Shorten the per-case output. Partition exceeds 640000 bytes.')
        results.append(raw)
    return b''.join(results)


def receipt(binary,raw,inputs,driver,rows):
    result=dict(binary=binary,stdout_and_stderr=digest(raw),input=digest(inputs),
                driver=digest(driver),batch_exit=0)
    if len(rows)>BATCH:
        parts=raw.split(b'\n@pve-row ')
        require(len(parts)==1+len(rows) and not parts[0], 'Incomplete batch.')
        result['chunks']=[]
        for k,items in enumerate(chunks(rows)):
            start=k*BATCH
            segment=b''.join(b'\n@pve-row '+p for p in parts[1+start:1+start+len(items)])
            require(len(segment)<=STREAM,'Oversize batch.')
            result['chunks'].append(dict(index=k,first_frame=start,count=len(items),binary=binary,
                input=digest(''.join(t['input']+'\n' for t in items).encode('ascii')),output=digest(segment)))
    return result
