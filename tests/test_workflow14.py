import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from portlab import contract, discovery_io, limits, partitions, search, discover
from portlab.pair_cases import derive
from portlab.inspection import envelope, inspect
from portlab.project import ROOT

def docs(x):
    return [dict(input="["+x+"]",expected="["+x+"]",group="real"),
            dict(input="["+x+"1,]",expected="",exit=1,group="trailing",stderr="diagnostic\n")]


class WorkflowTests(unittest.TestCase):
    def test_numeric_rejection(self):
        a,b=docs("1.2"),docs("-2.8")
        r=contract.separation('json-tree',a,b)
        self.assertEqual(r['coverage'],'complete real fields')
        self.assertEqual(r['counts']['binary64']['selection'],2)
        self.assertTrue(contract.separation('json-tree',a,b,True)['coverage'].startswith('partial'))
        for attr,v in (('exit',2),('input','[--4.2]'),('input','[2.3,,]'),('expected','stdout'),('stderr','')):
            other=copy.deepcopy(b)
            other[1][attr]=v
            self.assertFalse(contract.values('json-tree',other)[1])
        with self.assertRaises(ValueError):contract.separation('json-tree',a,b[:1])
        with self.assertRaises(ValueError):contract.separation('json-tree',a,docs("1.21"))
        with self.assertRaises(ValueError):contract.separation('json-tree',a[1:],b[1:])

    def test_numeric_rejection_streams(self):
        io=dict(kind='json-tree',argv=[],input='stdin',output='stdout')
        rows=docs("1.2")
        raw=b"\n@pve-row 0\n[1.2]\n@pve-err 0\n\n@pve-file\n\n@pve-row 1\n\n@pve-err 1\ndiagnostic\n\n@pve-file\n"
        def ok(payload):
            return all(row['correct'] for row in discovery_io.parse(payload,io,rows,1,False))
        self.assertTrue(ok(raw))
        for mutated in [raw.replace(b'diagnostic',b'wrong'),raw.replace(b'err 1',b'err 0'),
                        raw.replace(b'row 1\n',b'row 1\n[]'),raw.replace(b'err 0',b'err 1')]:
            self.assertFalse(ok(mutated))

    def test_pairs(self):
        rows=derive(["-8.25,-9.75","1e3,-0.0","?,1.2","1.25,"])
        self.assertEqual(rows[1]["expected"].split(",")[1],"8000000000000000")
        self.assertEqual(rows[2]["exit"],2)
        for bad in ('1,2,3','"1",2','1, 2','bad,2','1,2x'):
            with self.assertRaises(ValueError):derive([bad])
        with self.assertRaises(ValueError):
            contract.separation("decimal-pair",rows,derive(["1000.0,0.9",",4.5"]))

    def test_boundaries(self):
        io=dict(kind="bytes-text",argv=[],input="stdin",output="stdout")
        for n in (511,512,513,4096,4097):
            rows=[dict(input=str(i),group="frame",expected=str(i)) for i in range(n)]
            if n>4096:
                with self.assertRaises(ValueError):discovery_io.protocol(io,rows)
                continue
            driver,inputs=discovery_io.protocol(io,rows)
            raw=b"".join(f"\n@pve-row {i}\n{i}\n@pve-err 0\n\n@pve-file\n".encode() for i in range(n))
            r=partitions.receipt("a"*64,raw,inputs,driver,rows)
            self.assertEqual(len(r.get("chunks",[None])),(n+511)//512)
            if n<=512:continue
            self.assertEqual(n,sum(x["count"] for x in r["chunks"]))
            self.assertNotEqual(r,partitions.receipt("b"*64,raw,inputs,driver,rows))
            with self.assertRaises(ValueError):partitions.receipt("a"*64,raw.split(b'\n@pve-row 512')[0],inputs,driver,rows)
            with self.assertRaises(ValueError):discovery_io.parse(raw.replace(b'row 512',b'row 511'),io,rows,1,False)

    def test_different_budgets(self):
        self.assertEqual(limits.RECORD_FILES,785)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            f=folder/"builds.json"
            f.write_bytes(b"x"*(4194304+1))
            with self.assertRaises(ValueError):discover.p.inventory(folder)
            self.assertIn("builds.json",limits.inventory(folder))
        for n in (511,512,513):
            doc=dict(database=[{}]*64,files=list(range(n)))
            if n==513:
                with self.assertRaises(ValueError):limits.capacity(doc,63,[{}])
            else:
                self.assertEqual(limits.capacity(doc,63,[{}])['max_record_files'],n+273)

    def test_grouped(self):
        for n in [16,18,63]:
            base,full=search.seed(n)
            evidence=[dict(events=[[j,1,"a","b"] for j in (0,1,n-1)])]
            masks=search.advance([{}]*n,{}, {0:([],[1]),full:([],[1])},evidence,1)
            self.assertEqual(len(masks),7)
            self.assertIn(1+(1<<(n-1)),masks)
            self.assertEqual(len(set(masks)),len(masks))
        with self.assertRaises(ValueError):search.seed(64)

    def test_historical_read_only(self):
        folder=ROOT/"examples/six/check"
        actual=inspect(folder,None,26,1)
        self.assertFalse(actual["approval_issued"])
        self.assertEqual(actual["frame"],0)
        self.assertEqual(len(actual["edits"]),3)
        with self.assertRaises(ValueError):inspect(folder,None,26,0)
        with self.assertRaises(ValueError):inspect(folder,None,99,1)
        parent=folder/"selection"
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,"Replay only"):
                discover.copy_search(parent,Path(tmp),discover.digest((parent/"seal.json").read_bytes()))
        for origin in ("pinned replay","untrusted replay","fresh"):
            d=dict(origin=origin,status="ACCEPT",selection="s")
            self.assertFalse(envelope(d,"proof")["approval_issued"])
            self.assertEqual(envelope(d,"confirm")["usable_for_export"],origin=="fresh")
