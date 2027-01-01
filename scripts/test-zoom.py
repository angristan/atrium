#!/usr/bin/env python3
"""Exercise zoom on X11 and native Wayland via a nested Weston display."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

graphics = runpy.run_path(str(Path(__file__).with_name("test-graphics.py")))
clipboard = runpy.run_path(str(Path(__file__).with_name("test-clipboard.py")))
run = graphics["run"]
process = graphics["process"]
wait_for = graphics["wait_for"]


def window_for(child):
    def find():
        for win in run("xdotool", "search", "--onlyvisible", "--name", ".*").splitlines():
            if b"960x640" in run("xdotool", "getwindowgeometry", win):
                return win
    window = wait_for(child, find, "Window missing")
    run("xdotool", "windowfocus", "--sync", window)
    return window


def exercise(binary, weston=None):
    prefs = Path("config/Atrium/prefs.json")
    prefs.parent.mkdir(exist_ok=True, parents=True)
    prefs.write_text(json.dumps({"motion_pref": "instant", "font_scale": "compact", "zoom_percent": 125}))
    window = window_for(weston) if weston else None
    env = os.environ.copy()
    if weston:
        del env["DISPLAY"]
        env["MESA_VK_WSI_PRESENT_MODE"] = "mailbox"
        os.environ["WAYLAND_DISPLAY"] = env["WAYLAND_DISPLAY"] = "wayland-zoom"
    with subprocess.Popen([binary, "--demo", "--settings-tab", "appearance", "--width", "960", "--height", "640"],
                          env=env) as app:
        try:
            if not weston:
                window = window_for(app)

            def frame():
                run("magick", "import", "-window", window, "screen.png")
                data = run("magick", "screen.png", "-scale", "96x64!", "-depth", "8", "gray:-")
                return data if min(data) < 40 and max(data) > 110 else None

            def changed(before):
                image = frame()
                return image if image and graphics["difference"](image, before) > 2 else None

            def expect(percent):
                def saved():
                    values = json.loads(prefs.read_text())
                    return values["zoom_percent"] == percent and values["font_scale"] == "compact"
                wait_for(app, saved, f"Zoom did not reach {percent}%")

            def click(x, y):
                run("xdotool", "mousemove", "--window", window, str(x), str(y), "click", "1")

            initial = wait_for(app, frame, "No rendered preferences")
            click(777, 326)  # Reset at 125%, outside its 100% hit box.
            expect(100)
            normal = wait_for(app, lambda: changed(initial), "Reset did not reflow the window")
            run("xdotool", "key", "--delay", "60", "ctrl+shift+equal")
            expect(110)
            wait_for(app, lambda: changed(normal), "Shortcut did not reflow the window")
            run("xdotool", "key", "--delay", "60", "ctrl+equal")
            expect(125)
            run("xdotool", "key", "--delay", "60", "ctrl+minus")
            expect(110)
            run("xdotool", "key", "--delay", "60", "ctrl+0")
            expect(100)
            run("xdotool", "windowsize", "--sync", window, "1100", "720")
            wait_for(app, lambda: changed(normal), "Resize did not reflow the window")
            click(872, 291)  # Zoom in after a native window resize.
            expect(110)
            run("xdotool", "key", "--delay", "60", "ctrl+0")
            expect(100)
            run("xdotool", "windowsize", "--sync", window, "960", "640")
            wait_for(app, lambda: (image := frame()) and graphics["difference"](image, normal) < 1,
                     "Reset did not restore original geometry")
            # The compositor can also resize an already zoomed surface.
            run("xdotool", "key", "--delay", "60", "ctrl+equal")
            expect(110)
            zoomed = wait_for(app, lambda: changed(normal), "Missing zoomed view before resize")
            run("xdotool", "windowsize", "--sync", window, "1100", "720")
            wait_for(app, lambda: changed(zoomed), "Missing resize while zoomed")
            run("xdotool", "key", "--delay", "60", "ctrl+0")
            expect(100)
            run("xdotool", "windowsize", "--sync", window, "960", "640")
            wait_for(app, lambda: (image := frame()) and graphics["difference"](image, normal) < 1,
                     "Unable to reset after resizing a zoomed window")
            # Text produced by the keyboard must stay in the editor
            # while the primary-modifier shortcut only changes the scale.
            run("xdotool", "key", "--delay", "60", "Escape")
            wait_for(app, lambda: changed(normal), "Preferences remained open")
            click(520, 589)
            run("xdotool", "key", "--delay", "60", "equal", "shift+equal", "minus", "0", "ctrl+equal")
            expect(110)
            run("xdotool", "key", "--delay", "60", "ctrl+a", "ctrl+c")
            mime = "text/plain;charset=utf-8" if weston else "UTF8_STRING"
            wait_for(app, lambda: clipboard["read"](bool(weston), mime) == b"=+-0", "Draft changed during zoom")
            run("xdotool", "key", "--delay", "60", "ctrl+0")
            expect(100)
            run("xdotool", "key", "--delay", "60", "ctrl+q")
            if app.wait(timeout=10) != 0:
                raise RuntimeError("Unclean exit")
        finally:
            if app.poll() is None:
                app.kill()


def main():
    binary = Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2:] != ["--child"]:
        with tempfile.TemporaryDirectory(prefix="atrium-zoom-") as tmp:
            os.chdir(tmp)
            for name in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET"):
                os.environ.pop(name, None)
            os.environ.update(HOME=tmp, XDG_STATE_HOME=tmp + "/state", XDG_RUNTIME_DIR=tmp,
                              XDG_CONFIG_HOME=tmp + "/config", XDG_DATA_HOME=tmp + "/data",
                              XDG_CACHE_HOME=tmp + "/cache", DBUS_SESSION_BUS_ADDRESS=f"unix:path={tmp}/no-bus")
            subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1280x900x24 -nolisten tcp -noreset",
                            sys.executable, "-IB", __file__, binary, "--child"], check=True, timeout=120)
        return
    if os.environ.get("XDG_RUNTIME_DIR") != os.getcwd() or not Path.cwd().name.startswith("atrium-zoom-"):
        raise RuntimeError("Expected private test directory")
    exercise(binary)
    print("X11 zoom OK", flush=True)
    with process("weston", "-B", "x11", "--renderer=pixman", "--shell=kiosk-shell.so", "--no-config",
                 "--socket", "wayland-zoom", "--width=960", "--height=640", "--log=weston.log") as weston:
        wait_for(weston, lambda: Path("wayland-zoom").is_socket(), "Weston failed to start")
        exercise(binary, weston)
    print("Wayland zoom OK")


if __name__ == "__main__":
    main()
