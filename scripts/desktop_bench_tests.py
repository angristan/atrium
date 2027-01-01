"""Fast, offline checks for desktop-bench.py. Run directly; outside CI."""

from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import time
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, Mock, patch

from desktop_fixture import parse_sync_stats, SyncStats

bench = runpy.run_path(str(Path(__file__).with_name("desktop-bench.py")))
results = runpy.run_path(str(Path(__file__).with_name("desktop_results.py")))


class ResultTests(unittest.TestCase):
    def run_rows(self, reverse=False, first=False):
        names = ["atrium", "cinny"]
        if reverse:
            names.reverse()
        rows = [dict(client=name, sha256="0"*64, plan_sha256="1"*64, pairs=2,
                     kernel="test", machine="test", cpus=4, python="test", size=[1320, 840],
                     idle_s=30, settle_s=10, sync_timeout_s=45, ticks_per_s=100,
                     icd="test", lp_threads="4") for name in names]
        for name in names:
            for probe in ("startup", "scroll", "input", "search", "room"):
                rows.append(dict(client=name, probe=probe, sha256=["2"*64]))
            rows.append(dict(client=name, expected="3"*64))
        groups = {(name, mode): [] for name in names for mode in ("cold", "warm")}
        for pair in (1, 2):
            for position, name in enumerate(names[::-1] if pair == 1 else names):
                for mode in ("cold", "warm"):
                    data = dict(sync_200=2, sync_errors=0, sync_body_bytes=200, sync_window_ms=44000,
                                forced_exit=0, cpu_percent=0, processes=1, rss_KiB=200, pss_KiB=150,
                                sync_observed_ms=1000, input_ms=10, search_ms=15, scroll_ms=130,
                                room_ms=20 + position * 8 + reverse * 2)
                    if name == "cinny":
                        data.update(chooser_ms=400, assisted_workspace_ms=950)
                    else:
                        data.update(startup_ms=230)
                    if first:
                        data.update(dict.fromkeys(results["FIRST"], 8))
                    groups[name, mode].append(data)
                    rows.append(dict(client=name, pair=pair, mode=mode, **data))
        for (name, mode), samples in groups.items():
            rows.append(dict(client=name, mode=mode, summary=bench["summary"](samples)))
        return rows

    def test_pool_raw_samples_and_keep_order_effects(self):
        for first in (False, True):
            a, b = [results["parse"](self.run_rows(rev, first)) for rev in (False, True)]
            report = list(results["combine"](a, b))
            self.assertEqual(len(report), 4)
            for row in report:
                stats = row["summary"]
                self.assertEqual(stats["room_ms"], dict(n=4, median=25, p95=30,
                                                       run_medians=[24, 26], order_medians=[21, 29]))
                self.assertEqual("startup_ms" in stats, row["client"] == "atrium")
                self.assertEqual("input_first_change_ms" in stats, first)

    def test_reject_invalid_measurements_and_reordered_or_partial_logs(self):
        for change in (dict(pair=2), dict(sync_errors=1), dict(forced_exit=1), dict(sync_200=0),
                       dict(pss_KiB=205), dict(cpu_percent=float("nan")), dict(input_first_change_ms=5),
                       dict(input_ms=11), dict(sync_window_ms=2000)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                rows = self.run_rows()
                next(row for row in rows if "pair" in row).update(change)
                results["parse"](rows)
        rows = self.run_rows()
        for invalid in (rows[:-1], rows + rows[-1:], rows[:14] + rows[15:]):
            with self.assertRaises(ValueError):
                results["parse"](invalid)

    def test_paired_differences_respect_run_pair_and_cache_mode(self):
        for first in (False, True):
            runs = [results["parse"](self.run_rows(rev, first)) for rev in (False, True)]
            cold, warm, both = results["paired"](*runs)
            self.assertEqual((cold["left"], cold["right"]), ("atrium", "cinny"))
            self.assertEqual([cold["mode"], warm["mode"], both["mode"]], ["cold", "warm", "both"])
            for row, count in ((cold, 4), (warm, 4), (both, 8)):
                stats = row["summary"]
                expected = {f"{action}_ms" for action in results["ACTIONS"]} | {
                    "cpu_percent", "rss_KiB", "pss_KiB",
                }
                if first:
                    expected |= results["FIRST"]
                self.assertEqual(set(stats), expected)
                self.assertEqual(stats["room_ms"], dict(n=count, left_median=25, right_median=25,
                                                        median_delta=0, lower=count//2, equal=0, higher=count//2))
                self.assertEqual(stats["input_ms"]["equal"], count)
                self.assertEqual("input_first_change_ms" in stats, first)
                for key in ("startup_ms", "chooser_ms", "assisted_workspace_ms", "sync_200",
                            "sync_observed_ms", "sync_body_bytes", "sync_window_ms"):
                    self.assertNotIn(key, stats)

    def test_paired_delta_uses_raw_differences_instead_of_subtracting_medians(self):
        runs = [results["parse"](self.run_rows(rev)) for rev in (False, True)]
        for (_, groups), left, right in zip(runs, ([5, 6], [7, 80]), ([10, 90], [1, 81]), strict=True):
            for name, values in (("atrium", left), ("cinny", right)):
                for (_, sample), value in zip(groups[name, "warm"], values, strict=True):
                    sample["input_ms"] = value
        _, warm, both = results["paired"](*runs)
        # Differences [-5, -84, 6, -1]. The two separate medians differ by -39.
        self.assertEqual(warm["summary"]["input_ms"], dict(n=4, left_median=6.5, right_median=45.5,
                                                          median_delta=-3, lower=3, equal=0, higher=1))
        self.assertEqual(both["summary"]["input_ms"]["equal"], 4)
        _, reverse, _ = results["paired"](*reversed(runs))
        self.assertEqual(reverse["summary"]["input_ms"]["median_delta"], 3)
        self.assertEqual(reverse["summary"]["input_ms"]["higher"], 3)

    def test_reject_mismatched_runs(self):
        a = results["parse"](self.run_rows())
        changed = self.run_rows(True)
        changed[0]["plan_sha256"] = "f"*64
        for b in (a, results["parse"](changed), results["parse"](self.run_rows(True, True))):
            with self.assertRaises(ValueError):
                list(results["combine"](a, b))
            with self.assertRaises(ValueError):
                list(results["paired"](a, b))

    def test_complete_workload_fits_the_observation_window(self):
        row = next(r for r in self.run_rows() if "pair" in r)
        data = {k: v for k, v in row.items() if k not in ("pair", "client", "mode")}
        meta = self.run_rows()[0 if "startup_ms" in data else 1]
        sample = results["sample"]
        end = 41000 + 2100 + sum(data[k + "_ms"] for k in results["ACTIONS"])
        for extra in (0, 200):
            if extra:
                data.update(dict.fromkeys(results["FIRST"], 8))
            data["sync_window_ms"] = end + extra
            sample(data, meta)
            with self.assertRaisesRegex(ValueError, "window"):
                sample(dict(data, room_ms=data["room_ms"] + 1), meta)
        with self.assertRaisesRegex(ValueError, "Late sync"):
            sample(dict(data, sync_observed_ms=45001, sync_window_ms=90000), meta)
        with self.assertRaisesRegex(ValueError, "action timing"):
            sample(dict(data, room_ms=21001, sync_window_ms=90000), dict(meta, timeout_s=21))

    def test_match_harness_version_and_deadlines(self):
        rows = self.run_rows()
        settings = dict(harness_sha256=bench["harness_digest"](), calibrate_s=10, timeout_s=21)
        for meta in rows[:2]:
            meta.update(settings)
        results["parse"](rows)
        for bad in (dict(calibrate_s=3), dict(timeout_s=15), dict(harness_sha256="b"*64)):
            with self.assertRaisesRegex(ValueError, "environment"):
                results["parse"]([dict(rows[0], **bad)] + rows[1:])
        del rows[0]["timeout_s"]
        with self.assertRaisesRegex(ValueError, "Incomplete harness"):
            results["parse"](rows)

    def test_compare_two_atrium_revisions(self):
        def revision_run(reverse):
            rows = self.run_rows(reverse, first=True)
            for row in rows:
                if row["client"] != "cinny":
                    continue
                row["client"] = "atrium-base"
                if "plan_sha256" in row:
                    row["sha256"] = "b"*64
                data = row.get("summary", row)
                if "chooser_ms" in data:
                    del data["chooser_ms"]
                    data["startup_ms"] = data.pop("assisted_workspace_ms")
            return rows

        a, b = [results["parse"](revision_run(rev)) for rev in (False, True)]
        report = list(results["combine"](a, b))
        self.assertEqual(report[2]["client"], "atrium-base")
        self.assertEqual(report[2]["summary"]["startup_ms"]["median"], 950)
        self.assertEqual(list(results["paired"](a, b))[-1]["summary"]["startup_ms"]["median_delta"], -720)
        for field in ("client", "expected", "probe"):
            rows = revision_run(False)
            if field == "client":
                rows[1]["sha256"] = rows[0]["sha256"]
            else:
                row = next(r for r in rows if field in r)
                if field == "probe":
                    row["sha256"] = ["f"*64]
                else:
                    row[field] = "f"*64
            with self.assertRaises(ValueError):
                results["parse"](rows)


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

    def test_snapshot_rejects_an_unreadable_child_stat(self):
        original = Path.read_bytes
        with bench["process"](["sleep", "3"]) as child:
            path = Path(f"/proc/{child.pid}/stat")

            def read(entry):
                if entry == path:
                    raise PermissionError
                return original(entry)

            with patch.object(Path, "read_bytes", read), \
                    self.assertRaisesRegex(RuntimeError, "process accounting"):
                bench["snapshot"](os.getpid())

    def test_idle_requires_both_memory_counters_for_every_process(self):
        original = Path.read_text
        with bench["process"](["sleep", "3"]) as child:
            path = Path(f"/proc/{child.pid}/smaps_rollup")
            for counters in ("Rss: 32 kB\n", "Pss: 32 kB\n", "Rss: 32 kB\nPss: 0 kB\n",
                             "Rss: 32 kB\nPss: 33 kB\n", "Rss: 32 kB\nPss: 32 B\n"):
                with self.subTest(counters=counters), patch.object(
                        Path, "read_text", lambda p: counters if p == path else original(p)), \
                        self.assertRaisesRegex(RuntimeError, "memory counters"):
                    bench["snapshot"](child.pid)

    def test_atrium_setup_dismisses_security_after_initial_sync(self):
        plan = bench["ATRIUM"]
        client, screen = Mock(), Mock()
        client.poll.return_value = None
        progress = Mock(side_effect=[({"old"}, 1), ({"old", "new"}, 2)])
        with patch.dict(bench["preflight"].__globals__, login=Mock()), patch.object(time, "sleep"):
            result = bench["preflight"](plan, screen, {"progress": progress}, client, 2)
        screen.event.assert_called_once_with("Escape")
        self.assertEqual(len(result), len(plan["ready"]))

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

    def test_sync_stats_distinguish_initial_incremental_and_failed_responses(self):
        labels = b'servlet="SyncRestServlet",method="GET"'
        count = b'synapse_http_server_response_time_seconds_count{'
        stats = parse_sync_stats([
            count + labels + b',tag="sync_v2:initial_sync",code="200"} 1.0',
            count + b'code="200",' + labels + b',tag="sync_v2:incremental_sync"} 2.0',
            count + labels + b',tag="sync_v2:initial_sync",code="401"} 3.0',
            count + b'servlet="OtherServlet",code="200"} 42.0',
            b'synapse_http_server_response_time_seconds_sum{' + labels + b'} 9.0',
            b'synapse_http_server_in_flight_requests_count{' + labels + b'} 1.0',
            b'synapse_http_server_response_size_total{' + labels + b'} 3.5e+03',
            b'synapse_http_server_response_size_total{servlet="Metrics"} 5.0',
        ])
        self.assertEqual(stats, SyncStats(initial=1, completed=3, errors=3,
                                          active=1, body_bytes=3500))

    def test_old_long_poll_cannot_count_for_next_launch(self):
        active = SyncStats(completed=5, active=1)
        done = SyncStats(completed=6)
        read = Mock(side_effect=[SyncStats(completed=5), active, done, done])
        with patch.object(time, "sleep"):
            self.assertEqual(bench["sync_baseline"](read, 10), done)
        with self.assertRaisesRegex(RuntimeError, "still in flight"):
            bench["sync_baseline"](lambda: active, 0)

    def test_idle_sync_sample_must_arrive_before_the_deadline(self):
        baseline = bench["sync_baseline"]
        read = Mock(side_effect=[SyncStats(active=1), SyncStats(), SyncStats()])
        with patch.dict(baseline.__globals__, clock=Mock(side_effect=[0, 44.9, 45.15])), \
                patch.object(time, "sleep"), self.assertRaisesRegex(RuntimeError, "still in flight"):
            baseline(read, 45)
        self.assertEqual(read.call_count, 3)

    def test_calibration_delay_only_extends_untimed_sync_wait(self):
        observe = bench["observe_sync"]
        client = Mock()
        client.poll.return_value = None
        read = Mock(return_value=SyncStats(completed=2))
        with patch.dict(observe.__globals__, clock=Mock(side_effect=[10, 10.25, 10.25])):
            before = SyncStats(completed=1)
            self.assertEqual(observe(read, before, client, 0, 5, calibrating=True), 10250)
            with self.assertRaisesRegex(RuntimeError, "No timely successful sync"):
                observe(read, before, client, 0, 5)

    def test_live_runs_reject_abnormal_and_forced_shutdown(self):
        run = bench["run"]
        client, screen = Mock(), Mock()
        account = {"sync_stats": Mock(return_value=SyncStats())}
        args = SimpleNamespace(sync_timeout=5)

        @contextmanager
        def display(_):
            yield screen

        @contextmanager
        def process(*args, **kwargs):
            yield client

        with tempfile.TemporaryDirectory() as home, patch.dict(
                run.__globals__, display=display, process=process, replay=Mock(return_value={})):
            for result, error in [(1, "Abnormal"), (subprocess.TimeoutExpired("test", 10), "clean shutdown")]:
                client.wait.side_effect = [result]
                with self.assertRaisesRegex(RuntimeError, error):
                    run({"binary": "test"}, Path(home), {}, args, {}, account)
            client.wait.side_effect = [0]
            row = run({"binary": "test"}, Path(home), {}, args, {}, account)
            self.assertEqual(row["forced_exit"], 0)

    def test_relaunch_waits_for_new_success_before_idle(self):
        observe = bench["observe_sync"]
        client = Mock()
        client.poll.return_value = None
        before = SyncStats(completed=5)
        read = Mock(side_effect=[before, SyncStats(completed=5, errors=1),
                                 SyncStats(completed=6, errors=1)])
        with patch.dict(observe.__globals__, clock=Mock(side_effect=[2, 2.25, 2.5])), \
                patch.object(time, "sleep"):
            self.assertEqual(observe(read, before, client, 1, 3), 1500)
        with self.assertRaisesRegex(RuntimeError, "No timely successful sync"):
            observe(lambda: SyncStats(completed=6), before, client, 0, 0)
        client.poll.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "exited"):
            observe(lambda: SyncStats(completed=6), before, client, time.monotonic(), 1)

    def test_sync_totals_require_populated_non_decreasing_counters(self):
        baseline = SyncStats(initial=1, completed=5, errors=1, body_bytes=100)
        final = SyncStats(initial=1, completed=8, errors=2, body_bytes=550)
        totals = bench["sync_totals"]
        self.assertEqual(totals(baseline, final), dict(sync_200=3, sync_errors=1, sync_body_bytes=450))
        for before, after in [
                (SyncStats(), final), (baseline, baseline),
                (SyncStats(initial=1, completed=5), final),
                (baseline, SyncStats(initial=1, completed=6, body_bytes=150)),
                (baseline, SyncStats(initial=1, completed=6, errors=1, body_bytes=100)),
                (baseline, SyncStats(completed=6, errors=1, body_bytes=150))]:
            with self.assertRaisesRegex(RuntimeError, "counters"):
                totals(before, after)

    def replay_pixels(self, enabled, scroll, screen, timeout=1, unstable=False):
        replay = bench["replay"]
        client = SimpleNamespace(previous_children=set(), pid=1, poll=lambda: None)
        screen.server.poll.return_value = None
        args = SimpleNamespace(first_change=enabled, timeout=timeout, idle=1, settle=1)
        old, target = b"abcdefgh", b"Abcdefgh"
        baseline = [old] * (3 if enabled else 1)
        scroll_start = baseline.copy()
        if unstable:
            scroll_start[-1] = b"changed!"
        refs = dict(startup=[target], scroll=[target], input=[target], search=[target],
                    room=[target, target])
        plan = dict(bench["DEMO"], ready=["startup"])
        screen.crop.side_effect = [
            old, target, *scroll_start,
            *scroll, target, *baseline, target, *baseline, target,
            *(baseline * 2), old, target, target, target,
        ]
        with patch.dict(replay.__globals__, clock=lambda: screen.crop.call_count / 128,
                        children=lambda: {1}, idle=lambda *_: {}), patch.object(time, "sleep"):
            return replay(screen, client, refs, plan, args, 0, None)

    def test_first_change_reuses_reads_and_requires_final_match(self):
        # Unchanged, XWD padding, unrelated pixel, intermediate motion, more motion.
        motion = [b"abcdefgh", b"abcDefgh", b"abcdEfgh", b"zbcdefgh", b"ybcdefgh"]
        tick = 1000 / 128
        row = self.replay_pixels(True, motion, Mock())
        self.assertEqual(row["scroll_first_change_ms"], 4 * tick)
        self.assertEqual(row["scroll_ms"], 6 * tick)
        self.assertEqual(row["room_first_change_ms"], 2 * tick)
        self.assertEqual(row["room_ms"], 4 * tick)
        for action in ("input", "search"):
            self.assertEqual(row[action + "_first_change_ms"], row[action + "_ms"])
        self.assertNotIn("startup_first_change_ms", row)
        self.assertTrue(all(isinstance(value, float) for value in row.values()))
        default = self.replay_pixels(False, motion, Mock())
        self.assertEqual(default, {k: v for k, v in row.items() if "first_change" not in k})
        with self.assertRaisesRegex(RuntimeError, "Late scroll"):
            self.replay_pixels(True, motion, Mock(), timeout=5 / 128)

    def test_first_change_rejects_unstable_start_before_wheel(self):
        screen = Mock()
        # Change only the last pre-input observation.
        with self.assertRaisesRegex(RuntimeError, "^Unstable scroll probe before input$"):
            self.replay_pixels(True, [], screen, unstable=True)
        screen.event.assert_called_once_with([700, 400, 0])

    def test_first_change_rejects_padding_only_target(self):
        with self.assertRaisesRegex(RuntimeError, "Already at input RGB target"):
            bench["response_channels"]([b"abc0"], [b"abc1"], "input")

    def test_intermediate_pixels_are_timed_before_process_checks(self):
        wait = bench["wait_for_pixels"]
        now = 0

        def poll():
            nonlocal now
            now += 1 / 64

        def read():
            nonlocal now
            now += 1 / 8
            return now > 1 / 8

        client, screen, observed = Mock(), Mock(), Mock()
        client.poll.side_effect = screen.server.poll.side_effect = poll
        with patch.dict(wait.__globals__, clock=lambda: now), patch.object(time, "sleep"):
            final = wait(read, True, "scroll", client, screen, 0, 1, on_miss=observed)
        client.poll.assert_called_once_with()
        screen.server.poll.assert_called_once_with()
        observed.assert_called_once_with(False, 125)
        self.assertEqual(final, 281.25)

    def test_reset_waits_for_exact_pixels_and_rejects_late_frames(self):
        wait = bench["wait_for_pixels"]
        client, screen = Mock(), Mock()
        client.poll.return_value = screen.server.poll.return_value = None
        read = Mock(side_effect=[[b"birch"], [b"amber"]])
        with patch.dict(wait.__globals__, clock=Mock(side_effect=[.35, .59, 2, 2])), \
                patch.object(time, "sleep"):
            self.assertEqual(wait(read, [b"amber"], "reset", client, screen, 0, 1), 590)
            with self.assertRaisesRegex(RuntimeError, "Late reset"):
                wait(lambda: [b"amber"], [b"amber"], "reset", client, screen, 0, 1)
            with self.assertRaisesRegex(RuntimeError, "Timeout"):
                wait(lambda: [b"birch"], [b"amber"], "reset", client, screen, 0, 1)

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

    def test_assisted_launch_requires_explicit_cinny_plan(self):
        plan = dict(bench["CINNY"], binary=__file__)
        self.assertEqual(bench["validate"]([plan]), ["cinny"])
        for bad in (dict(name="atrium"), dict(restore="other")):
            with self.assertRaisesRegex(ValueError, "saved-account"):
                bench["validate"]([{**plan, **bad}])

    def test_atrium_reference_requires_a_matching_second_plan(self):
        plan = dict(bench["ATRIUM"], binary=__file__)
        base = dict(plan, name="atrium-base", binary=sys.executable)
        self.assertEqual(bench["validate"]([base, plan]), ["atrium", "atrium-base"])
        for plans in ([base], [dict(base, scroll=[40, 100, 4]), plan],
                      [dict(base, expected="d"*64), plan], [dict(base, binary=__file__), plan],
                      [base, dict(plan, name="cinny")]):
            with self.assertRaises(ValueError):
                bench["validate"](plans)

    def test_assisted_launch_times_both_choices_and_handles_connecting_banner(self):
        restore = bench["restore_cinny"]
        plan = bench["CINNY"]
        for shifted in (False, True):
            with self.subTest(shifted=shifted):
                client, screen = Mock(), Mock()
                client.poll.return_value = screen.server.poll.return_value = None
                chosen = plan["sidebars"][int(shifted)]
                checks = {plan["chooser"][1], chosen[1]}
                target = plan["connecting"][1] if shifted else plan["ready_rgb"]
                matches = Mock(side_effect=lambda _, rects, digest: digest in checks or
                               (screen.event.call_count == 2 and digest == target))
                with patch.dict(restore.__globals__, clock=Mock(side_effect=[.5, 1, 1.25]),
                                matches_rgb=matches):
                    result = restore(plan, screen, client, 5, 0)
                self.assertEqual(result, dict(chooser_ms=500, assisted_workspace_ms=1250))
                self.assertEqual(screen.event.call_args_list,
                                 [call(plan["account"]), call([145, 255, 1])])
                if shifted:
                    self.assertEqual(matches.call_args.args[1],
                                     [plan["connecting"][0], *plan["ready"][1:]])

    def test_assisted_launch_rejects_an_already_visible_room(self):
        restore = bench["restore_cinny"]
        plan = bench["CINNY"]
        for shifted in (False, True):
            with self.subTest(shifted=shifted):
                client, screen = Mock(), Mock()
                client.poll.return_value = screen.server.poll.return_value = None
                screen.crop.return_value = b"\x03\x02\x01\xff"
                digest = hashlib.sha256(b"\x01\x02\x03").hexdigest()
                target = hashlib.sha256(b"\x01\x02\x03" * len(plan["ready"])).hexdigest()
                case = dict(plan, chooser=([plan["ready"][0]], digest),
                            sidebars=[([plan["ready"][0]], digest)],
                            ready_rgb="absent" if shifted else target,
                            connecting=(plan["connecting"][0], target if shifted else "absent"))
                with patch.dict(restore.__globals__, clock=Mock(side_effect=[1, 1, 6])), \
                        self.assertRaisesRegex(RuntimeError, "already visible"):
                    restore(case, screen, client, 5, 0)
                screen.event.assert_called_once_with(plan["account"])

    def test_assisted_launch_rejects_missing_chooser_before_clicking(self):
        client, screen = Mock(), Mock()
        client.poll.return_value = screen.server.poll.return_value = None
        screen.crop.return_value = b"\x00" * 4
        with self.assertRaisesRegex(RuntimeError, "account chooser"):
            bench["restore_cinny"](bench["CINNY"], screen, client, 1, 0)
        screen.event.assert_not_called()

    def test_rgb_probe_ignores_only_xwd_padding(self):
        screen = Mock()
        screen.crop.side_effect = [b"\x03\x02\x01\x00", b"\x06\x05\x04\xff"]
        digest = hashlib.sha256(bytes(range(1, 7))).hexdigest()
        self.assertTrue(bench["matches_rgb"](screen, [[0, 0, 1, 1], [1, 1, 1, 1]], digest))

    def test_assisted_restore_requires_existing_devices_and_clean_close(self):
        run = bench["run"]
        client, screen = Mock(), Mock()
        screen.fit_window.return_value = 81
        client.wait.return_value = 0
        client.previous_children = bench["children"]()
        args = SimpleNamespace(timeout=2, sync_timeout=3)
        plan = dict(bench["CINNY"], binary="cinny")

        @contextmanager
        def display(_):
            yield screen

        @contextmanager
        def process(*args, **kwargs):
            yield client

        progress = Mock(side_effect=[({"old"}, 1), ({"old", "new"}, 2), ({"old"}, 1), ({"old"}, 1)])
        account = {"sync_stats": Mock(return_value=SyncStats()), "progress": progress}
        with tempfile.TemporaryDirectory() as home, patch.dict(
                run.__globals__, display=display, process=process, replay=Mock(return_value={})):
            with self.assertRaisesRegex(RuntimeError, "changed devices"):
                run(plan, Path(home), {}, args, {}, account)
            row = run(plan, Path(home), {}, args, {}, account)
            self.assertEqual(row["forced_exit"], 0)
            screen.close_window.assert_called_once_with(81)

    def test_lingering_renderer_invalidates_run(self):
        wait = bench["await_children"]
        with patch.dict(wait.__globals__, children=lambda: {11, 12}, clock=Mock(side_effect=[0, 5])), \
                patch.object(os, "waitpid", return_value=(0, 0)) as reap, \
                self.assertRaisesRegex(RuntimeError, "descendants"):
            wait({11})
        reap.assert_called_once_with(12, os.WNOHANG)

    def test_failed_renderer_invalidates_run(self):
        wait = bench["await_children"]
        for status in (signal.SIGSEGV, 1 << 8):
            with self.subTest(status=status), \
                    patch.dict(wait.__globals__, children=Mock(side_effect=[{11, 12}, {11}])), \
                    patch.object(os, "waitpid", return_value=(12, status)), \
                    self.assertRaisesRegex(RuntimeError, "Abnormal descendant"):
                wait({11})

    def test_stale_window_is_a_recoverable_error(self):
        screen = Mock()
        screen.conn = 1
        handlers = []
        screen.x.XSetErrorHandler.side_effect = lambda f: handlers.append(f) or 42
        screen.x.XInternAtom.side_effect = [1, 2]
        screen.x.XSendEvent.return_value = 1
        screen.x.XSync.side_effect = lambda *_: handlers[0](None, None)
        with self.assertRaisesRegex(RuntimeError, "window close"):
            bench["Screen"].close_window(screen, 17)
        self.assertEqual(handlers[-1], 42)

    def test_profile_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = [bench["environment"](Path(tmp) / s) for s in ("a", "b")]
            for key in ("HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                        "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "TMPDIR"):
                self.assertNotEqual(first[key], second[key])


if __name__ == "__main__":
    unittest.main()
