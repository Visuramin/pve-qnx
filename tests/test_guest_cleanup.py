"""A failed serial-log archive must not leave a disposable guest running."""
from contextlib import nullcontext
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from portlab.target import target


class GuestCleanup(unittest.TestCase):
    def test_reaps_guest_before_failed_serial_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            disk = root / "disk"
            disk.touch()
            payload = root / "payload"
            payload.mkdir()
            (root / "console").write_bytes(b"Startup complete")
            log = root / "guest.log"
            log.with_suffix(".serial").mkdir()  # The archive path cannot be written.
            proc = Mock()
            proc.poll.return_value = None
            proc.wait.side_effect = [subprocess.TimeoutExpired("guest", 8), 0]
            with (
                patch("portlab.target.tempfile.TemporaryDirectory", return_value=nullcontext(temp)),
                patch("portlab.target.subprocess.run"),
                patch("portlab.target.subprocess.Popen", return_value=proc),
                patch("portlab.target.serial", return_value=b"QNX 8.0.0 x86pc"),
                patch("portlab.target.socket") as sockets,
            ):
                sockets.socket.side_effect = OSError("monitor closed")
                with self.assertRaises(OSError):
                    with target(disk, payload, log):
                        pass
            proc.terminate.assert_called_once()
            proc.kill.assert_called_once()
            self.assertEqual(proc.wait.call_count, 2)
