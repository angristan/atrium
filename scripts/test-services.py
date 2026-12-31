#!/usr/bin/env python3
"""Check the real Linux desktop bindings against private D-Bus peers and X11."""

import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time

from jeepney import (DBusAddress, HeaderFields, MessageType, message_bus, new_error,
                     new_method_return, new_signal)
from jeepney.io.blocking import open_dbus_connection

ROOT = Path(__file__).resolve().parents[1]
BUS = runpy.run_path(str(ROOT / "scripts/test-keyring.py"))
PORTAL = "org.freedesktop.portal.Desktop"
NOTIFY = "org.freedesktop.Notifications"


def check(ok, label):
    if not ok:
        raise RuntimeError(f"Desktop integration: {label}")


def respond(conn, call, code, urls):
    token = call.body[-1]["handle_token"][1]
    sender = call.header.fields[HeaderFields.sender]
    path = "/org/freedesktop/portal/desktop/request/" + sender[1:].replace(".", "_") + "/" + token
    conn.send(new_method_return(call, "o", (path,)))
    request = DBusAddress(path, interface="org.freedesktop.portal.Request")
    values = {} if urls is None else {"uris": ("as", urls)}
    response = new_signal(request, "Response", "ua{sv}", (code, values))
    response.header.fields[HeaderFields.destination] = sender
    conn.send(response)


def desktop(conn, proc, directory):
    choices = iter([
        ("OpenFile", 0, ["file:///tmp/test%20image.png"]),
        ("OpenFile", 0, ["file:///tmp/one", "file:///tmp/r%C3%A9sum%C3%A9.pdf"]),
        ("SaveFile", 0, ["file:///tmp/photo.png"]),
        ("OpenFile", 1, None),  # user cancellation
        ("OpenFile", 0, ["file://other/tmp/remote"]),
        ("OpenFile", 0, ["https://example.org/"]),
        ("OpenFile", 0, ["file:///tmp/a", "file:///tmp/b"]),
        ("OpenDirectory", 0, None),
        ("OpenURI", 0, None),
    ])
    notifications = 0
    count = 0
    deadline = time.monotonic() + 15
    while proc.poll() is None and time.monotonic() < deadline:
        try:
            call = conn.receive(timeout=0.25)
        except TimeoutError:
            continue
        if call.header.message_type != MessageType.method_call:
            continue
        name = call.header.fields[HeaderFields.member]
        interface = call.header.fields[HeaderFields.interface]
        args = call.body
        if name == "Notify":
            check(interface == NOTIFY and args[0] == "Atrium" and args[3] == "Test room", "heading")
            check(args[4] == "Robin: cats &amp; &lt;b&gt;dogs&lt;/b&gt;", "escaped message")
            check(args[6]["desktop-entry"] == ("s", "atrium"), "desktop entry")
            conn.send(new_method_return(call, "u", (123,)))
            notifications += 1
        elif interface == "org.freedesktop.DBus.Properties":
            if name == "Get":
                conn.send(new_method_return(call, "v", (("u", 4),)))
            elif name == "GetAll":
                conn.send(new_method_return(call, "a{sv}", ({"version": ("u", 4)},)))
            else:
                raise RuntimeError("Unexpected portal property operation")
        elif interface in ("org.freedesktop.portal.FileChooser", "org.freedesktop.portal.OpenURI"):
            expected, code, urls = next(choices)
            check(name == expected, f"expected {expected}, received {name}")
            options = args[-1]
            if count == 0:
                globs = options["filters"][1][0][1]
                check(args[1] == "Choose Profile Avatar" and (0, "*.png") in globs, "image filter")
            elif count == 1:
                check(options["multiple"] == ("b", True), "multi-selection")
            elif name == "SaveFile":
                check(options["current_name"] == ("s", "photo.png"), "suggested name")
            elif name == "OpenDirectory":
                with args[1] as fd:
                    check(os.path.samefile(fd.fileno(), directory / "image.png"), "revealed file")
            elif name == "OpenURI":
                check(args[1] == "https://example.org/a%20b", "browser URL")
            respond(conn, call, code, urls)
            count += 1
        else:
            conn.send(new_error(call, "org.freedesktop.DBus.Error.UnknownMethod"))
            raise RuntimeError(f"Unexpected desktop method: {interface}.{name}")
    check(proc.wait(timeout=2) == 0, f"probe failed after {count} portal requests ({proc.returncode})")
    check(next(choices, None) is None and notifications == 1,
          f"incomplete service exchange ({count} requests, {notifications} alerts)")


def clipboard(client):
    with BUS["daemon"](["xclip", "-selection", "clipboard", "-target", "image/png",
                        "-quiet", "-in", "image.png"]) as owner:
        deadline = time.monotonic() + 5
        while owner.poll() is None and time.monotonic() < deadline:
            ready = subprocess.run(["xclip", "-selection", "clipboard", "-out", "-target", "TARGETS"],
                                   capture_output=True, timeout=2)
            if b"image/png" in ready.stdout:
                subprocess.run([client, "clipboard"], check=True, timeout=5)
                return
            time.sleep(0.05)
        raise RuntimeError("X11 clipboard owner did not start")


def main():
    with tempfile.TemporaryDirectory(prefix="atrium-services-") as tmp:
        directory = Path(tmp).resolve()
        client = directory / "probe"
        subprocess.run(["blood", "--frozen", "build", "--dev", "atrium.services.main", "-o", client],
                       cwd=ROOT, check=True)
        (directory / "image.png").write_bytes((ROOT / "assets/Atrium-1024.png").read_bytes())
        with BUS["private_bus"](tmp) as env:
            with open_dbus_connection(env["DBUS_SESSION_BUS_ADDRESS"], enable_fds=True) as conn:
                for name in (PORTAL, NOTIFY):
                    result = conn.send_and_get_reply(message_bus.RequestName(name), timeout=3)
                    check(result.body == (1,), "could not claim private service")
                with BUS["daemon"]([client], cwd=directory, env=env) as proc:
                    desktop(conn, proc, directory)
            subprocess.run(["xvfb-run", "-a", sys.executable, "-PB", __file__, "--clipboard", client],
                           cwd=directory, env=env, check=True, timeout=15)
    print("Portal: file filters, paths, cancellation, save, reveal and browser; alerts; X11 PNG paste")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--clipboard":
        clipboard(Path(sys.argv[2]))
    else:
        main()
