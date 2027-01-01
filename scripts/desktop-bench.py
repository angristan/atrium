#!/usr/bin/env python3
"""Measure a desktop client on private Xvfb. See docs/desktop-benchmarks.md."""

import argparse
from contextlib import contextmanager
import ctypes as C
import hashlib
import json
import math
import mmap
import os
from pathlib import Path
import platform
import resource
import runpy
import select
import shutil
import signal
import socket
import statistics
import struct
import subprocess as sp
import tempfile
import time

clock = time.monotonic
QUIET = dict(stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
WIDTH, HEIGHT = 1320, 840


def children():
    # This harness is single-threaded and runs one client at a time.
    return set(map(int, Path("/proc/thread-self/children").read_text().split()))


def reap_new_children(previous):
    # Direct children cannot have their PID reused until we reap them. Killing
    # one generation at a time brings even double-forked sessions back here.
    deadline = clock() + 5
    while pending := children() - previous:
        for pid in pending:
            try:
                if not os.waitpid(pid, os.WNOHANG)[0]:
                    os.kill(pid, signal.SIGKILL)
            except (ChildProcessError, ProcessLookupError):
                continue
        if clock() >= deadline:
            raise RuntimeError("Timed out reaping benchmark descendants")
        time.sleep(.005)


@contextmanager
def descendants():
    # PR_SET_CHILD_SUBREAPER: adopt orphans even after setsid/setpgid.
    if C.CDLL(None).prctl(36, 1, 0, 0, 0):
        raise RuntimeError("Linux child subreaper required")
    previous = children()
    try:
        yield previous
    finally:
        blocked = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT, signal.SIGHUP, signal.SIGTERM})
        try:
            reap_new_children(previous)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, blocked)


@contextmanager
def process(command, **kwargs):
    # Enter the guard *before* Popen; a signal can interrupt the constructor.
    with descendants() as previous:
        proc = sp.Popen(command, start_new_session=True, **QUIET, **kwargs)
        proc.previous_children = previous
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)


@contextmanager
def display(directory):
    reader, writer = os.pipe()
    cmd = ["Xvfb", "-displayfd", str(writer), "-nolisten", "tcp", "-noreset", "-screen", "0",
           f"{WIDTH}x{HEIGHT}x24", "-fbdir", str(directory)]
    with os.fdopen(reader, "rb") as ready, os.fdopen(writer, "wb") as notify, \
            process(cmd, pass_fds=(writer,)) as server:
        notify.close()
        if not select.select([ready], [], [], 10)[0]:
            raise RuntimeError("Xvfb timeout")
        number = int(ready.readline())
        os.environ["DISPLAY"] = f":{number}"
        with (directory / "Xvfb_screen0").open("rb") as f, \
                mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as pixels:
            h = struct.unpack(">25I", pixels[:100])
            if (h[1:6] != (7, 2, 24, WIDTH, HEIGHT) or h[11:13] != (32, WIDTH * 4)):
                raise RuntimeError("Unsupported XWD framebuffer")
            screen = Screen(pixels, h[0] + h[19] * 12, server)
            try:
                yield screen
            finally:
                if server.poll() is None:
                    screen.x.XCloseDisplay(screen.conn)


def library(name, version):
    try:
        return C.CDLL(f"lib{name}.so.{version}")
    except OSError:
        # Nix keeps the XTest dependencies of xdotool off the loader path.
        matches = list(Path("/nix/store").glob(f"*-lib{name.lower()}-*/lib/lib{name}.so.{version}"))
        if len(matches) != 1:
            raise
        return C.CDLL(str(matches[0]))


class Screen:
    def __init__(self, pixels, offset, server):
        self.pixels, self.offset, self.server = pixels, offset, server
        self.x, self.xt = library("X11", 6), library("Xtst", 6)
        self.x.XOpenDisplay.restype = C.c_void_p
        self.conn = C.c_void_p(self.x.XOpenDisplay(None))
        if not self.conn:
            raise RuntimeError("Cannot connect to private display")

    def crop(self, rect):
        x, y, w, h = rect
        if not (0 <= x < x+w <= WIDTH and 0 <= y < y+h <= HEIGHT):
            raise ValueError("Invalid probe")
        start = self.offset + (y * WIDTH + x) * 4
        return b"".join(self.pixels[i:i+w*4]
                        for i in range(start, start + h*WIDTH*4, WIDTH*4))

    def event(self, action):
        if isinstance(action, list):
            x, y, button = action
            self.xt.XTestFakeMotionEvent(self.conn, 0, x, y, 0)
            if button:
                for down in (1, 0):
                    self.xt.XTestFakeButtonEvent(self.conn, button, down, 0)
        else:
            codes = [self.x.XKeysymToKeycode(self.conn, self.x.XStringToKeysym(k.encode()))
                     for k in action.split("+")]
            if not all(codes):
                raise ValueError("Unmapped key")
            for code in codes:
                self.xt.XTestFakeKeyEvent(self.conn, code, 1, 0)
            for code in reversed(codes):
                self.xt.XTestFakeKeyEvent(self.conn, code, 0, 0)
        self.x.XFlush(self.conn)

    def fit_window(self, client, timeout):
        # Cinny opens a smaller window on bare Xvfb. Include placement in
        # the launch interval, and never query the user's desktop.
        deadline = clock() + timeout
        while clock() < deadline and client.poll() is None:
            found = sp.run(["xdotool", "search", "--onlyvisible", "--class", "."],
                           capture_output=True, timeout=3).stdout.splitlines()
            if found:
                break
            time.sleep(.02)
        else:
            raise RuntimeError("No visible client window")
        if len(found) != 1 or not found[0].isdigit():
            raise RuntimeError("Expected one client window on private Xvfb")
        window = found[0].decode("ascii")
        protocols = sp.check_output(["xprop", "-id", window, "WM_PROTOCOLS"], timeout=3)
        if b"WM_DELETE_WINDOW" not in protocols:
            raise RuntimeError("No clean window close available")
        for action in (["windowsize", "--sync", window, str(WIDTH), str(HEIGHT)],
                       ["windowmove", "--sync", window, "0", "0"], ["windowfocus", window]):
            sp.run(["xdotool", *action], check=True, timeout=5, **QUIET)
        return int(window)

    def close_window(self, window):
        # Deliver the same WM_PROTOCOLS message as a window manager. Killing
        # or destroying the window directly can corrupt a saved profile.
        class ClientMessage(C.Structure):
            _fields_ = [("type", C.c_int), ("serial", C.c_ulong), ("send_event", C.c_int),
                        ("display", C.c_void_p), ("window", C.c_ulong), ("message_type", C.c_ulong),
                        ("format", C.c_int), ("data", C.c_long * 5)]

        self.x.XInternAtom.restype = C.c_ulong
        protocols = self.x.XInternAtom(self.conn, b"WM_PROTOCOLS", 1)
        delete = self.x.XInternAtom(self.conn, b"WM_DELETE_WINDOW", 1)
        event = ClientMessage(type=33, display=self.conn, window=window,
                              message_type=protocols, format=32, data=(delete, 0, 0, 0, 0))
        # A window can disappear between the device check and this event.
        # X errors are asynchronous; the default BadWindow handler exits
        # Python before its profile and child-process guards can run.
        errors = []

        @C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p)
        def on_error(_display, _event):
            errors.append(True)
            return 0

        self.x.XSetErrorHandler.argtypes = [C.c_void_p]
        self.x.XSetErrorHandler.restype = C.c_void_p
        previous = self.x.XSetErrorHandler(on_error)
        try:
            sent = protocols and delete and self.x.XSendEvent(
                self.conn, C.c_ulong(window), 0, 0, C.byref(event))
            self.x.XSync(self.conn, 0)
        finally:
            self.x.XSetErrorHandler(previous)
        if not sent or errors:
            raise RuntimeError("Clean window close failed")


def snapshot(pid):
    # Include renderer/utility descendants even when they change process group.
    children = {}
    stats = {}
    # This runs in a private PID namespace. A denied read could hide a
    # renderer and its whole subtree, even with identical endpoint PID sets.
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fields = (entry / "stat").read_bytes().rsplit(b")", 1)[1].split()
        except (FileNotFoundError, ProcessLookupError):
            continue
        except PermissionError as exc:
            raise RuntimeError("Incomplete process accounting") from exc
        if fields[0] != b"Z":
            child = int(entry.name)
            children.setdefault(int(fields[1]), []).append(child)
            stats[child] = (int(fields[19]), int(fields[11]) + int(fields[12]))
    pending = [pid]
    ticks = {}
    totals = {"Rss:": 0, "Pss:": 0}
    while pending:
        p = pending.pop()
        pending.extend(children.get(p, []))
        if p not in stats:
            raise RuntimeError("Client unavailable during process accounting")
        start, cpu = stats[p]
        ticks[p, start] = cpu
        counters = {}
        for line in Path(f"/proc/{p}/smaps_rollup").read_text().splitlines():
            key, *rest = line.split()
            if key in totals:
                if key in counters or len(rest) != 2 or rest[1] != "kB" or not rest[0].isdigit():
                    raise RuntimeError("Invalid process memory counters")
                counters[key] = int(rest[0])
        if counters.keys() != totals.keys() or not 0 < counters["Pss:"] <= counters["Rss:"]:
            raise RuntimeError("Missing or inconsistent process memory counters")
        for key, value in counters.items():
            totals[key] += value
    return ticks, totals["Rss:"], totals["Pss:"]


def idle(pid, seconds):
    start = clock()
    before, _, _ = snapshot(pid)
    time.sleep(seconds)
    stop = clock()
    after, rss, pss = snapshot(pid)
    if before.keys() != after.keys():
        raise RuntimeError("Unstable process tree during idle")
    ticks = sum(after.values()) - sum(before.values())
    return dict(cpu_percent=100*ticks/os.sysconf("SC_CLK_TCK")/(stop-start),
                rss_KiB=rss, pss_KiB=pss, processes=len(after))


def summary(samples):
    result = {}
    for key in samples[0]:
        values = sorted(row[key] for row in samples)
        result[key] = dict(n=len(values), median=statistics.median(values),
                           p95=values[math.ceil(0.95 * len(values)) - 1])
    return result


DEMO = {
    "name": "atrium-demo",
    "args": ["--demo", "--dark"],
    "ready": [[402, 8, 118, 18], [412, 145, 250, 58], [410, 785, 144, 18]],
    "scroll": [700, 400, 4], "scrolled": [[420, 230, 220, 80]],
    "composer": [600, 790, 1], "typed": [[402, 786, 7, 16]],
    "search": "Control_L+k", "search_open_s": .75, "query": "p", "results": [[451, 180, 90, 30]],
    "room": [160, 510, 1], "switched": [[402, 8, 126, 18], [402, 676, 245, 17]],
}


ATRIUM = {
    "name": "atrium", "args": ["--dark"],
    "expected": "d361f5d5b0733c1345ec59b0061803306d21d771a410f4066e07c550c1b2ea1f",
    "login": [3, [600, 326, 1], .2, "Control_L+a", .2, "homeserver", .25,
              [600, 396, 1], .3, "username", .25, [600, 466, 1], .3, "password",
              .35, "Return", 2],
    "select": ["Escape"],  # Dismiss Security on a new device
    "ready": [[402, 14, 58, 22], [402, 730, 190, 18], [410, 785, 120, 17],
              [450, 345, 160, 20]],
    "scroll": [700, 400, 4], "scrolled": [[402, 346, 175, 19]],
    "composer": [600, 790, 1], "typed": [[402, 786, 7, 16]],
    "search": "Control_L+k", "query": "b", "results": [[451, 180, 90, 30]],
    "room": [145, 276, 1], "switched": [[402, 14, 50, 22], [402, 730, 190, 18]],
    "reset": [[145, 247, 1]],
}


# Cinny Desktop 5.0.1. The connecting banner moves the header and
# sidebar down 28 pixels, leaving the bottom of the timeline in place.
CINNY = {
    "name": "cinny", "restore": "cinny-5.0.1",
    "expected": "47c5c729b3f0f1866b01c5d45d9e2bd77fdf7459a0badd7769679602e04d1623",
    "login": [3, [575, 160, 1], .2, "Control_L+a", .1, "homeserver", 2, "Tab",
              .3, "Tab", .3, "username", .2, "Tab", .2, "password", .2, "Return"],
    "chooser": [[[546, 147, 229, 54], [532, 276, 51, 21], [767, 277, 73, 18]],
                "e8d034d670078614d6faeeb659de11afe1702225be1b88243696b6d8dad9a704"],
    "account": [576, 289, 1],
    "sidebars": [
        [[[116, 310, 68, 95]], "d30d276d0a51b8a9e4a6f9783603fcd1da602187513a3bee3dbba70c5bf5aff6"],
        [[[116, 258, 64, 100]], "497b6ac61cffd38aa471547442e898ed3357403d127d2534e3dec09692be25a2"],
    ],
    # Amber is centered at y=241 or 269. Click in the overlap of the two
    # rows in case the banner changes between the pixel check and XTest.
    "select_room": [145, 255, 1],
    "ready": [[402, 14, 72, 26], [402, 708, 169, 22], [419, 775, 123, 24]],
    "ready_rgb": "dd65eb581942e18f5222e693ce8847b535ff88d9c1f565074ff6d319211cdf5b",
    "connecting": [[402, 42, 72, 26], "a34ea15a75a849d085fb48cd9c29fc28826de6406adbdb883f7799e93fc7da48"],
    "scroll": [660, 430, 4], "scrolled": [[402, 706, 156, 22]],
    "composer": [570, 795, 1], "typed": [[405, 778, 7, 16]],
    "search": "Control_L+k", "query": "b", "results": [[448, 303, 43, 26]],
    "room": [145, 279, 1], "switched": [[402, 14, 72, 26], [402, 708, 169, 22]],
    "reset": [[145, 241, 1], [660, 430, 5]],
}


def fingerprint(refs):
    return hashlib.sha256(b"".join(region for regions in refs.values() for region in regions)).hexdigest()


def review_crops(directory, client, name, regions, crops):
    # Write only the same rectangles checked by the timer. No login frames.
    for index, ((_, _, w, h), crop) in enumerate(zip(regions, crops)):
        path = directory / f"{client}-{name}-{index}.ppm"
        rgb = bytearray(w * h * 3)
        rgb[::3], rgb[1::3], rgb[2::3] = crop[2::4], crop[1::4], crop[::4]
        path.write_bytes(f"P6\n{w} {h}\n255\n".encode() + rgb)


def sync_baseline(read, timeout):
    # A previous process may have quit while Synapse still had its long poll.
    # Confirm the idle gauge twice, so a response racing a scrape is counted.
    deadline = clock() + timeout
    while True:
        baseline = read()
        if not baseline.active:
            baseline = read()
        if clock() >= deadline:
            raise RuntimeError("Previous sync still in flight")
        if not baseline.active:
            return baseline
        time.sleep(.25)


def observe_sync(read, baseline, client, started, timeout, *, calibrating=False):
    # Sample after the visual probe so the metrics request cannot delay it.
    # Untimed calibration deliberately waits for settled reference pixels.
    deadline = (clock() if calibrating else started) + timeout
    while True:
        stats = read()
        now = clock()
        if client.poll() is not None:
            raise RuntimeError("Client exited before sync")
        if now > deadline:
            raise RuntimeError("No timely successful sync after relaunch")
        if stats.completed > baseline.completed:
            return (now - started) * 1000
        time.sleep(.25)


def sync_totals(baseline, final):
    # A signed-in profile has already completed at least its initial sync.
    # Missing series must never turn into a plausible zero-traffic result.
    if not 0 < baseline.initial <= baseline.completed or baseline.body_bytes <= 0 \
            or final.initial < baseline.initial or final.completed <= baseline.completed \
            or final.errors < baseline.errors or final.body_bytes <= baseline.body_bytes:
        raise RuntimeError("Missing or reset Synapse sync counters")
    return dict(sync_200=final.completed - baseline.completed,
                sync_errors=final.errors - baseline.errors,
                sync_body_bytes=final.body_bytes - baseline.body_bytes)


def response_channels(before, expected, name):
    # XWD stores BGR plus a padding byte. Exclude unrelated parts of the probe.
    channels = []
    for original, target in zip(before, expected):
        offsets = [i for i, (a, b) in enumerate(zip(original, target)) if a != b and i % 4 != 3]
        if not offsets:
            raise RuntimeError(f"Already at {name} RGB target")
        channels.append(offsets)
    return channels


def wait_for_pixels(read, expected, name, client, screen, start, timeout, on_miss=None):
    while (current := read()) != expected:
        elapsed = clock() - start
        if client.poll() is not None or screen.server.poll() is not None:
            raise RuntimeError(f"Process exited during {name}")
        if elapsed > timeout:
            raise RuntimeError(f"Timeout waiting for {name} pixels")
        if on_miss is not None:
            on_miss(current, elapsed * 1000)
        time.sleep(.001)
    elapsed = clock() - start
    if elapsed > timeout:
        raise RuntimeError(f"Late {name} match")
    return elapsed * 1000


def matches_rgb(screen, regions, expected):
    pixels = b"".join(screen.crop(r) for r in regions)
    rgb = bytearray(len(pixels) // 4 * 3)
    rgb[::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[::4]
    return hashlib.sha256(rgb).hexdigest() == expected


def select_amber(plan, screen, client, timeout, started, already_open=None):
    def ready():
        return any(matches_rgb(screen, regions, digest) for regions, digest in plan["sidebars"])

    wait_for_pixels(ready, True, "saved room list", client, screen, started, timeout)
    if already_open and already_open():
        raise RuntimeError("Amber already visible before room selection")
    screen.event(plan["select_room"])


def restore_cinny(plan, screen, client, timeout, started):
    """Measure an assisted launch separately from a client's automatic restore."""
    chooser = wait_for_pixels(lambda: matches_rgb(screen, *plan["chooser"]), True,
                              "account chooser", client, screen, started, timeout)
    screen.event(plan["account"])
    normal = plan["ready"]
    header, digest = plan["connecting"]
    connecting = [header, *normal[1:]]

    def visible():
        return (matches_rgb(screen, normal, plan["ready_rgb"])
                or matches_rgb(screen, connecting, digest))

    select_amber(plan, screen, client, timeout, started, visible)
    elapsed = wait_for_pixels(visible, True, "selected workspace", client, screen, started, timeout)
    return dict(chooser_ms=chooser, assisted_workspace_ms=elapsed)


def replay(screen, client, refs, plan, args, started, workspace, sync=None):
    recording = not refs
    samples = {}

    def capture(name, regions, action=None):
        def read():
            return [screen.crop(r) for r in regions]

        before = read()
        observe = action is not None and not recording and args.first_change
        note_change = None
        if observe:
            channels = response_channels(before, refs[name], name)
            for _ in range(2):
                time.sleep(.025)
                if read() != before:
                    raise RuntimeError(f"Unstable {name} probe before input")

            first = name + "_first_change_ms"

            def note_change(current, elapsed):
                if first in samples or current == before:
                    return
                for old, new, offsets in zip(before, current, channels):
                    if old != new and any(old[i] != new[i] for i in offsets):
                        samples[first] = elapsed
                        return

        if action is not None:
            start = clock()
            screen.event(action)
        else:
            start = started

        if recording:
            time.sleep(args.calibrate if action is None else .75)
            refs[name] = read()
            if name == "startup" and workspace and refs[name] != workspace:
                raise RuntimeError("Relaunch did not restore the synced workspace")
            if args.frames:
                sp.run(["magick", "import", "-window", "root",
                        args.frames / f"{plan['name']}-{name}.png"], timeout=5, check=True)
            for original, target in zip(before, refs[name]):
                if len(set(target[::4])) < 4 or (action is not None and original == target):
                    raise RuntimeError(f"Blank or unchanged {name} probe; check calibration")
            if args.review:
                review_crops(args.review, plan["name"], name, regions, refs[name])
            hashes = [hashlib.sha256(region).hexdigest() for region in refs[name]]
            print(json.dumps(dict(client=plan["name"], probe=name, sha256=hashes)), flush=True)
            return

        if action is not None and any(a == b for a, b in zip(before, refs[name])):
            raise RuntimeError(f"Already at {name} target")

        final = wait_for_pixels(read, refs[name], name, client, screen, start, args.timeout,
                                on_miss=note_change)
        samples[name + "_ms"] = final
        if observe:
            # The first changed sample may already match every reference.
            samples.setdefault(first, final)

    def prepare(action, delay=.35):
        screen.event(action)
        time.sleep(delay)

    assisted = plan.get("restore") == "cinny-5.0.1"
    if assisted:
        samples.update(restore_cinny(plan, screen, client, args.timeout, started))
    else:
        capture("startup", plan["ready"])
    if sync:
        read, baseline = sync
        samples["sync_observed_ms"] = observe_sync(
            read, baseline, client, started, args.sync_timeout, calibrating=recording)
    if assisted:
        # Wait for the connecting banner to clear before replaying clicks.
        # Only the standard, fully restored layout can become a reference.
        wait_for_pixels(lambda: matches_rgb(screen, plan["ready"], plan["ready_rgb"]), True,
                        "connected workspace", client, screen, clock(), args.timeout)
        if recording:
            capture("startup", plan["ready"])
    if not recording:
        time.sleep(args.settle)
        if children() - client.previous_children != {client.pid}:
            raise RuntimeError("Detached client process before idle")
        samples.update(idle(client.pid, args.idle))
        if children() - client.previous_children != {client.pid}:
            raise RuntimeError("Detached client process during idle")
    prepare([*plan["scroll"][:2], 0])
    capture("scroll", plan["scrolled"], plan["scroll"])
    prepare(plan["composer"])
    capture("input", plan["typed"], "x")
    prepare("BackSpace")
    prepare(plan["search"], plan.get("search_open_s", .35))
    capture("search", plan["results"], plan["query"])
    prepare("Escape")
    capture("room", plan["switched"], plan["room"])
    if "reset" in plan:
        for action in plan["reset"]:
            prepare(action)
        wait_for_pixels(lambda: [screen.crop(r) for r in plan["ready"]], refs["startup"],
                        "timeline reset", client, screen, clock(), args.timeout)
    if client.poll() is not None:
        raise RuntimeError("Client exited unexpectedly")
    if sync:
        samples.update(sync_totals(baseline, read()))
        samples["sync_window_ms"] = (clock() - started) * 1000
    return samples


def environment(home):
    home.mkdir(exist_ok=True)
    env = dict(os.environ, HOME=str(home), TZ="UTC", LIBGL_ALWAYS_SOFTWARE="1",
               XDG_RUNTIME_DIR=str(home / "runtime"), TMPDIR=str(home / "tmp"))
    for name in ("runtime", "tmp"):
        (home / name).mkdir(mode=0o700, exist_ok=True)
    for name in ("CACHE", "CONFIG", "DATA", "STATE"):
        env["XDG_" + name + "_HOME"] = str(home / name.lower())
    return env


def login(actions, screen, account):
    """Untimed, version-specific UI setup. Keep synthetic credentials off argv."""
    for action in actions:
        if isinstance(action, (int, float)):
            time.sleep(action)
        elif isinstance(action, str) and action in ("username", "password", "homeserver"):
            sp.run(["xdotool", "type", "--delay", "75", "--file", "-"],
                   input=account[action].encode(), timeout=10, check=True,
                   stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        else:
            screen.event(action)


def preflight(plan, screen, account, client, timeout):
    previous, syncs = account["progress"]()
    login(plan["login"], screen, account)
    deadline = clock() + timeout
    while True:
        devices, completed = account["progress"]()
        if client.poll() is not None:
            raise RuntimeError("Client exited during sign-in")
        if devices - previous and completed > syncs:
            break
        if clock() >= deadline:
            if not devices - previous:
                raise RuntimeError("Sign-in failed: no new device on fixture account")
            raise RuntimeError("Sign-in failed: no successful initial sync")
        time.sleep(.25)
    if plan.get("restore") == "cinny-5.0.1":
        select_amber(plan, screen, client, timeout, clock())
        wait_for_pixels(lambda: matches_rgb(screen, plan["ready"], plan["ready_rgb"]),
                        True, "initial workspace", client, screen, clock(), timeout)
    for action in plan.get("select", []):
        screen.event(action)
        time.sleep(.5)
    time.sleep(1)
    return [screen.crop(r) for r in plan["ready"]]


def run(plan, home, refs, args, bus, account=None, setup=False, workspace=None):
    with tempfile.TemporaryDirectory() as fb, display(Path(fb)) as screen:
        env = environment(home) | bus
        command = [plan["binary"], *plan.get("args", [])]
        sync = None
        if account:
            read = account["sync_stats"]
            sync = read, sync_baseline(read, args.sync_timeout)
        assisted = plan.get("restore") == "cinny-5.0.1"
        if assisted and not setup:
            devices, _ = account["progress"]()
        started = clock()
        with process(command, env=env, cwd=home) as client:
            if assisted:
                window = screen.fit_window(client, args.timeout)
            if setup:
                samples = {"workspace": preflight(plan, screen, account, client, args.timeout)}
            else:
                samples = replay(screen, client, refs, plan, args, started, workspace, sync)
            if assisted:
                if not setup and account["progress"]()[0] != devices:
                    raise RuntimeError("Saved profile changed devices")
                screen.close_window(window)
            else:
                screen.event(plan.get("quit", "Control_L+q"))
            try:
                status = client.wait(timeout=.5 if not account else 10)
                if status:
                    raise RuntimeError("Abnormal client exit")
                if assisted:
                    await_children(client.previous_children)
                samples["forced_exit"] = 0
            except sp.TimeoutExpired:
                if account:
                    raise RuntimeError("Live profile requires clean shutdown")
                samples["forced_exit"] = 1
            return samples


def await_children(previous):
    """Require natural renderer shutdown before the emergency cleanup guard."""
    deadline = clock() + 4
    while pending := children() - previous:
        for pid in pending:
            reaped, status = os.waitpid(pid, os.WNOHANG)
            if reaped and os.waitstatus_to_exitcode(status):
                raise RuntimeError("Abnormal descendant exit")
        if clock() >= deadline:
            raise RuntimeError("Client left live descendants")
        time.sleep(.02)


@contextmanager
def profile(home, live):
    if live:
        keyring = runpy.run_path(str(Path(__file__).with_name("test-keyring.py")))
        with keyring["private_keyring"](home) as env:
            yield {"DBUS_SESSION_BUS_ADDRESS": env["DBUS_SESSION_BUS_ADDRESS"]}
    else:
        yield {}


def benchmark(root, plans, args, accounts):
    refs = {p["name"]: {} for p in plans}
    results = {name: {"cold": [], "warm": []} for name in refs}
    for i in range(1 if args.review else args.runs + 1):
        for p in plans[i % len(plans):] + plans[:i % len(plans)]:
            name = p["name"]
            account = accounts[name] if accounts is not None else None
            with tempfile.TemporaryDirectory(dir=root) as tmp, profile(Path(tmp), account) as bus:
                home = Path(tmp)
                if account:
                    setup = run(p, home, refs[name], args, bus, account, setup=True)
                    if i and refs[name]["startup"] != setup["workspace"]:
                        raise RuntimeError("Unexpected signed-in workspace")
                    # Preserve the signed-in profile. Drop only the XDG cache.
                    cache = home / "cache"
                    if cache.exists():
                        shutil.rmtree(cache)
                for mode in (["calibrate"] if i == 0 else ["cold", "warm"]):
                    row = run(p, home, refs[name], args, bus, account,
                              workspace=setup["workspace"] if account else None)
                    if account and not i:
                        digest = fingerprint(refs[name])
                        print(json.dumps(dict(client=name, expected=digest)), flush=True)
                        if not args.review and p.get("expected") != digest:
                            raise RuntimeError("Unapproved calibration; review the synthetic crops")
                    if i:
                        results[name][mode].append(row)
                        print(json.dumps(dict(client=name, pair=i, mode=mode, **row)), flush=True)
    if args.review:
        return
    for name, modes in results.items():
        for mode, rows in modes.items():
            print(json.dumps(dict(client=name, mode=mode, summary=summary(rows))))


CLIENTS = {"atrium", "element", "cinny", "nheko"}
ATRIUM_PAIR = {"atrium", "atrium-base"}


def harness_digest():
    """Pin the driver and its local fixture helpers, even outside a Git checkout."""
    digest = hashlib.sha256()
    for name in ("desktop-bench.py", "desktop_fixture.py", "test-synapse.py", "test-keyring.py"):
        with Path(__file__).with_name(name).open("rb") as f:
            digest.update(hashlib.file_digest(f, "sha256").digest())
    return digest.hexdigest()


def validate(plans):
    names = {p["name"] for p in plans}
    if not plans or len(names) != len(plans) or not (names <= CLIENTS or names == ATRIUM_PAIR):
        raise ValueError("Expected unique client names")
    for p in plans:
        p["binary"] = str(Path(p["binary"]).resolve(strict=True))
        if "restore" in p and (p["name"], p["restore"]) != ("cinny", "cinny-5.0.1"):
            raise ValueError("Unsupported saved-account selection")
        if not isinstance(p["login"], list) or not all(
                key in p["login"] for key in ("homeserver", "username", "password")):
            raise ValueError("Expected synthetic sign-in steps")
        if not p["reset"] or p["scroll"][2] != 4:
            raise ValueError("Expected wheel-up and timeline reset actions")
        for key, count in (("ready", 3), ("scrolled", 1), ("typed", 1),
                           ("results", 1), ("switched", 2)):
            if len(p[key]) < count:
                raise ValueError(f"Missing {key} probe")
        p["query"] = "b"
    if names == ATRIUM_PAIR:
        # A layout or interaction change requires a separate experiment.
        a, b = [{k: v for k, v in p.items() if k not in ("name", "binary")} for p in plans]
        if a != b:
            raise ValueError("Both Atrium builds must use the same plan")
        if os.path.samefile(plans[0]["binary"], plans[1]["binary"]):
            raise ValueError("Supply two different Atrium builds")
    return sorted(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", type=Path, help="release Atrium executable")
    source.add_argument("--atrium", type=Path, help="release executable for live Synapse")
    source.add_argument("--cinny", type=Path, help="Cinny Desktop 5.0.1 with explicit account and room selection")
    source.add_argument("--live", type=Path, help="JSON array of approved launch plans")
    source.add_argument("--check-fixture", action="store_true", help="seed and verify four readers only")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--idle", type=float, default=5)
    parser.add_argument("--settle", type=float, default=2)
    parser.add_argument("--calibrate", type=float, default=3)
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--first-change", action="store_true",
                        help="also time the first observed change in target RGB channels")
    parser.add_argument("--sync-timeout", type=float, default=45,
                        help="seconds to observe a successful classic sync after relaunch")
    parser.add_argument("--frames", type=Path, help="new directory for demo calibration PNGs")
    parser.add_argument("--review", type=Path, help="save synced live crops without timing")
    args = parser.parse_args()
    if args.first_change and (args.review or args.frames or args.check_fixture):
        parser.error("--first-change requires timing without image exports")
    if args.review:
        if not (args.live or args.atrium or args.cinny):
            parser.error("--review requires a live plan")
        if args.review.exists():
            parser.error("--review requires a new output directory")
    if [name for _, name in socket.if_nameindex()] != ["lo"]:
        parser.error("Requires isolated loopback-only networking")
    if args.runs <= 0 or not all(math.isfinite(n) and n > 0 for n in
                                (args.idle, args.settle, args.calibrate, args.timeout, args.sync_timeout)):
        parser.error("Durations and pair count must be positive and finite")
    if args.frames:
        if not args.demo:
            parser.error("Calibration screenshots are demo-only")
        args.frames.mkdir(mode=0o700)
    keep = {"PATH", "LD_LIBRARY_PATH", "FONTCONFIG_FILE", "FONTCONFIG_PATH",
            "XDG_DATA_DIRS", "VK_DRIVER_FILES", "VK_ICD_FILENAMES", "LP_NUM_THREADS",
            "LANG", "LC_ALL", "LOCALE_ARCHIVE", "XKB_CONFIG_ROOT", "NIX_XDG_DESKTOP_PORTAL_DIR"}
    for key in list(os.environ):
        if key not in keep:
            del os.environ[key]
    if args.demo:
        plans = [dict(DEMO, binary=str(args.demo.resolve(strict=True)))]
    elif args.check_fixture:
        plans = []
        names = ["atrium", "cinny", "element", "nheko"]
    else:
        if args.live:
            plans = json.loads(args.live.read_text())
        else:
            plans = [dict(CINNY, binary=args.cinny) if args.cinny else dict(ATRIUM, binary=args.atrium)]
        names = validate(plans)
    harness = harness_digest()
    for p in plans:
        with open(p["binary"], "rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        recipe = hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()
        print(json.dumps(dict(client=p["name"], sha256=digest, plan_sha256=recipe,
                              kernel=platform.release(), ticks_per_s=os.sysconf("SC_CLK_TCK"),
                              machine=platform.machine(), cpus=len(os.sched_getaffinity(0)),
                              python=platform.python_version(), idle_s=args.idle,
                              settle_s=args.settle, sync_timeout_s=args.sync_timeout,
                              calibrate_s=args.calibrate, timeout_s=args.timeout, harness_sha256=harness,
                              pairs=args.runs, size=[WIDTH, HEIGHT],
                              icd=Path(os.getenv("VK_DRIVER_FILES", "")).name,
                              lp_threads=os.getenv("LP_NUM_THREADS"))), flush=True)
    with tempfile.TemporaryDirectory() as tmp, descendants():
        root = Path(tmp)
        os.environ.update(environment(root / "harness"))
        if not args.demo:
            from desktop_fixture import synapse
            with synapse(root / "server", names, process) as accounts:
                if args.check_fixture:
                    print("Verified four readers × eight rooms × 80 messages")
                    return
                destination = args.review
                if destination:
                    args.review = root / "probes"
                    args.review.mkdir(mode=0o700)
                benchmark(root, plans, args, accounts)
                if destination:
                    shutil.copytree(args.review, destination)
        else:
            benchmark(root, plans, args, None)


if __name__ == "__main__":
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    main()
