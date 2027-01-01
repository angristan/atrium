#!/usr/bin/env python3
"""Run ATRIUM_VOICE_LOOPBACK=1 python3 -IB scripts/test-voice-synapse.py
in a fresh loopback-only Linux namespace with frozen Blood dependencies,
the Linux voice build environment (see docs/development.md), and Synapse.

Two Atrium workers call through a disposable server, first in a private
plaintext room, then with Megolm. Both use audiotestsrc and fakesink.
This exercises neither physical devices nor TURN or the desktop UI.
"""

from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import resource
import runpy
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile

fixture = runpy.run_path(str(Path(__file__).with_name("test-synapse.py")))
HOST = fixture["HOST"]
QUIET = fixture["QUIET"]
STEPS = b"watch dial ring accept answer select trickle audio hangup".split()


def check_wire(directory):
    # Check only persisted envelope types. Never read or print signal bodies.
    with closing(sqlite3.connect(directory / "server.db")) as db:
        rows = db.execute("""
            SELECT room_id, type, count(*) FROM events
            WHERE type LIKE 'm.call.%' OR type = 'm.room.encrypted'
            GROUP BY room_id, type
        """).fetchall()
    rooms = {}
    for room, kind, count in rows:
        rooms.setdefault(room, {})[kind] = count
    plain = next((r for r in rooms.values() if "m.call.invite" in r), {})
    encrypted = next((r for r in rooms.values() if "m.room.encrypted" in r), {})
    if (len(rooms) != 2 or plain.get("m.call.candidates", 0) < 2
            or any(plain.get("m.call." + kind) != 1
                   for kind in ("invite", "answer", "select_answer", "hangup"))
            or len(encrypted) != 1 or encrypted.get("m.room.encrypted", 0) < 6):
        sys.exit("Unexpected Synapse call event envelopes.")


def run(directory):
    client = directory / "voice"
    subprocess.run(["blood", "--frozen", "build", "atrium.voice.main",
                    "--dev", "-o", client], check=True, cwd=fixture["ROOT"],
                   env={**os.environ, "BLOOD_OFFLINE": "1"})
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port = probe.getsockname()[1]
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
            "rc_message": {"per_second": 10, "burst_count": 50},
            "listeners": [{"port": port, "bind_addresses": [HOST], "tls": False,
                           "type": "http", "resources": [{"names": ["client"]}]}],
        }
        (directory / "homeserver.yaml").write_text(json.dumps(config))
        command = ["synapse_homeserver", "-c", "homeserver.yaml"]
        subprocess.run([*command, "--generate-keys"], cwd=directory, check=True,
                       timeout=60, **QUIET)

    with fixture["homeserver"](command, directory, port):
        alice, bob = secrets.token_hex(24), secrets.token_hex(24)
        fixture["register"](port, "alice", alice)
        fixture["register"](port, "bob", bob)
        result = subprocess.run([client], cwd=directory, timeout=120,
                                input=f"{port}\n{alice}\n{bob}".encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env={**os.environ, "GST_DEBUG": "0"})
        markers = result.stdout.splitlines()
        expected = [b"plaintext", *STEPS, b"encrypted", *STEPS, b"passed"]
        if result.returncode or markers != expected:
            room, stage = "setup", "login"
            for actual, known in zip(markers, expected):
                if actual != known:
                    break
                stage = known.decode()
                if known in (b"plaintext", b"encrypted"):
                    room, stage = stage, "join"
            sys.exit(f"Voice scenario failed at {room}: {stage}.")
    check_wire(directory)


if __name__ == "__main__":
    if (len(sys.argv) != 1 or os.environ.get("ATRIUM_VOICE_LOOPBACK") != "1"
            or [name for _, name in socket.if_nameindex()] != ["lo"]):
        sys.exit("Requires ATRIUM_VOICE_LOOPBACK=1 and an isolated loopback-only network.")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGTERM, fixture["interrupted"])
    signal.signal(signal.SIGHUP, fixture["interrupted"])
    try:
        with tempfile.TemporaryDirectory(prefix="atrium-voice-") as scratch:
            run(Path(scratch))
    except subprocess.TimeoutExpired:
        sys.exit("Voice scenario timed out.")
    except (OSError, subprocess.CalledProcessError, http.client.HTTPException,
            sqlite3.Error, ValueError, KeyError, TypeError):
        sys.exit("Local build, Synapse setup or teardown failed.")
    print("Synapse voice passed: plaintext and encrypted, two-way Opus and hangup.")
