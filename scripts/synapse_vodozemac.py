"""Ephemeral device fixture for --vodozemac. No key material leaves
memory except via Matrix and the private comparison pipe.
"""

from base64 import b64encode
from hashlib import sha256
import json
import os
import secrets
import sys
import time
from urllib.parse import urlencode

import vodozemac as v

OLM = "m.olm.v1.curve25519-aes-sha2"
MEGOLM = "m.megolm.v1.aes-sha2"
ENCRYPTED = "m.room.encrypted"
MESSAGE = "m.room.message"
STICKER = "m.sticker"


def check(ok, stage):
    if not ok:
        sys.exit(f"Encrypted interop failed: {stage}.")


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def device_keys(user, device, record):
    check(record["user_id"] == user and record["device_id"] == device, "signed device identity")
    ed = record["keys"][f"ed25519:{device}"]
    curve = record["keys"][f"curve25519:{device}"]
    signature = record.pop("signatures")[user][f"ed25519:{device}"]
    record.pop("unsigned", None)
    v.Ed25519PublicKey.from_base64(ed).verify_signature(
        canonical(record), v.Ed25519Signature.from_base64(signature))
    return ed, curve


class Device:
    def __init__(self, request, login, alice):
        self.request = request
        self.alice = alice
        self.user = login["user_id"]
        self.device = login["device_id"]
        self.account = v.Account()
        self.curve = self.account.curve25519_key.to_base64()
        self.ed = self.account.ed25519_key.to_base64()
        self.inbound = None
        self.outbound = v.GroupSession()
        self.account.generate_one_time_keys(1)
        self.request("POST", "/keys/upload", {
            "device_keys": self.signed({
                "user_id": self.user, "device_id": self.device,
                "algorithms": [OLM, MEGOLM],
                "keys": {f"ed25519:{self.device}": self.ed,
                         f"curve25519:{self.device}": self.curve},
            }),
            "one_time_keys": {
                f"signed_curve25519:{kid}": self.signed({"key": key.to_base64()})
                for kid, key in self.account.one_time_keys.items()
            },
        })
        self.account.mark_keys_as_published()

    def signed(self, data):
        signature = self.account.sign(canonical(data)).to_base64()
        return {**data, "signatures": {self.user: {f"ed25519:{self.device}": signature}}}

    def room_state(self):
        return [{"type": "m.room.encryption", "state_key": "",
                 "content": {"algorithm": MEGOLM}}]

    def receive_key(self, room, event):
        # The only other device in this fresh homeserver is the worker.
        records = self.request("POST", "/keys/query", {"device_keys": {self.alice: []}})
        devices = records["device_keys"][self.alice]
        check(len(devices) == 1, "worker device count")
        device, record = next(iter(devices.items()))
        ed, curve = device_keys(self.alice, device, record)
        self.worker = device, ed, curve

        envelope = event["content"]
        check(event["sender"] == self.alice and envelope["algorithm"] == OLM
              and envelope["sender_key"] == curve, "Olm sender")
        encrypted = envelope["ciphertext"][self.curve]
        check(encrypted["type"] == 0 and self.inbound is None, "initial Olm message")
        session, plaintext = self.account.create_inbound_session(
            v.Curve25519PublicKey.from_base64(curve), v.PreKeyMessage.from_base64(encrypted["body"]))
        payload = json.loads(plaintext)
        check(payload["sender"] == self.alice and payload["sender_device"] == device
              and payload["keys"]["ed25519"] == ed and payload["recipient"] == self.user
              and payload["recipient_keys"]["ed25519"] == self.ed
              and payload["type"] == "m.room_key", "Olm payload")
        key = payload["content"]
        check(key["room_id"] == room and key["algorithm"] == MEGOLM, "room key")
        self.inbound = v.InboundGroupSession(v.SessionKey(key["session_key"]))
        check(self.inbound.session_id == key["session_id"], "inbound session")
        self.sender_key = curve

        # Respond on the same Olm session, with Bob's separate outbound group.
        kind, body = session.encrypt(canonical({
            "sender": self.user, "sender_device": self.device, "keys": {"ed25519": self.ed},
            "recipient": self.alice, "recipient_keys": {"ed25519": ed}, "type": "m.room_key",
            "content": {"algorithm": MEGOLM, "room_id": room,
                        "session_id": self.outbound.session_id,
                        "session_key": self.outbound.session_key.to_base64()},
        })).to_parts()
        self.request("PUT", f"/sendToDevice/{ENCRYPTED}/share", {
            "messages": {self.alice: {device: {
                "algorithm": OLM, "sender_key": self.curve,
                "ciphertext": {curve: {"type": kind, "body": b64encode(body).decode().rstrip("=")}},
            }}},
        })

    def encrypt(self, room, kind, content):
        inner = content.copy()
        relation = inner.pop("m.relates_to", None)
        message = self.outbound.encrypt(canonical({
            "room_id": room, "type": kind, "content": inner,
        }))
        outer = {"algorithm": MEGOLM, "session_id": self.outbound.session_id,
                 "sender_key": self.curve, "device_id": self.device,
                 "ciphertext": message.to_base64()}
        if relation:
            outer["m.relates_to"] = relation
        return ENCRYPTED, outer

    def decode(self, room, event):
        check(event["type"] not in (MESSAGE, STICKER), "unexpected unencrypted worker message")
        if event["type"] != ENCRYPTED:
            return event  # Membership and reactions remain visible to the server.
        outer = event["content"]
        check(self.inbound is not None and outer["algorithm"] == MEGOLM
              and outer["sender_key"] == self.sender_key
              and outer["session_id"] == self.inbound.session_id
              and not {"body", "m.new_content", "url", "info"}.intersection(outer), "Megolm envelope")
        message = v.MegolmMessage.from_base64(outer["ciphertext"])
        inner = json.loads(self.inbound.decrypt(message).plaintext)
        check(inner["room_id"] == room and inner["type"] in (MESSAGE, STICKER), "decrypted room event")
        content = inner["content"]
        if "m.relates_to" in outer:
            content["m.relates_to"] = outer["m.relates_to"]
        return {**event, "type": inner["type"], "content": content}


    def compare(self, request, login, root, running):
        """Matrix v1.20 to-device SAS, initiated by Alice's second device."""
        tablet = Device(request, login, self.alice)
        user = self.alice
        worker, ed, curve = self.worker
        check(tablet.user == user and tablet.device != worker, "comparison participants")

        def check_devices():
            records = request("POST", "/keys/query", {"device_keys": {user: []}})
            devices = records["device_keys"][user]
            check(not records.get("failures") and set(devices) == {worker, tablet.device},
                  "comparison devices")
            for device, signing, identity in (self.worker, (tablet.device, tablet.ed, tablet.curve)):
                check(device_keys(user, device, devices[device]) == (signing, identity),
                      "comparison device evidence")

        txn = secrets.token_hex(16)
        prefix = "m.key.verification."

        def send(kind, **fields):
            content = {"transaction_id": txn, **fields}
            request("PUT", f"/sendToDevice/{prefix}{kind}/{secrets.token_hex(16)}",
                    {"messages": {user: {worker: content}}})
            return content

        since = request("GET", "/sync")["next_batch"]

        def receive(kind):
            nonlocal since
            while True:
                running()
                batch = request("GET", "/sync?" + urlencode({"since": since, "timeout": 500}))
                since = batch["next_batch"]
                events = [e for e in batch.get("to_device", {}).get("events", [])
                          if e["type"].startswith(prefix)]
                if events:
                    check(len(events) == 1 and events[0]["type"] == prefix + kind
                          and events[0]["sender"] == user
                          and events[0]["content"]["transaction_id"] == txn, f"SAS {kind}")
                    return events[0]["content"]

        check_devices()
        send("request", from_device=tablet.device, methods=["m.sas.v1"],
             timestamp=time.time_ns() // 1_000_000)
        ready = receive("ready")
        check(ready["from_device"] == worker and "m.sas.v1" in ready["methods"], "SAS ready")
        dh = "curve25519-hkdf-sha256"
        mac = "hkdf-hmac-sha256.v2"
        start = send("start", from_device=tablet.device, method="m.sas.v1",
                     hashes=["sha256"], key_agreement_protocols=[dh],
                     message_authentication_codes=[mac], short_authentication_string=["decimal", "emoji"])
        accepted = receive("accept")
        check(accepted["hash"] == "sha256" and accepted["key_agreement_protocol"] == dh
              and accepted["message_authentication_code"] == mac
              and set(accepted["short_authentication_string"]) == {"decimal", "emoji"}, "SAS methods")
        sas = v.Sas()
        public = sas.public_key.to_base64()
        send("key", key=public)
        remote = receive("key")["key"]
        digest = sha256(remote.encode() + canonical(start)).digest()
        check(accepted["commitment"] == b64encode(digest).decode().rstrip("="), "SAS commitment")
        session = sas.diffie_hellman(v.Curve25519PublicKey.from_base64(remote))
        display = session.bytes(f"MATRIX_KEY_VERIFICATION_SAS|{user}|{tablet.device}|{public}|"
                                f"{user}|{worker}|{remote}|{txn}")
        data = canonical({"txn": txn, "worker": worker, "device": tablet.device,
                          "ed": tablet.ed, "curve": tablet.curve,
                          "numbers": list(display.decimals), "emojis": list(display.emoji_indices)})
        os.mkfifo(root / "display", 0o600)
        with open(root / "display", "r+b", buffering=0) as pipe:
            check(len(data) < 1024 and pipe.write(data) == len(data), "display pipe")
            (root / "display-ready").touch(exist_ok=False)
            # Atrium confirms only after comparing both displays. Wait for
            # its authenticated confirmation before confirming here.
            proof = receive("mac")

        info = f"MATRIX_KEY_VERIFICATION_MAC{user}{worker}{user}{tablet.device}{txn}"
        kid = f"ed25519:{worker}"
        check(set(proof["mac"]) == {kid}, "SAS worker key")
        session.verify_mac(kid, info + "KEY_IDS", proof["keys"])
        session.verify_mac(ed, info + kid, proof["mac"][kid])
        check_devices()
        info = f"MATRIX_KEY_VERIFICATION_MAC{user}{tablet.device}{user}{worker}{txn}"
        kid = f"ed25519:{tablet.device}"
        send("mac", keys=session.calculate_mac(kid, info + "KEY_IDS"),
             mac={kid: session.calculate_mac(tablet.ed, info + kid)})
        receive("done")
        check_devices()
        send("done")
