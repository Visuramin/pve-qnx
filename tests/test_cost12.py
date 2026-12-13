"""Portable counterexamples. Synthetic fixtures never count as target observations."""
import base64
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

_file=Path(__file__).resolve().parents[1]/"guide/qnx-cost/review.py"
_spec=spec_from_file_location("archive_cost_review",_file)
review=module_from_spec(_spec)
_spec.loader.exec_module(review)

class CostReview(unittest.TestCase):
    def test_paired_median_is_not_ratio_of_medians(self):
        r=review.compare([1,10,100],[2,100,110])
        self.assertEqual(r["paired_median_overhead_pct"],100)
        self.assertEqual(r["ratio_of_separate_medians_overhead_pct"],900)
        self.assertEqual(r["raw_ratios"],[2,10,1.1])

    def test_invalid_pairs(self):
        for a,b in (([],[]),([1],[]),([0],[1]),([1],[float("nan")]),([1],[float("inf")])):
            with self.assertRaises(ValueError):
                review.compare(a,b)

    def test_incomplete_historical_session(self):
        with self.assertRaises(ValueError):
            review.historical("ROW 0 native\n0 3120 10 20\n",{"v10":{}})

    def test_balanced_order_and_all_exits_required(self):
        order=[(-1,0),(-1,1)]+[(i,(i+j)%2) for i in range(18) for j in range(2)]+[(-2,0),(-2,1)]
        raw="CLOCK 0 1\n"+"".join(f"RUN {i} {v} 20 0 0 120\n" for i,v in order)
        for i in (0,1):
            raw+=f"BEFORE_EOF {i} 4000\nASINFO {i} 0 10 10 4 6\nPAGES {i} 1 8 6 3 2\n"
        self.assertEqual(review.timings(raw,"qnx")["elapsed_ns"]["pairs"],18)
        for old,new in (("RUN 1 1","RUN 1 0"),(" 0 120"," 1 120"),
                        (" 0 120"," 0 119"),("ASINFO 1 0","ASINFO 1 5"),
                        ("PAGES 1 1","PAGES 1 512")):
            with self.assertRaises(ValueError):
                review.timings(raw.replace(old,new,1),"qnx")

    def test_ipc_must_reproduce_sender_and_controls(self):
        ref="MATCH 0000000000000000 0000000000000000 0000000000000000"
        raw="".join(f"BEGIN {i} 100 {200+i}\n0 {ref}\nTRUNCATED EINVAL\nEMPTY ETIMEDOUT\n"
                    for i in (0,1))
        def receipt(text):
            return review.ipc(text,{"native":[ref],"trial":[ref]},[ref])
        self.assertEqual(receipt(raw)["trial"]["transported"],1)
        for old,new in (("200","100"),("0 MATCH","1 MATCH"),("MATCH","CHANGED"),
                        ("0000","0001"),("ETIMEDOUT",""),("EINVAL","SUCCESS")):
            with self.assertRaises(ValueError):
                receipt(raw.replace(old,new,1))

    def test_serial_payload_bound_to_capture(self):
        data=b"record\n"
        body=base64.b64encode(data).decode()+"\n"
        tag="0123456789abcdef"
        raw=(f"BEGIN{tag}; cd /data/pve && export LC_ALL=C TZ=UTC0 && base64 result; rc=$?;\n"
             f"BEGIN{tag}\n{body}\nEND{tag} 0\n")
        cmd=[dict(command="base64 result",stdout_sha256=sha256(body.encode()).hexdigest())]
        review.replay_serial(raw,cmd,[data])
        for text,out in ((raw,[b"other"]), (raw.replace(" 0\n"," 2\n"),[data]),
                         (raw.replace(body,"YQ==\n"),[data]),(raw.replace("base64","echo"),[data])):
            with self.assertRaises(ValueError):
                review.replay_serial(text,cmd,out)

    def test_memory_milestones_cannot_be_dropped(self):
        raw="".join(f"POINT {i} {n} 300 200 0 20\n" for i in range(2) for n in range(0,121,12))
        self.assertEqual(review.points(raw)["native"]["samples"],11)
        with self.assertRaises(ValueError):
            review.points(raw.replace("POINT 1 24","POINT 1 12"))

if __name__=="__main__":
    unittest.main()
