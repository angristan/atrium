"""Independent Matrix client for test-synapse.py --interop (stdlib only)."""

from base64 import b64decode, b64encode
from contextlib import closing
import hashlib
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
STICKER = "m.sticker"
STICKER_INFO = {"mimetype": "image/png", "w": 1, "h": 1, "size": 68}


def require(condition, stage):
    if not condition:
        sys.exit(f"Interop failed: {stage}.")


def unpadded(data):
    return b64encode(data).decode("ascii").rstrip("=")


class Client:
    def __init__(self, port, user, password):
        self.port = port
        self.token = None
        self.login = self.request("POST", "/login", {
            "type": "m.login.password",
            "identifier": {"type": "m.id.user", "user": user},
            "password": password,
        })
        require(self.login["user_id"] == f"@{user}:atrium.test", "peer identity")
        self.token = self.login["access_token"]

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


class Peer(Client):
    def __init__(self, port, password, device):
        super().__init__(port, "bob", password)
        self.since = None
        self.events = []
        self.reply = None
        self.crypto = device(self.request, self.login, ALICE) if device else None
        self.room = self.request("POST", "/createRoom", {
            "preset": "private_chat", "name": "Interop", "invite": [ALICE],
            "initial_state": self.crypto.room_state() if self.crypto else [],
        })["room_id"]

        self.peer_url = self.upload_sticker()
        self.worker_url = self.upload_sticker()
        require(self.peer_url != self.worker_url, "distinct sticker uploads")

        # Opaque test bytes stand in for ciphertext in encrypted rooms.
        self.files = []
        self.urls = []
        for n in (1, 2, 3):
            data = bytes([n]) * n
            url = self.upload(data, "application/octet-stream")
            content = {"msgtype": "m.file", "body": f"version {n}", "filename": f"report-{n}.bin",
                       "info": {"mimetype": "application/octet-stream", "size": n}}
            if self.crypto:
                content["file"] = {
                    "url": url, "v": "v2", "iv": unpadded(bytes([n]) * 8 + bytes(8)),
                    "key": {"kty": "oct", "alg": "A256CTR", "ext": True,
                            "key_ops": ["encrypt", "decrypt"], "k": unpadded(bytes([n]) * 32)},
                    "hashes": {"sha256": unpadded(hashlib.sha256(data).digest())},
                }
            else:
                content["url"] = url
            self.files.append(content)
            self.urls.append(url)
        require(len(set(self.urls)) == 3, "distinct file uploads")

    def replace_file(self, txn, target, content, outer):
        # The outer fallback deliberately points at a different file.
        self.send(txn, {
            **outer, "body": "* fallback", "filename": "fallback.bin",
            "m.new_content": content,
            "m.relates_to": {"rel_type": "m.replace", "event_id": target},
        })

    def upload_sticker(self):
        # A one-pixel PNG. Upload twice so reusing the other sender's URL fails.
        png = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        return self.upload(png, "image/png")

    def upload(self, data, mime):
        with closing(http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)) as conn:
            conn.request("POST", "/_matrix/media/v3/upload", data,
                         {"Content-Type": mime, "Authorization": f"Bearer {self.token}"})
            response = conn.getresponse()
            require(response.status == 200, "media upload")
            url = json.load(response)["content_uri"]
            require(url.startswith("mxc://atrium.test/"), "media MXC")
            return url

    def sync(self):
        # Include the whole burst of edits and replies between peer syncs.
        params = {"timeout": 500, "filter": json.dumps({"room": {"timeline": {"limit": 25}}})}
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
        if self.crypto and kind in (MESSAGE, STICKER):
            kind, content = self.crypto.encrypt(self.room, kind, content)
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

    def respond_to_edit(self, root):
        self.file_id = self.send("file", self.files[0])
        self.replace_file("file-edit", self.file_id, self.files[1], self.files[2])
        missing = self.send("missing", self.files[0])
        with (root / "file-ids").open("x") as ids:
            ids.write(f"{self.file_id}\n{missing}")
        self.replace_file("missing-edit", missing, {"msgtype": "m.file", "body": "missing source"}, self.files[2])
        self.send_fallbacks()
        self.send("sticker", {
            "body": "雪 <b>flocon</b> ❄️", "url": self.peer_url, "info": STICKER_INFO,
        }, STICKER)
        self.reply = self.send("thread", {**text("peer reply"), "m.relates_to": {
            "rel_type": "m.thread", "event_id": self.root, "is_falling_back": True,
            "m.in_reply_to": {"event_id": self.root},
        }})

    def verify(self, hello):
        require(any(e["type"] == "m.room.member" and e["state_key"] == ALICE
                    and e["content"]["membership"] == "join" for e in self.events), "join")
        events = [e for e in self.events if e["type"] in (MESSAGE, "m.reaction", STICKER)]
        require(len(events) == 5 and len({e["event_id"] for e in events}) == 5,
                "worker event count")
        # A queued sync holds reactions until the worker has checked for a
        # leave/rejoin. The durable reply and sticker keep their own order.
        original, edit = events[:2]
        reactions = [e for e in events[2:] if e["type"] == "m.reaction"]
        require(len(reactions) == 1, "worker reaction count")
        reaction = reactions[0]
        reply, sticker = [e for e in events[2:] if e["type"] != "m.reaction"]
        require(sticker["type"] == STICKER and sticker["content"] == {
            "body": "Café **bonjour** 🦊", "url": self.worker_url,
            "info": STICKER_INFO, "m.mentions": {},
        }, "worker sticker")
        require(original["type"] == MESSAGE and original["event_id"] == hello
                and original["content"]["msgtype"] == "m.text"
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
        require(reaction["content"]["m.relates_to"] == {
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
                      b"invite-device", b"approve", b"display", b"confirm", b"verified",
                      b"media", b"restore", b"cache", b"restart", b"resume", b"replay", b"logout"):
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
                fields = [str(port), alice, peer.room, mode, peer.peer_url, peer.worker_url, *peer.urls]
                client.stdin.write("\n".join(fields).encode())
            deadline = time.monotonic() + 100
            tablet = None
            hello = None
            while not (root / "closed").exists():
                running(client, deadline)
                peer.sync()
                if device and tablet is None and (root / "compare").exists():
                    tablet = Client(port, "alice", alice)
                    peer.crypto.compare(tablet.request, tablet.login, root, lambda: running(client, deadline))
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
                    peer.respond_to_edit(root)
            peer.sync()
            peer.verify(hello)
            if device:
                require(tablet is not None, "comparison completed")
                tablet.request("POST", "/logout", {})

        # The server process has exited. Do not start another until a new
        # MatrixWorker has returned the cached timeline and sync position.
        (root / "offline").touch(exist_ok=False)
        while not (root / "restored").exists():
            running(client, deadline)
            time.sleep(0.05)
        with homeserver():
            peer.replace_file("resume-file", peer.file_id, peer.files[2], peer.files[0])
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
