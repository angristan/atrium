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

        def multiline():
            # The first line sits above the one-line placeholder.
            return max(region("160x16+401+562")) > 160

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
        wait_for(app, lambda: not multiline(), "Selection was not deleted")
        key("ctrl+v")
        wait_for(app, multiline, "Could not paste Atrium's own selection")
        key("ctrl+a", "ctrl+x")
        wait_for(app, lambda: not multiline(), "Cut left text in the composer")
        if read(wayland, mime) != text:
            raise RuntimeError("External client received different cut text")

        png = run("magick", "-size", "192x100", "xc:#fa01b3", "png32:-")

        def image_visible(geometry):
            return region(geometry).count(bytes([250, 1, 179])) > 15000

        room = "470x350+380+160"
        thread = "340x405+890+138"
        if image_visible(room) or image_visible(thread):
            raise RuntimeError("PNG fixture already visible")
        # Offer a path which does not exist until the review is visible.
        # A premature read would fail. The offer itself expires before Send.
        fixture = Path.cwd() / ("Wayland file.png" if wayland else "X11 file.png")
        offer = (fixture.as_uri() + "\r\n").encode()
        file_png = run("magick", "-size", "192x100", "xc:#02fa94", "png32:-")

        def send_button():
            # The only large accent rectangle in the middle of the workspace
            # is the confirmation button. Find it independently of font metrics.
            pixels = region("170x230+720+320")
            accent = bytes([186, 61, 88])
            rows = [i for i in range(230)
                    if pixels[i * 510:(i + 1) * 510].count(accent) > 48]
            if len(rows) >= 18:
                return 320 + (rows[0] + rows[-1]) // 2

        def file_visible(geometry):
            return region(geometry).count(bytes([2, 250, 148])) > 15000

        for cancel in (True, False):
            run("xdotool", "mousemove", "--window", window, "1000", "600", "click", "1")
            with selection(wayland, "text/uri-list", offer):
                key("ctrl+shift+o")
                y = wait_for(app, send_button, "Missing file review")
            if cancel:
                key("Escape")
                wait_for(app, lambda: not send_button(), "File review stayed visible")
                continue
            fixture.write_bytes(file_png)
            run("xdotool", "mousemove", "--window", window, "815", str(y), "click", "1")
            wait_for(app, lambda: file_visible(thread), "Missing confirmed file in thread")
            if file_visible(room):
                raise RuntimeError("Thread file appeared in room")
            fixture.unlink()

        run("xdotool", "mousemove", "--window", window, "1000", "600", "click", "1")
        with selection(wayland, "image/png", png):
            key("ctrl+v")
            wait_for(app, lambda: image_visible(thread), "Missing pasted image in thread")
            if image_visible(room):
                raise RuntimeError("Thread attachment appeared in room")
            # Search removes the focused editor without necessarily sending
            # blur. The next room paste must not follow the hidden thread.
            key("ctrl+f")
            wait_for(app, lambda: not image_visible(thread), "Thread stayed visible")
            run("xdotool", "mousemove", "--window", window, "550", "589", "click", "1")
            key("ctrl+v")
            wait_for(app, lambda: image_visible(room), "Missing pasted image in room")
        key("ctrl+q")
        if app.wait(timeout=5) != 0:
            raise RuntimeError("Unclean exit")
    print(f"{'Wayland' if wayland else 'X11'}: UTF-8 paste, external copy/cut, self-paste, file review/cancel/send and thread/room PNG attachments")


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
