#!/usr/bin/env python3
"""Exercise local search between running profiles in a disposable X11 session.

Run python3 -IB scripts/test-desktop-search.py /path/to/atrium in the same
loopback-only environment as test-desktop.py.
"""

from contextlib import closing, contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import resource
import runpy
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import quote, unquote

desktop = runpy.run_path(str(Path(__file__).with_name("test-desktop.py")))
run = desktop["run"]
request = desktop["request"]
SOURCE = (2, 5, 3)
TARGET = (4, 2, 4)
REPLACEMENT = (5, 3, 2)
TOAST = "275x40+655+64"
TERM = "matrix:u/a:b"


def fixture(port, name, pattern, invite=None):
    # Disjoint rooms. The same term must produce different excerpts locally.
    password = secrets.token_hex(16)
    token = desktop["account"](port, name, password)["access_token"]
    options = {"name": name.title()}
    if invite:
        options["invite"] = [invite]
    room = request(port, "POST", "createRoom", options, token)["room_id"]
    path = "rooms/" + quote(room, safe="") + "/send/m.room.message/fixture"
    request(port, "PUT", path, {
        "msgtype": "m.text", "body": TERM + "  " + desktop["blocks"](pattern),
    }, token)
    return password


@contextmanager
def monitored_server(port):
    # Only desktop clients use this proxy. Count successful logins to prove
    # coverage; never retain or log paths, credentials, or request contents.
    logins = []
    unexpected = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        timeout = 45

        def log_message(self, *args):
            pass

        def do_GET(self):
            path = unquote(self.path.partition("?")[0]).rstrip("/")
            if (path.endswith(("/search", "/preview_url", "/join", "/leave")) or "/join/" in path
                    or "/send/m.room.message/" in path or "/send/m.room.encrypted/" in path):
                unexpected.set()
                self.send_error(403)
                return
            headers = {k: self.headers[k] for k in ("Authorization", "Content-Type") if k in self.headers}
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=45)) as conn:
                conn.request(self.command, self.path, body, headers)
                response = conn.getresponse()
                data = response.read()
            if self.command == "POST" and path.endswith("/login") and response.status == 200:
                logins.append(True)
            self.send_response(response.status)
            self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_POST = do_PUT = do_DELETE = do_GET

    class Proxy(ThreadingHTTPServer):
        def handle_error(self, request, address):
            if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
                unexpected.set()

    with Proxy(("127.0.0.1", 0), Handler) as proxy:
        thread = threading.Thread(target=proxy.serve_forever)
        thread.start()
        try:
            yield proxy.server_port
        finally:
            proxy.shutdown()
            thread.join()
    if len(logins) != 3 or unexpected.is_set():
        raise RuntimeError("Unexpected Matrix traffic or incomplete proxy coverage")


def focus(app):
    app.x("windowraise", app.window, "windowfocus", "--sync", app.window, "mousemove", "5", "5")


def check_windows(active, *others):
    env = active.env
    windows = run("xdotool", "search", "--onlyvisible", "--name", "^Atrium", env=env).splitlines()
    if set(windows) != {app.window for app in (active, *others)}:
        raise RuntimeError("Unexpected running windows")
    if run("xdotool", "getwindowfocus", "-f", env=env).strip() != active.window:
        raise RuntimeError("Unexpected change of focus")


def stable(app, geometry, ready, message):
    # Wait for the requested content and the end of the pop/drawer animation.
    previous = None
    since = 0

    def settled():
        nonlocal previous, since
        pixels = app.region(geometry)
        if pixels != previous:
            previous, since = pixels, time.monotonic()
        elif time.monotonic() - since >= .2 and ready(pixels):
            return pixels

    return app.wait(settled, message)


def contains(pixels, pattern, width=320):
    # Like Desktop.shows, but restrict the scan to the results drawer. The
    # ordinary timeline has the same marker and must never satisfy this check.
    matches = 0
    for start in range(0, len(pixels), width):
        runs = re.findall(b"[\x80-\xff]{12,}", pixels[start:start + width])
        if len(runs) == len(pattern):
            unit = sum(map(len, runs)) / sum(pattern)
            if all(abs(len(run) / unit - n) < .3 for run, n in zip(runs, pattern)):
                matches += 1
    return matches >= 6


def results(app, own, other):
    pixels = stable(app, "320x340+630+240", lambda p: contains(p, own), "Missing local result")
    if contains(pixels, other):
        raise RuntimeError("A result crossed the profile boundary")


def profiles(app):
    # At 960x720 the 496pt dialog starts at x=232. The extra review
    # control shifts the heading up 20pt. Exclude the blinking name field.
    app.x("key", "ctrl+shift+n")
    pixels = stable(app, "400x115+260+125", lambda p: sum(v > 120 for v in p) > 100,
                    "Profiles did not open")
    for y in range(115):
        if sum(v > 120 for v in pixels[y * 400:(y + 1) * 400]) > 8:
            return y
    raise RuntimeError("Profiles heading missing")


def confirmation(app):
    # The only accent-filled button at the bottom of the review is consent.
    def ready():
        rgb = app.region("245x75+490+475", "rgb")
        return sum(r > 140 and r > g + 35 for r, g in zip(rgb[::3], rgb[1::3])) > 1200

    app.wait(ready, "Search confirmation missing")
    return stable(app, "420x45+230+220", lambda p: sum(v > 120 for v in p) > 80,
                  "Search preview missing")


def prepare(app):
    app.x("key", "ctrl+shift+h")
    # Wait for the picker heading and first saved profile before choosing.
    stable(app, "450x110+230+205", lambda p: sum(v > 120 for v in p) > 150,
           "Other profile missing")
    app.x("key", "ctrl+1")
    return confirmation(app)


def failed_delivery(source):
    # Error icon in the toast, offset left by the 356pt drawer.
    rgb = source.region("22x24+273+72", "rgb")
    return sum(r > 160 and r > g + 40 for r, g in zip(rgb[::3], rgb[1::3])) > 8


def incoming(target, before):
    return sum(p > 120 for p in target.region(TOAST)) > sum(p > 120 for p in before) + 60


def check_replacement(source, target, marker, preview, ordinary, case, failures):
    # A new workspace must reject consent from before it opened, even if it
    # restored the same Matrix device. Check receipt as well as the sender's ack.
    target.wait(lambda: target.shows(marker), case + ": replacement workspace missing")
    if abs(profiles(target) - ordinary) > 2:
        raise RuntimeError("Replacement started with a pending review")
    target.x("key", "Escape")
    target.wait(lambda: target.shows(marker), "Replacement profiles did not close")
    focus(source)
    if confirmation(source) != preview:
        raise RuntimeError("Original confirmation changed during destination restart")
    before = target.region(TOAST)
    source.x("key", "ctrl+Return")
    source.wait(lambda: failed_delivery(source) or incoming(target, before),
                "No delivery outcome after destination restart")
    check_windows(source, target)
    results(source, SOURCE, marker)
    rejected = failed_delivery(source)
    focus(target)
    target.wait(lambda: target.shows(marker), "Stale offer replaced the recipient timeline")
    if abs(profiles(target) - ordinary) > 2:
        # Confirm actual disclosure, then discard it so we can independently
        # exercise a fresh offer and report both replacement cases in one run.
        target.x("key", "ctrl+shift+h")
        if confirmation(target) != preview:
            raise RuntimeError("Unexpected review after destination restart")
        failures.append(case + ": stale search staged for review")
        target.x("key", "ctrl+d")
    else:
        target.x("key", "Escape")
    if not rejected:
        failures.append(case + ": sender did not report failure")
    target.wait(lambda: target.shows(marker), "Replacement timeline did not return")
    target.wait(lambda: target.region(TOAST) == before, "Stale notification did not expire")
    quiet = target.region("300x320+650+200")
    focus(source)
    source.wait(lambda: not failed_delivery(source), "Delivery error did not expire")
    return quiet


def exercise(binary, env, port, alice, bob, carol):
    home = Path(env["HOME"])
    # Catch external dispatch without recording the operand or running a viewer.
    opener = home / "xdg-open"
    opener.write_text('#!/usr/bin/env bash\n: > "$HOME/opened"\n')
    opener.chmod(0o700)
    env = dict(env, PATH=str(home) + os.pathsep + env["PATH"])
    command = [binary, "--profile", "work", "--dark", "--width", "960", "--height", "720"]
    with desktop["launch"](binary, env) as source:
        source.login(port, alice)
        source.dismiss_recovery()
        source.wait(lambda: source.shows(SOURCE), "Source timeline missing")
        with desktop["daemon"]([*command, "--login"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as child:
            target = desktop["Desktop"](child, env, exclude=source.window)
            # Leave the rightmost 320 pixels visible while the sender is raised.
            source.x("windowmove", source.window, "0", "0")
            target.x("windowmove", target.window, "320", "0")
            target.login(port, bob, "bob")
            target.dismiss_recovery()
            if desktop["credentials"](env, "profile.work.dev.atrium.matrix") != 1:
                raise RuntimeError("Missing second profile credentials")
            target.wait(lambda: target.shows(TARGET), "Receiver timeline missing")
            ordinary = profiles(target)
            target.x("key", "Escape")
            target.wait(lambda: target.shows(TARGET), "Profiles did not close")
            focus(source)
            source.x("key", "ctrl+shift+f")
            empty = stable(source, "310x380+640+180", lambda p: sum(v > 120 for v in p) > 150,
                           "All Rooms search did not open")
            source.x("key", "ctrl+s")
            source.type(TERM)
            results(source, SOURCE, TARGET)
            prepare(source)
            source.x("key", "Escape")
            results(source, SOURCE, TARGET)
            check_windows(source, target)
            focus(target)
            if abs(profiles(target) - ordinary) > 2:
                raise RuntimeError("Cancelled search appeared in the other profile")
            target.x("key", "Escape")
            target.wait(lambda: target.shows(TARGET), "Cancel changed the receiver")

            focus(source)
            stale = prepare(source)
            focus(target)
            target.quit()

        failures = []
        for accept in (False, True):
            # First restore Bob, then start a different signed-in workspace
            # in exactly the same profile directory and socket location.
            case = "changed account" if accept else "same-account restart"
            marker = REPLACEMENT if accept else TARGET
            args = [*command, "--login"] if accept else command
            with desktop["daemon"](args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as child:
                target = desktop["Desktop"](child, env, exclude=source.window)
                target.x("windowmove", target.window, "320", "0")
                if accept:
                    target.login(port, carol, "carol")
                    target.dismiss_recovery()
                quiet = check_replacement(source, target, marker, stale, ordinary, case, failures)
                preview = prepare(source)
                before = target.region(TOAST)
                source.x("key", "ctrl+Return")
                target.wait(lambda: incoming(target, before), "Missing incoming search notification")
                check_windows(source, target)
                results(source, SOURCE, marker)
                focus(target)
                target.wait(lambda: target.shows(marker) and target.region("300x320+650+200") == quiet,
                            case + ": delivery replaced the timeline or opened a modal")
                if abs(ordinary - profiles(target) - 20) > 2:
                    raise RuntimeError("Review control missing")
                target.x("key", "ctrl+shift+h")
                if confirmation(target) != preview:
                    raise RuntimeError("Receiver preview differs from sender preview")
                if not accept:
                    target.x("key", "ctrl+d")
                    target.wait(lambda: target.shows(marker) and target.region("300x320+650+200") == quiet,
                                "Decline changed the timeline")
                    if abs(profiles(target) - ordinary) > 2:
                        raise RuntimeError("Declined search still pending")
                    target.x("key", "Escape")
                    target.wait(lambda: target.shows(marker), "Profiles did not close after decline")
                    target.wait(lambda: target.region(TOAST) == before, "Notification did not expire")
                    focus(source)
                    stale = prepare(source)
                    focus(target)
                    target.quit()
                    continue
                target.x("key", "ctrl+Return")
                results(target, marker, SOURCE)

                for app, own, other in ((target, marker, SOURCE), (source, SOURCE, marker)):
                    focus(app)
                    results(app, own, other)
                    app.x("key", "ctrl+shift+s")
                    # The empty drawer includes the saved-search list, if present.
                    app.wait(lambda: app.region("310x380+640+180") == empty, "Search was automatically saved")
                check_windows(source, target)
                focus(target)
                target.quit()
        # The saved name is still listed after quit. Wait for the sender's
        # delivery error and check that no replacement window or socket appears.
        focus(source)
        source.x("key", "ctrl+s")
        source.type(TERM)
        results(source, SOURCE, REPLACEMENT)
        prepare(source)
        source.x("key", "ctrl+Return")

        source.wait(lambda: failed_delivery(source), "Closed profile did not report a delivery error")
        results(source, SOURCE, REPLACEMENT)
        check_windows(source)
        if (Path(env["XDG_STATE_HOME"]) / "Atrium/profile-work/.matrix.sock").exists():
            raise RuntimeError("Search restarted a closed profile")
        source.quit()
    if (home / "opened").exists():
        raise RuntimeError("Unexpected external dispatch")
    return failures


def run_profiles(scenario, *, invite=False):
    if len(sys.argv) != 2 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and an Atrium binary.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, desktop["synapse"]["interrupted"])
    binary = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="atrium-profiles-") as tmp:
        root = Path(tmp).resolve()
        os.chdir(root)
        with desktop["profile"](root / "profile") as env:
            directory = root / "synapse"
            directory.mkdir()
            port = desktop["configure"](directory, env)
            # Three fixture logins and three desktop logins share loopback.
            config = directory / "homeserver.yaml"
            settings = json.loads(config.read_text())
            settings["rc_login"] = {"address": {"per_second": 1, "burst_count": 6}}
            config.write_text(json.dumps(settings))
            with desktop["server"](directory, port, env):
                alice = fixture(port, "alice", SOURCE)
                bob = fixture(port, "bob", TARGET)
                carol = fixture(port, "carol", REPLACEMENT, "@bob:atrium.test" if invite else None)
                with monitored_server(port) as local:
                    return scenario(binary, env, local, alice, bob, carol)


def main():
    failures = run_profiles(exercise)
    if failures:
        raise RuntimeError("; ".join(failures))
    print("Desktop local search: cancel, workspace replacement, decline, accept and closed profile passed; "
          "no server search or automatic save.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError):
        sys.exit("Desktop search setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
