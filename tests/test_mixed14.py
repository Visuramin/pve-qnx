"""Cross-check the bundled data and reject a phase from a different recording."""
import json
from pathlib import Path
import tempfile
import shutil
import unittest
from guide.mixed.audit import review

EXAMPLE=Path(__file__).resolve().parents[1]/'guide/mixed'


class MixedRecordingTests(unittest.TestCase):
    def test_reference(self):
        result=review(EXAMPLE)
        self.assertFalse(result['approval_issued'])
        self.assertEqual(result['confirmation']['qnx']['edited']['wrong_fields'],0)
        self.assertEqual(result['confirmation']['qnx']['original']['wrong_fields'],24)

    def test_pairing(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder=Path(scratch)
            for phase in ['selection','confirmation']:
                shutil.copyfile(EXAMPLE/'selection.json',folder/(phase+'.json'))
            with self.assertRaises(ValueError):review(folder)

    def test_refusal_diagnostic(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder=Path(scratch)
            shutil.copyfile(EXAMPLE/'selection.json',folder/'selection.json')
            data=json.loads((EXAMPLE/'confirmation.json').read_bytes())
            data['observed']['qnx-a1.txt']=data['observed']['qnx-a1.txt'].replace("unexpected token","other")
            (folder/'confirmation.json').write_text(json.dumps(data))
            with self.assertRaises(ValueError):review(folder)
