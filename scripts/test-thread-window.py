#!/usr/bin/env python3
"""Detach, edit and dock a demo thread on private X11 and Wayland displays."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import runpy
import signal
import subprocess
import sys
import tempfile

clipboard = runpy.run_path(str(Path(__file__).with_name("test-clipboard.py")))
process, run, wait_for = (clipboard[k] for k in ("process", "run", "wait_for"))

MAIN = "Atrium — Matrix"
THREAD = "Atrium — Thread"


def x_windows():
    result = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Atrium .*"],
                            stdout=subprocess.PIPE, timeout=3)
    windows = {}
    for window in result.stdout.splitlines():
        # A window can disappear between search and getwindowname while docking.
        name = subprocess.run(["xdotool", "getwindowname", window], capture_output=True, timeout=3)
        if name.returncode == 0:
            windows[window] = name.stdout.decode().strip()
    return windows


def wayland_windows():
    # The X11 host of nested Weston is a single window. Inspect the compositor's
    # mapped views, including the main window behind the active thread.
    scene = run("weston-debug", "scene-graph").decode()
    return dict(re.findall(r"View (\S+) \(role xdg_toplevel, .*?top-level window '([^']*)'", scene))


def key(*keys):
    run("xdotool", "key", "--delay", "60", *keys)


@contextmanager
def stopped(app):
    app.send_signal(signal.SIGSTOP)
    try:
        os.waitid(os.P_PID, app.pid, os.WSTOPPED)
        yield
    finally:
        app.send_signal(signal.SIGCONT)


def painted(window):
    pixels = run("magick", "import", "-window", window, "-depth", "8", "gray:-")
    return max(pixels) - min(pixels) > 70


def exercise(binary, host=None):
    wayland = host is not None
    windows = wayland_windows if wayland else x_windows
    mime = "text/plain;charset=utf-8" if wayland else "UTF8_STRING"
    # Force native Wayland and avoid stalled FIFO callbacks under software Vulkan.
    prefix = ["env", "-u", "DISPLAY", "MESA_VK_WSI_PRESENT_MODE=mailbox"] if wayland else []
    with process(*prefix, binary, "--demo", "--drawer", "thread", "--dark",
                 "--width", "1240", "--height", "640") as app:
        def focus(window):
            # Bare Xvfb has no window manager. Weston manages its own seat.
            if not wayland:
                run("xdotool", "windowfocus", "--sync", window)

        def primary():
            return next((w for w, title in windows().items() if title == MAIN), None)

        main = wait_for(app, primary, "Missing main window")
        focus(main)
        wait_for(app, lambda: painted(host or main), "Blank workspace")

        def detached():
            views = windows()
            if len(views) == 2 and views.get(main) == MAIN and THREAD in views.values():
                return next(w for w in views if w != main)

        def composer_ink(geometry):
            # White glyphs in the dark fixture, excluding muted placeholders,
            # the pink focus border and the blinking caret alone.
            pixels = run("magick", "import", "-window", host or main, "-crop", geometry,
                         "-depth", "8", "rgb:-")
            return sum(min(r, g, b) > 190 for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3])) > 45

        def dock():
            key("Escape")
            wait_for(app, lambda: windows() == {main: MAIN}, "Dock did not restore main window")
            focus(main)
            wait_for(app, lambda: painted(host or main), "Blank workspace after docking")

        def mixed_clipboard(thread):
            # Queue both windows' keys while Atrium is stopped. Linux pumps
            # the previously focused primary first on the next poll.
            run("xdotool", "windowraise", main)
            focus(main)
            run("xdotool", "mousemove", "--window", main, "550", "589", "click", "1")
            key("ctrl+a", *"room")
            for operation in ("ctrl+x", "ctrl+v"):
                focus(main)
                key("ctrl+a", "ctrl+c")
                wait_for(app, lambda: clipboard["read"](False, mime) == b"room", "Room lost focus")
                with clipboard["selection"](False, mime, b"old") as owner:
                    with stopped(app):
                        key("ctrl+c")
                        focus(thread)
                        if operation == "ctrl+v":
                            key("End")
                        key(operation)
                    wait_for(app, lambda: owner.poll() is not None, "Primary copy did not run")
                    if operation == "ctrl+x":
                        wait_for(app, lambda: clipboard["read"](False, mime) == b"draft",
                                 "Room copy overwrote detached Cut")
                    else:
                        key("End", "x", "ctrl+a", "ctrl+c")
                        wait_for(app, lambda: clipboard["read"](False, mime) == b"roomx",
                                 "Detached Paste missed the room copy or Cut left text behind")
            run("xdotool", "windowraise", thread)

        def reverse_clipboard(thread, selected):
            def switch(window):
                if wayland:
                    # wl-clipboard maps temporary surfaces on Weston. Do not
                    # let them enter the switcher or receive the next shortcut.
                    other = thread if window == main else main
                    wait_for(app, lambda: list(windows()) == [other, window],
                             "Unexpected Weston views before switching")
                    key("Super_L+Tab")
                    wait_for(app, lambda: list(windows()) == [window, other],
                             "Weston did not bring the requested editor forward")
                else:
                    run("xdotool", "windowraise", window)
                    focus(window)

            switch(main)
            if wayland:
                key("ctrl+a", *"room")
            key("ctrl+a", "ctrl+c")
            wait_for(app, lambda: clipboard["read"](wayland, mime) == b"room",
                     "Room selection unavailable before Paste")

            # First invalidate the Cut before the write can run. End collapses
            # the selection, so the subsequent Copy must include the old text
            # and the new marker. Then cut that entire draft successfully.
            marked = selected + b"z"
            for cancel, previous in ((True, b"first selection"), (False, "previous — café 🌍".encode())):
                with clipboard["selection"](wayland, mime, previous) as owner:
                    if wayland:
                        wait_for(app, lambda: list(windows()) == [main, thread], "Room not frontmost after selection")
                    # Buffer both windows' input before the Linux reader starts.
                    with stopped(app):
                        key("ctrl+v")
                        switch(thread)
                        key("ctrl+x")
                        if cancel:
                            key("End", "z", "ctrl+a", "ctrl+c")
                    wait_for(app, lambda: owner.poll() is not None, "Detached editor did not take ownership")
                    value = clipboard["read"](wayland, mime)
                    if value != marked:
                        raise RuntimeError(f"Expected {marked!r}, got {value!r} (cancel={cancel})")

                if not cancel:
                    key("End", "y", "ctrl+a", "ctrl+c")
                    wait_for(app, lambda: clipboard["read"](wayland, mime) == b"y",
                             "Successful detached Cut left text behind")

                # The clipboard now differs from the external value. Only a
                # fresh copy from the room can prove which bytes Paste used.
                switch(main)
                key("ctrl+a", "ctrl+c")
                wait_for(app, lambda: clipboard["read"](wayland, mime) == previous,
                         "Room Paste did not use the previous external selection")

            # The destination has focus at both ends of a single buffered
            # round trip. Copy from the other editor during the visit.
            for destination, source, text in ((main, thread, "thread"), (thread, main, "room")):
                if destination == thread:
                    switch(thread)
                key("ctrl+a", *"target", "ctrl+a", "ctrl+c")
                wait_for(app, lambda: clipboard["read"](wayland, mime) == b"target", "Destination not selected")
                if destination == main:
                    key("BackSpace")
                    wait_for(app, lambda: not composer_ink("90x32+400+578"), "Room did not clear")
                with clipboard["selection"](wayland, mime, b"external") as owner:
                    if wayland:
                        wait_for(app, lambda: list(windows()) == [destination, source], "Wrong initial focus")
                    with stopped(app):
                        switch(source)
                        key("ctrl+a", *text, "ctrl+a", "ctrl+c")
                        switch(destination)
                        key("ctrl+v")
                    wait_for(app, lambda: owner.poll() is not None, "Copy did not replace external selection")
                    wait_for(app, lambda: clipboard["read"](wayland, mime) == text.encode(), "Wrong source draft")
                if destination == main:
                    wait_for(app, lambda: composer_ink("90x32+400+578"), "Room Paste did not render")
                key("End", "q", "ctrl+a", "ctrl+c")
                # The marker makes a stale source selection unable to pass.
                wait_for(app, lambda: clipboard["read"](wayland, mime) == text.encode() + b"q",
                         f"Expected {text}q after round trip")

        def resources(stage):
            if not os.environ.get("ATRIUM_THREAD_RESOURCES"):
                return
            proc = Path("/proc") / str(app.pid)
            stat = (proc / "smaps_rollup").read_text().splitlines()
            pss, = [int(line.split()[1]) for line in stat if line.startswith("Pss:")]
            print(f"{'Wayland' if wayland else 'X11'}: {stage}, {pss} KiB PSS, "
                  f"{len(list((proc / 'fd').iterdir()))} open descriptors", flush=True)

        resources("primary")
        for suffix, expected in (("draft", b"draft"), ("again", b"draftagain"),
                                 ("third", b"draftagainxthird")):
            key("ctrl+shift+a")
            run("xdotool", "type", "--delay", "45", "open thread in new window")
            key("Return")
            thread = wait_for(app, detached, "Expected main and detached thread windows")
            focus(thread)
            wait_for(app, lambda: painted(host or thread), "Blank thread window")

            # No click: the detached editor must take focus. Append a different
            # suffix after reopening so an old clipboard cannot satisfy the check.
            key("End", *suffix, "ctrl+a", "ctrl+c")
            wait_for(app, lambda: clipboard["read"](wayland, mime) == expected,
                     f"Expected thread draft {expected!r}")
            if suffix == "draft":
                if not wayland:
                    mixed_clipboard(thread)
                reverse_clipboard(thread, b"draft" if wayland else b"roomx")
                # Paste text from a separate process, then replace its
                # selection while the detached window has focus.
                external = "café — 🌍".encode()
                with clipboard["selection"](wayland, mime, external) as owner:
                    key("ctrl+v", "End", "x", "ctrl+a", "ctrl+c")
                    wait_for(app, lambda: owner.poll() is not None, "Copy did not replace external selection")
                    wait_for(app, lambda: clipboard["read"](wayland, mime) == external + b"x",
                             "Detached paste used the wrong selection")
                with clipboard["selection"](wayland, mime, b"newer selection"):
                    dock()
                    wait_for(app, lambda: clipboard["read"](wayland, mime) == b"newer selection",
                             "Dock replaced a newer external selection")
                key("ctrl+a")
                run("xdotool", "type", "--delay", "45", "draft")
                key("Right")
                resources("docked after external replacement")
                continue
            resources("detached")
            with clipboard["selection"](wayland, mime, b"before cut") as owner:
                key("ctrl+x")
                wait_for(app, lambda: owner.poll() is not None, "Cut did not replace external selection")
            dock()
            wait_for(app, lambda: clipboard["read"](wayland, mime) == expected,
                     "Clipboard selection lost when docking")
            resources("docked after cut")
            # Clear any selection before pasting. A copy without a deletion
            # would now append a second copy, instead of replacing its source.
            key("End")
            wait_for(app, lambda: not composer_ink("110x36+920+580"), "Cut left text in the docked composer")
            key("ctrl+v")
            # A pending Linux Paste is cancelled by an intervening edit.
            wait_for(app, lambda: composer_ink("110x36+920+580"), "Docked Paste did not render")
            key("End", "x", "ctrl+a", "ctrl+c")
            wait_for(app, lambda: clipboard["read"](wayland, mime) == expected + b"x",
                     "Cut text did not paste in the docked composer")

        key("ctrl+q")
        if app.wait(timeout=10) != 0:
            raise RuntimeError("Unclean exit")
    print(f"{'Wayland' if wayland else 'X11'}: thread window, ordered clipboard, cut, dock, reopen and quit", flush=True)


def main():
    binary = Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2:] != ["--child"]:
        with tempfile.TemporaryDirectory(prefix="atrium-thread-") as tmp:
            os.chdir(tmp)
            for name in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET"):
                os.environ.pop(name, None)
            os.environ.update(HOME=tmp, XDG_STATE_HOME=tmp + "/state", XDG_RUNTIME_DIR=tmp,
                              XDG_CONFIG_HOME=tmp + "/config", XDG_DATA_HOME=tmp + "/data",
                              XDG_CACHE_HOME=tmp + "/cache", DBUS_SESSION_BUS_ADDRESS=f"unix:path={tmp}/no-bus")
            subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1280x900x24 -nolisten tcp -noreset",
                            sys.executable, "-IB", __file__, binary, "--child"], check=True, timeout=120)
        return
    if os.environ.get("XDG_RUNTIME_DIR") != os.getcwd() or not Path.cwd().name.startswith("atrium-thread-"):
        raise RuntimeError("Expected private test directory")
    exercise(binary)
    # Use Weston's desktop switcher to change keyboard focus even while
    # Atrium is stopped. Expose the scene graph only on this private display.
    Path("weston.ini").write_text("[shell]\nlocking=false\npanel-position=none\nclose-animation=none\n")
    with process("weston", "-B", "x11", "--renderer=pixman", "--shell=desktop-shell.so",
                 f"--config={Path.cwd() / 'weston.ini'}",
                 "--debug", "--socket=wayland-thread", "--width=1240", "--height=640",
                 "--log=weston.log") as weston:
        wait_for(weston, lambda: Path("wayland-thread").is_socket(), "Weston unavailable")
        os.environ["WAYLAND_DISPLAY"] = "wayland-thread"

        def find_host():
            for win in run("xdotool", "search", "--onlyvisible", "--name", ".*").splitlines():
                if b"1240x640" in run("xdotool", "getwindowgeometry", win):
                    return win

        host = wait_for(weston, find_host, "Missing Weston display")
        run("xdotool", "windowfocus", "--sync", host)
        exercise(binary, host)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    main()
