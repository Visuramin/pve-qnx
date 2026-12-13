"""Exercise the shipped, pinned case study. Never run a user program here."""
from pathlib import Path
import os
import sys
import subprocess
import tempfile
import unittest
import copy

from portlab import discover as d
from portlab.discovery_proof import decide, readback
from portlab.discovery_io import protocol,jsonword
from portlab.field import read, pack


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.temp.name)
        cls.record=d.restore_example(cls.root/'test')
        cls.final,cls.search=d.verify(cls.record)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_application(self):
        s=self.search
        self.assertEqual(self.final['status'],'ACCEPT')
        self.assertEqual(s['status'],'PROPOSED')
        self.assertEqual(len(s['table']),2**len(s['sites']))
        self.assertEqual(len(s['proof']),3)
        for x in s['proof']:
            self.assertTrue(x['witness'])
            self.assertEqual(x['without']^(1<<x['site']),s['winner'])
        self.assertFalse({x['input'] for x in s['rows']} & {x['input'] for x in self.final['rows']})

    def test_status_changes(self):
        def corrupt(data,key,system):
            v=copy.deepcopy(data)
            v['parsed'][key][system][0]['correct']=False
            return v
        self.assertEqual(decide(corrupt(self.final,'a7','qnx'),self.search)['status'],'REJECT')
        self.assertEqual(decide(corrupt(self.final,'a7','linux'),self.search)['status'],'REJECT')
        self.assertEqual(decide(corrupt(self.final,'a0','linux'),self.search)['status'],'REVIEW')
        altered=copy.deepcopy(self.search)
        for row in altered['parsed']['a0']['qnx']:row['correct']=True
        self.assertEqual(decide(altered)['status'],'KEEP')
        self.assertEqual(decide(altered)['table'][1]['verdict'],'REJECT')

    def test_dormant_and_uncertain(self):
        altered=copy.deepcopy(self.search)
        for row in altered['parsed']['t7']['qnx']:row['events']=[e for e in row['events'] if e[0]!=1]
        self.assertEqual(decide(altered)['status'],'REVIEW')
        altered=copy.deepcopy(self.search)
        altered['files'][0]['header_references'].append('unresolved')
        self.assertEqual(decide(altered)['status'],'REVIEW')

    def test_no_approval_from_offline_data(self):
        out=self.root/'review'
        cmd=[sys.executable,'-B',str(d.p.ROOT/'workflow.py'),'proof','--record',str(self.record),'--out',str(out)]
        run=subprocess.run(cmd,capture_output=True)
        self.assertEqual(run.returncode,0,run.stdout)
        self.assertIn(b'untrusted replay',run.stdout)
        self.assertFalse((out/'approved').exists())
        self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,13)
        self.assertTrue((out/'evidence.html').is_file())
        with self.assertRaises(ValueError):d.verify(self.record,'0'*64)

    def test_bounded_search(self):
        for n in range(1,11):
            masks=d.b.masks(n)
            self.assertEqual(len(set(masks)),len(masks))
            self.assertLessEqual(len(masks),32)
            if n<=4:self.assertEqual(masks,list(range(1<<n)))
            else:self.assertLess(len(masks),1<<n)

    def test_protocol(self):
        self.assertEqual(jsonword('[-0.0]'),'8000000000000000')
        for bad in ['["1.0"]','[1]','[0.3, 2]','[1.0] extra']:
            with self.assertRaises(ValueError):jsonword(bad)
        with self.assertRaises(ValueError):protocol(self.search['io'],self.search['rows']*2)
        with self.assertRaises(ValueError):protocol(dict(self.search['io'],argv=['two words']),self.search['rows'])
        with self.assertRaises(ValueError):d.b.inspect(self.record/'record/original',dict(self.search['build'],selected={}))
        with self.assertRaises(ValueError):d.b.inspect(self.record/'record/original',dict(self.search['build'],rows=[]))

    def test_directory_collision(self):
        a=self.root/'temp'
        b=self.root/'taken'
        a.mkdir()
        b.mkdir()
        (a/'t').write_bytes(b'abc')
        with self.assertRaises((ValueError,OSError)):d.publish(a,b)
        self.assertEqual(list(b.iterdir()),[])
        self.assertEqual((a/'t').read_bytes(),b'abc')

    def test_rehashed_malformed_record(self):
        # Deliberately regenerate the updated raw and stream digests.
        with tempfile.TemporaryDirectory() as tmp:
            folder=d.restore_example(Path(tmp)/'sample')
            rec=folder/'record'
            raw=rec/'qnx-a7.txt'
            raw.write_bytes(raw.read_bytes().split(b'\n@pve-row 1\n')[0])
            execution=read(rec/'execution.json')
            execution['runs']['a7']['qnx']['stdout_and_stderr']=d.digest(raw.read_bytes())
            (rec/'execution.json').write_bytes(pack(execution))
            with self.assertRaisesRegex(ValueError,'Missing or excess'):readback(rec,self.search)

    def test_lock_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            rec=d.restore_example(Path(tmp)/'sample')/'record'
            build=read(rec/'builds.json')
            build['a7']['arms']['linux']['binary_sha256']='0'*64
            (rec/'builds.json').write_bytes(pack(build))
            with self.assertRaisesRegex(ValueError,'locked build'):readback(rec,self.search)
