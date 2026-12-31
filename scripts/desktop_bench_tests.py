"""Fast, offline checks for desktop-bench.py. Run directly; outside CI."""

from pathlib import Path
import runpy
import tempfile
import unittest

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
