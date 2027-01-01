#!/usr/bin/env python3
"""Exercise voice messages on private X11 and loopback Synapse.

Build atrium.main with -DATRIUM_TEST_VOICE_X11 in the native compiler flags
and a separate BLOOD_CACHE_DIR. Run python3 -IB scripts/test-desktop-voice.py
/path/to/test-binary in the isolated test-desktop.py environment.
"""

from contextlib import closing
import http.client
import os
from pathlib import Path
import re
import resource
import runpy
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import quote

desktop = runpy.run_path(str(Path(__file__).with_name("test-desktop.py")))
request = desktop["request"]
MARKER = b"atrium-test-voice-x11:"
CALL_MARKER = b"atrium-test-call-x11:"


def panel(app, step):
    # At 960x720 in dark mode, sample a stripe above the button labels.
    # Record is coral, Send is carmine. The transport controls are gray;
    # Pause is narrower than Cancel, Resume is wider.
    y = {"ready": 232, "review": 180}.get(step, 151)
    pixels = app.region(f"260x4+350+{y}", "rgb")
    if step in ("ready", "review"):
        return sum(r > 160 and r > g + 50 and (g > 110) == (step == "ready")
                   for r, g in zip(pixels[::3], pixels[1::3])) > 150
    for row in range(4):
        runs = re.findall(b"[\x32-\x37]{35,}", pixels[780*row:780*(row+1):3])
        if step == "recording" and len(runs) == 2:
            return True
        if len(runs) == 3 and step in ("playing", "paused"):
            return (len(runs[0]) > len(runs[2])) == (step == "paused")
    return False


def verify_audio(port, bob, content):
    info = content["info"]
    audio = content["org.matrix.msc1767.audio"]
    duration = audio["duration"]
    peaks = audio["waveform"]
    if (content["msgtype"] != "m.audio" or content["org.matrix.msc3245.voice"] != {}
            or info["mimetype"] != "audio/ogg" or duration != info["duration"]
            or type(duration) is not int or not 4000 <= duration <= 20000
            or len(peaks) != 64 or not all(type(p) is int and 0 <= p <= 1024 for p in peaks)
            or not any(peaks)):
        raise RuntimeError("Incorrect voice message metadata")
    prefix = "mxc://atrium.test/"
    if not content["url"].startswith(prefix):
        raise RuntimeError("Non-local voice media")
    media_id = quote(content["url"][len(prefix):], safe="")
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
        conn.request("GET", "/_matrix/client/v1/media/download/atrium.test/" + media_id,
                     headers={"Authorization": "Bearer " + bob})
        response = conn.getresponse()
        data = response.read(4194305)
    if (response.status != 200 or len(data) != info["size"] or not data.startswith(b"OggS")
            or b"OpusHead" not in data[:100]):
        raise RuntimeError("Expected an Ogg Opus recording")
    # Match the advertised duration against the peer's actual Opus stream.
    # Ogg Opus granule positions count 48 kHz samples including pre-skip.
    head = data.index(b"OpusHead")
    last = data.rfind(b"OggS")
    skip = int.from_bytes(data[head + 10:head + 12], "little")
    samples = int.from_bytes(data[last + 6:last + 14], "little") - skip
    if not data[last + 5] & 4 or abs(samples // 48 - duration) > 25:
        raise RuntimeError("Incomplete recording or incorrect Opus duration")


def exercise(binary, root, env, port):
    password = secrets.token_hex(16)
    alice = desktop["account"](port, "alice", password)
    bob = desktop["account"](port, "bob", secrets.token_hex(16))["access_token"]
    room = request(port, "POST", "createRoom", {
        "name": "Studio", "invite": [alice["user_id"]],
    }, bob)["room_id"]
    path = "rooms/" + quote(room, safe="") + "/"
    request(port, "POST", path + "join", {}, alice["access_token"])
    pattern = (3, 5, 2, 4)
    request(port, "PUT", path + "send/m.room.message/start", {
        "msgtype": "m.text", "body": desktop["blocks"](pattern),
    }, bob)

    def messages():
        chunk = request(port, "GET", path + "messages?dir=b&limit=100", token=bob)["chunk"]
        return [e["content"] for e in chunk if e["type"] == "m.room.message"
                and e["sender"] == alice["user_id"]]

    def uploads():
        # A canceled draft could leak media without ever posting a room event.
        database = (root / "synapse" / "server.db").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(database, uri=True)) as db:
            rows = db.execute("SELECT media_id FROM local_media_repository WHERE user_id = ?",
                              (alice["user_id"],))
            return ["mxc://atrium.test/" + media_id for media_id, in rows]

    def unpublished():
        if messages() or uploads():
            raise RuntimeError("Voice message posted or uploaded before Send")

    trace = root / "opens"

    def check_opens(*expected):
        seen = [line.removeprefix(MARKER) for line in trace.read_bytes().splitlines()
                if line.startswith(MARKER)]
        if seen != list(expected):
            raise RuntimeError("Unexpected native voice opens")

    with trace.open("wb") as output, desktop["daemon"](
            [binary, "--dark", "--width", "960", "--height", "720"],
            env=env, stdin=subprocess.DEVNULL, stdout=output) as child:
        app = desktop["Desktop"](child, env)
        app.login(port, password)
        app.dismiss_recovery()
        app.wait(lambda: app.shows(pattern), "Studio missing")

        def click(x, y):
            app.click(x, y)
            app.x("mousemove", "--window", app.window, "320", "350")

        def clock_tick():
            # Only the elapsed seconds change in the left half of this row.
            frame = app.region("90x20+380+116")
            app.wait(lambda: app.region("90x20+380+116") != frame, "Voice clock stalled")

        def record(seconds, previous):
            click(917, 672)
            app.wait(lambda: panel(app, "ready"), "Record prompt missing")
            check_opens(*previous)
            click(410, 242)
            app.wait(lambda: panel(app, "recording"), "Recording did not start")
            check_opens(*previous, b"record")
            for _ in range(seconds):
                clock_tick()
            click(435, 166)
            app.wait(lambda: panel(app, "review"), "Review missing after Stop")
            unpublished()

        record(1, [])
        click(548, 190)
        app.wait(lambda: not panel(app, "review"), "Cancel did not dismiss Review")
        unpublished()
        record(6, [b"record"])
        click(412, 190)
        app.wait(lambda: panel(app, "playing"), "Preview did not play")
        check_opens(b"record", b"record", b"play")
        click(412, 166)
        app.wait(lambda: panel(app, "paused"), "Pause did not offer Resume")
        click(412, 166)
        app.wait(lambda: panel(app, "playing"), "Resume did not restore Pause")
        clock_tick()
        # Stop from acknowledged Pause: natural EOS would also restore Review
        # during playback, but the paused transport cannot advance to EOS.
        click(412, 166)
        app.wait(lambda: panel(app, "paused"), "Preview did not pause again before Stop")
        click(480, 166)
        app.wait(lambda: panel(app, "review"), "Preview Stop did not restore Review")
        unpublished()
        click(466, 190)
        sent = app.wait(messages, "No voice message received")
        app.quit()
        check_opens(b"record", b"record", b"play")
        if len(sent) != 1 or messages() != sent:
            raise RuntimeError("Expected only the explicitly sent clip")
        if uploads() != [sent[0]["url"]]:
            raise RuntimeError("Expected exactly one upload matching the sent clip")
        verify_audio(port, bob, sent[0])


def main():
    if len(sys.argv) != 2 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires loopback-only isolation and a test binary.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, desktop["synapse"]["interrupted"])
    with tempfile.TemporaryDirectory(prefix="atrium-voice-x11-") as tmp:
        root = Path(tmp).resolve()
        # A concurrent rebuild can replace the source path during onboarding.
        # Execute exactly the bytes checked here, never reopen that path.
        image = Path(sys.argv[1]).read_bytes()
        if MARKER + b"%s\n\0" not in image or CALL_MARKER in image:
            sys.exit("Requires a dedicated ATRIUM_TEST_VOICE_X11 build.")
        binary = root / "atrium"
        binary.write_bytes(image)
        binary.chmod(0o500)
        del image
        os.chdir(root)
        directory = root / "synapse"
        directory.mkdir()
        with desktop["profile"](root / "desktop") as env:
            port = desktop["configure"](directory, env)
            with desktop["server"](directory, port, env):
                exercise(binary, root, env, port)
    print("Desktop voice: canceled one clip, previewed and sent one peer-verified Ogg Opus message.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError, sqlite3.Error):
        sys.exit("Desktop voice setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
