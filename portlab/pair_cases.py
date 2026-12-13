"""Create a bounded, one-record-per-line decimal-pair contract."""
import argparse
import sys
from pathlib import Path
from .contract import DECIMAL, pair, word
from .field import pack, require
from .discovery_io import protocol


def derive(lines):
    rows=[]
    for index,line in enumerate(lines,1):
        fields=line.split(",")
        require(len(fields)==2, f"Line {index} needs exactly two comma-separated fields.")
        if all(DECIMAL.fullmatch(x) for x in fields):
            row=dict(input=line,expected=",".join(map(word,fields)),group="pair")
        else:
            row=dict(input=line,expected="",exit=2,stderr="invalid pair\n",group="invalid")
        pair(row)
        rows.append(row)
    protocol(dict(kind="decimal-pair",input="stdin",output="stdout",argv=[]),rows)
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path,help="ASCII lines. No quotes or spaces. An empty field or ? means rejection.")
    parser.add_argument("--out",type=Path,required=True,help="new JSON case file")
    a=parser.parse_args()
    try:
        require(a.input.stat().st_size<=9*1024**2,"Input exceeds 9 MiB.")
        rows=derive(a.input.read_text(encoding="ascii").splitlines())
        with a.out.open("xb") as f:
            f.write(pack(rows))
    except (OSError,ValueError,OverflowError) as exc:
        print(pack(dict(schema=1,status="REVIEW",approval_issued=False,usable_for_export=False,reason=str(exc))).decode(),end="")
        return 13
    print(pack(dict(schema=1,status="PLAN",approval_issued=False,usable_for_export=False,
                    method="two binary64 words, nearest ties to even",rows=len(rows),
                    negative_controls=sum(bool(row.get("exit")) for row in rows))).decode(),end="")
    return 0


if __name__=="__main__":
    sys.exit(main())
