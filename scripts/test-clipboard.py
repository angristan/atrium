#!/usr/bin/env python3
"""Exercise the demo composer against external selection owners on private displays."""

from contextlib import contextmanager
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile

graphics = runpy.run_path(str(Path(__file__).with_name("test-graphics.py")))
process, run, wait_for = (graphics[k] for k in ("process", "run", "wait_for"))


def read(wayland, mime):
    cmd = (["wl-paste", "--no-newline", "--type", mime] if wayland else
           ["xclip", "-selection", "clipboard", "-o", "-target", mime])
    result = subprocess.run(cmd, capture_output=True, timeout=3)
    return result.stdout if result.returncode == 0 else None


@contextmanager
def selection(wayland, mime, data):
    # Keep both owners in the foreground so the test can reap them on every exit.
    cmd = (["wl-copy", "--foreground", "--type", mime] if wayland else
           ["xclip", "-quiet", "-selection", "clipboard", "-target", mime])
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL) as owner:
        try:
            owner.stdin.write(data)
            owner.stdin.close()
            wait_for(owner, lambda: read(wayland, mime) == data, "Selection unavailable")
            yield owner
        finally:
            if owner.poll() is None:
                owner.terminate()
                try:
                    owner.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    owner.kill()


def exercise(binary, wayland):
    prefix = []
    if wayland:
        # Prevent silent X11 fallback.
        # With the software Vulkan driver and nested Weston, FIFO can stop
        # delivering frame callbacks after the second frame.
        prefix = ["env", "-u", "DISPLAY", "MESA_VK_WSI_PRESENT_MODE=mailbox"]
    with process(*prefix, binary, "--demo", "--drawer", "thread", "--dark", "--width", "1240", "--height", "640") as app:
        def find():
            windows = run("xdotool", "search", "--onlyvisible", "--name", ".*").splitlines()
            for win in windows:
                if b"1240x640" in run("xdotool", "getwindowgeometry", win):
                    return win

        window = wait_for(app, find, "Missing desktop window")
        run("xdotool", "windowfocus", "--sync", window)

        def region(geometry):
            return run("magick", "import", "-window", window, "-crop", geometry,
                       "-depth", "8", "rgb:-")

        def key(*keys):
            run("xdotool", "key", "--delay", "60", *keys)

        wait_for(app, lambda: max(region("200x32+400+3")) > 180, "Blank workspace")
        run("xdotool", "mousemove", "--window", window, "550", "589", "click", "1")
        text = "élève 東京 🐈\nשלום".encode()
        mime = "text/plain;charset=utf-8" if wayland else "UTF8_STRING"

        # Compare the placeholder itself, away from the blinking caret. The
        # focused card's pink top border crosses the first line when empty.
        def placeholder():
            return region("205x26+408+580")

        def empty():
            pixels = placeholder()
            # Wait for the muted placeholder glyphs before saving the baseline.
            return pixels if sum(100 < p < 180 for p in pixels[1::3]) > 120 else None

        baseline = wait_for(app, empty, "Missing empty room composer")

        def multiline():
            # Check both paragraphs in one frame: the Latin line starts
            # on the left and the Hebrew line is aligned to the right.
            # Require all channels to exclude the pink focus border.
            pixels = region("390x52+403+556")
            ink = [min(r, g, b) > 190 for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3])]
            latin = sum(sum(ink[i:i + 120]) for i in range(0, 390 * 26, 390))
            hebrew = sum(sum(ink[i + 270:i + 390]) for i in range(390 * 26, len(ink), 390))
            return latin > 50 and hebrew > 25

        with selection(wayland, mime, text) as owner:
            key("ctrl+v")
            wait_for(app, multiline, "Missing pasted text")
            key("ctrl+a", "ctrl+c")
            # Reading the original owner would give a false positive.
            wait_for(app, lambda: owner.poll() is not None, "Atrium did not take ownership")
            if read(wayland, mime) != text:
                raise RuntimeError("External client received different text")

        # A blocking read here would deadlock against the application's own
        # event loop. Cut also checks that the composer really cleared.
        key("BackSpace")
        wait_for(app, lambda: placeholder() == baseline, "Selection was not deleted")
        key("ctrl+v")
        wait_for(app, multiline, "Could not paste Atrium's own selection")
        # Replace the previous clipboard so a delete without a fresh copy
        # cannot masquerade as Cut.
        with selection(wayland, mime, b"before cut") as owner:
            key("ctrl+a", "ctrl+x")
            wait_for(app, lambda: placeholder() == baseline, "Cut left text in the composer")
            wait_for(app, lambda: owner.poll() is not None, "Cut did not replace the selection")
            if read(wayland, mime) != text:
                raise RuntimeError("External client received different cut text")

        # Cover the full timelines between the header and composer, excluding
        # the divider. Images can move when the composer or status line grows.
        room = "540x490+340+64"
        thread = "350x490+890+64"
        pasted = bytes([250, 1, 179])
        confirmed = bytes([2, 250, 148])
        cancelled = bytes([3, 184, 251])

        def visible(geometry, color):
            return region(geometry).count(color) > 15000

        def absent(color, reason):
            for pane in (room, thread):
                if region(pane).count(color) > 100:
                    raise RuntimeError(reason)

        for color in (pasted, confirmed, cancelled):
            absent(color, "Fixture already visible")

        # Cancellation gets its own readable image: an accidental send would
        # be visible even after the second review. The confirmed file only
        # exists after review, and its clipboard owner exits before Send.
        backend = "Wayland" if wayland else "X11"
        cancel_path = Path.cwd() / f"{backend} cancel.png"
        send_path = Path.cwd() / f"{backend} send.png"

        def image(color):
            return run("magick", "-size", "192x100", "xc:#" + color.hex(), "png32:-")

        def send_button():
            # The only large accent rectangle in the middle of the workspace
            # is the confirmation button. Find it independently of font metrics.
            pixels = region("170x230+720+320")
            accent = bytes([186, 61, 88])
            rows = [i for i in range(230)
                    if pixels[i * 510:(i + 1) * 510].count(accent) > 48]
            if len(rows) >= 18:
                return 320 + (rows[0] + rows[-1]) // 2

        cancel_path.write_bytes(image(cancelled))
        for fixture in (cancel_path, send_path):
            offer = (fixture.as_uri() + "\r\n").encode()
            run("xdotool", "mousemove", "--window", window, "1000", "600", "click", "1")
            with selection(wayland, "text/uri-list", offer):
                key("ctrl+shift+o")
                y = wait_for(app, send_button, "Missing file review")
            if fixture == cancel_path:
                key("Escape")
                wait_for(app, lambda: not send_button(), "File review stayed visible")
                absent(cancelled, "Cancelled file was sent")
            else:
                fixture.write_bytes(image(confirmed))
                run("xdotool", "mousemove", "--window", window, "815", str(y), "click", "1")
                wait_for(app, lambda: visible(thread, confirmed), "Missing confirmed file in thread")
                absent(cancelled, "Cancelled file was sent")
                if region(room).count(confirmed) > 100:
                    raise RuntimeError("Thread file appeared in room")
        cancel_path.unlink()
        send_path.unlink()

        run("xdotool", "mousemove", "--window", window, "1000", "600", "click", "1")
        with selection(wayland, "image/png", image(pasted)):
            key("ctrl+v")
            wait_for(app, lambda: visible(thread, pasted), "Missing pasted image in thread")
            if region(room).count(pasted) > 100:
                raise RuntimeError("Thread attachment appeared in room")
            # Search removes the focused editor without necessarily sending
            # blur. The next room paste must not follow the hidden thread.
            key("ctrl+f")
            wait_for(app, lambda: region(thread).count(pasted) < 100, "Thread stayed visible")
            run("xdotool", "mousemove", "--window", window, "550", "589", "click", "1")
            key("ctrl+v")
            wait_for(app, lambda: visible(room, pasted), "Missing pasted image in room")

        # A search paste goes through the desktop worker. Copy back from
        # the focused control to check the original logical order, including
        # when Atrium is itself the selection owner.
        key("ctrl+f")
        search = "مرحبا 12345".encode()
        with selection(wayland, mime, search) as owner:
            key("ctrl+v")

            def search_ink():
                pixels = region("95x22+930+71")
                return sum(min(r, g, b) > 180 for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3])) > 55

            wait_for(app, search_ink, "Search did not show mixed text")
            key("ctrl+a", "ctrl+x")
            wait_for(app, lambda: owner.poll() is not None, "Search cut did not take ownership")
            if read(wayland, mime) != search:
                raise RuntimeError("Search cut changed logical text")
        wait_for(app, lambda: not search_ink(), "Search cut did not clear the field")
        key("ctrl+v")
        wait_for(app, search_ink, "Search did not paste its own selection")
        # The caret at the end of the RTL paragraph is at its left edge.
        # Move visually between 1 and 2, then select the second digit.
        key("Right", "shift+Right", "ctrl+c")
        wait_for(app, lambda: read(wayland, mime) == b"2", "Search selected the wrong digit")
        key("ctrl+a", "ctrl+c")
        wait_for(app, lambda: read(wayland, mime) == search, "Search copy changed logical text")
        # Identical suffixes must paint identically at the scrolled end.
        # 5000 bytes exceeds the toolkit's single-measurement limit. Compare
        # the final 90 pixels (including the caret) to a short scrolled line.
        def tail():
            return region("90x24+1098+70")

        for letter in (b"i", b"W"):
            reference = selected = None
            for count in (136, 5000):
                key("ctrl+a", "BackSpace")
                wait_for(app, lambda: not search_ink(), "Search did not clear")
                value = b"prefix " + letter * count + b"12345"
                with selection(wayland, mime, value) as owner:
                    key("ctrl+v")
                    wait_for(app, search_ink, "Long paste not visible")
                    if reference is None:
                        reference = tail()
                    else:
                        wait_for(app, lambda: tail() == reference,
                                 f"Scrolled search suffix moved after 5000 {letter!r} characters")
                    key("shift+Left")
                    if selected is None:
                        selected = wait_for(app, lambda: (image := tail()) != reference and image,
                                            "Search selection was not painted")
                    else:
                        wait_for(app, lambda: tail() == selected, "Long search selection moved")
                    key("ctrl+c")
                    wait_for(app, lambda: owner.poll() is not None, "Long selection was not copied")
                    if read(wayland, mime) != b"5":
                        raise RuntimeError("Long selection missed the last digit")
                    key("ctrl+a", "ctrl+c")
                    wait_for(app, lambda: read(wayland, mime) == value, "Paste changed the prefix or text")
        key("ctrl+q")
        if app.wait(timeout=5) != 0:
            raise RuntimeError("Unclean exit")
    print(f"{'Wayland' if wayland else 'X11'}: UTF-8 paste, external copy/cut, self-paste, mixed search selection, 5000-character pastes, file review/cancel/send and thread/room PNG attachments")


def main():
    binary = Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2:] != ["--child"]:
        with tempfile.TemporaryDirectory(prefix="atrium-clipboard-") as tmp:
            os.chdir(tmp)
            for name in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "XAUTHORITY"):
                os.environ.pop(name, None)
            os.environ.update(HOME=tmp, XDG_STATE_HOME=tmp + "/state", XDG_CONFIG_HOME=tmp + "/config",
                              XDG_CACHE_HOME=tmp + "/cache", XDG_DATA_HOME=tmp + "/data",
                              XDG_RUNTIME_DIR=tmp, DBUS_SESSION_BUS_ADDRESS="unix:path=" + tmp + "/no-bus")
            subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1280x900x24 -nolisten tcp -noreset",
                            sys.executable, "-IB", __file__, binary, "--child"], check=True, timeout=100)
        return
    if os.environ.get("XDG_RUNTIME_DIR") != os.getcwd() or not Path.cwd().name.startswith("atrium-clipboard-"):
        raise RuntimeError("Expected private test directory")
    exercise(binary, False)
    # Nested Weston gives the Wayland seat real keyboard serials for selection writes.
    with process("weston", "-B", "x11", "--renderer=pixman", "--shell=kiosk-shell.so",
                 "--socket=wayland-test", "--no-config", "--width=1240", "--height=640",
                 "--log=weston.log") as weston:
        wait_for(weston, lambda: Path("wayland-test").is_socket(), "Weston unavailable")
        os.environ["WAYLAND_DISPLAY"] = "wayland-test"
        exercise(binary, True)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    main()
