#!/usr/bin/env python3
"""Exercise the native libsecret client against a private scripted D-Bus service (Jeepney)."""

from pathlib import Path
import runpy
import secrets
import subprocess
import tempfile
import time

from jeepney import (DBusAddress, HeaderFields, MessageType, message_bus, new_error,
                     new_method_return, new_signal)
from jeepney.io.blocking import open_dbus_connection

BUS = runpy.run_path(str(Path(__file__).with_name("test-keyring.py")))
SERVICE = "org.freedesktop.secrets"
ROOT = "/org/freedesktop/secrets"
ITEM = ROOT + "/collection/login/1"
PROMPT = ROOT + "/prompt/1"
SESSION = ROOT + "/session/1"


def serve(conn, proc, action):
    locked = action in ("locked", "hold")
    prompts = 0
    deadline = time.monotonic() + 10
    while proc.poll() is None and time.monotonic() < deadline:
        try:
            call = conn.receive(timeout=0.1)
        except TimeoutError:
            continue
        if call.header.message_type != MessageType.method_call:
            continue
        method = call.header.fields[HeaderFields.member]
        path = call.header.fields[HeaderFields.path]
        if method == "GetAll":
            props = {"Locked": ("b", locked)} if path == ITEM else {"Collections": ("ao", [])}
            conn.send(new_method_return(call, "a{sv}", (props,)))
        elif method == "OpenSession":
            if call.body[0] != "plain":
                conn.send(new_error(call, "org.freedesktop.DBus.Error.NotSupported"))
            else:
                conn.send(new_method_return(call, "vo", (("s", ""), SESSION)))
        elif method == "SearchItems":
            matches = ([], [ITEM]) if locked else ([ITEM], [])
            # A missing legacy item must not mask a denied primary or a
            # dismissed deletion. An unsafe fallback would return no session.
            if action == "dismiss-create" or call.body[0]["service"].endswith(".dev.crimson.matrix"):
                matches = ([], [])
            conn.send(new_method_return(call, "aoao", matches))
        elif method == "Unlock":
            paths, = call.body
            result = ([], PROMPT) if locked and paths else (paths, "/")
            conn.send(new_method_return(call, "aoo", result))
        elif method == "CreateItem" and action == "dismiss-create":
            conn.send(new_method_return(call, "oo", ("/", PROMPT)))
        elif method == "Delete" and path == ITEM and action == "dismiss-delete":
            conn.send(new_method_return(call, "o", (PROMPT,)))
        elif method == "Prompt" and path == PROMPT:
            conn.send(new_method_return(call))
            if action == "hold":
                return
            address = DBusAddress(PROMPT, interface="org.freedesktop.Secret.Prompt")
            result = ("ao", []) if locked else ("s", "")
            if action == "dismiss-create":
                result = ("o", "/")
            response = new_signal(address, "Completed", "bv", (True, result))
            response.header.fields[HeaderFields.destination] = call.header.fields[HeaderFields.sender]
            conn.send(response)
            prompts += 1
        elif method == "GetSecrets" and locked:
            conn.send(new_method_return(call, "a{o(oayays)}", ({},)))
        elif method == "SetSecret" and path == ITEM and action == "interrupted":
            # Disconnect before acknowledging the update, leaving its
            # outcome unknown. The native call must fail without retrying.
            return
        else:
            raise RuntimeError(f"Unexpected Secret Service call: {method}")
    if action == "interrupted" or not prompts:
        raise RuntimeError("Probe missed the requested failure")


def outstanding_prompt(tmp):
    # Hold a real Unlock prompt indefinitely. The live window must still
    # consume keyboard input and quit without a service response.
    desktop = runpy.run_path(str(Path(__file__).with_name("test-desktop.py")))
    binary = Path(tmp) / "atrium"
    subprocess.run(["blood", "--frozen", "build", "--dev", "atrium.main", "-o", binary],
                   cwd=Path(__file__).resolve().parents[1], check=True)
    with BUS["private_bus"](tmp) as env, desktop["display"](env) as private:
        with open_dbus_connection(private["DBUS_SESSION_BUS_ADDRESS"]) as conn:
            if conn.send_and_get_reply(message_bus.RequestName(SERVICE), timeout=3).body != (1,):
                raise RuntimeError("Could not claim private Secret Service")
            with desktop["launch"](binary, private) as app:
                serve(conn, app.process, "hold")
                app.x("key", "ctrl+q")
                if app.process.wait(timeout=3):
                    raise RuntimeError("Quit failed with outstanding unlock prompt")


def main():
    with tempfile.TemporaryDirectory(prefix="atrium-secret-bus-") as tmp:
        client = Path(tmp) / "probe"
        BUS["build"](client)
        with BUS["private_bus"](tmp) as env:
            for action in ("dismiss-create", "dismiss-delete", "locked", "interrupted"):
                with BUS["daemon"]([client, action], cwd=tmp, env=env, stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL) as proc:
                    with open_dbus_connection(env["DBUS_SESSION_BUS_ADDRESS"]) as conn:
                        result = conn.send_and_get_reply(message_bus.RequestName(SERVICE), timeout=3)
                        if result.body != (1,):
                            raise RuntimeError("Could not claim private Secret Service")
                        proc.stdin.write(secrets.token_hex(16).encode())
                        proc.stdin.close()
                        serve(conn, proc, action)
                    if proc.wait(timeout=5):
                        raise RuntimeError(f"{action} probe failed ({proc.returncode})")
    with tempfile.TemporaryDirectory(prefix="atrium-prompt-") as tmp:
        outstanding_prompt(tmp)
    print("Secret Service: dismissed prompts, interrupted writes and responsive quit during unlock")


if __name__ == "__main__":
    main()
