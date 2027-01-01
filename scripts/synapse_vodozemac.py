"""Ephemeral two-device fixture for --vodozemac. No key material leaves
memory except via Matrix device-key upload and encrypted CS API messages.
"""

from base64 import b64encode
import json
import sys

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
    # This fixture only signs strings, objects and lists.
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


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
        check(record["user_id"] == self.alice and record["device_id"] == device, "worker identity")
        ed = record["keys"][f"ed25519:{device}"]
        curve = record["keys"][f"curve25519:{device}"]
        signature = record.pop("signatures")[self.alice][f"ed25519:{device}"]
        record.pop("unsigned", None)
        v.Ed25519PublicKey.from_base64(ed).verify_signature(
            canonical(record), v.Ed25519Signature.from_base64(signature))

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
