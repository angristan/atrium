#!/usr/bin/env python3
"""Interrupt real desktop downloads on private X11 and loopback Synapse.

Run python3 -IB scripts/test-desktop-transfer.py /path/to/atrium in the same
isolated environment as test-desktop.py. No desktop applications are opened.
"""

from array import array
from contextlib import closing, contextmanager
import fcntl
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import resource
import runpy
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time
from urllib.parse import quote

desktop = runpy.run_path(str(Path(__file__).with_name("test-desktop.py")))
request = desktop["request"]
NAME = desktop["blocks"]((2, 4, 3)) + ".txt"
DATA = b"".join(f"line {i:06d}\n".encode() for i in range(65536))
CUT = len(DATA) // 2


def send_file(port, password):
    alice = desktop["account"](port, "alice", password)
    bob = desktop["account"](port, "bob", secrets.token_hex(16))["access_token"]
    room = request(port, "POST", "createRoom", {
        "name": "Downloads", "invite": [alice["user_id"]],
    }, bob)["room_id"]
    path = "rooms/" + quote(room, safe="") + "/"
    request(port, "POST", path + "join", {}, alice["access_token"])
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
        conn.request("POST", "/_matrix/media/v3/upload", DATA,
                     {"Authorization": "Bearer " + bob, "Content-Type": "text/plain"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Media upload failed (HTTP {response.status})")
        uri = json.load(response)["content_uri"]
    request(port, "PUT", path + "send/m.room.message/file", {
        "msgtype": "m.file", "body": NAME, "url": uri,
        "info": {"size": len(DATA), "mimetype": "text/plain"},
    }, bob)
    return "/_matrix/client/v1/media/download/" + uri.removeprefix("mxc://")


@contextmanager
def gated_server(port, media):
    # Forward only to the fixture. Pause each real Synapse response until the
    # test observes the transfer, including on retries and after a restart.
    attempts = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log request targets or headers.

        def do_GET(self):
            headers = {k: self.headers[k] for k in ("Authorization", "Content-Type") if k in self.headers}
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=45)) as conn:
                conn.request(self.command, self.path, body, headers)
                response = conn.getresponse()
                data = response.read()
            self.send_response(response.status)
            self.send_header("Content-Type", response.getheader("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.path.partition("?")[0] == media:
                if (self.command != "GET" or "Authorization" not in headers
                        or response.status != 200 or data != DATA):
                    raise RuntimeError("Unexpected media response")
                self.wfile.write(data[:CUT])
                # Linux TIOCOUTQ includes unacknowledged TCP bytes. Only
                # signal readiness after the peer has ACKed the entire prefix.
                pending = array("i", [0])
                until = time.monotonic() + 10
                while True:
                    fcntl.ioctl(self.connection, termios.TIOCOUTQ, pending)
                    if pending[0] == 0:
                        break
                    if time.monotonic() >= until:
                        raise RuntimeError("Media prefix not acknowledged")
                    time.sleep(.01)
                release = threading.Event()
                attempts.append(release)
                if not release.wait(45):
                    raise RuntimeError("Media gate timed out")
                data = data[CUT:]
            self.wfile.write(data)

        do_POST = do_PUT = do_DELETE = do_GET

    class Proxy(ThreadingHTTPServer):
        def handle_error(self, request, address):
            if not isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError)):
                print("Local Matrix forwarding failed", file=sys.stderr)

    with Proxy(("127.0.0.1", 0), Handler) as proxy:
        thread = threading.Thread(target=proxy.serve_forever)
        thread.start()
        try:
            yield proxy.server_port, attempts
        finally:
            for gate in attempts:
                gate.set()
            proxy.shutdown()
            thread.join()


def marker(app, top, height):
    # Locate the same full-block filename in the file card and transfer panel.
    pixels = app.region(f"640x{height}+300+{top}")
    lines = []
    for row in range(height):
        runs = list(re.finditer(b"[\x80-\xff]{12,}", pixels[row * 640:(row + 1) * 640]))
        if len(runs) == 3:
            unit = sum(len(r[0]) for r in runs) / 9
            if all(abs(len(r[0]) / unit - n) < .3 for r, n in zip(runs, (2, 4, 3))):
                lines.append((300 + runs[1].start(), top + row))
    if len(lines) >= 6:
        return lines[len(lines) // 2]


def exercise(binary, env, port, password, attempts):
    home = Path(env["HOME"])
    # .txt goes through platform.view_file. Snapshot the file synchronously
    # at dispatch, so a later successful rename cannot hide an early open.
    viewer = home / "xdg-open"
    viewer.write_text("""#!/usr/bin/env bash
echo "$1" >> "$HOME/opens"
[[ $# == 1 && $1 == "$XDG_STATE_HOME"/Atrium/account-*/store/media-cache-files/*.txt ]] || exit 1
cat "$1" > "$HOME/snapshot"
""")
    viewer.chmod(0o700)
    env = dict(env, PATH=str(home) + os.pathsep + env["PATH"])
    opens = home / "opens"
    snapshot = home / "snapshot"
    state = Path(env["XDG_STATE_HOME"]) / "Atrium"
    committed = None

    def check_cache(count):
        files = list(cache.iterdir())
        paths = opens.read_text().splitlines() if opens.exists() else []
        if not count:
            if files or paths or snapshot.exists():
                raise RuntimeError("Premature publication or viewer dispatch")
            return
        if len(files) != 1 or paths != [str(files[0])] * count:
            raise RuntimeError("Unexpected publication or viewer dispatch")
        if not os.path.samestat(files[0].stat(), committed):
            raise RuntimeError("Cache does not contain the expected staged inode")
        if files[0].read_bytes() != DATA or snapshot.read_bytes() != DATA:
            raise RuntimeError("Incorrect file or viewer bytes")

    def start(app, index):
        card = app.wait(lambda: marker(app, 115, 515), "Attachment missing")
        app.click(*card)
        app.wait(lambda: len(attempts) == index + 1, "Missing authenticated download")
        app.wait(lambda: marker(app, 54, 60), "Transfer panel missing")
        stage, = stages.glob(".download.blood-tmp-*")
        # Loopback uses ClientFetch, which buffers during open. The private
        # stage may still be empty despite the acknowledged response prefix.
        data = stage.read_bytes()
        if not DATA.startswith(data) or len(data) > CUT or stage.stat().st_mode & 0o777 != 0o600:
            raise RuntimeError("Incorrect staged file content or mode")
        check_cache(index // 2)
        return stage

    def retry(app, index):
        nonlocal committed
        stage = start(app, index)
        committed = stage.stat()
        snapshot.unlink(missing_ok=True)
        attempts[index].set()
        app.wait(lambda: snapshot.exists() and snapshot.stat().st_size == len(DATA),
                 "Retry did not dispatch complete file")
        app.wait(lambda: not marker(app, 54, 60), "Transfer panel stuck")
        check_cache((index + 1) // 2)
        if stage.exists():
            raise RuntimeError("Retry left staged bytes")

    with desktop["launch"](binary, env) as app:
        app.login(port, password)
        app.dismiss_recovery()
        store, = state.glob("account-*/store")
        cache = store / "media-cache-files"
        stages = store / "media-cache-transfers-v1"
        stage = start(app, 0)
        app.x("key", "shift+F8")
        app.wait(lambda: not marker(app, 54, 60), "Shift+F8 did not cancel")
        attempts[0].set()
        app.wait(lambda: not stage.exists(), "Cancellation left staged file")
        check_cache(0)
        retry(app, 1)
        stage = start(app, 2)
        app.process.kill()
        if app.process.wait(timeout=5) != -signal.SIGKILL:
            raise RuntimeError("Desktop exited before interruption")
        attempts[2].set()
        if not stage.is_file():
            raise RuntimeError("Missing abandoned stage")
        check_cache(1)

    with desktop["launch"](binary, env) as app:
        app.wait(lambda: marker(app, 115, 515), "Saved account did not reopen")
        app.wait(lambda: not stage.exists(), "Startup left abandoned stage")
        check_cache(1)
        retry(app, 3)
        app.quit()
    check_cache(2)
    if len(attempts) != 4 or list(stages.glob(".download.blood-tmp-*")):
        raise RuntimeError("Extra download or abandoned stage")


def main():
    if len(sys.argv) != 2 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and an Atrium binary.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, desktop["synapse"]["interrupted"])
    signal.signal(signal.SIGHUP, desktop["synapse"]["interrupted"])
    binary = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="atrium-transfer-") as tmp:
        root = Path(tmp).resolve()
        os.chdir(root)
        with desktop["profile"](root / "profile") as env:
            directory = root / "synapse"
            directory.mkdir()
            port = desktop["configure"](directory, env)
            password = secrets.token_hex(16)
            with desktop["server"](directory, port, env):
                media = send_file(port, password)
                with gated_server(port, media) as (local, attempts):
                    exercise(binary, env, local, password, attempts)
    print(f"Desktop download: {CUT} bytes acknowledged before interruption; "
          "cancel, retry, kill, recover and retry passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError):
        sys.exit("Desktop transfer setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
