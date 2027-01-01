#!/usr/bin/env python3
"""Exercise signed-in Inbox consent on two private Weston kiosks.

Run python3 -IB scripts/test-desktop-wayland.py /path/to/atrium in the same
loopback-only environment as test-desktop-inbox.py, with Weston available.
"""

from contextlib import contextmanager
import http.client
from pathlib import Path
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
               "--socket=" + socket, "--no-config", "--width=960", "--height=720",
               "--log=" + socket + ".log"]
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
            app = Kiosk(child, env, window)
            app.login(port, password, user)
            app.dismiss_recovery()
            app.wait(lambda: app.shows(marker), "Wayland timeline missing")
            yield app
            app.quit()


def review(app):
    # Queue approval before the client can draw the review. Pick must
    # remain visible until a fresh, explicit chord.
    with stopped(app.process):
        app.x("key", "ctrl+shift+h", "ctrl+Return")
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
                    inbox["refused"](source)
                    inbox["approve"](target)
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
    print("Wayland Inbox: queued approval blocked, bilateral consent, distinct counts and dismissal passed.")
