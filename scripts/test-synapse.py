#!/usr/bin/env python3
"""Run in a fresh offline Linux network namespace with only loopback up.

Requires Blood with frozen dependencies, Python 3 and matrix-synapse.
No arguments: encrypted Atrium devices. --interop: threaded Atrium and a
standalone Python Matrix client, including offline restore and sign-out.
--sliding: experimental Simplified Sliding Sync on a fresh device.
--vodozemac: encrypted interop with python-vodozemac 0.10.0.
"""

from contextlib import closing, contextmanager
import http.client
import json
import os
from pathlib import Path
import resource
import runpy
import secrets
import signal
import socket
import subprocess
import sys
import tempfile
import time

HOST = "127.0.0.1"
ROOT = Path(__file__).resolve().parents[1]
QUIET = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def listening(server, port, host="127.0.0.1"):
    # Fail closed if another process won the ephemeral-port race.
    target = f"{socket.inet_aton(host)[::-1].hex().upper()}:{port:04X}"
    with open("/proc/net/tcp") as table:
        for line in table:
            fields = line.split()
            if fields[1] == target and fields[3] == "0A":
                listener = f"socket:[{fields[9]}]"
                for fd in Path(f"/proc/{server.pid}/fd").iterdir():
                    try:
                        if os.readlink(fd) == listener:
                            return True
                    except FileNotFoundError:
                        continue
                sys.exit("Synapse does not own the loopback listener.")
    return False


def register(port, name, password):
    body = json.dumps({
        "username": name,
        "password": password,
        "inhibit_login": True,
        "auth": {"type": "m.login.dummy"},
    })
    with closing(http.client.HTTPConnection(HOST, port, timeout=10)) as conn:
        conn.request("POST", "/_matrix/client/v3/register", body,
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            sys.exit(f"Local registration failed (HTTP {response.status}).")
        if json.load(response)["user_id"] != f"@{name}:atrium.test":
            sys.exit("Unexpected local account.")


EPHEMERAL_STAGES = (
    b"presence-private", b"presence-online", b"presence-away", b"presence-withdraw",
    b"presence-verified", b"typing-start", b"typing-stop", b"typing-refresh", b"typing-control",
    b"typing-renew", b"typing-extended", b"typing-expiry",
)


def check_ephemeral(stdout):
    lines = stdout.splitlines()
    if [line for line in lines if line in EPHEMERAL_STAGES] != list(EPHEMERAL_STAGES):
        sys.exit("Missing, repeated or out-of-order presence or typing check.")
    timings = [line.split() for line in lines if line.startswith(b"typing-ms ")]
    if len(timings) != 1 or len(timings[0]) != 6 or not all(
        v.isdigit() and len(v) <= 6 for v in timings[0][1:]
    ):
        sys.exit("Missing or invalid typing completion.")
    start, stop, expiry, renewals, extended = map(int, timings[0][1:])
    print(f"Typing observed on loopback: start {start} ms, stop {stop} ms, "
          f"{renewals} acknowledged renewals, Alice alone after {extended} ms, "
          f"expiry after last refresh {expiry} ms.")


def run(directory, interop):
    entry = "atrium.interop.main" if interop else "atrium.worker.main"
    if interop == "--sliding":
        entry = "atrium.sliding.main"
    client = directory / "scenario"
    subprocess.run(["blood", "--frozen", "build", entry,
                    "--dev", "-o", client], cwd=ROOT, check=True,
                   env={**os.environ, "BLOOD_OFFLINE": "1"})
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port = probe.getsockname()[1]
        # JSON is a YAML subset. All writable paths are relative to the private cwd.
        config = {
            "server_name": "atrium.test",
            "report_stats": False,
            "trusted_key_servers": [],
            "federation_domain_whitelist": [],
            "enable_registration": True,
            "enable_registration_without_verification": True,
            "macaroon_secret_key": secrets.token_hex(32),
            "signing_key_path": "server.signing.key",
            "database": {"name": "sqlite3", "args": {"database": "server.db"}},
            "listeners": [{"port": port, "bind_addresses": [HOST], "tls": False,
                           "type": "http", "resources": [{"names": ["client"]}]}],
        }
        if not interop:
            config["presence"] = {"enabled": True}
            # Permit Online, Away and withdrawal back to back (default burst: one).
            config["rc_presence"] = {"per_user": {"per_second": 0.1, "burst_count": 3}}
            config["max_upload_size"] = "64K"
            config["allow_guest_access"] = True
            config["rc_registration"] = {"per_second": 1, "burst_count": 8}
            # Seed enough public history for a second page.
            config["rc_message"] = {"per_second": 10, "burst_count": 50}
            # Only the expiry scenario needs short lifetimes. Independent peers
            # restart the server while the desktop's refresh token is on disk.
            # Eight password logins share one loopback address, including the
            # fresh account before and after the password change.
            # Two seeded accounts and two independent client registrations.
            config["rc_registration"] = {"per_second": 1, "burst_count": 5}
            config["rc_login"] = {"address": {"per_second": 1, "burst_count": 10}}
            config.update(refreshable_access_token_lifetime="1s", refresh_token_lifetime="2s")
        if interop in ("--interop", "--vodozemac"):
            # Allow the peer's burst of messages, edits, reaction and sticker,
            # plus the seeded history in the clear room.
            config["rc_message"] = {"per_second": 10, "burst_count": 50}
        (directory / "homeserver.yaml").write_text(json.dumps(config))
        command = ["synapse_homeserver", "-c", "homeserver.yaml"]
        subprocess.run([*command, "--generate-keys"], cwd=directory, check=True,
                       timeout=60, **QUIET)

    if interop and interop != "--sliding":
        sys.dont_write_bytecode = True
        scripts = ROOT / "scripts"
        exchange = runpy.run_path(str(scripts / "synapse_peer.py"))["exchange"]
        device = None
        if interop == "--vodozemac":
            device = runpy.run_path(str(scripts / "synapse_vodozemac.py"))["Device"]
        exchange(directory, client, port, lambda: homeserver(command, directory, port), register, device)
        return

    with homeserver(command, directory, port):
        if interop == "--sliding":
            password = secrets.token_hex(24)
            register(port, "sliding", password)
            payload = f"{port}\n{password}"
        else:
            alice, bob = secrets.token_hex(24), secrets.token_hex(24)
            register(port, "alice", alice)
            register(port, "bob", bob)
            payload = f"{port}\n{alice}\n{bob}"
        # Only expose known progress markers, even on a runtime assertion failure.
        result = subprocess.run([client], cwd=directory, timeout=180,
                                input=payload.encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if result.returncode or not result.stdout.endswith(b"passed\n"):
            stage = "startup"
            for marker in result.stdout.splitlines():
                if marker in (b"sliding-discovery", b"sliding-initial", b"sliding-update",
                              b"login", b"register", b"password", b"deactivate", b"signing", b"signing-login", b"signing-keys",
                              b"signing-device", b"signing-readback", b"signing-uia", b"join",
                              b"upgrade-room", b"upgrade-tags", b"upgrade-state", b"upgrade-redaction",
                              b"upgrade-save", b"upgrade-worker", b"upgrade-ui", b"upgrade-reopen",
                              b"qr-recovery", b"qr-request", b"qr-cancel", b"qr-read", b"qr-confirm", b"qr-restart",
                              b"qr-expire", b"qr-replace", b"qr-changed", b"qr-during-enrollment",
                              b"sharing-sign", b"sharing-grants", b"sharing-request", b"sharing-cancel",
                              b"sharing-again", b"sharing-consent", b"sharing-delivery", b"sharing-restart",
                              b"sharing-restore", b"sharing-forget", b"sharing-replace",
                              b"origin membership", b"tablet sync", b"joining device sync", b"joined room",
                              b"joining device membership", b"joined encryption", b"direct echo",
                              b"origin roster", b"exchange", b"restore",
                              *EPHEMERAL_STAGES,
                              b"receipts-main", b"receipts-thread", b"receipts-private", b"receipts-local",
                              b"receipts-flag", b"receipts-public",
                              b"pin encrypted message", b"concurrent pins", b"unpin after sync",
                              b"visibility-review", b"visibility-stale", b"visibility-permission", b"visibility-fresh",
                              b"receipts-final", b"poll",
                              b"upload", b"put", b"reconcile", b"threads", b"leave", b"ignore", b"unignore", b"revoke",
                              b"guest-register", b"guest-preview", b"guest-history", b"guest-poll",
                              b"guest-hidden", b"guest-join", b"guest-revoke",
                              b"search-seed", b"search-pages", b"search-context",
                              b"media-limit", b"media-thumbnail", b"media-missing", b"media-expired",
                              b"logout", b"refresh-login", b"refresh-rotation", b"refresh-expiry"):
                    stage = marker.decode()
            sys.exit(f"Synapse scenario failed during {stage}.")
        if not interop:
            check_ephemeral(result.stdout)

    if not interop:
        # Synapse acknowledges presence PUTs even when publication is disabled.
        config["presence"] = {"enabled": False}
        (directory / "homeserver.yaml").write_text(json.dumps(config))
        with homeserver(command, directory, port):
            result = subprocess.run([client], cwd=directory, timeout=30,
                                    input=f"{port}\n{alice}\npresence-disabled".encode(),
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if result.returncode or result.stdout != b"passed\n":
                sys.exit("Synapse scenario failed during disabled presence.")


@contextmanager
def homeserver(command, directory, port):
    server = subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL, **QUIET)
    try:
        deadline = time.monotonic() + 60
        while not listening(server, port):
            if server.poll() is not None or time.monotonic() >= deadline:
                sys.exit("Local Synapse failed to start.")
            time.sleep(0.1)

        yield
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def interrupted(signum, frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--interop"], ["--vodozemac"], ["--sliding"]) or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and optionally --interop, --sliding or --vodozemac.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    try:
        with tempfile.TemporaryDirectory(prefix="atrium-synapse-") as scratch:
            run(Path(scratch), sys.argv[1] if len(sys.argv) > 1 else None)
    except subprocess.TimeoutExpired:
        sys.exit("Synapse scenario timed out.")
    except ImportError:
        sys.exit("Encrypted interop requires python-vodozemac.")
    except (OSError, subprocess.CalledProcessError, http.client.HTTPException,
            ValueError, KeyError, TypeError):
        sys.exit("Local build, Synapse setup or teardown failed.")
    print("Synapse scenario passed.")
