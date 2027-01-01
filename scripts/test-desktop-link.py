#!/usr/bin/env python3
"""Opt-in Matrix link preview exercise with private X11, HTTPS and Synapse.

Run python3 -IB scripts/test-desktop-link.py /path/to/atrium in the offline
desktop Synapse environment with clang, dbus-monitor and cryptography.
Only the desktop under test gets the temporary CA. No link is resolved.
"""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import resource
import runpy
import secrets
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
from urllib.parse import quote

SCRIPTS = Path(__file__).resolve().parent
desktop = runpy.run_path(str(SCRIPTS / "test-desktop.py"))
request, blocks = desktop["request"], desktop["blocks"]
HOST = "127.0.0.1"
LINK = "https://news.example.org/a%20b?x=1&ts=2+3"
PREVIEW = "/_matrix/client/v1/media/preview_url?url=" + quote(LINK, safe="")
MESSAGE = (2, 4, 3)
SITE, TITLE, DESCRIPTION = (3, 5, 2), (4, 2, 5), (5, 3, 4)


def tls_server(root):
    # The isolated Nix runner keeps Synapse's Python dependencies outside
    # the system interpreter's sys.path. Require an unambiguous closure.
    if importlib.util.find_spec("cryptography") is None and Path(sys.executable).is_relative_to("/nix/store"):
        wrapper, = Path("/nix/store").glob("*-matrix-synapse-*/bin/.synapse_homeserver-wrapped")
        version = re.escape(f"python{sys.version_info.major}.{sys.version_info.minor}")
        for dependency in ("cryptography", "cffi"):
            package, = re.findall(rf"/nix/store/[a-z0-9]+-{version}-{dependency}-[0-9.]+/lib/{version}/site-packages",
                                  wrapper.read_text())
            sys.path.append(package)
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    now = datetime.now(timezone.utc)
    ca = ec.generate_private_key(ec.SECP256R1())
    key = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Atrium test CA")])
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)])
    base = (x509.CertificateBuilder().issuer_name(issuer)
            .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(hours=1)))
    anchor = (base.subject_name(issuer).public_key(ca.public_key()).serial_number(1)
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .sign(ca, hashes.SHA256()))
    leaf = (base.subject_name(subject).public_key(key.public_key()).serial_number(2)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(HOST))]),
                           critical=False).sign(ca, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    (root / "fixture-ca.pem").write_bytes(anchor.public_bytes(pem))
    chain = root / "server.pem"
    chain.write_bytes(leaf.public_bytes(pem) + key.private_bytes(
        pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(chain)
    chain.unlink()
    return context


@contextmanager
def recording_server(port, context):
    # Forward ordinary Matrix traffic exclusively to our loopback Synapse.
    # Retain only the login token in memory and boolean results, never logs.
    authorization = None
    consent = threading.Event()
    calls = []
    errors = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            nonlocal authorization
            headers = {k: self.headers[k] for k in ("Authorization", "Content-Type") if k in self.headers}
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            path = self.path.partition("?")[0]
            if "preview_url" in path:
                calls.append(consent.is_set() and self.command == "GET" and self.path == PREVIEW
                             and not body and authorization is not None
                             and self.headers.get_all("Authorization") == [authorization])
                status = 200
                data = json.dumps({
                    "og:site_name": blocks(SITE), "og:title": blocks(TITLE),
                    "og:description": blocks(DESCRIPTION) + " https://other.example.org/",
                    "og:image": "mxc://atrium.test/previewImage",
                }).encode()
            elif "/download/" in path or "/thumbnail/" in path or "previewImage" in path:
                errors.append("Unexpected media request")
                status, data = 404, b"{}"
            elif "example.org" in self.path or b"example.org" in body:
                errors.append("Unexpected URL disclosure")
                status, data = 400, b"{}"
            else:
                with closing(http.client.HTTPConnection(HOST, port, timeout=45)) as conn:
                    conn.request(self.command, self.path, body, headers)
                    response = conn.getresponse()
                    status, data = response.status, response.read()
                if path == "/_matrix/client/v3/login" and self.command == "POST" and status == 200:
                    authorization = "Bearer " + json.loads(data)["access_token"]
                if path == "/_matrix/client/v3/capabilities" and status == 200:
                    result = json.loads(data)
                    result["capabilities"]["m.preview_url"] = {"enabled": True}
                    data = json.dumps(result).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_HEAD = do_PATCH = do_POST = do_PUT = do_DELETE = do_GET

    class Proxy(ThreadingHTTPServer):
        def handle_error(self, request, address):
            if not isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ssl.SSLEOFError)):
                errors.append("Local forwarding failed")

    def check(expected):
        if errors:
            raise RuntimeError(errors[0])
        if calls != [True] * expected:
            raise RuntimeError(f"Expected {expected} authorized previews, saw {len(calls)} calls")

    with Proxy((HOST, 0), Handler) as proxy:
        proxy.socket = context.wrap_socket(proxy.socket, server_side=True)
        thread = threading.Thread(target=proxy.serve_forever)
        thread.start()
        try:
            yield proxy.server_port, consent, check
        finally:
            proxy.shutdown()
            thread.join()
    check(1)


@contextmanager
def no_browser(env):
    # The private bus has no service activation. Watch metadata only. A
    # marker on each side proves the subscription covers the entire run.
    interface = "org.freedesktop.portal.OpenURI"
    command = ["dbus-monitor", "--session", "--profile", "type=method_call,interface=" + interface]
    with desktop["daemon"](command, env=env, stdout=subprocess.PIPE) as monitor:
        observed = []
        ready = threading.Event()

        def read():
            for line in monitor.stdout:
                ready.set()
                if interface.encode() in line:
                    observed.append(line.rstrip().split()[-1])

        reader = threading.Thread(target=read, daemon=True)
        reader.start()

        def marker(name):
            subprocess.run(["dbus-send", "--session", "--type=method_call",
                            "--dest=org.atrium.Test", "/test", interface + "." + name],
                           env=env, check=True, timeout=3)
            desktop["wait_for"](monitor, lambda: name.encode() in observed, "Portal monitor unavailable")

        desktop["wait_for"](monitor, ready.is_set, "Portal monitor unavailable")
        marker("Begin")
        yield
        marker("End")
        if observed != [b"Begin", b"End"]:
            raise RuntimeError("Unexpected desktop portal call")


def fields(app):
    # The three distinct blocks must appear in order inside the dialog.
    pixels = app.region("470x220+240+250")
    rows = {pattern: [] for pattern in (SITE, TITLE, DESCRIPTION)}
    for y in range(220):
        runs = list(re.finditer(b"[\x80-\xff]{12,}", pixels[y * 470:(y + 1) * 470]))
        if len(runs) != 3:
            continue
        for pattern, matches in rows.items():
            unit = sum(len(r[0]) for r in runs) / sum(pattern)
            if all(abs(len(r[0]) / unit - n) < .3 for r, n in zip(runs, pattern)):
                matches.append(250 + y)
    if all(len(matches) >= 6 for matches in rows.values()):
        site, title, description = (m[len(m) // 2] for m in rows.values())
        if site < title < description:
            return description


def exercise(binary, env, port, proxy, password, path, bob):
    local, consent, check = proxy
    home = Path(env["HOME"])
    opener = home / "xdg-open"
    opener.write_text('#!/bin/sh\n: > "$HOME/browser-attempt"\nexit 1\n')
    opener.chmod(0o700)
    client = dict(env, LD_PRELOAD=str(Path.cwd() / "fixture-ca.so"), PATH=str(home) + os.pathsep + env["PATH"])
    with no_browser(env), desktop["launch"](binary, env, client_env=client) as app:
        app.login(local, password, https=True)
        app.dismiss_recovery()
        event = request(port, "PUT", path + "send/m.room.message/link", {
            "msgtype": "m.text", "body": blocks(MESSAGE) + "\nhttps://example.org/first\n" + LINK,
        }, bob)["event_id"]
        app.wait(lambda: app.shows(MESSAGE), "Incoming link missing")
        check(0)
        rail = "65x600+0+40"
        bright = sum(app.region(rail))

        def review():
            app.click(510, 673)
            app.x("key", "--delay", "100", "shift+F6", "End", "p")
            app.wait(lambda: sum(app.region(rail)) < bright * .85, "Link review missing")
            check(0)

        review()
        app.x("key", "Escape")
        app.wait(lambda: sum(app.region(rail)) > bright * .95 and app.shows(MESSAGE),
                 "Cancel did not return to the message")
        check(0)
        review()
        # Select the second link. The longer query adds ink on the right
        # of the URL line; wait for its frame before authorizing disclosure.
        url = "210x32+415+286"
        first = sum(app.region(url))
        app.x("key", "Right")
        app.wait(lambda: sum(app.region(url)) > first + 10000, "Second link missing")
        check(0)
        consent.set()
        app.x("key", "ctrl+l")
        y = app.wait(lambda: fields(app), "Preview fields missing")
        check(1)
        app.click(470, y)
        app.x("key", "ctrl+l")
        app.wait(lambda: fields(app), "Inert preview changed after activation")
        request(port, "PUT", path + "redact/" + quote(event, safe="") + "/remove", {}, bob)
        app.wait(lambda: sum(app.region(rail)) > bright * .95 and not fields(app) and not app.shows(MESSAGE),
                 "Redaction did not withdraw the preview")
        app.quit()
    check(1)
    if (home / "browser-attempt").exists():
        raise RuntimeError("Unexpected xdg-open invocation")


def main():
    if len(sys.argv) != 2 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and an Atrium binary.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, desktop["synapse"]["interrupted"])
    signal.signal(signal.SIGHUP, desktop["synapse"]["interrupted"])
    binary = Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="atrium-link-") as tmp:
        root = Path(tmp).resolve()
        os.chdir(root)
        context = tls_server(root)
        shim = root / "fixture-ca.so"
        subprocess.run(["clang", "-shared", "-fPIC", "-Wall", "-Werror",
                        "-DFIXTURE_CA=" + json.dumps(str(root / "fixture-ca.pem")), SCRIPTS / "test-desktop-ca.c",
                        "-o", shim], check=True, timeout=30)
        with desktop["profile"](root / "profile") as env:
            directory = root / "synapse"
            directory.mkdir()
            port = desktop["configure"](directory, env)
            password = secrets.token_hex(16)
            with desktop["server"](directory, port, env):
                alice = desktop["account"](port, "alice", password)
                bob = desktop["account"](port, "bob", secrets.token_hex(16))["access_token"]
                room = request(port, "POST", "createRoom", {
                    "name": "Links", "invite": [alice["user_id"]],
                }, bob)["room_id"]
                path = "rooms/" + quote(room, safe="") + "/"
                request(port, "POST", path + "join", {}, alice["access_token"])
                with recording_server(port, context) as proxy:
                    exercise(binary, env, port, proxy, password, path, bob)
    print("Desktop link: cancel, one authenticated preview, inert text and redaction passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException, subprocess.SubprocessError,
            ValueError, KeyError, TypeError, ImportError):
        sys.exit("Desktop link setup, local Matrix request or child process failed.")
    except RuntimeError as error:
        sys.exit(str(error))
