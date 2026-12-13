import json
from pathlib import Path
import shutil
import tempfile
import unittest

from guide.lua import qualify_decimal as lua


class LuaDecimalTest(unittest.TestCase):
    record = lua.HERE / "decimal-record"

    def test_release_replays_the_registered_decision(self):
        expected = json.loads((self.record/"decision.json").read_bytes())
        self.assertEqual(lua.evaluate(self.record), expected)
        self.assertEqual(expected["counts"], {"decimal": 39, "hex": 5, "invalid": 6})

    def test_replacing_a_candidate_with_original_words_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)/"record"
            shutil.copytree(self.record, copy)
            shutil.copyfile(copy/"qnx-original.txt", copy/"qnx-adapted.txt")
            lua.save(copy/"manifest.json", lua.fingerprint(copy))
            with self.assertRaisesRegex(ValueError, "Unexpected decimal results"):
                lua.evaluate(copy)

    def test_explicit_controls_and_row_count(self):
        rows = (self.record/"qnx-adapted.txt").read_bytes().splitlines(keepends=True)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            lua.inspect_results(b"".join(rows[:-1]))
        with self.assertRaisesRegex(ValueError, "Hexadecimal"):
            lua.inspect_results(b"".join(rows).replace(b"4018000000000000", b"4018000000000001"))
        with self.assertRaisesRegex(ValueError, "Malformed numeral"):
            lua.inspect_results(b"".join(rows).replace(b"nil", b"0000000000000000", 1))

    def test_wrong_source_stops_before_editing(self):
        with self.assertRaisesRegex(ValueError, "Unexpected Lua conversion source"):
            lua.adapt(b"lua_str2number(s, &endptr)", b"")

    def test_rehashed_build_changes_do_not_qualify(self):
        for change in ("patch", "notice", "compiler", "original", "adapted", "duplicate", "binary"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as folder:
                record = Path(folder) / "record"
                shutil.copytree(self.record, record)
                build = json.loads((record / "build.json").read_bytes())
                if change == "patch":
                    (record / "source.patch").write_bytes(b"unrelated change\n")
                elif change == "notice":
                    (record / "LUA-LICENSE").write_bytes(b"")
                elif change == "compiler":
                    build["commands"][2][0] = "clang-17"
                elif change in ("original", "adapted"):
                    build[change] = "0" * 64
                elif change == "duplicate":
                    build["binaries"]["qnx-adapted"] = build["binaries"]["qnx-original"]
                else:
                    build["binaries"]["qnx-adapted"] = "a" * 64
                lua.save(record / "build.json", build)
                lua.save(record / "manifest.json", lua.fingerprint(record))
                with self.assertRaises(ValueError):
                    lua.evaluate(record)
