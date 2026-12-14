"""Host-only synthetic records for paired.c and receiver.c."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

source = Path(__file__).resolve().parents[1] / 'guide/qnx-documents/measure.py'
spec = spec_from_file_location('nested_measure', source)
measure = module_from_spec(spec)
spec.loader.exec_module(measure)


def timing(warmup='0 -1 0 24 1600\n0 -1 1 24 1550\n', loops=24, times=None):
    fixed = [900] * 18 if times is None else times
    return ('CLOCK 10\n' + warmup + ''.join(
        f'1 {i} {arm} {loops} {fixed[i] if arm else 1000}\n'
        for i in range(18) for arm in (i % 2, 1-i % 2))).encode()


class NestedTiming(unittest.TestCase):
    def test_complete_or_doubled_warmup(self):
        self.assertTrue(measure.summarize(timing())['speed_gate'])
        warm = '0 -1 0 24 1499\n0 -1 1 24 1500\n0 -1 0 48 1500\n0 -1 1 48 1500\n'
        self.assertEqual(measure.summarize(timing(warm, 48))['pairs'][0]['processes'], 48)

    def test_preserve_the_speed_thresholds(self):
        for times, accepted in [([950]*15+[1000]*3, False), ([949]*14+[1000]*4, False),
                                (([950]*5+[1000])*3, True), ([951]*18, False),
                                (([900]*4+[1000]*2)*3, False)]:
            self.assertIs(measure.summarize(timing(times=times))['speed_gate'], accepted)

    def test_incomplete_or_unbalanced_samples_are_not_evidence(self):
        raw = timing()
        bad = {
            'no warmup': timing(''),
            'warmup too short': raw.replace(b'1550', b'1400'),
            'loops not calibrated': timing(loops=48),
            'no operations': timing(loops=0),
            'missing pair': raw[:-len(b'1 17 0 24 1000\n')],
            'wrong order': raw.replace(b'1 0 0 24', b'1 0 1 24'),
            'wrong clock': raw.replace(b'CLOCK 10', b'CLOCK 0'),
            'unknown section': raw + b'2 0 0 24 1000\n',
            'truncated line': raw[:-1],
            'different work': raw.replace(b'1 1 1 24', b'1 1 1 48').replace(b'1 1 0 24', b'1 1 0 48'),
            'missing field': raw.replace(b'1 0 0 24 1000', b'1 0 0 24'),
        }
        for defect, capture in bad.items():
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                measure.summarize(capture)


class NestedMessages(unittest.TestCase):
    def setUp(self):
        base = '[1.0,2.0,3.0,4.0,5.0]'
        other = '[1.5,2.0,3.0,4.0,5.0]'
        self.expected = [measure.words(base)]*2
        self.rows = [[dict(stdout=other), dict(stdout=base)], [dict(stdout=base)]*2]
        def frame(s, i):
            fields = measure.words(self.rows[s][i]['stdout'])
            return f'FRAME {s} {i} {int(fields!=self.expected[i])} ' + ' '.join(fields) + '\n'
        self.raw = 'PIDS 40 41 42\n' + frame(0, 0) + frame(1, 0)
        self.raw += ''.join(f'CONTROL {pid} {n} {err}\n'
                            for n, err in [(4,22), (56,22), (48,237), (48,34), (48,33)]
                            for pid in [42, 41])
        self.raw += frame(1, 1) + frame(0, 1) + 'CLOSED 3\nCOMPLETE 2 2 1 0 TIMEOUT\n'

    def parse(self, raw):
        return measure.inspect_ipc(raw.encode(), self.rows, self.expected)

    def test_interleaved_senders(self):
        report = self.parse(self.raw)
        self.assertEqual(report['changed'], [1, 0])
        self.assertEqual(report['controls'], 10)

    def test_require_each_sender_and_each_refusal(self):
        for old, new in [('41 4 22', '42 4 22'), ('42 56 22', '42 4 22'),
                         ('41 48 237', '41 48 34'), ('42 48 33', '42 48 0'),
                         ('41 56 22', '41 48 22'), ('FRAME 1 1', 'FRAME 1 0'),
                         ('FRAME 0 0 1', 'FRAME 0 0 0'), ('3ff8', '3ff0'),
                         ('PIDS 40', 'PIDS 40 40'), ('CLOSED 3', 'CLOSED 0'),
                         ('COMPLETE', 'UNKNOWN'), ('TIMEOUT\n', 'TIMEOUT'),
                         ('CLOSED 3', 'junk\nCLOSED 3')]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                self.parse(self.raw.replace(old, new, 1))
