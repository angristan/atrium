#!/usr/bin/env python3
"""Two signed-in X11 desktops calling through private loopback Synapse.

Build atrium.main with -DATRIUM_TEST_CALL_X11 in the native compiler flags
and a separate BLOOD_CACHE_DIR. Run python3 -IB scripts/test-desktop-calls.py
/path/to/test-binary in the isolated test-desktop.py media environment.
Negative control: ATRIUM_TEST_DROP_RESUMED=1 must fail at peer decoding.
"""

from collections import Counter
from contextlib import closing, contextmanager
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
import time
from urllib.parse import quote

desktop = runpy.run_path(str(Path(__file__).with_name("test-desktop.py")))
request = desktop["request"]
MARKER = b"atrium-test-call-x11:"
VOICE_MARKER = b"atrium-test-voice-x11:"


@contextmanager
def client(binary, env):
    with desktop["daemon"]([binary, "--dark", "--width", "960", "--height", "720"],
                           env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as child:
        os.set_blocking(child.stdout.fileno(), False)
        # Keep only fixed native milestones. No signaling payloads or logs.
        seen = []
        pending = b""

        def events():
            nonlocal pending
            data = child.stdout.read(8192) or b""
            lines = (pending + data).split(b"\n")
            pending = lines.pop()[-64:]
            for line in lines:
                if line.startswith(MARKER):
                    seen.append(line[len(MARKER):])
            if b"failed" in seen:
                raise RuntimeError("Native call worker failed before teardown")
            return seen

        yield desktop["Desktop"](child, env), events


def header(app):
    # The Voice / Stop listening control is the wide gray header button.
    pixels = app.region("600x88+350+0")
    widths = []
    for y in range(88):
        for run in re.finditer(b"[\x32-\x37]{75,145}", pixels[600*y:600*(y+1)]):
            widths.append((len(run[0]), 350 + run.start() + len(run[0]) // 2, y))
    if len(widths) >= 5:
        return max(widths)


def primary(app):
    # Call and Accept are the only carmine fills in the panel's left column.
    pixels = app.region("30x115+290+125", "rgb")
    rows = []
    for y in range(115):
        row = pixels[90*y:90*(y+1)]
        if sum(r > 160 and r > g + 80 for r, g in zip(row[::3], row[1::3])) >= 25:
            rows.append(y + 125)
    if len(rows) >= 8:
        return (rows[0] + rows[-1]) // 2


def mute_width(app):
    pixels = app.region("115x55+280+105")
    return max((len(run) for y in range(55)
                for run in re.findall(b"[\x32-\x37]{40,}", pixels[115*y:115*(y+1)])), default=0)


def click(app, x, y):
    app.click(x, y)
    app.x("mousemove", "--window", app.window, "750", "420")


def ready(app):
    width, x, y = app.wait(lambda: header(app), "Voice header missing")
    click(app, x, y)
    return width, app.wait(lambda: primary(app), "Call and Listen missing")


def history(app, *, enable=False):
    # History is local to these disposable profiles. Only a Finished outcome
    # matches "Ended"; Interrupted, Failed and still-active calls do not.
    def selected():
        return sum(49 <= p <= 56 for p in app.region("90x20+565+185")) > 1600

    app.x("key", "ctrl+k")
    app.wait(selected, "Quick switcher missing")
    app.type(">call history")
    app.x("key", "Return")
    if enable:
        app.x("key", "Return")
        app.type("ended")
        app.wait(lambda: not selected(), "Expected an empty call history")
        app.x("key", "Escape")
    else:
        # Require a no-match transition first, so a stale selected row
        # cannot pass while the filter is waiting for input.
        app.type("endedx")
        app.wait(lambda: not selected(), "Expected an unmatched history query")
        app.x("key", "BackSpace")
        app.wait(selected, "Missing completed call in history")
        # A matching call opens its room. Empty results cannot dismiss the palette.
        app.x("key", "Return")
    app.wait(lambda: header(app), "History did not return to room")


def envelopes(directory, room):
    # Read only persisted envelope metadata; never inspect SDP or candidates.
    with closing(sqlite3.connect((directory / "server.db").as_uri() + "?mode=ro", uri=True)) as db:
        return Counter(db.execute("""
            SELECT sender, type FROM events WHERE room_id = ?
            AND (type LIKE 'm.call.%' OR type IN ('m.room.message', 'm.room.encrypted'))
        """, (room,)))


def exercise(binary, directory, port, left, right, encrypted):
    passwords = secrets.token_hex(16), secrets.token_hex(16)
    alice = desktop["account"](port, "alice", passwords[0])
    bob = desktop["account"](port, "bob", passwords[1])
    caller, callee = alice["user_id"], bob["user_id"]
    state = [{"type": "m.room.encryption", "state_key": "",
              "content": {"algorithm": "m.megolm.v1.aes-sha2"}}] if encrypted else []
    room = request(port, "POST", "createRoom", {
        "name": "Calls", "preset": "private_chat", "invite": [callee], "initial_state": state,
    }, alice["access_token"])["room_id"]
    path = "rooms/" + quote(room, safe="") + "/"
    request(port, "POST", path + "join", {}, bob["access_token"])

    def keys_ready():
        users = {caller: [], callee: []}
        keys = request(port, "POST", "keys/query", {"device_keys": users},
                       alice["access_token"])["device_keys"]
        for account in (alice, bob):
            user = account["user_id"]
            devices = keys.get(user, {}).keys() - {account["device_id"]}
            if len(devices) != 1 or not desktop["one_time_keys"](directory, user, next(iter(devices))):
                return False
        return True

    with client(binary, left) as (a, outgoing), client(binary, right) as (b, incoming):
        desktop["encrypted_login"](a, port, "alice", passwords[0])
        desktop["encrypted_login"](b, port, "bob", passwords[1])
        if encrypted:
            a.wait(keys_ready, "Desktop encryption keys missing")
        history(a, enable=True)
        history(b, enable=True)
        width, listen = ready(b)
        click(b, 390, listen)
        b.wait(lambda: (header(b) or (0,))[0] > width + 10, "Listening not armed")
        _, dial = ready(a)
        if outgoing() or incoming() or envelopes(directory, room):
            raise RuntimeError("Unexpected call activity before Dial")
        click(a, 305, dial)
        accept = b.wait(lambda: primary(b), "Incoming call missing")
        # Allow the caller to publish ICE while Bob is still reviewing the
        # invite. Both capture pipelines must stay closed throughout.
        def offered():
            first = envelopes(directory, room)
            if any(user != caller for user, _ in first):
                raise RuntimeError("Callee sent signaling before Accept")
            if encrypted:
                return first[caller, "m.room.encrypted"] >= 2
            return first[caller, "m.call.invite"] == 1 and first[caller, "m.call.candidates"]

        a.wait(offered, "Missing invite or early ICE")
        if outgoing() != [b"open"] or incoming():
            raise RuntimeError("Expected caller offer only, with both mics closed before Accept")
        click(b, 305, accept)
        live = [b"open", b"start", b"audio"]
        a.wait(lambda: outgoing() == live, "Caller did not poll decoded audio")
        b.wait(lambda: incoming() == live, "Callee did not poll decoded audio")
        mute = a.wait(lambda: mute_width(a), "Mute button missing")
        click(a, 310, 135)
        a.wait(lambda: outgoing() == live + [b"muted"] and mute_width(a) > mute + 5,
               "Mute did not release capture")
        if incoming() != live:
            raise RuntimeError("Unexpected peer media before Unmute")
        unmute = time.monotonic()
        click(a, 310, 135)
        resumed = live + [b"muted", b"start"]
        a.wait(lambda: outgoing() == resumed and mute_width(a) == mute, "Unmute did not restart capture")
        heard = live + [b"resumed"]
        b.wait(lambda: incoming() == heard, "Peer did not decode restarted source")
        elapsed = time.monotonic() - unmute
        before = envelopes(directory, room)
        if outgoing() != resumed or incoming() != heard or before[caller, "m.call.hangup"]:
            raise RuntimeError("Call ended before Hang up")
        hangup = time.monotonic()
        click(a, 380, 135)
        a.wait(lambda: outgoing() == resumed + [b"closed"], "Local hangup missing")
        b.wait(lambda: incoming() == heard + [b"closed"], "Remote hangup missing")
        closed = time.monotonic() - hangup
        # Check before quitting: session teardown can send its own hangup.
        verify_wire(envelopes(directory, room), before, caller, callee, encrypted)
        history(a)
        history(b)
        if outgoing() != resumed + [b"closed"] or incoming() != heard + [b"closed"]:
            raise RuntimeError("Unexpected call activity after hangup")
        print(f"Desktop call: resumed tone in {elapsed:.2f}s, both workers closed in {closed:.2f}s.")
        a.quit()
        b.quit()


def verify_wire(wire, before, caller, callee, encrypted):
    hangup = "m.room.encrypted" if encrypted else "m.call.hangup"
    if wire != before + Counter([(caller, hangup)]):
        raise RuntimeError("Expected one new caller envelope after Hang up")
    if encrypted:
        if (any(kind != "m.room.encrypted" for _, kind in wire)
                or wire[caller, "m.room.encrypted"] < 4 or wire[callee, "m.room.encrypted"] < 2):
            raise RuntimeError("Unexpected Megolm signaling envelopes")
    else:
        for sender in (caller, callee):
            if wire.pop((sender, "m.call.candidates"), 0) < 1:
                raise RuntimeError("Missing ICE candidates")
        if wire != Counter([(caller, "m.call.invite"), (callee, "m.call.answer"),
                            (caller, "m.call.select_answer"), (caller, "m.call.hangup")]):
            raise RuntimeError("Unexpected plaintext call signaling")


def main():
    if len(sys.argv) != 2 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires loopback-only isolation and a test binary.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, desktop["synapse"]["interrupted"])
    with tempfile.TemporaryDirectory(prefix="atrium-calls-x11-") as tmp:
        root = Path(tmp).resolve()
        image = Path(sys.argv[1]).read_bytes()
        if (not all(MARKER + event + b"\n\0" in image for event in (b"open", b"resumed", b"failed"))
                or VOICE_MARKER in image):
            sys.exit("Requires a dedicated ATRIUM_TEST_CALL_X11 build.")
        binary = root / "atrium"
        binary.write_bytes(image)
        binary.chmod(0o500)
        del image
        os.chdir(root)
        for mode in ("plaintext", "encrypted"):
            directory = root / mode
            directory.mkdir()
            with desktop["profile"](directory / "a") as left, desktop["profile"](directory / "b") as right:
                port = desktop["configure"](directory, left)
                with desktop["server"](directory, port, left):
                    exercise(binary, directory, port, left, right, mode == "encrypted")
            print(f"Desktop calls ({mode}): explicit acceptance, two-way Opus, mute, unmute and hangup.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError, sqlite3.Error):
        sys.exit("Desktop call setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
