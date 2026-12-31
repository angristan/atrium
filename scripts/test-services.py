#!/usr/bin/env python3
"""Check the real Linux desktop bindings against private D-Bus peers and X11."""

import os
from pathlib import Path
import runpy
import select
import subprocess
import sys
import tempfile
import time

from jeepney import (DBusAddress, HeaderFields, MessageType, message_bus, new_error,
                     new_method_call, new_method_return, new_signal)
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


def desktop(conn, proc, directory, entry):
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
            check(args[2] == entry, "notification icon")
            check(args[6]["desktop-entry"] == ("s", entry), "desktop entry")
            conn.send(new_method_return(call, "u", (123,)))
            notifications += 1
        elif interface == NOTIFY and name == "CloseNotification":
            check(args == (123,), "shutdown dismissal")
            conn.send(new_method_return(call))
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


def alerts(client, env, directory):
    address = env["DBUS_SESSION_BUS_ADDRESS"]
    path = DBusAddress("/org/freedesktop/Notifications", interface=NOTIFY)
    with BUS["daemon"]([client, "alerts"], cwd=directory, env=env, stdin=subprocess.PIPE,
                       stdout=subprocess.PIPE) as proc:
        def reply():
            check(select.select([proc.stdout], [], [], 1)[0], "UI blocked by D-Bus")
            return proc.stdout.readline().strip().decode()

        def command(text):
            proc.stdin.write(text.encode())
            proc.stdin.flush()
            return reply()

        def method(conn, name):
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                call = conn.receive(timeout=2)
                if call.header.message_type == MessageType.method_call:
                    check(call.header.fields[HeaderFields.member] == name, f"expected {name}")
                    return call
            raise RuntimeError(f"Missing {name}")

        def accept(conn, call, number):
            conn.send(new_method_return(call, "u", (number,)))

        def close(conn, number):
            call = method(conn, "CloseNotification")
            check(call.body == (number,), "dismissed wrong notification")
            conn.send(new_method_return(call))

        def signal(conn, number, action="default"):
            conn.send(new_signal(path, "ActionInvoked", "us", (number, action)))

        def owner(conn):
            check(conn.send_and_get_reply(message_bus.RequestName(NOTIFY), timeout=2).body == (1,),
                  "could not claim private notification service")
            # Let the private client's name watcher observe the new owner.
            time.sleep(0.1)

        fd = int(reply())
        check(fd >= 0, "missing eventfd")

        def wake_count():
            info = Path(f"/proc/{proc.pid}/fdinfo/{fd}").read_text()
            return int(next(line.split()[1] for line in info.splitlines() if line.startswith("eventfd-count:")), 16)

        check(command("absent") == "ok", "missing daemon")
        time.sleep(0.1)
        with open_dbus_connection(address) as conn, open_dbus_connection(address) as stranger:
            owner(conn)
            command("silent")
            first = method(conn, "Notify")
            check(first.body[1] == 0 and first.body[4] == "Robin: silent", "first alert")
            check(first.body[5] == ["default", "Open"], "default action")
            check(first.body[6].get("suppress-sound") == ("b", True), "silent hint")
            check("local-1" not in repr(first.body), "local identifier escaped")
            # No reply until another UI action has completed.
            check(command("sound") == "ok", "replacement blocked on daemon")
            accept(conn, first, 123)
            second = method(conn, "Notify")
            check(second.body[1] == 123 and second.body[4] == "Robin: sound", "replacement")
            check("suppress-sound" not in second.body[6] and "sound-name" in second.body[6], "sound hint")
            accept(conn, second, 123)
            signal(stranger, 123)
            signal(conn, 123, "unexpected")
            signal(conn, 0)
            signal(conn, 999)
            time.sleep(0.05)
            check(command("poll") == "none", "foreign action accepted")
            signal(conn, 123)
            close(conn, 123)
            check(wake_count() > 0, "click did not wake the window")
            check(command("poll") == "local-1" and command("poll") == "none", "click once")
            check(wake_count() == 0, "click wake remained readable")
            command("read")
            pending = method(conn, "Notify")
            command("dismiss")
            accept(conn, pending, 17)
            close(conn, 17)
            command("old")
            accept(conn, method(conn, "Notify"), 19)
            conn.send(new_signal(path, "NotificationClosed", "uu", (19, 2)))
            signal(conn, 19)
            time.sleep(0.05)
            command("old-owner")
            old = method(conn, "Notify")
            check(old.body[1] == 0, "closed ID retained")
            accept(conn, old, 42)
        with open_dbus_connection(address) as conn:
            owner(conn)
            signal(conn, 42)
            command("other")
            fresh = method(conn, "Notify")
            check(fresh.body[1] == 0, "reused ID across daemons")
            accept(conn, fresh, 42)
            command("reset")
            close(conn, 42)
            signal(conn, 42)
            check(command("poll") == "none", "stale session or daemon action")
            command("reject")
            rejected = method(conn, "Notify")
            conn.send(new_error(rejected, "org.freedesktop.DBus.Error.Failed"))
            command("no-reply")
            method(conn, "Notify")  # deliberately unanswered
            command("other")
            late = method(conn, "Notify")
            proc.stdin.write(b"quit")
            proc.stdin.flush()
            time.sleep(0.05)
            accept(conn, late, 193)
            check(proc.wait(timeout=1) == 0, "shutdown blocked on an unanswered Notify")
            # Read only after teardown: the worker must flush the close itself.
            check(method(conn, "CloseNotification").body == (193,), "late preview survived quit")


def activated_service():
    """A one-shot daemon started by the private bus, never by the client."""
    address = os.environ["DBUS_STARTER_ADDRESS"]
    with open_dbus_connection(address) as conn:
        check(conn.send_and_get_reply(message_bus.RequestName(NOTIFY), timeout=2).body == (1,),
              "activation name")
        while True:
            call = conn.receive(timeout=3)
            if call.header.message_type != MessageType.method_call:
                continue
            check(call.header.fields[HeaderFields.member] == "Notify", "activation method")
            check(call.body[1] == 0, "activation reused an old notification ID")
            conn.send(new_method_return(call, "u", (55,)))
            with (Path.home() / "activated").open("a") as out:
                print(call.body[4], file=out)
            return


def activation(client, env, directory):
    # This fixture is the only service installed on the isolated test bus.
    services = directory / "services"
    services.mkdir()
    (services / f"{NOTIFY}.service").write_text(
        f"[D-BUS Service]\nName={NOTIFY}\nExec={sys.executable} -PB {Path(__file__).resolve()} --activated\n")
    config = directory / "session.conf"
    config.write_text(config.read_text().replace("</busconfig>", f"<servicedir>{services}</servicedir></busconfig>"))
    bus = DBusAddress("/org/freedesktop/DBus", bus_name="org.freedesktop.DBus", interface="org.freedesktop.DBus")
    with open_dbus_connection(env["DBUS_SESSION_BUS_ADDRESS"]) as conn:
        conn.send_and_get_reply(new_method_call(bus, "ReloadConfig"), timeout=2)
        with BUS["daemon"]([client, "alerts"], cwd=directory, env=env, stdin=subprocess.PIPE,
                           stdout=subprocess.PIPE) as proc:
            check(select.select([proc.stdout], [], [], 2)[0] and int(proc.stdout.readline()) >= 0, "activation client")
            log = directory / "activated"
            for index, text in enumerate(["first", "again"], 1):
                proc.stdin.write(text.encode())
                proc.stdin.flush()
                check(select.select([proc.stdout], [], [], 1)[0] and proc.stdout.readline() == b"ok\n",
                      "UI blocked by service activation")
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline:
                    if log.exists() and len(log.read_text().splitlines()) == index:
                        if conn.send_and_get_reply(message_bus.NameHasOwner(NOTIFY), timeout=1).body == (False,):
                            break
                    time.sleep(0.02)
                else:
                    raise RuntimeError(f"No activation for {text}")
            check(log.read_text().splitlines() == ["Robin: first", "Robin: again"], "activation delivery")
            proc.stdin.write(b"quit")
            proc.stdin.flush()
            check(proc.wait(timeout=1) == 0, "activation probe shutdown")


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
                env.pop("FLATPAK_ID", None)
                for flatpak, entry in [(None, "atrium"), ("org.example.Other", "atrium"),
                                       ("dev.atrium.matrix", "dev.atrium.matrix")]:
                    probe_env = {**env, "FLATPAK_ID": flatpak} if flatpak else env
                    with BUS["daemon"]([client], cwd=directory, env=probe_env) as proc:
                        desktop(conn, proc, directory, entry)
            alerts(client, env, directory)
            activation(client, env, directory)
            subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1280x900x24 -nolisten tcp -noreset",
                            sys.executable, "-PB", __file__, "--clipboard", client],
                           cwd=directory, env=env, check=True, timeout=15)
    print("Portal: file filters, paths, cancellation, save, reveal and browser; async alerts, sound, replacement, clicks, restart, shutdown; X11 PNG paste")


if __name__ == "__main__":
    if sys.argv[1:] == ["--activated"]:
        activated_service()
    elif len(sys.argv) == 3 and sys.argv[1] == "--clipboard":
        clipboard(Path(sys.argv[2]))
    else:
        main()
