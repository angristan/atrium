"""Independent Matrix client for test-synapse.py --interop (stdlib only)."""

from contextlib import closing
import http.client
import json
import secrets
import subprocess
import sys
import time
from urllib.parse import quote, urlencode

ALICE = "@alice:atrium.test"
BOB = "@bob:atrium.test"
MESSAGE = "m.room.message"


def require(condition, stage):
    if not condition:
        sys.exit(f"Interop failed: {stage}.")


class Peer:
    def __init__(self, port, password, device):
        self.port = port
        self.token = None
        self.since = None
        self.events = []
        self.reply = None
        login = self.request("POST", "/login", {
            "type": "m.login.password",
            "identifier": {"type": "m.id.user", "user": "bob"},
            "password": password,
        })
        require(login["user_id"] == BOB, "peer identity")
        self.token = login["access_token"]
        self.crypto = device(self.request, login, ALICE) if device else None
        self.room = self.request("POST", "/createRoom", {
            "preset": "private_chat", "name": "Interop", "invite": [ALICE],
            "initial_state": self.crypto.room_state() if self.crypto else [],
        })["room_id"]

    def request(self, method, path, body=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)) as conn:
            conn.request(method, "/_matrix/client/v3" + path,
                         json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            require(response.status == 200, f"peer HTTP {response.status}")
            return json.load(response)

    def sync(self):
        params = {"timeout": 500}
        if self.since:
            params["since"] = self.since
        data = self.request("GET", "/sync?" + urlencode(params))
        initial = self.since is None
        self.since = data["next_batch"]
        if initial:
            return  # The seeded history precedes the worker login.
        timeline = data.get("rooms", {}).get("join", {}).get(self.room, {}).get("timeline", {})
        require(not timeline.get("limited"), "peer timeline gap")
        if self.crypto:
            for event in data.get("to_device", {}).get("events", []):
                if event["type"] == "m.room.encrypted":
                    self.crypto.receive_key(self.room, event)
        for event in timeline.get("events", []):
            if event["sender"] == ALICE:
                self.events.append(self.crypto.decode(self.room, event) if self.crypto else event)

    def send(self, txn, content, kind=MESSAGE):
        if self.crypto and kind == MESSAGE:
            kind, content = self.crypto.encrypt(self.room, content)
        path = f"/rooms/{quote(self.room, safe='')}/send/{kind}/{txn}"
        return self.request("PUT", path, content)["event_id"]

    def respond(self, hello):
        self.root = self.send("root", text("peer original"))
        self.send("edit", {
            **text("* peer revised"), "m.new_content": text("peer revised"),
            "m.relates_to": {"rel_type": "m.replace", "event_id": self.root},
        })
        self.send("react", {"m.relates_to": {
            "rel_type": "m.annotation", "event_id": hello, "key": "🌱",
        }}, "m.reaction")

    def send_fallbacks(self):
        # Send before the thread reply, which triggers Alice's final actions.
        original = self.send("forecast", text("old forecast"))
        self.send("forecast-edit", {
            **text("* outer forecast"),
            "m.new_content": weather("Sunny **today** ☀"),
            "m.relates_to": {"rel_type": "m.replace", "event_id": original},
        })
        self.send("forecast-reply", {
            **weather(f"> <{BOB}> old forecast\n\nLiteral <b>reply</b>"),
            "m.relates_to": {"m.in_reply_to": {"event_id": original}},
            "url": "mxc://atrium.test/image", "filename": "image.png",
            "info": {"mimetype": "image/png", "thumbnail_url": "mxc://atrium.test/thumb"},
            "file": {"url": "mxc://atrium.test/file", "key": {"k": "fixture"},
                     "iv": "fixture", "hashes": {"sha256": "fixture"}},
        })
        hidden = self.send("hidden", {
            **weather("hidden forecast"),
            "formatted_body": "<span DATA-MX-SPOILER>hidden forecast</span>",
        })
        self.send("hidden-reply", {
            **weather("||hidden reply||"),
            "m.relates_to": {"m.in_reply_to": {"event_id": hidden}},
        })

    def respond_to_edit(self):
        self.send_fallbacks()
        self.reply = self.send("thread", {**text("peer reply"), "m.relates_to": {
            "rel_type": "m.thread", "event_id": self.root, "is_falling_back": True,
            "m.in_reply_to": {"event_id": self.root},
        }})

    def verify(self, hello):
        require(any(e["type"] == "m.room.member" and e["state_key"] == ALICE
                    and e["content"]["membership"] == "join" for e in self.events), "join")
        events = [e for e in self.events if e["type"] in (MESSAGE, "m.reaction")]
        require(len(events) == 4 and len({e["event_id"] for e in events}) == 4,
                "worker event count")
        original, edit, reaction, reply = events
        require(original["event_id"] == hello and original["content"]["msgtype"] == "m.text"
                and original["content"]["m.mentions"] == {},
                "original message")
        content = edit["content"]
        require(edit["type"] == MESSAGE and content["body"] == f"* worker revised {BOB}"
                and content["m.new_content"]["body"] == f"worker revised {BOB}"
                and content["m.mentions"] == {"user_ids": [BOB]}
                and content["m.new_content"]["m.mentions"] == {"user_ids": [BOB]}
                and content["m.new_content"]["msgtype"] == "m.text"
                and content["m.relates_to"] == {"rel_type": "m.replace", "event_id": hello},
                "edit")
        require(reaction["type"] == "m.reaction" and reaction["content"]["m.relates_to"] == {
            "rel_type": "m.annotation", "event_id": self.root, "key": "👍",
        }, "reaction")
        require(reply["type"] == MESSAGE and reply["content"]["body"] == "worker reply"
                and reply["content"]["m.mentions"] == {"user_ids": [BOB]}
                and reply["content"]["m.relates_to"] == {
                    "rel_type": "m.thread", "event_id": self.root, "is_falling_back": False,
                    "m.in_reply_to": {"event_id": self.reply},
                }, "thread reply")


def text(body):
    return {"msgtype": "m.text", "body": body}


def weather(body):
    return {"msgtype": "org.example.weather", "body": body,
            "format": "org.matrix.custom.html",
            "formatted_body": "<b>misleading</b><img src='mxc://atrium.test/image'>"}


def running(client, deadline):
    if client.poll() is not None:
        fail_client(client.stdout.read())
    require(time.monotonic() < deadline, "worker timeout")


def fail_client(output):
    stage = "startup"
    for marker in output.splitlines():
        if marker in (b"login", b"unlock", b"commit", b"invite", b"join",
                      b"exchange", b"relations", b"thread", b"sync-echoes", b"live-history",
                      b"restore", b"cache", b"restart", b"resume", b"replay", b"logout"):
            stage = marker.decode()
    sys.exit(f"Interop worker failed during {stage}.")


def exchange(directory, binary, port, homeserver, register, device):
    client = None
    try:
        with homeserver():
            alice, bob = secrets.token_hex(24), secrets.token_hex(24)
            register(port, "alice", alice)
            register(port, "bob", bob)
            peer = Peer(port, bob, device)
            # Exceed the worker filter (25) before Alice joins.
            if not device:
                for i in range(26):
                    peer.send(f"history{i}", text(f"history {i}"))
            peer.sync()
            root = directory / "interop-worker"
            root.mkdir(mode=0o700)
            client = subprocess.Popen(
                [binary], cwd=root,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
            with client.stdin:
                mode = "encrypted" if device else "plain"
                client.stdin.write(f"{port}\n{alice}\n{peer.room}\n{mode}".encode())
            deadline = time.monotonic() + 100
            hello = None
            while not (root / "closed").exists():
                running(client, deadline)
                peer.sync()
                if not hello:
                    for event in peer.events:
                        if event["type"] == MESSAGE and event["content"]["body"] == "worker original":
                            hello = event["event_id"]
                            peer.respond(hello)
                            break
                # The root must already be visible before the thread reply arrives.
                if hello and not peer.reply and any(
                    e["content"].get("m.relates_to", {}).get("rel_type") == "m.replace"
                    for e in peer.events
                ):
                    peer.respond_to_edit()
            peer.sync()
            peer.verify(hello)

        # The server process has exited. Do not start another until a new
        # MatrixWorker has returned the cached timeline and sync position.
        (root / "offline").touch(exist_ok=False)
        while not (root / "restored").exists():
            running(client, deadline)
            time.sleep(0.05)
        with homeserver():
            event_id = peer.send("resume", text("after restart"))
            with (root / "event").open("x") as event:
                event.write(event_id)
            (root / "online").touch(exist_ok=False)
            client.wait(timeout=90)
            output = client.stdout.read()
            if client.returncode or not output.endswith(b"passed\n"):
                fail_client(output)
            peer.request("POST", "/logout", {})
    finally:
        if client is not None:
            if client.poll() is None:
                client.kill()
            client.wait()
            client.stdout.close()
