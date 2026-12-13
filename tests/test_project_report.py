"""Synthetic renderer checks. These rows represent no QNX measurement."""
import json
from pathlib import Path
import tempfile
import unittest

from portlab.project_report import BUILDS, write_page


def sample():
    def unit(name, selected, kind):
        return {"path": name, "sha256": "a"*64, "selected": [1] if selected else [],
                "sites": [dict(id=1, kind=kind, token="read_number" if kind == "indirect" else "strtod",
                               line=8, column=9, caller="sample", decision="TRIAL", reason="Eligible.")],
                "patch": "@@ -8 +8 @@\n- x = read_number(text, end);\n+ x = pve_exact(text, end);" if selected else ""}

    def row(i, text, expected, native=None):
        item = {key: expected for key in BUILDS}
        return dict(item, id=i, input=text, group="controls" if i >= 3 else "numeric",
                    expected=expected, qnx_native=native if native is not None else expected)

    units = [unit("reader.c", True, "indirect"), unit("folder/" + "long"*35 + ".c", False, "direct")]
    units[1]["sites"].append(dict(id=2, kind="indirect", token="uncertain", caller="callback",
                                  line=None, column=None, decision="REVIEW", reason="Several targets."))
    units[0]["header_dependencies"] = ["reader.h"]
    units[0]["sites"][0]["binding_chain"] = [
        {"name": "read_number", "initializer": "next_number", "metadata": "/private/extra"},
        {"name": "next_number", "initializer": "strtod"},
    ]
    units.append({"path": "reader.h", "sha256": "c"*64, "selected": [], "sites": [], "patch": ""})
    return dict(title="Synthetic report test", files=units, identity="QNX 8.0.0 x86pc",
                link_order=[unit["path"] for unit in units if unit["path"].endswith(".c")],
                decision="ACCEPT", manifest_sha256="b"*64, project_sha256="a"*64,
                mode="OFFLINE_REPLAY_VERIFIED", exported=False, regressions=[],
                binaries={key: str(i)*64 for i, key in enumerate(BUILDS)},
                rows=[
                    row(1, "1,1", "MATCH 3ff0000000000000 3ff0000000000000",
                        "CHANGED 3ff0000000000001 3ff0000000000002"),
                    row(2, "1.0", "1.000000", "1.000000 "),
                    row(3, "1e999", "INVALID"),
                ])


class ProjectReportTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.out = Path(root.name)/"report.html"

    def test_preserves_text_omits_other_fields_and_does_not_overwrite(self):
        data = sample()
        data["files"][0]["patch"] += "\n+ /* </script> λ <div id=fake> */"
        data["rows"][2]["input"] = "</script> < > &"
        data["private"] = "/private/extra"
        data["files"][0]["host"] = "/private/extra"
        data["files"][0]["sites"][0]["host"] = "/private/extra"
        write_page(self.out, data)
        before = self.out.read_text(encoding="utf-8")
        self.assertEqual(before.count("</script>"), 2)
        self.assertNotIn("/private/extra", before)
        record = json.loads(before.split('id="payload">')[1].split("</script>")[0])
        self.assertEqual(record["rows"], data["rows"])
        self.assertEqual(record["files"][0]["patch"], data["files"][0]["patch"])
        self.assertEqual(record["files"][0]["sites"][0]["bindings"], ["next_number", "strtod"])
        with self.assertRaises(FileExistsError):
            write_page(self.out, data)
        self.assertEqual(before, self.out.read_text(encoding="utf-8"))

    def test_reject_missing_inconsistent_and_duplicate_data(self):
        for mutate in [
            lambda d: d.update(files=[]), lambda d: d.update(rows=[]),
            lambda d: d.update(project_sha256=""),
            lambda d: d.update(link_order=["reader.c"]),
            lambda d: d["files"][0]["sites"][0]["binding_chain"][1].update(initializer="other"),
            lambda d: d.update(identity="unknown"),
            lambda d: d.update(decision="KEEP"),
            lambda d: d["files"][0].update(selected=[]),
            lambda d: d["files"][0].update(selected=[True]),
            lambda d: d["files"][1].update(selected=[2], patch="ineligible"),
            lambda d: d["files"][1].update(path="reader.c"),
            lambda d: d["files"][1]["sites"][1].update(id=1),
            lambda d: d["rows"][0].pop("qnx_trial"),
            lambda d: d["rows"][0].update(linux_native="differs"),
            lambda d: d["rows"][0].update(id=2),
            lambda d: d["rows"][0].update(input="1.0"),
            lambda d: d["binaries"].pop("linux_trial"),
            lambda d: d.update(regressions=[2]),
        ]:
            data = sample()
            mutate(data)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                write_page(self.out, data)
            self.assertFalse(self.out.exists())

    def test_rejection_requires_regression_list_and_blocks_export(self):
        data = sample()
        data["rows"][2]["qnx_trial"] = "BAD"
        data.update(decision="REJECT")
        with self.assertRaisesRegex(ValueError, "regressions"):
            write_page(self.out, data)
        data.update(regressions=[3], exported=True)
        with self.assertRaisesRegex(ValueError, "export"):
            write_page(self.out, data)
        data.update(exported=False)
        write_page(self.out, data)
        self.assertIn(b'"decision":"REJECT"', self.out.read_bytes())

    def test_keep_when_all_builds_match(self):
        data = sample()
        for row in data["rows"]:
            row["qnx_native"] = row["expected"]
        data.update(decision="KEEP")
        write_page(self.out, data)
        self.assertIn(b'"decision":"KEEP"', self.out.read_bytes())
