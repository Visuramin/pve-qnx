import json
from pathlib import Path
import shutil
import tempfile
import unittest
from guide.lua.extended import qualify as q


class LuaExtended(unittest.TestCase):
    record=q.HERE/"record"

    def test_exact_replay_and_known_signed_cases(self):
        saved=q.replay(self.record)
        self.assertEqual(saved["status"],"ACCEPT_RESTRICTED_LUA_DECIMAL_FORMATS")
        self.assertEqual(saved["systems"]["qnx"]["groups"]["known/f"]["corrected"],[1,2])
        self.assertEqual(saved["repeated_v10_rows"],179)
        self.assertEqual(saved["new_suite_rows"],736)
        self.assertEqual(q.oracle("44a52d02c7e14af6","%+f"),"+49999999999999995805696.000000")
        self.assertEqual(q.oracle("4340000000000000","%+f"),"+9007199254740992.000000")

    def test_precision_ranges_are_separate(self):
        baseline={word for _,word,_ in q.old.series()}
        cases=[(word,form) for group,word,form,_ in q.series() if group=="holdout"]
        self.assertEqual(len({w for w,_ in cases}),500)
        self.assertFalse(baseline.intersection(w for w,_ in cases))
        for family in "feEgG":
            self.assertEqual([int(form.split(".")[1][:-1]) for _,form in cases if form[-1]==family],list(range(100)))

    def test_flags_rounding_and_hex_equivalence(self):
        self.assertEqual(q.oracle("4004000000000000","%+010.0f"),"+000000002")
        self.assertEqual(q.oracle("8000000000000000","%# .0f"),"-0.")
        self.assertEqual(q.oracle("4023ffffffffffff","%#.0g"),"1.e+01")
        self.assertEqual(q.oracle("3ff0000000000000","%-#08.3G"),"1.00    ")
        self.assertEqual(q.oracle("3ff0000000000000","%#01.0E"),"1.E+00")
        for s in ("0x1p+0","0x8.0p-3","0X0.4P+2"):
            self.assertTrue(q.equivalent_hex("3ff0000000000000",s))
        self.assertFalse(q.equivalent_hex("8000000000000000","0x0p+0"))
        self.assertFalse(q.equivalent_hex("3ff0000000000000","0x1.00000000000001p+0"))

    def test_semantic_replay_with_updated_digests(self):
        for attack in ("signed","length","duplicate","invalid","native","guard","binary","identity"):
            with self.subTest(case=attack), tempfile.TemporaryDirectory() as top:
                path=Path(top)/"record"
                shutil.copytree(self.record,path)
                arm="qnx-guards" if attack=="guard" else "qnx-extended"
                file=path/(arm+".txt")
                rows=file.read_bytes().splitlines(keepends=True)
                if attack=="signed": rows[179]=rows[179].replace(b"5696.",b"5695.")
                if attack=="length": rows[179]=rows[179].replace(b"\t31\t",b"\t30\t")
                if attack=="duplicate": rows[200]=rows[199]
                if attack=="invalid": rows[-1]=rows[-1].replace(b"-1\terror",b"1\t[0]")
                if attack=="native": rows[-10]=rows[-10].replace(b"[",b"[x")
                if attack=="guard": rows[0]=b"PASS\n"
                if attack=="identity": (path/"identity.txt").write_bytes(b"QNX 7 x86pc\n")
                file.write_bytes(b"".join(rows))
                build=json.loads((path/"build.json").read_bytes())
                if attack=="binary":
                    build["binaries"][arm]=build["binaries"]["qnx-fixed"]
                    q.old.decimal.save(path/"build.json",build)
                rec=json.loads((path/"executions.json").read_bytes())
                rec[arm]=q.receipt(arm,build["binaries"][arm],file.read_bytes())
                q.old.decimal.save(path/"executions.json",rec)
                q.old.decimal.save(path/"manifest.json",q.fingerprint(path))
                with self.assertRaises(ValueError):
                    q.evaluate(path)
