import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from portlab.console import (adjudicate, code_bytes, compare, frames, validate, variants,
                             verify, materialize, prepare)
from portlab.field import pack
from portlab.project import inventory

class ConsoleEvidence(unittest.TestCase):
    def setUp(self):
        self.data=dict(policy='terminal6-v1',argv=[],tail='',
                       rows=[dict(input='1.25',words=['3ff4000000000000'],stdout='1.250000\n')],
                       negative=[dict(input='oops',exit=0,stderr='invalid\n',stdout='')])
        self.plain=[(0,'1.250000\n',''),(0,'','invalid\n')]
        self.trace=[(0,'1.250000\n','@pve6 3ff4000000000000\n'),self.plain[1]]
        self.table={f'a{i}':dict(choice=[i],qnx=dict(bytes=b,code=c)) for i,(b,c)
                    in enumerate([(1000,600),(1180,800),(1200,700)])}
        self.results={key:dict(linux=dict(ok=True),qnx=dict(ok=key!='a0',bad=[dict(row=0)] if key=='a0' else []))
                      for key in self.table}

    def test_two_objectives(self):
        self.assertEqual(adjudicate(self.table,self.results)['winner'],'a1')
        self.assertEqual(adjudicate(self.table,self.results,'code')['winner'],'a2')
        self.results['a2']['linux']['ok']=False
        self.assertEqual(adjudicate(self.table,self.results,'code')['winner'],'a1')

    def test_keep_and_budget(self):
        self.table['a1']['qnx']['bytes']=1501
        self.table['a2']['qnx']['bytes']=1502
        self.assertEqual(adjudicate(self.table,self.results)['status'],'REVIEW')
        self.results['a0']['qnx']['ok']=True
        self.assertEqual(adjudicate(self.table,self.results)['status'],'KEEP')

    def test_cost_required(self):
        for key in ('code','bytes'):
            t=copy.deepcopy(self.table)
            t['a1']['qnx'][key]=0
            with self.assertRaises(ValueError):adjudicate(t,self.results)
        with self.assertRaises(ValueError):code_bytes(b'ELF')

    def test_stream_status(self):
        self.assertTrue(compare(self.data,self.plain,self.trace)['ok'])
        for bad in [(0,'',''),(1,'','invalid\n'),(0,'extra','invalid\n')]:
            self.assertFalse(compare(self.data,self.plain[:1]+[bad],self.trace)['ok'])
        for bad in [(0,'1.250000\n',''),(0,'1.250000\n','@pve6 3ff4000000000001\n'),
                    (0,'1.250000','@pve6 3ff4000000000000\n')]:
            self.assertFalse(compare(self.data,self.plain,[bad,self.trace[1]])['ok'])

    def test_framing(self):
        self.assertEqual(frames(b'0 1 2\nabc',1),[(0,'a','bc')])
        for raw in (b'0 1 2\nab',b'0 1 2\nabcd',b'0 -1 0\n'):
            with self.assertRaises(ValueError):frames(raw,1)

    def test_distinct_cases_and_finite_words(self):
        self.assertEqual(len(validate(self.data)),2)
        self.data['rows']*=2
        with self.assertRaises(ValueError):validate(self.data)
        self.data['rows'].pop()
        self.data['rows'][0]['words']=['7ff0000000000000']
        with self.assertRaises(ValueError):validate(self.data)

    def test_multimethod_identity(self):
        self.assertEqual(variants([dict(methods=[0,1]),dict(methods=[0,1,2])]),
                         [[0,0],[1,0],[0,1],[1,1],[0,2],[1,2]])

    def test_stale_lock(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'review.json').write_bytes(b'{}')
            with self.assertRaises(ValueError):verify(p,'0'*64)

    def test_order_and_original(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)/'base'
            base.mkdir()
            original=b'printf("%f\\n",v[i++]); printf("%g\\n",v[i++]);\r\n'
            (base/'app.c').write_bytes(original)
            unit=dict(path='app.c',sha256=inventory(base)['app.c'])
            sites=[dict(op='emit',path='app.c',offset=k,end=k+6,token='printf')
                   for k in [0,original.rindex(b'printf')]]
            dst=Path(tmp)/'dst'
            materialize(base,dst,[unit],sites,[2,1])
            result=(dst/'app.c').read_bytes()
            self.assertIn(b'pve_line2("%f\\n",v[i++]); pve_line1("%g\\n",v[i++]);\r\n',result)
            self.assertEqual(result.count(b'i++'),2)
            self.assertEqual((base/'app.c').read_bytes(),original)
            sites[1]['offset']=1
            with self.assertRaises(ValueError):materialize(base,Path(tmp)/'bad',[unit],sites,[2,1])
