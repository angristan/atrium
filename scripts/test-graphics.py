#!/usr/bin/env python3
"""Check an Atrium desktop binary using synthetic data and private displays."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import signal
from statistics import median
import subprocess
import sys
import tempfile
import time


def run(*args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          timeout=30, **kwargs).stdout


@contextmanager
def process(*args):
    with subprocess.Popen(args) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()


def wait_for(child, condition, message):
    until = time.monotonic() + 15
    while child.poll() is None and time.monotonic() < until:
        result = condition()
        if result:
            return result
        time.sleep(0.05)
    raise RuntimeError(f"{message} (process status: {child.poll()})")


def pixels(path, width=960, height=640, *, size="96x64"):
    info = run("magick", "identify", "-format", "%m %w %h", path).decode()
    if info != f"PNG {width} {height}":
        raise RuntimeError(f"{path}: unexpected image {info}")
    # Area averages keep the checks insensitive to font hinting and antialiasing.
    return run("magick", path, "-background", "black", "-alpha", "remove",
               "-scale", size + "!", "-depth", "8", "gray:-")


def difference(a, b):
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


def region(image, box):
    # All offscreen fixtures use the minimum window size in logical pixels.
    left, top, right, bottom = box
    return b"".join(image[y * 960 + left:y * 960 + right] for y in range(top, bottom))


def check_ink(scene, image, label, box, minimum, *, light=False):
    # Use broad text bands and count contrasting pixels, allowing glyphs to
    # move within each band as font metrics and hinting change.
    band = region(image, box)
    background = median(band)
    ink = sum(p < background - 70 if light else p > background + 70 for p in band)
    if ink < minimum:
        raise RuntimeError(f"{scene}: {label} at {box}: {ink} contrasting pixels, "
                           f"expected at least {minimum} (background {background})")


def check_workspace(scene, image, *, light=False):
    for label, box, minimum in (
        ("room search", (83, 63, 212, 90), 60),
        ("inbox and threads", (102, 134, 207, 207), 160),
        ("selected room name", (106, 310, 264, 339), 160),
        ("account", (118, 578, 255, 630), 140),
        ("room title", (398, 2, 550, 28), 220),
        ("timeline message", (540, 150, 880, 300), 450),
        ("composer placeholder", (397, 576, 650, 612), 180),
    ):
        check_ink(scene, image, label, box, minimum, light=light)

    # The first favorite is active. Compare its fill with the next row,
    # away from avatars and badges. Selection reverses polarity in light mode.
    selected = median(region(image, (218, 314, 285, 335)))
    neighbor = median(region(image, (218, 345, 285, 363)))
    contrast = neighbor - selected if light else selected - neighbor
    if contrast < 10:
        raise RuntimeError(f"{scene}: selected room fill {selected} blends into row below {neighbor}")


def check_switcher(home, switcher):
    check_ink("switcher", switcher, "search prompt", (263, 120, 596, 158), 260)
    check_ink("switcher", switcher, "first result", (269, 174, 600, 218), 320)
    check_ink("switcher", switcher, "lower results", (269, 328, 600, 513), 900)
    check_ink("switcher", switcher, "keyboard hints", (248, 540, 633, 568), 220)
    # The sidebar should still be visible through the dimmed backdrop.
    sidebar = (0, 0, 180, 640)
    ratio = sum(region(switcher, sidebar)) / sum(region(home, sidebar))
    if not 0.45 < ratio < 0.9:
        raise RuntimeError(f"switcher: expected a dimmed sidebar, brightness ratio {ratio:.2f}")


def check_settings(capture):
    scene = "settings-shortcuts-fr"
    shortcuts = capture(scene, "--demo", "--dark", "--settings-tab", "shortcuts",
                        "--screenshot-language", "fr")
    check_ink(scene, shortcuts, "copy diagnostics", (335, 184, 490, 216), 180)
    check_ink(scene, shortcuts, "split view action", (330, 300, 490, 330), 120)
    check_ink(scene, shortcuts, "split view shortcut", (710, 300, 835, 330), 130)

    for lang in ("en", "fr"):
        scene = f"appearance-large-{lang}"
        image = capture(scene, "--demo", "--dark", "--settings-tab", "appearance",
                        "--screenshot-large", "--screenshot-language", lang, "--high-contrast")
        # Selection must follow the locale. The high-contrast accent is
        # brighter than the track even with the dark label inside it.
        english = median(region(image, (603, 236, 718, 266)))
        french = median(region(image, (735, 236, 851, 266)))
        contrast = english - french if lang == "en" else french - english
        if contrast < 70:
            raise RuntimeError(f"{scene}: language selection unclear: EN {english}, FR {french}")
        # A fixed-width track used to split even “Theme” across lines.
        # Check the hint extends across the card above the selected segment.
        check_ink(scene, image, "color mode hint suffix", (527, 331, 648, 359), 120)
        check_ink(scene, image, "selected dark theme", (456, 372, 615, 406), 220, light=True)
        check_ink(scene, image, "zoom reset", (676, 461, 778, 506), 160)


def check_large(capture):
    # At 160% zoom the minimum window fits 600×400 logical points. Probe
    # the actual 960×640 framebuffer so a no-op scale change fails too.
    for lang in ("en", "fr"):
        flags = ("--dark", "--screenshot-large", "--screenshot-language", lang)
        scene = f"workspace-large-{lang}"
        image = capture(scene, "--demo", *flags)
        check_ink(scene, image, "inbox", (171, 224, 308, 257), 200)
        # The end of gpu-shaders must remain visible above both buttons.
        # Previously the French row showed just "gp…" beside the actions.
        check_ink(scene, image, "invitation name suffix", (295, 377, 356, 406), 115)
        decline = (290, 411, 375, 441) if lang == "fr" else (350, 411, 435, 441)
        check_ink(scene, image, "decline invitation", decline, 120)
        check_ink(scene, image, "join invitation", (444, 411, 498, 441), 100)
        check_ink(scene, image, "room title", (616, 10, 813, 54), 500)
        check_ink(scene, image, "composer", (640, 542, 783, 588), 310)

        scene = f"login-large-{lang}"
        login = capture(scene, "--login", *flags)
        check_ink(scene, login, "heading", (216, 61, 558, 100), 650)
        check_ink(scene, login, "username hint", (251, 324, 463, 369), 250)
        check_ink(scene, login, "sign in", (380, 515, 580, 560), 260)
        if lang == "fr":
            check_ink(scene, login, "end of Se connecter", (530, 517, 572, 556), 90)
        check_ink(scene, login, "OAuth", (330, 583, 630, 627), 300)


def check_search_digits(capture):
    # Change one tabular digit per frame. Its changed pixels give the physical
    # position of that logical digit without a font-specific reference image.
    box = (610, 65, 910, 98)
    digits = "12345"

    def field(tag, prefix, value):
        image = capture(f"search-{tag}-{value}", "--demo", "--dark",
                        "--search-query", prefix + value)
        return region(image, box)

    for tag, prefix in (("ltr", "hello "), ("rtl", "مرحبا ")):
        original = field(tag, prefix, digits)
        positions = []
        for i, digit in enumerate(digits):
            edited = field(tag, prefix, digits[:i] + "0" + digits[i + 1:])
            pairs = zip(original, edited, strict=True)
            columns = [j % (box[2] - box[0]) for j, (a, b) in enumerate(pairs) if abs(a - b) > 50]
            if len(columns) < 5 or max(columns) - min(columns) > 14:
                raise RuntimeError(f"Could not isolate {tag} search digit {digit}")
            positions.append(median(columns))
        centers = sorted(positions)
        if any(b - a < 4 for a, b in zip(centers, centers[1:])):
            raise RuntimeError(f"Overlapping search digits: {positions}")
        order = "".join(digit for _, digit in sorted(zip(positions, digits)))
        print(f"Room search ({tag}): {digits} rendered as {order}, digit centers {positions}")
        # Blood 0.0.28 shapes the whole Linux field in one HarfBuzz buffer.
        # Remove this exception when field painting supports directional runs.
        if tag == "rtl" and order == "54321":
            print("XFAIL: Blood 0.0.28 reverses room search digits beside Arabic")
        elif order != digits:
            raise RuntimeError(f"Unexpected {tag} search digit order: {order}")


def render(binary):
    for flags in (["--headless-render", "unsafe.png"], ["--headless-daemon"],
                  ["--room", "--headless-render", "unsafe.png"]):
        result = subprocess.run([binary, *flags, "--frames", "1"], capture_output=True, timeout=5)
        if result.returncode != 2 or b"--screenshot" not in result.stderr or Path("unsafe.png").exists():
            raise RuntimeError("Raw headless flags must be refused before opening an account")

    def capture(name, *args, scale=1):
        path = Path(name + ".png")
        run(binary, *args, "--width", "960", "--height", "640", "--frames", "4",
            "--screenshot", path, "--screenshot-scale", str(scale))
        return pixels(path, 960 * scale, 640 * scale, size="960x640")

    dark = capture("dark", "--demo", "--dark")
    light = capture("light", "--demo", "--light")
    login = capture("login", "--login", "--dark")
    switcher = capture("switcher", "--demo", "--dark", "--switcher")
    hidpi = capture("hidpi", "--demo", "--dark", scale=2)
    draft = capture("draft", "--demo", "--dark", "--draft",
                    "Review the release\nCheck the attachments\nSend to the team")
    check_workspace("dark", dark)
    check_workspace("light", light, light=True)
    check_workspace("dark 2×", hidpi)
    for line, top in enumerate((540, 561, 582), start=1):
        check_ink("draft", draft, f"composer line {line}", (397, top, 650, top + 21), 180)
    check_ink("login", login, "heading", (312, 31, 570, 68), 300)
    check_ink("login", login, "homeserver", (332, 134, 553, 162), 80)
    check_ink("login", login, "username hint", (332, 202, 553, 233), 100)
    check_ink("login", login, "sign-in label", (389, 320, 568, 350), 80)
    check_switcher(dark, switcher)
    check_settings(capture)
    check_large(capture)
    check_search_digits(capture)
    if difference(dark, light) < 120 or difference(dark, hidpi) > 12:
        raise RuntimeError("Unexpected theme or backing scale")
    if difference(dark, login) < 4 or difference(dark, switcher) < 4:
        raise RuntimeError("Login, workspace and quick switcher must be distinct")
    if Path("state/Atrium").exists() or Path("config/Atrium").exists():
        raise RuntimeError("Capturing a fixture touched the user profile")
    print("Offscreen: login, room selection, timeline, composer, themes, quick switcher, "
          "1× and 2×, EN/FR at 160%")


def x11(binary):
    def find():
        return subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Atrium .* Matrix$"],
                              stdout=subprocess.PIPE, timeout=3).stdout.splitlines()

    with process(binary, "--demo", "--dark", "--width", "960", "--height", "640") as app:
        window, = wait_for(app, find, "X11 window missing")
        if binary.name == "atrium":
            matches = run("xdotool", "search", "--class", "^Atrium$").splitlines()
            if window not in matches:
                raise RuntimeError("Unexpected X11 window class")
        run("xdotool", "windowfocus", "--sync", window)

        def frame():
            run("magick", "import", "-window", window, "screen.png")
            return pixels("screen.png")

        def workspace():
            geometry = run("xdotool", "getwindowgeometry", "--shell", window).splitlines()
            if b"WIDTH=960" not in geometry or b"HEIGHT=640" not in geometry:
                return None
            image = frame()
            return image if min(image) < 40 and max(image) > 110 else None

        home = wait_for(app, workspace, "X11 window stayed blank")
        run("xdotool", "key", "ctrl+k")
        wait_for(app, lambda: difference(home, frame()) > 4, "Ctrl+K did not open the switcher")
        run("xdotool", "key", "Escape")
        wait_for(app, lambda: difference(home, frame()) < 2, "Escape did not dismiss the switcher")
        run("xdotool", "key", "ctrl+q")
        if app.wait(timeout=10) != 0:
            raise RuntimeError("Unclean X11 exit")
    print("X11: mapped window, keyboard shortcuts, redraw and shutdown")


def wayland(binary):
    # No DISPLAY: a failed Wayland connection cannot fall back to X11.
    socket = "wayland-atrium"
    with process("weston", "-B", "headless", "--shell=kiosk-shell.so", "--no-config",
                 "--socket", socket, "--width=1200", "--height=800", "--log=weston.log") as server:
        wait_for(server, lambda: Path("runtime", socket).is_socket(), "Weston failed to start")
        # Blood sends EV_QUIT after a successful swapchain presentation.
        # Keep only the app IDs from the synthetic client's protocol trace.
        for flatpak, expected in [(None, b"atrium"), ("org.example.Other", b"atrium"),
                                  ("dev.atrium.matrix", b"dev.atrium.matrix")]:
            env = {**os.environ, "WAYLAND_DISPLAY": socket, "WAYLAND_DEBUG": "client"}
            if flatpak:
                env["FLATPAK_ID"] = flatpak
            result = subprocess.run([binary, "--demo", "--light", "--frames", "1"],
                                    env=env, stderr=subprocess.PIPE, timeout=30, check=True)
            ids = re.findall(rb'xdg_toplevel[#@]\d+\.set_app_id\("([^"]*)"\)', result.stderr)
            if ids != [expected]:
                raise RuntimeError(f"Expected Wayland app ID {expected!r}, received {ids!r}")
            print(f"Wayland: set_app_id({expected.decode()})")
    print("Wayland: window, swapchain presentation and shutdown")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--offscreen-only", action="store_true")
    parser.add_argument("--x11-child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    if args.x11_child:
        x11(binary)
        os.environ["FLATPAK_ID"] = "dev.atrium.matrix"
        x11(binary)
        return
    with tempfile.TemporaryDirectory(prefix="atrium-graphics-") as tmp:
        base = Path(tmp).resolve()
        os.chdir(base)
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "XAUTHORITY", "FLATPAK_ID"):
            os.environ.pop(key, None)
        os.environ.update(HOME=str(base), XDG_STATE_HOME=str(base / "state"),
                          XDG_RUNTIME_DIR=str(base / "runtime"), XDG_CONFIG_HOME=str(base / "config"),
                          XDG_CACHE_HOME=str(base / "cache"), XDG_DATA_HOME=str(base / "data"),
                          DBUS_SESSION_BUS_ADDRESS=f"unix:path={base}/no-bus")
        Path("runtime").mkdir(mode=0o700)
        render(binary)
        if not args.offscreen_only:
            # xdotool can be the first and only client before Atrium maps.
            # Keep Xvfb available when that short-lived probe disconnects.
            subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1280x900x24 -nolisten tcp -noreset",
                            sys.executable, "-IB", __file__, binary, "--x11-child"],
                           check=True, timeout=80)
            wayland(binary)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    main()
