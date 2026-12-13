"""Small exhaustive and bounded interaction checks. No guest, compiler or network."""
from contextlib import redirect_stdout
import io
import json
import random
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

from portlab import search
from portlab.discover import copy_search
from portlab.discovery_proof import decide


class SearchRegressions(unittest.TestCase):
    def run_model(self, n, evaluate, visible, *, replay=False, suppress_trace=False):
        sites = [dict(path=str(i//2)) for i in range(n)]
        scores, builds, waves = {}, {}, []
        jobs = search.seed(n)
        advance = search.replay_v14 if replay else search.advance
        trace = [dict(events=[[i, 1, '0', '1'] for i in active]) for active in visible]
        while jobs:
            self.assertLess(len(waves), 5)
            waves.append(jobs)
            for mask in jobs:
                self.assertTrue(0 <= mask < 1 << n)
                self.assertNotIn(mask, scores)
                scores[mask] = ([], evaluate(mask))
                builds['a'+str(mask)] = dict(patch_bytes=20*mask.bit_count())
            self.assertLessEqual(len(scores), 128)
            jobs = advance(sites, builds, scores, trace, len(waves))
        winner = search.pick(sites, builds, scores)
        probe = winner or 0
        parsed = {'a'+str(m):{system:[dict(correct=i not in errs)
                                      for i in range(1,len(trace)+1)]
                             for system, errs in zip(('linux','qnx'), pair)}
                  for m,pair in scores.items()}
        # The winning trace is separate. A passing score without an active
        # witness can never validate an edit or substitute for confirmation.
        parsed['t'+str(probe)] = {'qnx':[dict(events=[] if suppress_trace else
            [[j,1,'0','1'] for j in range(n) if probe>>j&1]) for row in trace]}
        result = decide(dict(sites=sites, parsed=parsed, order=list(scores), builds=builds,
                             files=[], probe=probe, rows=[{} for row in trace],
                             overlap={}, waves=waves))
        self.assertEqual(result['winner'], winner)
        self.assertNotEqual(result['status'], 'ACCEPT')
        if result['status']=='PROPOSED':
            self.assertTrue(all(p['witness'] for p in result['proof']))
            self.assertFalse(evaluate(winner))
            self.assertTrue(all(evaluate(t) for t in search.confirmation(winner) if t!=winner))
        return result

    def test_recover_twelve_previously_inconclusive_models(self):
        for n in (9,11,63):
            for seed in (8748,339,9411):
                order = list(range(n))
                random.Random(seed).shuffle(order)
                a, b, guard = (1<<order[k] for k in (0,-1,3))
                need = a | b
                cases = [(lambda m: [] if m&need==need and not m&guard else [1],
                          [order[:1]])]
                if n==63:
                    ties = a | 1<<order[1]
                    cases.append((lambda m: [] if m&ties else [1], [order[:4]]))
                for evaluate, visible in cases:
                    with self.subTest(n=n, seed=seed, visible=visible):
                        self.assertEqual(self.run_model(n,evaluate,visible,replay=True)['status'],'REVIEW')
                        self.assertEqual(self.run_model(n,evaluate,visible)['status'],'PROPOSED')

    def test_partner_only_changes_a_previously_correct_row(self):
        for n in (7,9,11,15,16,33,63):
            for seed in (110957,301153,481213):
                order = list(range(n))
                random.Random(seed).shuffle(order)
                a,b,c = (1<<i for i in order[:3])
                def evaluate(m):
                    wrong = [] if m&a else [1]
                    if bool(m&a) != bool(m&b) or m&c:
                        wrong.append(2)
                    return wrong
                visible = [order[:1],order[:3]]
                with self.subTest(n=n, seed=seed):
                    result = self.run_model(n,evaluate,visible)
                    self.assertEqual((result['winner'], result['status']), (a|b,'PROPOSED'))
                    self.assertEqual(self.run_model(n,evaluate,visible,suppress_trace=True)['status'],'REVIEW')

    def test_grouped_success_retains_original_query_count(self):
        for n in (16,63):
            def evaluate(m):
                return [] if m&7==7 and not m&8 else [1]
            result = self.run_model(n,evaluate,[[0,1,2,3]])
            self.assertEqual((result['explored'], result['winner']), (17,7))

    def test_unchanged_and_bounded_failure(self):
        for n in (7,16,63):
            self.assertEqual(self.run_model(n,lambda m:[],[[0]])['status'],'KEEP')
            self.assertEqual(self.run_model(n,lambda m:[1],[[0]])['status'],'REVIEW')

    def test_old_proposal_is_read_only(self):
        with patch('portlab.discover.verify',return_value=({'status':'PROPOSED','v14':True},None)):
            with self.assertRaisesRegex(ValueError,'Replay only'):
                copy_search(Path('.'),Path('.'),'a'*64)

    def test_both_confirm_commands_share_the_atomic_handoff(self):
        import workflow
        args = ['workflow.py','confirm','--record','selection','--expect-sha256','b'*64,
                '--cases','fresh.json','--out','confirmation','--disk','disk','--execute-reviewed']
        with patch.object(sys,'argv',args), patch('portlab.guide.process') as guided:
            guided.return_value = dict(status='REVIEW',reason='a bounded decision')
            with redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(workflow.main(),13)
            self.assertEqual(json.loads(buf.getvalue()), guided.return_value)
            ns = guided.call_args.args[0]
            self.assertEqual((ns.action,ns.expect_sha256,ns.out),('confirm','b'*64,Path('confirmation')))
            self.assertFalse(guided.call_args.kwargs['interactive'])
            self.assertTrue(ns.execute_reviewed)
            guided.side_effect = OSError('handoff write failed')
            with redirect_stdout(io.StringIO()) as buf:
                self.assertEqual(workflow.main(),13)
            record = json.loads(buf.getvalue())
            self.assertFalse(record['approval_issued'])
            self.assertFalse(record['usable_for_export'])
            self.assertEqual(record['status'],'REVIEW')

if __name__=='__main__':
    unittest.main()
