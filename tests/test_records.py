"""Negative controls must identify the exact failing document in each captured program."""
import json
import unittest

from portlab.build import ROOT
from portlab.jansson import replay, verify_build
from portlab.jansson_evidence import evaluate, finite_json


RECORD = ROOT / "jansson-record"


class JanssonRecordTests(unittest.TestCase):
    def test_bundled_raw_paths_still_agree_with_their_decision(self):
        self.assertEqual(replay(RECORD)["decision"], "ACCEPT")

    def test_negative_controls_require_matching_message_token_and_offset(self):
        raw = (RECORD / "linux.txt").read_bytes()
        edits = (
            (b"1 10 10\nreal number overflow", b"1 27 27\nreal number overflow"),
            (b"overflow near '1e309'", b"overflow near '0.0'"),
            (b"ERROR OVERFLOW 27 real number overflow", b"ERROR OVERFLOW 27 invalid token"),
            (b"unexpected token near ']'", b"unexpected runtime fault"),
            (b"invalid token near 'NaN'", b"invalid token near '1e'"),
        )
        for before, after in edits:
            with self.subTest(before=before):
                self.assertIn(before, raw)
                with self.assertRaisesRegex(ValueError, "linux native document"):
                    evaluate(raw.replace(before, after, 1), "linux")

    def test_invalid_candidate_library_diagnostic(self):
        raw = (RECORD / "qnx.txt").read_bytes()
        altered = raw.replace(b"@@RUN 48 bitsc 0\nLOAD file ERROR SYNTAX 4",
                              b"@@RUN 48 bitsc 0\nLOAD file ERROR OVERFLOW 4")
        self.assertNotEqual(raw, altered)
        with self.assertRaisesRegex(ValueError, "qnx candidate document 48"):
            evaluate(altered, "qnx")

    def test_process_order_must_match_the_recorded_batch(self):
        raw = (RECORD / "linux.txt").read_bytes()
        first, second, rest = raw.split(b"@@END\n", 2)
        with self.assertRaisesRegex(ValueError, "Expected process record 0 appn"):
            evaluate(b"@@END\n".join((second, first, rest)), "linux")

    def test_overflow_is_not_a_serialized_finite_value(self):
        for value in ("1e309", "-1e309", "1e12345"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                finite_json('{"v":'+value+',"tail":["end",17,true,null]}')

    def test_complete_recipe_and_distinct_executables_required(self):
        receipt = json.loads((RECORD / "build.json").read_bytes())
        verify_build(receipt)
        with self.assertRaisesRegex(ValueError, "compiler"):
            verify_build(dict(receipt, commands=receipt["commands"][:-1]))
        programs = receipt["executables"]["qnx"]
        programs["appc"] = programs["appn"]
        with self.assertRaisesRegex(ValueError, "repeated"):
            verify_build(receipt)
