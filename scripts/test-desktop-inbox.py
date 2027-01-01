#!/usr/bin/env python3
"""Exercise reciprocal Inbox sharing between isolated, signed-in X11 profiles.

Run python3 -IB scripts/test-desktop-inbox.py /path/to/atrium in the same
loopback-only environment as test-desktop.py. Includes a real 30 s expiry.
"""

from contextlib import contextmanager
import http.client
from pathlib import Path
import re
import runpy
import subprocess
import sys
import time

profiles = runpy.run_path(str(Path(__file__).with_name("test-desktop-search.py")))
desktop = profiles["desktop"]
focus = profiles["focus"]
check_windows = profiles["check_windows"]
stable = profiles["stable"]

# At 960x720, each value is centred in a 124pt column. The extra line about
# retention in the initial review shifts the counters down by 12pt.
PICK = "392x18+284+405"
VALUES = "392x18+284+393"
STATUS = "390x18+225+428"
EMPTY = "----"
ZERO = "0000"
BOB = "0100"  # Carol invited only Bob. A switch must not accept this invitation.


def digit(pixels, offset):
    # Distinguish the three glyphs we expect by their scanlines. The em dash
    # spans the column centre; zero has two stems and one has a single stem.
    runs = [re.findall(b"[\xa0-\xff]+", pixels[x:x + 20])
            for x in range(offset, len(pixels), 392)]
    ink = sum(bool(row) for row in runs)
    if 1 <= ink <= 3 and max(sum(map(len, row)) for row in runs) >= 10:
        return "-"
    if 10 <= ink <= 14:
        split = sum(len(row) == 2 for row in runs)
        if split >= 6:
            return "0"
        if split <= 2:
            return "1"
    return "?"


def totals(pixels):
    return "".join(digit(pixels, i * 124) for i in range(4))


def expect(app, expected, description, area=VALUES):
    stable(app, area, lambda p: totals(p) == expected, description)


def open_panel(app, *, enter=False):
    focus(app)
    if enter:
        app.x("key", "ctrl+shift+i")
    app.x("key", "ctrl+shift+h")
    expect(app, EMPTY, "Missing Inbox approval panel", PICK)


def approve(app):
    app.x("key", "ctrl+Return")
    expect(app, EMPTY, "Approval revealed counts without a refresh")
    # The ready text extends beyond the shorter 'No reply' error.
    return stable(app, STATUS, lambda p: tail(p) > 60, "Sharing did not become ready")


def tail(pixels):
    return sum(v > 120 for i, v in enumerate(pixels) if i % 390 >= 290)


def refused(app):
    app.x("key", "ctrl+r")
    text = stable(app, STATUS, lambda p: sum(v > 120 for v in p) > 300 and tail(p) < 10,
                  "Missing refusal from unapproved or replaced profile")
    expect(app, EMPTY, "Unapproved or replaced profile disclosed counts")
    return text


def refresh(app, peer, expected):
    focus(app)
    app.x("key", "ctrl+r")
    expect(app, expected, "Wrong remote Inbox totals")
    check_windows(app, peer)


def wait_expiry(app, since):
    # A timer in the client must remove the snapshot without input or focus
    # changes. Retain the process deadline even if it stays on the same frame.
    while time.monotonic() - since < 35:
        values = totals(app.region(VALUES))
        if values == EMPTY:
            if time.monotonic() - since < 29:
                raise RuntimeError("Snapshot disappeared early")
            return
        if values != BOB:
            raise RuntimeError("Snapshot changed without another request")
        try:
            app.process.wait(timeout=.25)
        except subprocess.TimeoutExpired:
            continue
        raise RuntimeError("Client exited while displaying the snapshot")
    raise RuntimeError("Snapshot did not expire while idle")


@contextmanager
def counterpart(binary, source, port, user, password, marker):
    env = source.env
    args = [binary, "--profile", "work", "--dark", "--width", "960", "--height", "720", "--login"]
    with desktop["daemon"](args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as child:
        app = desktop["Desktop"](child, env, exclude=source.window)
        app.x("windowmove", app.window, "320", "0")
        app.login(port, password, user)
        app.dismiss_recovery()
        app.wait(lambda: app.shows(marker), "Other workspace missing")
        if desktop["credentials"](env, "profile.work.dev.atrium.matrix") != 1:
            raise RuntimeError("Missing second profile credentials")
        yield app
        focus(app)
        app.quit()


def exercise(binary, env, port, alice, bob, carol):
    with desktop["launch"](binary, env) as a:
        a.login(port, alice)
        a.dismiss_recovery()
        a.wait(lambda: a.shows(profiles["SOURCE"]), "First workspace missing")
        a.x("windowmove", a.window, "0", "0")
        with counterpart(binary, a, port, "bob", bob, profiles["TARGET"]) as b:
            open_panel(a, enter=True)
            approve(a)
            denial = refused(a)
            check_windows(a, b)
            open_panel(b, enter=True)
            approve(b)
            refresh(b, a, ZERO)
            focus(a)
            expect(a, EMPTY, "Peer refresh also populated the first window")
            if a.region(STATUS) != denial:
                raise RuntimeError("Peer approval changed the first window")
            refresh(a, b, BOB)
            focus(b)
            b.x("key", "Escape")
            focus(a)
            refused(a)
            check_windows(a, b)

            open_panel(b)
            approve(b)
            since = time.monotonic()
            refresh(a, b, BOB)
            wait_expiry(a, since)
            a.x("key", "ctrl+o")
            expect(a, EMPTY, "Stale Switch changed the snapshot")
            check_windows(a, b)
            refresh(a, b, BOB)

        # The profile name and socket path stay the same. The new login
        # and the surviving process must both obtain fresh consent.
        with counterpart(binary, a, port, "carol", carol, profiles["REPLACEMENT"]) as c:
            open_panel(c, enter=True)
            approve(c)
            refused(c)
            focus(a)
            refused(a)
            check_windows(a, c)
            a.x("key", "Escape")
            open_panel(a)
            approve(a)
            refresh(c, a, ZERO)
            refresh(a, c, ZERO)
            a.x("key", "ctrl+o")
            c.wait(lambda: desktop["run"]("xdotool", "getwindowfocus", "-f", env=env).strip() == c.window,
                   "Explicit switch did not focus the second Inbox")
            check_windows(c, a)
            open_panel(c)
            approve(c)
            refused(c)  # A retired its approval when committing the switch.
            check_windows(c, a)
            focus(a)
            a.x("key", "Escape")  # Dismiss the manual-switch guidance.

        focus(a)
        open_panel(a)
        status = "390x18+225+440"
        picking = a.region(status)
        a.x("key", "ctrl+Return")
        stable(a, status, lambda p: p != picking and sum(v > 120 for v in p) > 200,
               "Missing closed-profile warning")
        expect(a, EMPTY, "Closed peer became available", PICK)
        check_windows(a)
        if (Path(env["XDG_STATE_HOME"]) / "Atrium/profile-work/.matrix.sock").exists():
            raise RuntimeError("Sharing restarted a closed peer")
        a.quit()


if __name__ == "__main__":
    try:
        profiles["run_profiles"](exercise, invite=True)
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError):
        sys.exit("Desktop Inbox setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
    print("Desktop Inbox: bilateral approval, distinct counts, refusal, expiry, replacement, "
          "explicit switch and closed profile passed.")
