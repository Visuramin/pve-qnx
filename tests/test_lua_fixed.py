import json
from pathlib import Path
import shutil
import tempfile
import unittest

from guide.lua.fixed import qualify as q


class LuaFixedTest(unittest.TestCase):
    record = q.HERE / "record"

    def test_replay(self):
        result = q.replay(self.record)
        self.assertEqual(result["decision"], "ACCEPT_LUA_RESTRICTED_FIXED")
        self.assertEqual(result["per_cli"], {"holdout": 76, "boundary": 12, "native": 35, "invalid": 6})
        self.assertEqual(result["arms"]["qnx-decimal"]["legacy_misses"], ["5e+22", "9007199254740993.0"])
        self.assertFalse(result["arms"]["qnx-fixed"]["legacy_misses"])

    def test_wrong_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "Wrong Lua source"):
            q.adapt(b"nb = l_sprintf(buff, maxitem, form, (LUAI_UACNUMBER)n);", b"")

    def test_independent_rounding_and_holdout(self):
        self.assertEqual(q.oracle("44a52d02c7e14af6", "%f"), "49999999999999995805696.000000")
        self.assertEqual(q.oracle("4340000000000000", "%.6f"), "9007199254740992.000000")
        self.assertEqual(q.oracle("8000000000000000", "%.0f"), "-0")
        self.assertEqual(q.oracle("3fe0000000000000", "%.0f"), "0")
        self.assertEqual(q.oracle("3ff8000000000000", "%.0f"), "2")
        held = {word for group, word, _ in q.series() if group == "holdout"}
        self.assertEqual(len(held), 76)
        self.assertFalse(held.intersection(word for _, _, word in q.decimal.cases()))

    def test_invalid_captures_fail_with_updated_receipts(self):
        for change in ("wrong_arm", "short", "duplicate", "holdout", "native", "invalid", "guards"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as folder:
                copy = Path(folder) / "record"
                shutil.copytree(self.record, copy)
                arm = "qnx-guards" if change == "guards" else "qnx-fixed"
                path = copy / (arm + ".txt")
                rows = path.read_bytes().splitlines(keepends=True)
                if change == "wrong_arm":
                    rows = [(copy / "qnx-decimal.txt").read_bytes()]
                elif change == "short":
                    rows.pop()
                elif change == "duplicate":
                    rows[51] = rows[50]
                elif change == "holdout":
                    rows[51] = rows[51].replace(b"[", b"[1")
                elif change == "native":
                    rows[138] = rows[138].replace(b"[", b"[1")
                elif change == "invalid":
                    rows[-1] = rows[-1].replace(b"error", b"[0]")
                else:
                    rows = [b"PASS\n"]
                path.write_bytes(b"".join(rows))
                receipts = json.loads((copy / "executions.json").read_bytes())
                receipts[arm]["output"] = q.digest(path.read_bytes())
                q.decimal.save(copy / "executions.json", receipts)
                q.decimal.save(copy / "manifest.json", q.fingerprint(copy))
                with self.assertRaises(ValueError):
                    q.evaluate(copy)

    def test_changed_build_or_patch_fails_with_updated_manifest(self):
        for change in ("patch", "source", "commands", "duplicate", "binary", "identity", "decision"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as folder:
                copy = Path(folder) / "record"
                shutil.copytree(self.record, copy)
                build = json.loads((copy / "build.json").read_bytes())
                if change == "patch":
                    (copy / "fixed.patch").write_bytes(b"unrelated patch\n")
                elif change == "source":
                    build["sources"]["lstrlib.c"] = build["sources"]["original/lstrlib.c"]
                elif change == "commands":
                    build["commands"][4][0] = "clang-17"
                elif change == "duplicate":
                    build["binaries"]["qnx-fixed"] = build["binaries"]["qnx-decimal"]
                elif change == "binary":
                    build["binaries"]["qnx-fixed"] = "d" * 64
                elif change == "identity":
                    (copy / "identity.txt").write_bytes(b"Linux\n")
                else:
                    q.decimal.save(copy / "decision.json", {"decision": "ACCEPT"})
                q.decimal.save(copy / "build.json", build)
                q.decimal.save(copy / "manifest.json", q.fingerprint(copy))
                with self.assertRaises(ValueError):
                    q.replay(copy)
