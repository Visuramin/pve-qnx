"""Offline regression tests for the application contract and source export."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from portlab import field
from portlab.build import ROOT
from portlab.target import digest


LAB = ROOT / "examples" / "telemetry"
RECORD = LAB / "record"


def edit(path, change):
    obj = field.read(path)
    change(obj)
    path.write_bytes(field.pack(obj))


def reseal(rec):
    """Refresh checksums, so a semantic error must be detected independently."""
    manifest = rec / "manifest.json"
    manifest.write_bytes(field.pack(field.fingerprint(rec)))
    stamp = digest(manifest.read_bytes())
    edit(rec / "decision.json", lambda decision: decision.update(manifest_sha256=stamp))


def replace_output(rec, arm, data):
    (rec / (arm + ".txt")).write_bytes(data)
    edit(rec / "execution.json", lambda runs: runs[arm].update(output_sha256=digest(data)))
    reseal(rec)


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def copy(self):
        return shutil.copytree(RECORD, Path(tempfile.mkdtemp(dir=self.root)) / "capture")

    def args(self, **kwargs):
        base = dict(record=RECORD, input=None, out=self.root/"result", contract=None,
                    disk=None, execute_reviewed=False, expect_sha256=None)
        return SimpleNamespace(**{**base, **kwargs})

    def replay(self, name, pin):
        out = self.root / name
        stream = io.StringIO()
        with redirect_stdout(stream), patch.object(field, "execute") as execute:
            rc = field.run(self.args(record=LAB/name, out=out, expect_sha256=pin))
            execute.assert_not_called()
        info = json.loads(stream.getvalue())
        self.assertEqual(info["mode"], "OFFLINE_REPLAY_VERIFIED")
        self.assertTrue((out / "evidence.html").is_file())
        self.assertEqual((out / "approved").exists(), info["exported"])
        return rc, info

    def test_four_recorded_decisions_and_trusted_exports(self):
        for name, verdict, total, original, trial in [
                ("record", "ACCEPT", 116, 53, 0), ("partial", "REJECT", 116, 53, 22),
                ("exact", "KEEP", 20, 0, 0), ("offsets", "ACCEPT", 48, 14, 0)]:
            with self.subTest(name=name):
                rec = LAB / name
                pin = digest((rec / "manifest.json").read_bytes())
                rc, info = self.replay(name, pin)
                self.assertEqual(info["decision"], verdict)
                self.assertEqual(rc, 2 if verdict == "REJECT" else 0)
                self.assertEqual(info["rows"], total)
                self.assertEqual(info["manifest_sha256"], pin)
                self.assertEqual(info["regressions"], [])
                self.assertEqual({k: len(v) for k, v in info["mismatch_rows"].items()},
                                 dict(linux_native=0, linux_trial=0, qnx_native=original, qnx_trial=trial))
                self.assertEqual(info["exported"], verdict == "ACCEPT")
                if info["exported"]:
                    approved = self.root / name / "approved"
                    expected = {file: rec/file for file in ("adapted.c", "source.patch", "decision.json")}
                    expected.update({"PVE-LICENSE": ROOT/"LICENSE", "exact.h": ROOT/"qualification/exact.h"})
                    self.assertEqual({p.name: p.read_bytes() for p in approved.iterdir()},
                                     {name: path.read_bytes() for name, path in expected.items()})

    def test_unpinned_accept_is_report_only(self):
        rc, info = self.replay("record", None)
        self.assertEqual((rc, info["decision"], info["exported"]), (0, "ACCEPT", False))

    def test_resealed_capture_cannot_replace_the_trusted_record(self):
        rec = self.copy()
        pin = digest((rec / "manifest.json").read_bytes())
        edit(rec / "contract.json", lambda plan: plan.update(title="Another comparison"))
        reseal(rec)
        self.assertEqual(field.evaluate(rec)[0]["decision"], "ACCEPT")
        with self.assertRaisesRegex(ValueError, "trusted SHA-256"):
            field.run(self.args(record=rec, expect_sha256=pin))
        self.assertFalse((self.root / "result").exists())

    def test_destination_must_be_new(self):
        existing = self.root / "existing"
        existing.mkdir()
        sentinel = existing / "keep"
        sentinel.write_bytes(b"preserve this")
        with self.assertRaisesRegex(ValueError, "new output directory"):
            field.run(self.args(out=existing))
        self.assertEqual(sentinel.read_bytes(), b"preserve this")

    def test_review_authorization_and_modes_checked_before_execution(self):
        fresh = dict(input=LAB/"pairs.c", record=None, disk=self.root/"disk",
                     contract=RECORD/"contract.json", execute_reviewed=True)
        with patch.object(field, "execute") as execute:
            for changes in [dict(execute_reviewed=False), dict(disk=None), dict(contract=None),
                            dict(expect_sha256="a"*64)]:
                with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "Fresh measurement"):
                    field.run(self.args(**{**fresh, **changes}))
            with self.assertRaisesRegex(ValueError, "Replay"):
                field.run(self.args(execute_reviewed=True))
            execute.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_compiler_failure_stops_before_any_execution_and_discards_the_stage(self):
        # Substitute the recorded preview and compiler stand-ins. No SDK or guest is used.
        disk = self.root / "disk"
        disk.touch()

        def preview(source, draft, **kwargs):
            draft.mkdir()
            for name in ("source.patch", "adapted.c"):
                shutil.copyfile(RECORD/name, draft/name)
            return field.read(RECORD/"sites.json")

        def compiler(command, cwd, **kwargs):
            arm = command[-1]
            self.assertIn(arm, field.ARMS)
            if arm == "qnx_trial":
                return SimpleNamespace(returncode=1, stderr=b"simulated compiler failure")
            (cwd / arm).write_bytes(arm.encode())
            return SimpleNamespace(returncode=0)

        # Redirect the Linux-only scratch directory for the offline test.
        scratch = SimpleNamespace(TemporaryDirectory=lambda **kw: tempfile.TemporaryDirectory(dir=self.root))
        with (patch.object(field, "preview", preview), patch.object(field, "tempfile", scratch),
              patch.object(field, "sys", SimpleNamespace(platform="linux")),
              patch.object(field, "subprocess", SimpleNamespace(run=compiler)),
              patch.object(field, "target") as target,
              self.assertRaisesRegex(ValueError, "Compiler failed for qnx_trial")):
            field.run(self.args(input=LAB/"pairs.c", record=None, disk=disk, execute_reviewed=True,
                                contract=RECORD/"contract.json"))
        target.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [disk])

    def test_incomplete_or_unexpected_capture_files(self):
        for name in ("qnx_native.txt", "decision.json", "build.json", "manifest.json", "extra.txt"):
            with self.subTest(file=name):
                rec = self.copy()
                if name == "extra.txt":
                    (rec/name).touch()
                else:
                    (rec/name).unlink()
                with self.assertRaisesRegex(ValueError, "Missing or unexpected"):
                    field.evaluate(rec)

    def test_changed_raw_file_or_stale_decision(self):
        rec = self.copy()
        (rec/"qnx_trial.txt").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "engine changed"):
            field.evaluate(rec)
        rec = self.copy()
        edit(rec/"decision.json", lambda decision: decision.update(decision="KEEP"))
        with self.assertRaisesRegex(ValueError, "Saved decision"):
            field.evaluate(rec)

    def test_resealed_contract_and_call_sites_are_still_checked(self):
        for name, change, reason in [
            ("contract.json", lambda v: v.update(selected=[1, 1]), "unique site"),
            ("contract.json", lambda v: v["rows"].reverse(), "Input bytes"),
            ("contract.json", lambda v: v["rows"].append(v["rows"][0]), "Repeated contract input"),
            ("contract.json", lambda v: v["rows"][0].update(expected="A\nB"), "ASCII lines"),
            ("contract.json", lambda v: v.update(source_sha256="0"*64), "Source digest"),
            ("sites.json", lambda v: v.update(selected=[1]), "site list"),
            ("sites.json", lambda v: v["sites"][0].update(decision="REVIEW"), "conversion site"),
            ("sites.json", lambda v: v["sites"][1].update(line=1), "conversion site"),
            ("sites.json", lambda v: v["sites"][1].update(offset=0), "conversion site"),
        ]:
            with self.subTest(file=name, reason=reason):
                rec = self.copy()
                edit(rec/name, change)
                reseal(rec)
                with self.assertRaisesRegex(ValueError, reason):
                    field.evaluate(rec)

    def test_resealed_wrong_target_or_candidate(self):
        for name, reason in [("identity.txt", "target identity"), ("source.patch", "Candidate bytes"),
                             ("adapted.c", "Candidate bytes"), ("source.c", "Source digest")]:
            with self.subTest(name=name):
                rec = self.copy()
                (rec/name).write_bytes((rec/name).read_bytes() + b"\n")
                reseal(rec)
                with self.assertRaisesRegex(ValueError, reason):
                    field.evaluate(rec)

    def test_resealed_build_and_execution_links(self):
        for name, change, reason in [
            ("build.json", lambda v: v.pop("linux_trial"), "Incomplete run"),
            ("build.json", lambda v: v["qnx_native"].update(exit=1), "Invalid build"),
            ("build.json", lambda v: v["qnx_trial"].update(helper_sha256="0"*64), "Invalid build"),
            ("build.json", lambda v: v["qnx_trial"]["command"].pop(), "Invalid build"),
            ("execution.json", lambda v: v["qnx_trial"].update(input_sha256="0"*64), "Execution record"),
            ("execution.json", lambda v: v["linux_trial"].update(exit=1), "Execution record"),
            ("execution.json", lambda v: v["qnx_trial"].update(system="linux"), "Execution record"),
            ("execution.json", lambda v: v["qnx_trial"].update(binary_sha256="0"*64), "Execution record"),
        ]:
            with self.subTest(file=name, reason=reason):
                rec = self.copy()
                edit(rec/name, change)
                reseal(rec)
                with self.assertRaisesRegex(ValueError, reason):
                    field.evaluate(rec)
        rec = self.copy()
        for name in ("build.json", "execution.json"):
            edit(rec/name, lambda v: v["qnx_trial"].update(binary_sha256=v["qnx_native"]["binary_sha256"]))
        reseal(rec)
        with self.assertRaisesRegex(ValueError, "Indistinguishable builds"):
            field.evaluate(rec)

    def test_resealed_invalid_outputs_cannot_count_as_matches(self):
        raw = (RECORD/"qnx_trial.txt").read_bytes()
        for bad in (raw[:-1], raw.split(b"\n", 1)[1], raw + b"INVALID\n", b"\n"+raw[1:], b"\0"+raw[1:]):
            with self.subTest(length=len(bad)):
                rec = self.copy()
                replace_output(rec, "qnx_trial", bad)
                with self.assertRaisesRegex(ValueError, "malformed application output"):
                    field.evaluate(rec)

    def test_one_extra_space_fails_the_exact_contract_in_each_required_build(self):
        for arm in ("linux_native", "linux_trial", "qnx_trial"):
            with self.subTest(arm=arm):
                rec = self.copy()
                replace_output(rec, arm, b" " + (rec/(arm+".txt")).read_bytes())
                with self.assertRaisesRegex(ValueError, "Saved decision"):
                    field.evaluate(rec)
                (rec/"decision.json").unlink()
                result, _ = field.evaluate(rec, saved=False)
                self.assertEqual(result["decision"], "REJECT")
                self.assertEqual(result["mismatch_rows"][arm], [1])
                self.assertEqual(result["regressions"], [1] if arm == "qnx_trial" else [])
