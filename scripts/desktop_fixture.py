"""Shared synthetic Matrix history for desktop-bench.py. Loopback only."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
import http.client
import json
from pathlib import Path
import runpy
import secrets
import socket
import subprocess as sp
import time
from urllib.parse import quote

HOST = "127.0.0.1"
ROOMS = ("Amber", "Birch", "Cobalt", "Dune", "Elm", "Frost", "Grove", "Hazel")
MESSAGES = 80


@dataclass(frozen=True)
class SyncStats:
    initial: int = 0
    completed: int = 0
    errors: int = 0
    active: int = 0
    body_bytes: int = 0


def parse_sync_stats(lines):
    """Synapse's counters cover all clients. Run exactly one at a time."""
    initial = completed = errors = active = body_bytes = 0
    for line in lines:
        if b'servlet="SyncRestServlet"' not in line:
            continue
        if line.startswith(b"synapse_http_server_response_time_seconds_count{"):
            count = int(float(line.split()[-1]))
            if b'code="200"' in line:
                completed += count
                if b'tag="sync_v2:initial_sync"' in line:
                    initial += count
            else:
                errors += count
        elif line.startswith(b"synapse_http_server_in_flight_requests_count{"):
            active += int(float(line.split()[-1]))
        elif line.startswith(b"synapse_http_server_response_size_total{"):
            body_bytes += int(float(line.split()[-1]))
    return SyncStats(initial, completed, errors, active, body_bytes)


def sync_stats(port):
    """Read aggregate counters without recording URLs, tokens or response bodies."""
    with closing(http.client.HTTPConnection(HOST, port, timeout=5)) as conn:
        conn.request("GET", "/_synapse/metrics")
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Synapse metrics unavailable")
        return parse_sync_stats(response)


def seed(port, clients):
    def request(method, path, body, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        with closing(http.client.HTTPConnection(HOST, port, timeout=15)) as conn:
            conn.request(method, "/_matrix/client/v3/" + path,
                         json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Fixture request failed: HTTP {response.status}")
            return json.load(response)

    members = {}
    accounts = {}
    for name in ["writer", *clients]:
        password = secrets.token_hex(18)
        signup = request("POST", "register", dict(username=name, password=password,
                                                 auth={"type": "m.login.dummy"}))
        members[signup["user_id"]] = signup["access_token"]

        def progress(token=signup["access_token"]):
            devices = request("GET", "devices", None, token)["devices"]
            return {d["device_id"] for d in devices}, sync_stats(port).initial

        accounts[name] = dict(username=name, password=password, progress=progress,
                              sync_stats=lambda: sync_stats(port),
                              homeserver=f"http://{HOST}:{port}")
    writer, *readers = members
    for name in reversed(ROOMS):
        room = request("POST", "createRoom", dict(name=name, invite=readers,
                                                  preset="private_chat"), members[writer])
        path = "rooms/" + quote(room["room_id"], safe="") + "/"
        for reader in readers:
            request("POST", path + "join", {}, members[reader])
        expected = []
        for i in range(MESSAGES):
            body = f"{name} sample {i:03d}: The quick brown fox jumps over the lazy dog."
            expected.append(body)
            request("PUT", path + f"send/m.room.message/{name}{i}",
                    dict(msgtype="m.text", body=body), members[writer])
        for reader in readers:
            events = request("GET", path + "messages?dir=b&limit=100", None, members[reader])
            texts = [e["content"]["body"] for e in events["chunk"] if e["type"] == "m.room.message"]
            if texts != expected[::-1]:
                raise RuntimeError("Seeded room history mismatch")
    del accounts["writer"]
    return accounts


@contextmanager
def synapse(directory, clients, process):
    # Reuse the integration test's listener ownership check before sending credentials.
    listening = runpy.run_path(str(Path(__file__).with_name("test-synapse.py")))["listening"]
    directory.mkdir()
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port = probe.getsockname()[1]
        config = {
            "server_name": "atrium.test", "report_stats": False, "enable_metrics": True,
            "trusted_key_servers": [], "federation_domain_whitelist": [],
            "enable_registration": True, "enable_registration_without_verification": True,
            "macaroon_secret_key": secrets.token_hex(32),
            "signing_key_path": "server.signing.key",
            "database": {"name": "sqlite3", "args": {"database": "server.db"}},
            "listeners": [{"port": port, "bind_addresses": [HOST], "tls": False,
                           "type": "http", "resources": [{"names": ["client", "metrics"]}]}],
            "rc_login": {k: {"per_second": 1000, "burst_count": 1000}
                         for k in ("address", "account")},
            "rc_joins": {"local": {"per_second": 1000, "burst_count": 1000}},
            "rc_invites": {"per_user": {"per_second": 1000, "burst_count": 1000}},
            **{k: {"per_second": 1000, "burst_count": 1000}
               for k in ("rc_registration", "rc_message")},
        }
        (directory / "homeserver.yaml").write_text(json.dumps(config))
        cmd = ["synapse_homeserver", "-c", "homeserver.yaml"]
        sp.run([*cmd, "--generate-keys"], cwd=directory, check=True, timeout=60,
               stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    with process(cmd, cwd=directory) as server:
        deadline = time.monotonic() + 60
        while not listening(server, port):
            if server.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Synapse startup failed")
            time.sleep(.1)
        yield seed(port, clients)
