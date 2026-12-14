"""A failed observation cannot justify changing a call site."""
import unittest

from portlab.console import adjudicate, compare, validate
from replay import check


class ConsoleWitnesses(unittest.TestCase):
    def setUp(self):
        self.word = '3ff4000000000000'
        self.trace = '@pve6 ' + self.word + '\n'
        self.text = '1.250000\n'
        self.control = (0, '', 'invalid\n')
        self.data = dict(policy='terminal6-v1', argv=[], tail='end\n',
                         rows=[dict(input='1.25', words=[self.word], stdout=self.text)],
                         negative=[dict(input='oops', exit=0, stderr='invalid\n', stdout='')])
        validate(self.data)
        self.stdout = self.text + self.data['tail']
        self.table = {f'a{i}': dict(choice=[i], qnx=dict(bytes=1000+i, code=500+i))
                      for i in (0, 1)}

    def readout(self, text=None, trace=None, normal_error='', exit_code=0, traced_text=None, control=None):
        out = self.stdout if text is None else text
        plain = [(exit_code, out, normal_error), self.control]
        traced = [(exit_code, out if traced_text is None else traced_text,
                   self.trace if trace is None else trace), control or self.control]
        return compare(self.data, plain, traced)

    def verdict(self, **kwargs):
        good = self.readout()
        runs = dict(a0=dict(linux=good, qnx=self.readout(**kwargs)),
                    a1=dict(linux=good, qnx=good))
        return adjudicate(self.table, runs)['status']

    def test_real_mismatch_is_still_a_witness(self):
        self.assertEqual(self.verdict(), 'KEEP')
        self.assertEqual(self.verdict(trace='@pve6 3ff4000000000001\n'), 'PROPOSED')
        self.assertEqual(self.verdict(text='1.250001\nend\n'), 'PROPOSED')

    def test_incomplete_observation_cannot_propose_an_edit(self):
        wrong = '@pve6 3ff4000000000001\n'
        cases = {
            'missing word': dict(trace=''),
            'extra word': dict(trace=wrong+self.trace),
            'trace diagnostic': dict(trace=wrong+'diagnostic\n'),
            'different traced output': dict(trace=wrong, traced_text='changed\nend\n'),
            'exit failure': dict(trace=wrong, exit_code=1),
            'ordinary stderr': dict(trace=wrong, normal_error='warning\n'),
            'negative control': dict(trace=wrong, control=(1, '', 'invalid\n')),
            'short output': dict(text=''),
            'missing tail': dict(text='1.25\n'),
            'extra output': dict(text='extra\n'+self.stdout),
        }
        for defect, options in cases.items():
            with self.subTest(defect=defect):
                self.assertEqual(self.verdict(**options), 'REVIEW')

    def test_both_pinned_yajl_phases_have_complete_witnesses(self):
        # The public streams are historical fixtures. No execution or approval occurs here.
        index = check.load('runs')
        table = {k: dict(choice=b['choice'], qnx=dict(bytes=b['file_bytes'],
                       code=b['executable_section_bytes'])) for k, b in index['builds'].items()}
        for phase, size in [('select', 24), ('confirm', 48)]:
            sheet = check.load(phase)
            check.verify_phase(sheet, size)
            data = sheet['contract']
            controls = [(r['exit'], r['stdout'], r['stderr']) for r in sheet['error_responses']]
            scores = {}
            for tag in table:
                scores[tag] = {}
                for system in ('linux', 'qnx'):
                    sample = sheet['streams'][system][tag]['sample']
                    rows = sheet['measurements'][sample]
                    stdout = ''.join(check.line(*r[:2]) for r in rows) + data['tail']
                    trace = ''.join('@pve6 '+w+'\n' for r in rows for w in r[2:])
                    scores[tag][system] = compare(data, [(0, stdout, ''), *controls],
                                                  [(0, stdout, trace), *controls])
            verdict = adjudicate(table, scores, index['objective'])
            self.assertEqual(verdict['winner'], 'a9')
            self.assertEqual([w['without'] for w in verdict['witnesses']], ['a8', 'a1'])
