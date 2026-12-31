#!/usr/bin/env python3
"""serve/server.py's MIXED_SPLIT hook mixed_split_stop_once: a second Ctrl+C never kills the engine of a split config. No GPU.

    .venv/bin/python mixed_split/tests/test_server_stop.py      (two of the tests start the server, which needs the module `regex`)
"""
import contextlib
import importlib.util
import io
import json
import os
import signal
import sys
import tempfile
import threading
import time as real_time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from serve import server  # noqa: E402

SERVER = unittest.skipUnless(importlib.util.find_spec("regex"), "the server needs `regex`: run this file with .venv/bin/python")
SPLIT, PLAIN = ["--front-exe", "f", "--front-layers", "14"], []


class _Clock:
    """serve.server's `time`: the main thread's idle `time.sleep(1)` sends this process a real Ctrl+C."""

    def __getattr__(self, name):
        return getattr(real_time, name)

    @staticmethod
    def sleep(seconds):
        if threading.current_thread() is threading.main_thread() and seconds == 1:
            os.kill(os.getpid(), signal.SIGINT)
        real_time.sleep(seconds)


@unittest.skipIf(os.name == "nt", "POSIX signals")
class SecondStop(unittest.TestCase):
    def setUp(self):
        self.before = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        signal.signal(signal.SIGINT, signal.default_int_handler)   # as at a server's start (another test may have set its own)

    def tearDown(self):
        for s, h in self.before.items():
            signal.signal(s, h)

    def stop_twice(self, args, second):
        """Ctrl+C, then `second` while the engine closes -> (closed to its end, engine.proc.kill called, output)."""
        proc, ended = mock.Mock(), []

        def close(engine):
            engine.proc = proc
            os.kill(os.getpid(), second)
            real_time.sleep(0.05)                       # the signal arrives here, as in proc.wait()
            ended.append(True)

        env = {k: v for k, v in os.environ.items() if k not in ("STRATA_API_KEY", "STRATA_TELEMETRY_KEY")}
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "c.json"
            cfg.write_text(json.dumps({"args": args}))
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(server, "time", _Clock()), \
                    mock.patch.object(server.MockEngine, "close", close, create=True), \
                    mock.patch.object(server.os, "write", lambda fd, b: said.append(b)), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                said = []
                server.main(["--engine", "mock", "--port", "0", "--config", str(cfg)])
        return bool(ended), proc.kill.called, out.getvalue() + b"".join(said).decode()

    @SERVER
    def test_a_split_engine_closes_to_its_end(self):
        for second in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(second=second):
                ended, killed, out = self.stop_twice(SPLIT, second)
                self.assertTrue(ended)
                self.assertFalse(killed)
                self.assertIn("the cards finish their step first", out)
                self.assertIn("already stopping", out)
                self.assertNotIn("Ctrl+C again", out)
                self.assertIn("[strata] stopped", out)
                self.tearDown()
                self.setUp()

    def test_a_closed_terminal_does_not_break_off_the_stop(self):
        """Writing to it fails then (EIO): an exception in the handler would leave the engine unclosed."""
        real, server.os.write = os.write, mock.Mock(side_effect=OSError(5, "Input/output error"))
        try:
            self.assertTrue(server.mixed_split_stop_once({"args": SPLIT}))
            os.kill(os.getpid(), signal.SIGHUP)
            real_time.sleep(0.05)                       # nothing is raised here
            self.assertTrue(server.os.write.called)
        finally:
            server.os.write = real

    @SERVER
    def test_other_configs_are_as_before(self):
        ended, killed, out = self.stop_twice(PLAIN, signal.SIGINT)
        self.assertFalse(ended)
        self.assertTrue(killed)
        self.assertIn("Ctrl+C again to end the engine at once", out)

    def test_an_ignored_hangup_stays_ignored(self):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)    # nohup
        self.assertTrue(server.mixed_split_stop_once({"args": SPLIT}))
        self.assertEqual(signal.getsignal(signal.SIGHUP), signal.SIG_IGN)
        self.assertFalse(server.mixed_split_stop_once({"args": PLAIN}))


if __name__ == "__main__":
    unittest.main()
