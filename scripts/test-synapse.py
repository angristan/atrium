#!/usr/bin/env python3
"""Run in a fresh offline Linux network namespace with only loopback up.

Requires Blood with frozen dependencies, Python 3 and matrix-synapse.
"""

from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import resource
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


def listening(server, port):
    # Fail closed if another process won the ephemeral-port race.
    target = f"0100007F:{port:04X}"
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


def run(directory):
    client = directory / "scenario"
    subprocess.run(["blood", "--frozen", "build", "atrium.worker.main",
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
        (directory / "homeserver.yaml").write_text(json.dumps(config))
        command = ["synapse_homeserver", "-c", "homeserver.yaml"]
        subprocess.run([*command, "--generate-keys"], cwd=directory, check=True,
                       timeout=60, **QUIET)

    server = subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL, **QUIET)
    try:
        deadline = time.monotonic() + 60
        while not listening(server, port):
            if server.poll() is not None or time.monotonic() >= deadline:
                sys.exit("Local Synapse failed to start.")
            time.sleep(0.1)

        alice, bob = secrets.token_hex(24), secrets.token_hex(24)
        register(port, "alice", alice)
        register(port, "bob", bob)
        # Only expose known progress markers, even on a runtime assertion failure.
        result = subprocess.run([client], cwd=directory, timeout=180,
                                input=f"{port}\n{alice}\n{bob}".encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if result.returncode or not result.stdout.endswith(b"passed\n"):
            stage = "startup"
            for marker in result.stdout.splitlines():
                if marker in (b"login", b"join", b"exchange", b"restore",
                              b"upload", b"put", b"reconcile", b"leave", b"logout"):
                    stage = marker.decode()
            sys.exit(f"Synapse scenario failed during {stage}.")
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
    if len(sys.argv) != 1 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and no arguments.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    try:
        with tempfile.TemporaryDirectory(prefix="atrium-synapse-") as scratch:
            run(Path(scratch))
    except subprocess.TimeoutExpired:
        sys.exit("Synapse scenario timed out.")
    except (OSError, subprocess.CalledProcessError, http.client.HTTPException,
            ValueError, KeyError, TypeError):
        sys.exit("Local build, Synapse setup or teardown failed.")
    print("Synapse scenario passed.")
