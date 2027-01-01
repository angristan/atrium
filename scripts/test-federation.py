#!/usr/bin/env python3
"""Opt-in federation test. Run only in a fresh loopback-only Linux namespace.

Requires Blood with frozen dependencies, Python 3, Synapse and OpenSSL 3.
Two independent Synapses use literal IP:port identities and pin each other's
temporary TLS certificates. Only the local client API uses plain HTTP.
"""

from contextlib import ExitStack, closing, contextmanager
import http.client
import ipaddress
import json
import os
from pathlib import Path
import resource
import runpy
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
# Room ACLs match hosts without ports. Keep both identities on loopback.
PEER_HOST = "127.0.0.2"
QUIET = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
# Reuse the single-server suite's Linux listener ownership check.
listening = runpy.run_path(str(ROOT / "scripts/test-synapse.py"))["listening"]


def register(port, server_name, name):
    password = secrets.token_hex(24)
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
        if json.load(response)["user_id"] != f"@{name}:{server_name}":
            sys.exit("Unexpected federated account.")
    return password


def reserve(stack, host=HOST):
    sock = stack.enter_context(socket.socket())
    sock.bind((host, 0))
    return sock


def certificate(directory, host):
    directory.mkdir()
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-noenc",
        "-subj", f"/CN={host}", "-addext", f"subjectAltName=IP:{host}",
        "-days", "1", "-keyout", "tls.key", "-out", "tls.crt",
    ], cwd=directory, check=True, timeout=30, stdin=subprocess.DEVNULL, **QUIET)


@contextmanager
def synapse(directory, client, federation, peer, peer_directory):
    port = client.getsockname()[1]
    host, tls_port = federation.getsockname()
    config = {
        "server_name": f"{host}:{tls_port}",
        "report_stats": False,
        "presence": {"enabled": True},
        # Permit the opt-in and withdrawal back to back (default burst: one).
        "rc_presence": {"per_user": {"per_second": 0.1, "burst_count": 2}},
        "default_room_version": "12",
        "trusted_key_servers": [],
        "federation_domain_whitelist": [peer],
        # Synapse's literal-IP federation agent checks only the blocklist.
        # Exclude precisely the peer's loopback address from the IPv4 block.
        "federation_ip_range_blacklist": [
            "::/0", *map(str, ipaddress.ip_network("0.0.0.0/0").address_exclude(
                ipaddress.ip_network(f"{peer.split(':')[0]}/32"))),
        ],
        "tls_certificate_path": "tls.crt",
        "tls_private_key_path": "tls.key",
        "federation_custom_ca_list": [str(peer_directory / "tls.crt")],
        "enable_registration": True,
        "enable_registration_without_verification": True,
        # Match the single-server fixture: the combined pin, receipt and
        # encrypted poll scenario exceeds Synapse's default message burst.
        "rc_message": {"per_second": 10, "burst_count": 50},
        "macaroon_secret_key": secrets.token_hex(32),
        "signing_key_path": "server.signing.key",
        "database": {"name": "sqlite3", "args": {"database": "server.db"}},
        "listeners": [
            {"port": port, "bind_addresses": [HOST], "tls": False,
             "type": "http", "resources": [{"names": ["client"]}]},
            {"port": tls_port, "bind_addresses": [host], "tls": True,
             "type": "http", "resources": [{"names": ["federation"]}]},
        ],
    }
    (directory / "homeserver.yaml").write_text(json.dumps(config))
    command = ["synapse_homeserver", "-c", "homeserver.yaml"]
    subprocess.run([*command, "--generate-keys"], cwd=directory, check=True,
                   timeout=60, **QUIET)
    client.close()
    federation.close()
    server = subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL, **QUIET)
    try:
        deadline = time.monotonic() + 60
        while not (listening(server, port) and listening(server, tls_port, host)):
            if server.poll() is not None or time.monotonic() >= deadline:
                sys.exit("Federation listener startup failed.")
            time.sleep(0.1)
        yield port, config["server_name"]
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def run(directory):
    client = directory / "scenario"
    subprocess.run(["blood", "--frozen", "build", "atrium.worker.main",
                    "--dev", "-o", client], cwd=ROOT, check=True,
                   env={**os.environ, "BLOOD_OFFLINE": "1"})
    first, second = directory / "a", directory / "b"
    certificate(first, HOST)
    certificate(second, PEER_HOST)
    with ExitStack() as stack:
        a, b, fa = (reserve(stack) for _ in range(3))
        fb = reserve(stack, PEER_HOST)
        alice_name = f"{HOST}:{fa.getsockname()[1]}"
        bob_name = f"{PEER_HOST}:{fb.getsockname()[1]}"
        left = stack.enter_context(synapse(first, a, fa, bob_name, second))
        right = stack.enter_context(synapse(second, b, fb, alice_name, first))
        alice = register(*left, "alice")
        bob = register(*right, "bob")
        result = subprocess.run([client], cwd=directory, timeout=240,
                                input=f"{left[0]}\n{alice}\n{bob}\n{right[0]}".encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if result.returncode or not result.stdout.endswith(b"passed\n"):
            stage = "startup"
            for marker in result.stdout.splitlines():
                if marker in (b"login", b"routing", b"join", b"remote invite", b"remote join",
                              b"origin membership", b"tablet sync", b"joining device sync", b"joined room",
                              b"joining device membership", b"joined encryption", b"origin roster", b"exchange", b"restore",
                              b"presence-private", b"presence-online", b"presence-withdraw",
                              b"receipts-main", b"receipts-thread", b"receipts-private", b"receipts-local",
                              b"receipts-flag", b"receipts-public",
                              b"pin encrypted message", b"concurrent pins", b"unpin after sync", b"poll",
                              b"visibility-review", b"visibility-stale", b"visibility-permission", b"visibility-fresh",
                              b"receipts-final", b"upgrade-review", b"upgrade-original", b"upgrade-transfer",
                              b"upgrade-route", b"upgrade-reciprocal", b"upgrade-v11-v12-alias-verified",
                              b"acl-entry", b"acl-exclude", b"acl-read", b"acl-refusal", b"acl-join",
                              b"acl-permit", b"acl-rejoin", b"acl-verified",
                              b"upload", b"put", b"reconcile", b"threads", b"leave", b"revoke", b"logout"):
                    stage = marker.decode()
            sys.exit(f"Federation scenario failed during {stage}.")
        if result.stdout.splitlines().count(b"upgrade-v11-v12-alias-verified") != 1:
            sys.exit("Missing or repeated federated upgrade and alias verification.")
        if result.stdout.splitlines().count(b"acl-verified") != 1:
            sys.exit("Missing or repeated federated server ACL verification.")


def interrupted(signum, frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    if len(sys.argv) != 1 or [name for _, name in socket.if_nameindex()] != ["lo"]:
        sys.exit("Requires an isolated loopback-only network and no arguments.")
    if not shutil.which("openssl"):
        sys.exit("Requires the OpenSSL 3 CLI for ephemeral federation certificates.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGHUP, interrupted)
    try:
        with tempfile.TemporaryDirectory(prefix="atrium-federation-") as scratch:
            run(Path(scratch))
    except subprocess.TimeoutExpired:
        sys.exit("Federation scenario timed out.")
    except (OSError, subprocess.CalledProcessError, http.client.HTTPException,
            ValueError, KeyError, TypeError):
        sys.exit("Local build, TLS, Synapse setup or teardown failed.")
    print("Federated Synapse scenario passed.")
