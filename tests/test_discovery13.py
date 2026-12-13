"""End-user guarantees of the measured search. No guest required."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from portlab import search
from portlab.contract import typed, word, separation
from portlab.discovery_io import parse, protocol
from portlab.discovery_proof import decide
from portlab.discovery_measure import next_job
from portlab.discover import restore_example, verify, copy_search
from portlab.field import pack


class RealDocuments(unittest.TestCase):
    def test_followup_wave_without_original(self):
        pending = {3, 7, 14, 24}
        results = {}
        while pending:
            mask = next_job(pending, results)
            results[mask] = [1, 4]
            pending.remove(mask)
        self.assertEqual(list(results), [3, 24, 7, 14])

    def test_equivalent_order_and_exponent(self):
        self.assertEqual(typed('{"b":1.00,"a":[-0.0,3,true]}'),
                         typed('{"a":[-0e0,3,true],"b":10e-1}'))

    def test_types_and_shape(self):
        variants=['1','1.0','true','null','"1"','["real","3ff0000000000000"]',
                  '{"real":"3ff0000000000000"}','0.0','-0.0','[]','{}','[1]','[1,1]']
        self.assertEqual(len(set(map(typed,variants))),len(variants))
        for bad in ['{"x":1,"x":2}','NaN','Infinity','1.2 junk','1.0e5999']:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                typed(bad)

    def test_aliases(self):
        for token in ['1.00','10e-1','1.00000000000000000001']:
            with self.assertRaises(ValueError):
                separation('json-tree',[{'input':'{"a":1.0}'}],[{'input':'['+token+']'}])
        a=separation('text',[{'input':'1.5'}],[{'input':'-1.5'}])
        self.assertEqual(a['counts']['binary64']['shared'],0)
        b=separation('text',[{'input':'not-a-number'}],[{'input':'2.0'}])
        self.assertTrue(b['coverage'].startswith('partial'))

    def test_every_field(self):
        io=dict(kind='json-tree',input='stdin',output='stdout',argv=[])
        rows=[dict(input='[1.0,2.0]',expected='[1.0,2.0]',group='nested')]
        protocol(io,rows)
        for val in ['[1.0,2]','[1.0]','[1.0,2.00000000001]','[2.0,1.0]']:
            data=('\n@pve-row 0\n'+val+'\n\n@pve-err 0\n\n@pve-file\n').encode()
            self.assertFalse(parse(data,io,rows,1,False)[0]['correct'])

    def test_negative_zero(self):
        self.assertEqual(word('-0.00'),'8000000000000000')


class AdaptiveSearch(unittest.TestCase):
    def test_reference_grid(self):
        for n in range(1,7):
            self.assertEqual(search.initial(n),list(range(1<<n)))
        for n in range(7,17):
            masks=search.initial(n)
            self.assertEqual(len(set(masks)),2+2*n)
            self.assertIn((1<<n)-1,masks)
        for n in [0,17]:
            with self.assertRaises(ValueError):search.initial(n)

    def test_interaction_even_when_no_single_fixes_anything(self):
        sites=[dict(path=str(i)) for i in range(11)]
        scores={m:([],[1]) for m in search.initial(11)}
        trace=[{'events':[[i,1,'a','b',6,0] for i in [1,4,6,7]]}]
        batch=search.expand(sites,{},scores,trace,1)
        win=(1<<1)|(1<<4)|(1<<7)
        self.assertIn(win,batch)
        self.assertTrue(set(search.confirmation(win))<=set(batch)|set(scores))

    def test_every_rollback(self):
        for i in [1,7,30,93,211,65535]:
            self.assertEqual(set(search.confirmation(i)),{0,i}|{i-(1<<b) for b in range(16) if (i>>b)&1})

    def test_correct_large_mask_needs_fresh_removals(self):
        sites=[dict(path=str(i)) for i in range(10)]
        mask=1022
        scores={m:([],[] if m==mask else [2]) for m in search.initial(10)}
        got=search.expand(sites,{'a1022':dict(patch_bytes=42)},scores,[],1)
        self.assertTrue(set(search.confirmation(mask))<=set(got)|set(scores))

    def test_historical_is_replay_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            folder=restore_example(root/'example')
            checked,s=verify(folder)
            self.assertTrue(checked['legacy'])
            with self.assertRaisesRegex(ValueError,'Replay only'):
                copy_search(folder/'selection',root,s['seal'])

    def test_changed_does_not_mean_necessary(self):
        with tempfile.TemporaryDirectory() as d:
            checked,search_data=verify(restore_example(Path(d)/'example'))
            current=copy.deepcopy(checked)
            current.update(legacy=False,waves=[{}],overlap={'coverage':'complete real fields'})
            self.assertEqual(decide(current,search_data)['status'],'REVIEW')
