"""Unit tests for the kill switch: flag file, stop state, and the
interruptible call that abandons a slow network call on stop."""

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.killswitch import KillSwitch, Stopped


def _boom():
    raise ValueError("boom")


class TestKillSwitch(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.ks = KillSwitch(Path(self._dir.name))

    def tearDown(self):
        self.ks.disarm_flag()
        self._dir.cleanup()

    def test_flag_file_stops(self):
        self.assertFalse(self.ks.check())
        self.ks.arm_flag("test")
        self.assertTrue(self.ks.check())
        self.assertEqual(self.ks.reason, "STOP flag file present")
        self.ks.disarm_flag()
        self.assertFalse(self.ks.check())

    def test_request_stop(self):
        self.ks.request_stop("test stop")
        self.assertTrue(self.ks.check())
        self.assertEqual(self.ks.reason, "test stop")

    def test_call_returns_value(self):
        self.assertEqual(self.ks.call(lambda: 42), 42)

    def test_call_propagates_error(self):
        with self.assertRaises(ValueError):
            self.ks.call(_boom)

    def test_call_abandoned_on_stop(self):
        timer = threading.Timer(0.3, lambda: self.ks.request_stop("test stop"))
        timer.start()
        started = time.monotonic()
        with self.assertRaises(Stopped):
            self.ks.call(lambda: time.sleep(10))
        self.assertLess(time.monotonic() - started, 5)

    def test_call_already_stopped(self):
        self.ks.request_stop("already stopped")
        with self.assertRaises(Stopped):
            self.ks.call(lambda: 42)


if __name__ == "__main__":
    unittest.main()
