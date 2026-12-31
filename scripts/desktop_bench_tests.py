"""Fast, offline checks for desktop-bench.py. Run directly; outside CI."""

from contextlib import contextmanager
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import time
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

bench = runpy.run_path(str(Path(__file__).with_name("desktop-bench.py")))


class DesktopTests(unittest.TestCase):
    def test_summary(self):
        rows = [{"ms": n} for n in reversed(range(1, 21))]
        self.assertEqual(bench["summary"](rows)["ms"], dict(n=20, median=10.5, p95=19))
        self.assertEqual(bench["summary"](rows[:3])["ms"]["p95"], 20)

    def test_idle_excludes_harness_and_stops_child(self):
        with bench["process"](["sleep", "3"]) as child:
            result = bench["idle"](child.pid, .05)
            self.assertEqual(result["processes"], 1)
            self.assertGreater(result["pss_KiB"], 0)
            self.assertGreaterEqual(result["rss_KiB"], result["pss_KiB"])
        self.assertIsNotNone(child.poll())

    def test_detached_grandchild_is_reaped_on_exit_and_interruption(self):
        for interrupt in (False, True):
            with self.subTest(interrupt=interrupt), tempfile.TemporaryDirectory() as tmp:
                flag = Path(tmp) / "ready"
                script = """
import os, sys, time
if not os.fork():
    os.setsid()
    if not os.fork():
        with open(sys.argv[1], 'w') as f:
            f.write(str(os.getpid()))
        time.sleep(60)
    os._exit(0)
if sys.argv[2] == 'True':
    time.sleep(60)
"""
                try:
                    with bench["process"]([sys.executable, "-c", script, flag, str(interrupt)]) as child:
                        deadline = time.monotonic() + 3
                        while not flag.exists() or not flag.stat().st_size:
                            self.assertLess(time.monotonic(), deadline)
                            time.sleep(.01)
                        escaped = int(flag.read_text())
                        if interrupt:
                            signal.raise_signal(signal.SIGINT)
                        child.wait(timeout=2)
                except KeyboardInterrupt:
                    self.assertTrue(interrupt)
                self.assertFalse(Path(f"/proc/{escaped}").exists())
            self.assertFalse(Path(tmp).exists())

    def test_interruption_inside_launch(self):
        original = subprocess.Popen
        spawned = []

        def interrupted(*args, **kwargs):
            spawned.append(original(*args, **kwargs))
            raise KeyboardInterrupt

        with patch.object(subprocess, "Popen", interrupted), self.assertRaises(KeyboardInterrupt):
            with bench["process"](["sleep", "60"]):
                self.fail("unexpected launch")
        self.assertFalse(Path(f"/proc/{spawned[0].pid}").exists())
        spawned[0].poll()

    def test_failed_server_setup_reaps_server_and_removes_profile(self):
        import desktop_fixture

        @contextmanager
        def server(*args, **kwargs):
            with bench["process"](["sleep", "60"]) as proc:
                yield proc

        before = bench["children"]()
        with self.assertRaisesRegex(RuntimeError, "seed failed"), \
                tempfile.TemporaryDirectory() as tmp, \
                patch.object(subprocess, "run"), \
                patch.object(runpy, "run_path", return_value={"listening": lambda *_: True}), \
                patch.object(desktop_fixture, "seed", side_effect=RuntimeError("seed failed")), \
                desktop_fixture.synapse(Path(tmp) / "server", ["atrium"], server):
            self.fail("unexpected setup success")
        self.assertEqual(bench["children"](), before)
        self.assertFalse(Path(tmp).exists())

    def test_failed_launch(self):
        before = bench["children"]()
        with self.assertRaises(FileNotFoundError), bench["process"](["/nonexistent/desktop"]):
            self.fail("unexpected launch")
        self.assertEqual(bench["children"](), before)

    def test_preflight_requires_new_device_and_completed_sync(self):
        for result, reason in ((({"old"}, 4), "new device"), (({"new"}, 3), "initial sync")):
            progress = Mock(side_effect=[({"old"}, 3), result])
            screen = Mock()
            client = Mock()
            client.poll.return_value = None
            with self.assertRaisesRegex(RuntimeError, reason):
                bench["preflight"]({"login": []}, screen, {"progress": progress}, client, 0)
            screen.crop.assert_not_called()

    def test_credentials_pass_only_through_stdin(self):
        with patch.object(subprocess, "run") as run:
            bench["login"](["password"], Mock(), {"password": "synthetic-only"})
        self.assertNotIn("synthetic-only", repr(run.call_args.args))
        self.assertEqual(run.call_args.kwargs["input"], b"synthetic-only")
        self.assertEqual(run.call_args.kwargs["stderr"], subprocess.DEVNULL)

    def test_no_crops_on_failed_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = SimpleNamespace(review=Path(tmp), calibrate=0)
            screen = Mock()
            screen.crop.return_value = b"unexpected"
            with self.assertRaisesRegex(RuntimeError, "restore"):
                bench["replay"](screen, Mock(), {}, bench["ATRIUM"], args, 0, [b"expected"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_plan_requires_probes_and_synthetic_login(self):
        plan = dict(bench["DEMO"], name="element", binary=__file__,
                    reset=["End"], login=["homeserver", "username", "password"])
        self.assertEqual(bench["validate"]([plan]), ["element"])
        self.assertEqual(plan["query"], "b")
        for bad in (dict(ready=[]), dict(switched=[[]]), dict(login=["password"])):
            with self.assertRaises(ValueError):
                bench["validate"]([{**plan, **bad}])

    def test_profile_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = [bench["environment"](Path(tmp) / s) for s in ("a", "b")]
            for key in ("HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                        "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "TMPDIR"):
                self.assertNotEqual(first[key], second[key])


if __name__ == "__main__":
    unittest.main()
