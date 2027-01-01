"""Check and pool two opposite-order live runs of scripts/desktop-bench.py."""

import argparse
import json
import math
from pathlib import Path
import re
import runpy
from statistics import median


bench = runpy.run_path(str(Path(__file__).with_name("desktop-bench.py")))
ACTIONS = ("scroll", "input", "search", "room")
FIRST = {f"{action}_first_change_ms" for action in ACTIONS}
REQUIRED = {f"{action}_ms" for action in ACTIONS} | {
    "sync_observed_ms", "cpu_percent", "rss_KiB", "pss_KiB", "processes",
    "sync_200", "sync_errors", "sync_body_bytes", "sync_window_ms", "forced_exit",
}
MODES = ("cold", "warm")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def sample(row, meta):
    fields = set(row)
    startup = {"startup_ms"} if "startup_ms" in fields else {"chooser_ms", "assisted_workspace_ms"}
    check("startup_ms" in fields or meta["client"] == "cinny", "Unexpected assisted startup")
    check(fields in (REQUIRED | startup, REQUIRED | FIRST | startup), "Missing or unexpected metric")
    for value in row.values():
        check(type(value) in (int, float) and math.isfinite(value) and value >= 0, "Invalid counter")
    for key in ("rss_KiB", "pss_KiB", "processes", "sync_200", "sync_body_bytes"):
        check(type(row[key]) is int and row[key] > 0, f"Invalid {key}")
    check(row["pss_KiB"] <= row["rss_KiB"], "Inconsistent memory counters")
    check(not row["sync_errors"] and not row["forced_exit"], "Failed sync or unclean shutdown")
    ready = row.get("startup_ms", row.get("assisted_workspace_ms"))
    check(0 < row.get("chooser_ms", ready) <= ready <= row["sync_observed_ms"], "Invalid startup timing")
    check(row["sync_observed_ms"] <= 1000 * meta["sync_timeout_s"], "Late sync observation")
    deadline = 1000 * meta.get("timeout_s", math.inf)
    check(ready <= deadline, "Late startup")
    # replay() prepares five inputs plus at least one reset. With first-change
    # enabled it also waits twice for each of the four stable baselines.
    minimum = row["sync_observed_ms"] + 1000 * (meta["idle_s"] + meta["settle_s"]) + 6 * 350
    if FIRST <= fields:
        minimum += len(ACTIONS) * 50
    for action in ACTIONS:
        end = row[f"{action}_ms"]
        check(0 < row.get(f"{action}_first_change_ms", end) <= end <= deadline, "Invalid action timing")
        minimum += end
    check(row["sync_window_ms"] >= minimum, "Incomplete observation window")


def parse(records):
    """Match the harness's print order, including calibration and final summaries."""
    stream = iter(records)

    def read(**expected):
        row = next(stream, None)
        check(isinstance(row, dict) and expected.items() <= row.items(), f"Expected {expected}")
        return {k: v for k, v in row.items() if k not in expected}

    left, right = read(), read()
    names = [left["client"], right["client"]]
    paired = set(names) == bench["ATRIUM_PAIR"]
    check(len(set(names)) == 2 and (set(names) <= bench["CLIENTS"] or paired), "Expected two clients")
    pairs = left["pairs"]
    check(type(pairs) is int and pairs > 0 and pairs % 2 == 0, "Expected balanced launch order")
    environment = ("kernel", "machine", "ticks_per_s", "cpus", "python", "idle_s", "settle_s",
                   "sync_timeout_s", "pairs", "size", "icd", "lp_threads")
    durations = ("idle_s", "settle_s", "ticks_per_s", "cpus", "sync_timeout_s")
    # Historical logs predate these fields. Accept only complete groups.
    settings = ("calibrate_s", "timeout_s", "harness_sha256")
    if any(k in left or k in right for k in settings):
        check(all(k in left and k in right for k in settings), "Incomplete harness settings")
        check(digest(left["harness_sha256"]), "Invalid harness digest")
        durations += ("calibrate_s", "timeout_s")
        environment += settings
    check(all(left[k] == right[k] for k in environment), "Unmatched environments")
    for k in durations:
        check(type(left[k]) in (int, float) and math.isfinite(left[k]) and left[k] > 0, f"Invalid {k}")
    calibration = {}
    groups = {}
    observed = None
    for name, meta in zip(names, (left, right)):
        check(digest(meta["sha256"]) and digest(meta["plan_sha256"]), "Missing build or plan hash")
        probes = {}
        for key in ("startup", *ACTIONS):
            hashes = read(client=name, probe=key)["sha256"]
            check(isinstance(hashes, list) and hashes and all(map(digest, hashes)), "Missing calibration crop")
            probes[key] = hashes
        expected = read(client=name)["expected"]
        check(digest(expected), "Missing calibration fingerprint")
        calibration[name] = meta, probes, expected
        for mode in MODES:
            groups[name, mode] = []

    if paired:
        check(left["sha256"] != right["sha256"], "Identical Atrium binaries")
        check(calibration[names[0]][1:] == calibration[names[1]][1:], "Atrium calibration changed")

    for i in range(1, pairs + 1):
        for position, name in enumerate(reversed(names) if i % 2 else names):
            for mode in MODES:
                row = read(client=name, pair=i, mode=mode)
                sample(row, calibration[name][0])
                if observed is None:
                    observed = FIRST <= row.keys()
                check(observed == (FIRST <= row.keys()), "Mixed first-change settings")
                cold = groups[name, "cold"]
                check(not cold or row.keys() == cold[0][1].keys(), "Changed metrics")
                groups[name, mode].append((position, row))

    for (name, mode), group in groups.items():
        stats = bench["summary"]([row for _, row in group])
        check(read(client=name, mode=mode) == {"summary": stats}, "Summary disagrees with raw samples")
    check(not list(stream), "Unexpected trailing records")
    return calibration, groups


def combine(a, b):
    cal, first = a
    other, second = b
    check(list(cal) == list(reversed(other)), "Repeat with reversed client order")
    check(cal == other, "Build, plan, environment or calibration changed")
    for key, group in first.items():
        left = [row for _, row in group]
        right = [row for _, row in second[key]]
        check(left[0].keys() == right[0].keys(), "Different metrics across runs")
        pooled = bench["summary"](left + right)
        for field, info in pooled.items():
            info["run_medians"] = [median(row[field] for row in rows) for rows in (left, right)]
            info["order_medians"] = [median(row[field] for pos, row in group + second[key] if pos == order)
                                     for order in (0, 1)]
        yield dict(client=key[0], mode=key[1], summary=pooled)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs=2, metavar="JSONL")
    try:
        results = list(combine(*(parse(map(json.loads, path.read_text().splitlines()))
                                 for path in parser.parse_args().runs)))
    except (KeyError, OSError, TypeError, ValueError, OverflowError) as error:
        parser.error(str(error))
    for result in results:
        print(json.dumps(result, allow_nan=False))
