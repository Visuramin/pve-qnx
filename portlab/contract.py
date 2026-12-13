"""Exact JSON document semantics and discovery/confirmation data separation."""
import json
import re
import struct
from fractions import Fraction
from .field import require

DECIMAL = re.compile(r'(?<![\w.])[-+]?(?:[0-9]+\.[0-9]*|\.[0-9]+|[0-9]+)(?:[eE][-+]?[0-9]+)?(?![\w.])')


def word(t):
    require(len(t) <= 1024 and ('e' not in t.lower() or abs(int(t.lower().split('e')[-1])) <= 5000),
            'Numeric token outside the bounded comparison contract.')
    f = Fraction(t)
    return struct.pack('>d',float(f) if f else (-0.0 if t.startswith('-') else 0.0)).hex()


def typed(raw, collect=None):
    """Canonical typed tree. Do not collapse booleans, integer/real types or signed zeros."""
    def real(t):
        if collect is not None:
            collect.append(t)
        return {'real': word(t)}
    def obj(pairs):
        require(len(dict(pairs)) == len(pairs), 'Duplicate JSON member.')
        return {'object': sorted(pairs)}
    def invalid(t):
        raise ValueError('Non-JSON numeric constant: '+t)
    return json.dumps(json.loads(raw, parse_float=real, parse_int=lambda s:{'integer':s},
                                 object_pairs_hook=obj, parse_constant=invalid),
                      separators=(',',':'),ensure_ascii=True)


def classify_rejection(row, tokens):
    # Only a single terminal trailing comma. The prefix must be exhaustively
    # parseable after removing it. Neither other syntax errors nor range errors
    # are inferred from a nonzero exit.
    raw=row["input"]
    if not (len(raw)>2 and raw[-2:]==",]" and row.get("exit")==1 and
            row.get("expected")=="" and row.get("stderr") and not row.get("stdout")):
        return False
    try:
        typed(raw[:-2]+"]",tokens)
    except (ValueError,OverflowError):
        return False
    return True


def pair(row):
    fields=row["input"].split(",")
    valid=len(fields)==2 and all(DECIMAL.fullmatch(t) for t in fields)
    if valid:
        require(not row.get("exit") and row["expected"]==",".join(map(word,fields)),
                "Supply the two signed binary64 words, comma-separated.")
    else:
        require(len(fields)==2 and row.get("exit")==2 and row["expected"]=="" and
                row.get("stderr")=="invalid pair\n" and all(not s or s=="?" or DECIMAL.fullmatch(s)
                for s in fields), "Only an empty field or ? can be used as an invalid pair.")
    return [t for t in fields if DECIMAL.fullmatch(t)]


def values(kind, rows, historical=False):
    tokens=[]
    complete=True
    for row in rows:
        val=row['input']
        if kind in ('json-real-array','json-tree'):
            if row.get('exit',0):
                complete &= not historical and kind=="json-tree" and classify_rejection(row,tokens)
            else:
                typed(val,tokens)
        elif kind=="decimal-pair":
            tokens.extend(pair(row))
        elif '|' in val and re.fullmatch('[0-9a-f]{16,}',val.split('|')[-1]):
            fields=val.split('|')[:-1]
            tokens.extend(t for t in fields if DECIMAL.fullmatch(t))
            complete &= all(DECIMAL.fullmatch(t) is not None for t in fields)
        elif DECIMAL.fullmatch(val):
            tokens.append(val)
        else:
            complete=False
    return {'inputs':{r['input'] for r in rows},'spellings':set(tokens),
            'rationals':{Fraction(t) for t in tokens}, 'binary64':{word(t) for t in tokens}},complete


def separation(kind, selection, holdout, historical=False):
    if not historical and kind in ("json-tree","decimal-pair") and any(r.get("exit") for r in selection+holdout):
        for group in (selection,holdout):
            require({bool(r.get("exit")) for r in group}=={True,False},
                    "Both phases need positive cases and negative controls.")
    a,ac = values(kind,selection,historical)
    b,bc = values(kind,holdout,historical)
    counts={k:{'selection':len(v),'confirmation':len(b[k]),'shared':len(v & b[k])} for k,v in a.items()}
    require(not counts['inputs']['shared'], 'Confirmation cannot reuse search inputs.')
    for k in ('spellings','rationals','binary64'):
        require(not counts[k]['shared'],'Overlapping numeric '+k+' in confirmation. Use independent values.')
    return dict(coverage='complete real fields' if ac and bc else 'partial: unrecognized or rejected input',
                counts=counts, integer_fields='structural metadata in JSON, not counted as real tokens')
