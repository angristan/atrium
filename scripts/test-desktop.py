#!/usr/bin/env python3
"""Exercise the native Linux client in an isolated loopback-only network.

Run python3 -IB scripts/test-desktop.py /path/to/atrium with the dependencies
of test-synapse.py, test-keyring.py and the X11 parts of test-graphics.py
and test-clipboard.py (xclip). Append --thread-window to run only the signed-in
thread scenario.
"""

from contextlib import closing, contextmanager, suppress
import http.client
import json
import os
from pathlib import Path
import re
import resource
import runpy
import secrets
import selectors
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import quote

SCRIPTS = Path(__file__).resolve().parent
synapse = runpy.run_path(str(SCRIPTS / "test-synapse.py"))
keyring = runpy.run_path(str(SCRIPTS / "test-keyring.py"))
graphics = runpy.run_path(str(SCRIPTS / "test-graphics.py"))
wait_for = graphics["wait_for"]
run = graphics["run"]
daemon = keyring["daemon"]


@contextmanager
def display(env):
    # Keep xvfb-run alive until EOF. Some versions need an explicit -auth
    # argument to Xvfb even when they generate a private cookie with xauth.
    auth = Path(env["HOME"]) / "Xauthority"
    auth.touch(mode=0o600)
    with subprocess.Popen([
        "xvfb-run", "-a", "-f", auth, "-s", "-screen 0 1280x900x24 -nolisten tcp -noreset -auth Xauthority",
        "sh", "-c", 'echo "$DISPLAY"; cat >/dev/null',
    ], cwd=auth.parent, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True) as xvfb:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(xvfb.stdout, selectors.EVENT_READ)
                if not sel.select(15):
                    raise RuntimeError("Private X display timed out")
            name = xvfb.stdout.readline().decode().strip()
            if not re.fullmatch(r":\d+", name):
                raise RuntimeError("Private X display failed to start")
            private = dict(env, DISPLAY=name, XAUTHORITY=str(auth))
            run("xdotool", "getdisplaygeometry", env=private)
            probe = subprocess.run(["xdotool", "getdisplaygeometry"], timeout=3,
                                   env=dict(private, XAUTHORITY=os.devnull), **synapse["QUIET"])
            if probe.returncode == 0:
                raise RuntimeError("Private X display accepted unauthenticated clients")
            yield private
        finally:
            xvfb.stdin.close()
            try:
                xvfb.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # The wrapper and its Xvfb child must both exit, even if a
                # client still owns the display or the wrapper is stuck.
                with suppress(ProcessLookupError):
                    os.killpg(xvfb.pid, signal.SIGTERM)
                try:
                    xvfb.wait(timeout=2)
                finally:
                    with suppress(ProcessLookupError):
                        os.killpg(xvfb.pid, signal.SIGKILL)


def configure(directory, env):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        config = {
            "server_name": "atrium.test", "report_stats": False,
            "trusted_key_servers": [], "federation_domain_whitelist": [],
            "enable_registration": True, "enable_registration_without_verification": True,
            "macaroon_secret_key": secrets.token_hex(32),
            "signing_key_path": "server.signing.key",
            "database": {"name": "sqlite3", "args": {"database": "server.db"}},
            "listeners": [{"port": port, "bind_addresses": ["127.0.0.1"], "tls": False,
                           "type": "http", "resources": [{"names": ["client"]}]}],
        }
        (directory / "homeserver.yaml").write_text(json.dumps(config))
        subprocess.run(["synapse_homeserver", "-c", "homeserver.yaml", "--generate-keys"],
                       cwd=directory, env=env, check=True, timeout=60, **synapse["QUIET"])
        return port


@contextmanager
def server(directory, port, env):
    with daemon(["synapse_homeserver", "-c", "homeserver.yaml"], cwd=directory, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as child:
        wait_for(child, lambda: synapse["listening"](child, port), "Synapse failed to start")
        yield


def request(port, method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
        conn.request(method, "/_matrix/client/v3/" + path,
                     None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Local Matrix request failed (HTTP {response.status})")
        return json.load(response)


def account(port, name, password):
    synapse["register"](port, name, password)
    return request(port, "POST", "login", {
        "type": "m.login.password", "identifier": {"type": "m.id.user", "user": name},
        "password": password,
    })


def credentials(env, service):
    # Search item paths only. Never retrieve or print secret values.
    items = run("gdbus", "call", "--session", "--dest", "org.freedesktop.secrets",
                "--object-path", "/org/freedesktop/secrets",
                "--method", "org.freedesktop.Secret.Service.SearchItems",
                "{'service': '" + service + "'}", env=env)
    return items.count(b"/org/freedesktop/secrets/collection/")


class Desktop:
    def __init__(self, process, env, *, exclude=None):
        self.process = process
        self.env = env

        def find():
            windows = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Atrium"],
                                     env=env, stdout=subprocess.PIPE, timeout=3).stdout.splitlines()
            return [w for w in windows if w != exclude]

        self.window, = self.wait(find, "Atrium window missing")
        self.x("windowfocus", "--sync", self.window)

    def wait(self, condition, message):
        return wait_for(self.process, condition, message)

    def x(self, *args, **kwargs):
        run("xdotool", *args, env=self.env, stderr=subprocess.DEVNULL, **kwargs)

    def click(self, x, y):
        self.x("mousemove", "--window", self.window, str(x), str(y), "click", "1")

    def type(self, text):
        self.x("type", "--delay", "45", "--file", "-", input=text.encode())

    def region(self, geometry, mode="gray"):
        return run("magick", "import", "-window", self.window, "-crop", geometry,
                   "-depth", "8", mode + ":-", env=self.env)

    def login_fields(self):
        # Locate the three equal-height inputs by their horizontal borders.
        # Adding another sign-in method can move the entire centered form.
        pixels = self.region("320x340+320+200")
        rows = [sorted(pixels[i:i + 320])[160] for i in range(0, len(pixels), 320)]
        # Fractional placement can put the lower hairline 37 or 38 rows
        # below the upper one. Compare both to the flat field interior.
        tops = [i for i in range(1, len(rows) - 38)
                if rows[i] > rows[i - 1] + 20 and rows[i] > rows[i + 2] + 20
                and max(rows[i + 37], rows[i + 38]) > rows[i + 35] + 20]
        if len(tops) == 3 and all(60 <= b - a <= 80 for a, b in zip(tops, tops[1:])):
            return [200 + top + 19 for top in tops]

    def recovery_visible(self):
        # At 960x720 new accounts land in Preferences > Security. Require
        # both the fourth row's selected fill and the Check eligibility label.
        nav = self.region("30x20+255+237")
        if sum(48 <= p <= 60 for p in nav) < 500:
            return False
        action = self.region("125x24+338+220", "rgb")
        return sum(r > 140 and r > g + 35 for r, g in zip(action[::3], action[1::3])) > 180

    def dismiss_recovery(self):
        self.wait(self.recovery_visible, "Missing first-login Security recovery prompt")
        # Preferences covers the timeline. Check the backdrop on the
        # exposed workspace rail, then check the room after dismissal.
        rail = "65x600+0+40"
        dimmed = sum(self.region(rail))
        self.x("key", "Escape")
        self.wait(lambda: not self.recovery_visible() and sum(self.region(rail)) > dimmed * 1.1,
                  "Recovery prompt did not release the workspace")

    def login(self, port, password, user_name="alice", *, https=False):
        server, user, secret = self.wait(self.login_fields, "Login form missing")
        if self.recovery_visible():
            raise RuntimeError("Recovery detector matched the sign-in form")
        self.click(480, server)
        self.x("key", "ctrl+a")
        self.type(f"{'https' if https else 'http'}://127.0.0.1:{port}")
        self.click(480, user)
        self.type(user_name)
        self.click(480, secret)
        self.type(password)
        self.x("key", "Return")
        self.wait(lambda: credentials(self.env, "dev.atrium.matrix") == 1, "Login failed")

    def shows(self, pattern, dimmed=False, *, composer=False, left=400):
        # Messages contain groups of full-block glyphs. Match their relative widths
        # on several scanlines, excluding the composer unless explicitly requested.
        # Nothing gets written to disk, and no OCR or reference font is needed.
        pixels = self.region("540x70+330+640" if composer else f"540x540+{left}+90")
        matches = 0
        for off in range(0, len(pixels), 540):
            runs = re.findall(b"[\x80-\xff]{12,}", pixels[off:off + 540])
            if len(runs) == len(pattern) and (max(runs[0]) < 205) == dimmed:
                unit = sum(map(len, runs)) / sum(pattern)
                if all(abs(len(run) / unit - n) < 0.3 for run, n in zip(runs, pattern)):
                    matches += 1
        return matches >= 6

    def sign_out(self):
        def button():
            pixels = self.region("150x26+126+619", "rgb")
            return sum(r > 160 and r > g + 40 for r, g in zip(pixels[::3], pixels[1::3])) > 20

        self.x("key", "ctrl+comma")
        self.wait(button, "Sign Out button missing in Preferences")
        self.click(200, 632)

    def quit(self):
        self.x("key", "ctrl+q")
        if self.process.wait(timeout=15):
            raise RuntimeError("Unclean exit")


@contextmanager
def launch(binary, env, *, client_env=None):
    with daemon([binary, "--dark", "--width", "960", "--height", "720"],
                env=client_env or env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as child:
        yield Desktop(child, env)


def blocks(pattern):
    return "  ".join("█" * n for n in pattern)


@contextmanager
def profile(directory):
    directory.mkdir()
    with keyring["private_keyring"](directory) as env, display(env) as private:
        yield private


def encrypted_login(app, port, user, password):
    app.login(port, password, user)

    app.dismiss_recovery()
    if credentials(app.env, "dev.atrium.matrix.storage") != 1:
        raise RuntimeError("Missing private storage key")


def send_blocks(app, pattern):
    # A private foreground clipboard owner supplies Unicode without depending
    # on the keyboard layout. Wait for the composer itself before submitting.
    data = blocks(pattern).encode()
    with daemon(["xclip", "-quiet", "-selection", "clipboard", "-target", "UTF8_STRING"],
                env=app.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as owner:
        owner.stdin.write(data)
        owner.stdin.close()

        def ready():
            result = subprocess.run(["xclip", "-selection", "clipboard", "-o", "-target", "UTF8_STRING"],
                                    env=app.env, capture_output=True, timeout=3)
            return result.returncode == 0 and result.stdout == data

        wait_for(owner, ready, "Private clipboard unavailable")
        app.click(560, 673)
        app.x("key", "ctrl+v")
        app.wait(lambda: app.shows(pattern, composer=True), "Composer paste failed")
        app.x("key", "Return")


def one_time_keys(directory, user, device):
    # /keys/query only covers identity keys. Observe the fresh fixture's
    # inventory without consuming a key with /keys/claim.
    with closing(sqlite3.connect((directory / "server.db").as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute("SELECT COUNT(*) FROM e2e_one_time_keys_json "
                          "WHERE user_id=? AND device_id=? AND algorithm='signed_curve25519'",
                          (user, device)).fetchone()[0]


def receive_state(directory, app, user, device):
    # Only metadata from this isolated single-room profile. A queued envelope
    # is distinct from a key import or a persisted timeline update.
    with closing(sqlite3.connect((directory / "server.db").as_uri() + "?mode=ro", uri=True)) as db:
        pending = db.execute("SELECT COUNT(*) FROM device_inbox WHERE user_id=? AND device_id=?",
                             (user, device)).fetchone()[0]
    state = Path(app.env["XDG_STATE_HOME"]) / "Atrium"
    account, = state.glob("account-*")
    store = account / "store" / "timeline.sqlite"
    with closing(sqlite3.connect(store.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT COUNT(*) FROM protected_cache WHERE slot>0 AND pos>=0").fetchone()[0]
    return pending, (account / "megolm").stat().st_size, rows


def encrypted_scenario(binary, root, left, right):
    directory = root / "encrypted"
    directory.mkdir()
    port = configure(directory, left)
    question, answer = (2, 5, 3, 4), (4, 3, 5, 2)
    algorithm = "m.megolm.v1.aes-sha2"
    with server(directory, port, left):
        passwords = secrets.token_hex(16), secrets.token_hex(16)
        alice = account(port, "alice", passwords[0])
        bob = account(port, "bob", passwords[1])
        token = alice["access_token"]
        room = request(port, "POST", "createRoom", {
            "name": "Private", "invite": [bob["user_id"]],
            "initial_state": [{"type": "m.room.encryption", "state_key": "",
                               "content": {"algorithm": algorithm}}],
        }, token)["room_id"]
        path = "rooms/" + quote(room, safe="") + "/"
        request(port, "POST", path + "join", {}, bob["access_token"])

        def published():
            users = {u["user_id"]: [] for u in (alice, bob)}
            keys = request(port, "POST", "keys/query", {"device_keys": users}, token)["device_keys"]
            devices = {}
            for account in (alice, bob):
                user = account["user_id"]
                desktop = keys.get(user, {}).keys() - {account["device_id"]}
                if len(desktop) != 1:
                    return None
                device, = desktop
                if not one_time_keys(directory, user, device):
                    return None
                devices[user] = device
            return devices

        def encrypted_events(expected):
            # This fresh room has only setup state and the two desktop sends.
            chunk = request(port, "GET", path + "messages?dir=b&limit=100", token=token)["chunk"]
            senders = []
            if len(chunk) >= 100:
                raise RuntimeError("Encrypted test room history exceeded a single page")
            for event in reversed(chunk):
                content = event["content"]
                if any(blocks(p) in json.dumps(content, ensure_ascii=False) for p in (question, answer)):
                    raise RuntimeError("Message body visible to Synapse")
                if "state_key" in event:
                    continue
                if (event["type"] != "m.room.encrypted" or content.get("algorithm") != algorithm
                        or not content.get("ciphertext") or not content.get("session_id") or "body" in content):
                    raise RuntimeError("Expected only Megolm messages")
                senders.append(event["sender"])
            return senders == [user["user_id"] for user in expected]

        with launch(binary, left) as a, launch(binary, right) as b:
            encrypted_login(a, port, "alice", passwords[0])
            encrypted_login(b, port, "bob", passwords[1])
            devices = a.wait(published, "Desktop identity or signed one-time keys unavailable")

            def exchange(sender, receiver, recipient, pattern, expected, label):
                user = recipient["user_id"]
                device = devices[user]
                _, keys_before, rows_before = receive_state(directory, receiver, user, device)
                available = one_time_keys(directory, user, device)
                send_blocks(sender, pattern)
                try:
                    sender.wait(lambda: encrypted_events(expected), f"Missing encrypted {label}")
                    receiver.wait(lambda: receiver.shows(pattern), f"Encrypted {label} not visible")
                except RuntimeError as error:
                    if sender.process.poll() is not None or receiver.process.poll() is not None:
                        raise
                    pending, keys, rows = receive_state(directory, receiver, user, device)
                    claimed = one_time_keys(directory, user, device) < available
                    raise RuntimeError(f"{error}; one-time key count fell={claimed}, pending to-device={pending}, "
                                       f"Megolm store grew={keys > keys_before}, "
                                       f"timeline grew={rows > rows_before}, "
                                       f"sender recovery visible={sender.recovery_visible()}, "
                                       f"receiver recovery visible={receiver.recovery_visible()}, "
                                       f"message dimmed={receiver.shows(pattern, dimmed=True)}") from None

            exchange(a, b, bob, question, [alice], "question")
            exchange(b, a, alice, answer, [alice, bob], "response")
            a.quit()
            b.quit()
        if not encrypted_events([alice, bob]):
            raise RuntimeError("Unexpected final encrypted timeline")

    for env in (left, right):
        state = Path(env["XDG_STATE_HOME"]) / "Atrium"
        stores = list(state.glob("account-*/store/timeline.sqlite"))
        if len(stores) != 1:
            raise RuntimeError("Expected one protected timeline per desktop")
        with closing(sqlite3.connect(stores[0].as_uri() + "?mode=ro", uri=True)) as db:
            if not db.execute("SELECT 1 FROM protected_cache WHERE slot > 0 AND pos >= 0").fetchone():
                raise RuntimeError("Missing protected timeline records")
        for item in state.rglob("*"):
            if item.is_file():
                data = item.read_bytes()
                if any(blocks(p).encode() in data for p in (question, answer)):
                    raise RuntimeError("Plaintext message in desktop state")
        with launch(binary, env) as app:
            app.wait(lambda: app.shows(question) and app.shows(answer),
                     "Encrypted conversation did not restore offline")
            app.quit()


def reopen_saved_profile(binary, env, state, marker):
    # Keep a signed-out window open. The switcher must launch the saved default
    # account without making a new device or borrowing it for the other profile.
    command = [binary, "--profile", "other", "--login", "--dark", "--width", "960", "--height", "720"]
    with daemon(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as owner:
        launcher = Desktop(owner, env)
        launcher.wait(launcher.login_fields, "Other profile did not start signed out")

        def select_default():
            before = launcher.region("320x120+320+275")
            launcher.x("key", "ctrl+shift+n")
            launcher.wait(lambda: launcher.region("320x120+320+275") != before, "Profiles did not open")
            launcher.type("default")
            launcher.x("key", "Return")

        select_default()
        # The launcher owns and reaps this child. Observe its window and socket.
        saved = Desktop(owner, env, exclude=launcher.window)
        try:
            saved.x("windowsize", "--sync", saved.window, "960", "720")
            saved.wait(lambda: saved.shows(marker), "Profile switch did not restore the offline timeline")

            # Desktop.__init__ focuses a newly discovered window. Reuse the
            # original XIDs here so only Atrium can activate the saved one.
            launcher.x("windowraise", launcher.window, "windowfocus", "--sync", launcher.window)
            launcher.wait(launcher.login_fields, "Profile launcher did not return to sign-in")
            select_default()
            saved.wait(lambda: run("xdotool", "getwindowfocus", "-f", env=env).strip() == saved.window,
                       "Selecting the running default profile did not focus its window")
            windows = run("xdotool", "search", "--onlyvisible", "--name", "^Atrium", env=env).splitlines()
            if set(windows) != {launcher.window, saved.window}:
                raise RuntimeError("Selecting a running profile changed the open Atrium windows")
        finally:
            saved.x("windowfocus", "--sync", saved.window, "key", "ctrl+q")
        launcher.wait(lambda: not (state / ".matrix.sock").exists(), "Saved profile did not close")
        launcher.x("windowfocus", "--sync", launcher.window)
        launcher.wait(launcher.login_fields, "Opening another profile changed this sign-in")
        if (list((state / "profile-other").glob("account-*")) or
                any(credentials(env, "profile.other.dev.atrium.matrix" + suffix) for suffix in ("", ".storage"))):
            raise RuntimeError("Other profile acquired the saved account")
        launcher.quit()


def idle_sample(app, count):
    """Opt-in only: measure CPU and main-thread scheduling on a private display."""
    if not os.environ.get("ATRIUM_THREAD_IDLE"):
        return

    def snapshot():
        proc = Path("/proc") / str(app.pid)
        stat = (proc / "stat").read_bytes().rsplit(b") ", 1)[1].split()
        status = (proc / "status").read_text().splitlines()
        switches, = [int(line.split()[1]) for line in status if line.startswith("voluntary_ctxt_switches:")]
        return time.monotonic(), int(stat[11]) + int(stat[12]), switches

    time.sleep(4)
    start, ticks, switches = snapshot()
    time.sleep(10)
    end, later, after = snapshot()
    cpu = 100 * (later - ticks) / os.sysconf("SC_CLK_TCK") / (end - start)
    print(f"X11: {count} window(s), idle {cpu:.2f}% CPU, "
          f"{(after - switches)/(end - start):.1f} voluntary switches/s", flush=True)


def thread_window(app, port, path, bob, alice_id, root_id, marker):
    # Give Bob's root a reply so it appears in Room Threads.
    request(port, "PUT", path + "send/m.room.message/seed", {
        "msgtype": "m.text", "body": "first reply",
        "m.relates_to": {"rel_type": "m.thread", "event_id": root_id,
                         "is_falling_back": True, "m.in_reply_to": {"event_id": root_id}},
    }, bob["access_token"])

    def command(name):
        app.x("key", "--delay", "60", "ctrl+shift+a")
        app.type(name)
        app.x("key", "Return")

    def received(count):
        result = request(port, "GET", path + "messages?dir=b", token=bob["access_token"])
        messages = [e["content"] for e in reversed(result["chunk"])
                    if e["sender"] == alice_id and e["type"] == "m.room.message"]
        if len(messages) < count:
            return False
        if len(messages) != count:
            raise RuntimeError("Unexpected extra desktop message")
        return messages

    room = "keep this room draft"
    reply = "sent from thread"
    app.click(560, 673)
    app.type(room)
    app.x("windowsize", "--sync", app.window, "1240", "720")
    command("room threads")
    app.wait(lambda: app.shows(marker, left=700), "Missing root in Room Threads")
    app.click(1050, 130)
    idle_sample(app.process, 1)
    command("open thread in new window")
    thread = Desktop(app.process, app.env, exclude=app.window)
    app.wait(lambda: run("xdotool", "getwindowname", thread.window, env=app.env).decode().strip()
             == "Atrium — Thread", "Missing native thread title")
    idle_sample(app.process, 2)
    thread.type(reply)
    thread.x("key", "Return")
    sent, = app.wait(lambda: received(1), "Bob did not receive the detached reply")
    relation = sent.get("m.relates_to", {})
    if (sent.get("body") != reply or sent.get("msgtype") != "m.text"
            or relation.get("rel_type") != "m.thread" or relation.get("event_id") != root_id):
        raise RuntimeError("Detached reply had the wrong body or thread relation")

    # Bare Xvfb has no WM to handle xdotool windowquit. Use the benchmark's
    # WM_DELETE_WINDOW sender on the same authenticated private display.
    screen = runpy.run_path(str(SCRIPTS / "desktop-bench.py"))["Screen"]
    with patch.dict(os.environ, DISPLAY=app.env["DISPLAY"], XAUTHORITY=app.env["XAUTHORITY"]):
        display = screen(None, 0, None)
        try:
            display.close_window(int(thread.window))
        finally:
            display.x.XCloseDisplay(display.conn)
    app.wait(lambda: run("xdotool", "search", "--onlyvisible", "--name", "^Atrium",
                         env=app.env).splitlines() == [app.window], "Thread window did not close")
    app.x("windowfocus", "--sync", app.window)
    app.click(510, 673)
    app.x("key", "Return")
    _, sent = app.wait(lambda: received(2), "Bob did not receive the original room draft")
    if sent.get("body") != room or "m.relates_to" in sent:
        raise RuntimeError("Room draft changed or was sent as a reply")
    app.quit()


def scenario(binary, root, env, *, thread_only=False):
    directory = root / "synapse"
    directory.mkdir()
    port = configure(directory, env)
    password = secrets.token_hex(16)
    with server(directory, port, env):
        alice = account(port, "alice", password)
        bob = account(port, "bob", secrets.token_hex(16))

        def post(path, txn, pattern):
            body = blocks(pattern)
            return request(port, "PUT", path + "send/m.room.message/" + txn,
                           {"msgtype": "m.text", "body": body}, bob["access_token"])

        rooms = {}
        links = {}
        room_ids = {}
        for name, marker in (("Observatory", (2, 4, 3, 5)), ("Garden", (5, 3, 4, 2))):
            room = request(port, "POST", "createRoom", {
                "name": name, "invite": [alice["user_id"]],
            }, bob["access_token"])["room_id"]
            path = "rooms/" + quote(room, safe="") + "/"
            request(port, "POST", path + "join", {}, alice["access_token"])
            event = post(path, name, marker)
            rooms[marker] = name, path, event["event_id"]
            room_ids[marker] = room
            links[marker] = "matrix:roomid/" + quote(room[1:], safe="") + "?via=atrium.test"

        def devices():
            result = request(port, "GET", "devices", token=alice["access_token"])
            return {d["device_id"] for d in result["devices"]}

        state = Path(env["XDG_STATE_HOME"]) / "Atrium"

        def stored(expected):
            return all(credentials(env, name) == expected
                       for name in ("dev.atrium.matrix", "dev.atrium.matrix.storage"))

        if not stored(0) or state.exists():
            raise RuntimeError("Profile was not empty")
        with launch(binary, env) as app:
            app.login(port, password)
            if not stored(1) or len(devices() - {alice["device_id"]}) != 1:
                raise RuntimeError("Missing desktop session or storage key")
            if not list(state.glob("account-*/store/timeline.sqlite")):
                raise RuntimeError("Missing protected timeline")

            app.dismiss_recovery()

            def initial_room():
                return next((marker for marker in rooms if app.shows(marker)), None)

            first = app.wait(initial_room, "Missing initial room after onboarding")
            target, = rooms.keys() - {first}
            name, path, root_id = rooms[target]
            app.x("key", "ctrl+k")
            app.wait(lambda: sum(p > 100 for p in app.region("210x38+350+119")) > 75,
                     "Quick switcher did not open")
            app.type(name.lower())
            app.x("key", "Return")
            app.wait(lambda: app.shows(target), "Room switch failed")

            if thread_only:
                return thread_window(app, port, path, bob, alice["user_id"], root_id, target)

            app.click(560, 673)  # Composer
            body = "hello " + secrets.token_hex(6)
            app.type(body)
            app.x("key", "Return")

            def received():
                events = request(port, "GET", path + "messages?dir=b", token=bob["access_token"])
                return any(event["type"] == "m.room.message" and event["sender"] == alice["user_id"] and
                           event["content"].get("body") == body for event in events["chunk"])

            app.wait(received, "Bob did not receive the desktop message")
            reply = (3, 5, 2, 4)
            # Bob is a joined member of both rooms. Only one belongs to
            # Bob in Alice's m.direct, irrespective of the sidebar order.
            request(port, "PUT", "user/" + quote(alice["user_id"], safe="") + "/account_data/m.direct",
                    {bob["user_id"]: [room_ids[first]], "@carol:atrium.test": [room_ids[target]]},
                    alice["access_token"])
            post(path, "reply", reply)
            app.wait(lambda: app.shows(reply), "Bob's reply did not render")

            # The second launcher must never open the store or create a
            # second window. The original process asks before changing rooms.
            endpoint = state / ".matrix.sock"
            if not endpoint.is_socket() or endpoint.stat().st_mode & 0o077:
                raise RuntimeError("Missing or non-private desktop link socket")

            def second(operand, expected):
                result = subprocess.run([binary, "--open-uri", operand], timeout=6,
                                        env=env, stdin=subprocess.DEVNULL, **synapse["QUIET"])
                if result.returncode != expected:
                    raise RuntimeError(f"Unexpected desktop handoff status {result.returncode}")

            second("matrix:r/public:atrium.test?via=bad@server", 2)
            second("https://example.org/", 2)
            second("--demo", 2)
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(3)
                client.connect(str(endpoint))
                client.sendall(b"matrix:roomid/abc?via=bad%00server")
                client.shutdown(socket.SHUT_WR)
                if client.recv(1):
                    raise RuntimeError("Invalid local link was acknowledged")
            second(links[first], 0)
            app.wait(lambda: app.shows(reply, dimmed=True), "Missing Matrix link confirmation")
            second(links[target], 5)  # Cannot replace the target behind a visible prompt.
            app.x("key", "Escape")
            app.wait(lambda: app.shows(reply), "Cancelled link changed rooms")
            second("matrix:u/bob:atrium.test", 0)
            app.wait(lambda: app.shows(reply, dimmed=True), "Direct room confirmation missing")
            app.click(686, 438)
            app.wait(lambda: app.shows(first), "Confirmed link did not navigate")
            if len(devices() - {alice["device_id"]}) != 1:
                raise RuntimeError("Link launch created a second device")
            app.quit()
        if endpoint.exists():
            raise RuntimeError("Desktop link socket survived shutdown")

        # Simulate the socket left by an interrupted instance. Only the next
        # process holding the profile lock may remove it.
        with socket.socket(socket.AF_UNIX) as stale:
            stale.bind(str(endpoint))

        # Launch via the same desktop entry with no running instance.
        # Resize the normal window to the fixture geometry for pixel checks.
        with daemon([binary, "--open-uri", links[target]], env=env,
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL) as child:
            app = Desktop(child, env)
            app.x("windowsize", "--sync", app.window, "960", "720")
            app.wait(lambda: app.shows(first, dimmed=True), "Startup link was not confirmed")
            app.click(686, 416)
            app.wait(lambda: app.shows(reply), "Startup link did not reach the saved workspace")
            second("matrix:u/bob:atrium.test", 0)
            app.wait(lambda: app.shows(reply, dimmed=True), "Restored DM confirmation missing")
            app.click(686, 438)
            app.wait(lambda: app.shows(first), "Restored DM did not open the mapped room")
            second(links[target], 0)
            app.wait(lambda: app.shows(first, dimmed=True), "Return link confirmation missing")
            app.click(686, 416)
            app.wait(lambda: app.shows(reply), "Return link did not reach the saved room")
            app.quit()

    # With the listener gone the only source of the reply is local storage.
    # The original data directory can be a symlink. Named profiles must
    # still be real directories beneath this root.
    relocated = state.with_name("relocated")
    state.rename(relocated)
    state.symlink_to(relocated, target_is_directory=True)
    outside = state.with_name("outside")
    outside.mkdir(mode=0o700)
    (state / "profile-link").symlink_to(outside, target_is_directory=True)
    attempt = subprocess.run([binary, "--login", "--profile", "link", "--frames", "1"],
                             env=env, stdin=subprocess.DEVNULL, timeout=10, **synapse["QUIET"])
    if attempt.returncode != 5 or any(outside.iterdir()):
        raise RuntimeError("Named profile followed a symlink")
    reopen_saved_profile(binary, env, state, reply)
    with launch(binary, env) as app:
        app.wait(lambda: app.shows(reply), "Offline timeline did not restore")
        with server(directory, port, env):
            app.sign_out()
            app.wait(lambda: stored(0) and not list(state.glob("account-*")),
                     "Local credentials or device files survived sign-out")
            app.wait(lambda: devices() == {alice["device_id"]}, "Server device survived sign-out")
            app.quit()


def main():
    thread_only = sys.argv[2:] == ["--thread-window"]
    if (len(sys.argv) != 2 and not thread_only) or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and an Atrium binary.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, synapse["interrupted"])
    signal.signal(signal.SIGHUP, synapse["interrupted"])
    binary = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="atrium-desktop-") as tmp:
        root = Path(tmp).resolve()
        os.chdir(root)
        with keyring["private_keyring"](root) as env, display(env) as private:
            scenario(binary, root, private, thread_only=thread_only)
        if thread_only:
            print("Desktop thread window: peer confirmed thread reply and original room draft after close.")
            return
        with profile(root / "a") as left, profile(root / "b") as right:
            encrypted_scenario(binary, root, left, right)
    print("Desktop scenario passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError, sqlite3.Error):
        sys.exit("Desktop test setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
