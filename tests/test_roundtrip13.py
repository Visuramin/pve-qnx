import tempfile
import unittest
from pathlib import Path
from portlab.roundtrip import positions, check, write
from portlab.field import read,pack


class Draft(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work=Path(self.tmp.name)
        self.src=self.work/'readings.ndjson'
        self.src.write_text('{"x/y":[2.0,"2.0",-0.0],"serial":51}\n')
        self.out=self.work/'own'

    def test_pointers(self):
        p=positions(self.src.read_text())
        self.assertEqual(p[0]['pointer'],'/x~1y/0')
        self.assertEqual(p[-1]['binary64'],'8000000000000000')

    def test_overlapping(self):
        write(self.src,self.out)
        self.src.write_text('[20e-1]\n')
        with self.assertRaisesRegex(ValueError,'Overlapping'):
            write(self.src,self.work/'alias',compare=self.out)
        self.assertFalse((self.work/'alias').exists())

    def test_chunk_boundaries(self):
        write(self.src,self.out,batch=512,generate=513)
        rows=check(self.out)
        self.assertEqual(len(rows),513)
        self.assertIn('"2.0"',rows[0]['input'])
        self.assertIn('"serial":51',rows[0]['input'])
        p=self.out/'index.json'
        m=read(p)
        m['parts'].reverse()
        p.write_bytes(pack(m))
        with self.assertRaisesRegex(ValueError,'reordered'):
            check(self.out)

    def test_damaged_and_existing(self):
        write(self.src,self.out)
        p=self.out/'cases-0000.json'
        p.write_bytes(b'[]')
        with self.assertRaises(ValueError):check(self.out)
        with self.assertRaises(ValueError):write(self.src,self.out)
        self.assertEqual(p.read_bytes(),b'[]')
