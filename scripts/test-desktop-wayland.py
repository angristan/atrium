#!/usr/bin/env python3
"""Exercise signed-in Inbox consent on two private Weston kiosks.

Run python3 -IB scripts/test-desktop-wayland.py /path/to/atrium in the same
loopback-only environment as test-desktop-inbox.py, with Weston available.
"""

from contextlib import contextmanager
import http.client
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

scripts = Path(__file__).resolve().parent
inbox = runpy.run_path(str(scripts / "test-desktop-inbox.py"))
profiles = inbox["profiles"]
desktop = inbox["desktop"]
stopped = runpy.run_path(str(scripts / "test-thread-window.py"))["stopped"]


class Kiosk(desktop["Desktop"]):
    # Input and captures go to the enclosing Weston output. The client
    # itself has no DISPLAY, so it cannot silently fall back to X11.
    def __init__(self, process, env, window):
        self.process = process
        self.env = env
        self.window = window
        self.x("windowfocus", "--sync", window)


@contextmanager
def login(binary, env, port, user, password, marker):
    socket = "wayland-" + user
    command = ["weston", "-B", "x11", "--renderer=pixman", "--shell=kiosk-shell.so",
               "--socket=" + socket, "--debug", "--no-config", "--width=960", "--height=720",
               "--log=" + os.devnull]
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    with desktop["daemon"](command, env=env, **quiet) as weston:
        def output():
            if (Path(env["XDG_RUNTIME_DIR"]) / socket).is_socket():
                windows = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", ".*"],
                                         env=env, stdout=subprocess.PIPE, timeout=3)
                for window in windows.stdout.splitlines():
                    if b"960x720" in desktop["run"]("xdotool", "getwindowgeometry", window, env=env):
                        return window

        window = desktop["wait_for"](weston, output, "Weston output missing")
        # As in test-clipboard.py, avoid FIFO stalls under software Vulkan.
        client = dict(env, WAYLAND_DISPLAY=socket, MESA_VK_WSI_PRESENT_MODE="mailbox")
        del client["DISPLAY"]
        args = [binary, "--dark", "--width", "960", "--height", "720"]
        if user != "alice":
            args.extend(["--profile", "work", "--login"])
        with desktop["daemon"](args, env=client, **quiet) as child:
            app = Kiosk(child, dict(env, WAYLAND_DISPLAY=socket), window)
            app.login(port, password, user)
            app.dismiss_recovery()
            app.wait(lambda: app.shows(marker), "Wayland timeline missing")
            yield app
            app.quit()


def review(app):
    # Subscribe only after login, in memory, on this private kiosk. Verify
    # Weston emitted both chords to this PID before resuming Atrium. The
    # headless tests cover the exact poll and frame that consume the keys.
    with stopped(app.process), desktop["daemon"](
        ["weston-debug", "proto"], env=app.env, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL,
    ) as trace:
        os.set_blocking(trace.stdout.fileno(), False)
        desktop["wait_for"](trace, trace.stdout.read, "Weston protocol stream unavailable")
        app.x("key", "ctrl+shift+h", "ctrl+Return")
        events = bytearray()
        key = re.compile(rb"\(PID %d\) ev wl_keyboard@\d+\.key\(\d+, \d+, (\d+), 1\)" % app.process.pid)

        def emitted():
            events.extend(trace.stdout.read() or b"")
            # Linux evdev press codes: Ctrl, Shift, H, Ctrl, Enter.
            return key.findall(events) == [b"29", b"42", b"35", b"29", b"28"]

        desktop["wait_for"](trace, emitted, "Weston did not emit both shortcuts to Atrium")
    inbox["expect"](app, inbox["EMPTY"], "Expected unapproved Inbox panel after queued keys", inbox["PICK"])


def exercise(binary, env, port, alice, bob, carol):
    # Separate Xvfb outputs keep both kiosks visible and keyboard-focused.
    # Share the private session bus, keyring and profile directories.
    peer = Path.cwd() / "peer"
    peer.mkdir()
    with desktop["display"](dict(env, HOME=str(peer))) as display:
        other = dict(display, HOME=env["HOME"])
        with login(binary, env, port, "alice", alice, profiles["SOURCE"]) as source:
            source.x("key", "ctrl+shift+i")
            for user, password, marker, counts in (
                ("bob", bob, profiles["TARGET"], inbox["BOB"]),
                ("carol", carol, profiles["REPLACEMENT"], inbox["ZERO"]),
            ):
                with login(binary, other, port, user, password, marker) as target:
                    target.x("key", "ctrl+shift+i")
                    review(source)
                    inbox["approve"](source)
                    review(target)
                    denial = inbox["refused"](source)
                    inbox["approve"](target)
                    inbox["expect"](source, inbox["EMPTY"], "Peer approval populated the first window")
                    if source.region(inbox["STATUS"]) != denial:
                        raise RuntimeError("Peer approval changed the first window")
                    source.x("key", "ctrl+r")
                    inbox["expect"](source, counts, "Wrong Wayland peer totals")
                    target.x("key", "Escape")
                    target.wait(lambda: inbox["totals"](target.region(inbox["VALUES"])) != inbox["EMPTY"],
                                "Inbox review did not close")
                    inbox["refused"](source)
                    source.x("key", "Escape")


if __name__ == "__main__":
    try:
        profiles["run_profiles"](exercise, invite=True)
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError):
        sys.exit("Wayland Inbox setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
    print("Wayland Inbox: review stayed unapproved after Weston emitted both shortcuts; "
          "explicit refresh, distinct counts and dismissal passed.")
