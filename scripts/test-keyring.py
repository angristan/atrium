#!/usr/bin/env python3
"""Exercise the Linux credential provider on a private D-Bus and keyring."""

from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import selectors
import subprocess
import tempfile
import time
from xml.sax.saxutils import escape


@contextmanager
def daemon(command, **kwargs):
    with subprocess.Popen(command, stderr=subprocess.DEVNULL, **kwargs) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()


@contextmanager
def private_bus(directory):
    """Provide an isolated desktop environment, including data and control sockets."""
    root = Path(directory).resolve()
    runtime = root / "runtime"
    runtime.mkdir(mode=0o700)
    env = {k: v for k, v in os.environ.items() if not k.startswith(
        ("DBUS_", "GNOME_KEYRING_", "XDG_", "DISPLAY", "WAYLAND_", "XAUTHORITY"))}
    env.update(HOME=str(root), XDG_RUNTIME_DIR=str(runtime), XDG_DATA_HOME=str(root / "data"),
               XDG_CONFIG_HOME=str(root / "config"), XDG_CACHE_HOME=str(root / "cache"),
               XDG_STATE_HOME=str(root / "state"))
    # No desktop service activation or inherited user session.
    config = root / "session.conf"
    config.write_text(f"""<busconfig>
      <type>session</type><listen>unix:tmpdir={escape(str(runtime))}</listen>
      <policy context="default">
        <allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/>
      </policy>
    </busconfig>""")
    with daemon(["dbus-daemon", "--nofork", "--print-address=1", f"--config-file={config}"],
                stdout=subprocess.PIPE, env=env) as bus:
        with selectors.DefaultSelector() as sel:
            sel.register(bus.stdout, selectors.EVENT_READ)
            if not sel.select(5):
                raise RuntimeError("Private session bus failed to start")
        address = bus.stdout.readline().decode().strip()
        if not address.startswith("unix:"):
            raise RuntimeError("Missing private session bus")
        env["DBUS_SESSION_BUS_ADDRESS"] = address
        yield env


@contextmanager
def private_keyring(directory):
    with private_bus(directory) as env:
        runtime = env["XDG_RUNTIME_DIR"]
        with daemon(["gnome-keyring-daemon", "--foreground", "--components=secrets", "--unlock",
                     f"--control-directory={runtime}/keyring"], env=env,
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as service:
            service.stdin.write(secrets.token_hex(32).encode())
            service.stdin.close()
            until = time.monotonic() + 10
            while service.poll() is None and time.monotonic() < until:
                owner = subprocess.check_output([
                    "gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                    "--object-path", "/org/freedesktop/DBus", "--method",
                    "org.freedesktop.DBus.NameHasOwner", "org.freedesktop.secrets",
                ], env=env, timeout=2)
                if owner.strip() == b"(true,)":
                    yield env
                    return
                time.sleep(0.05)
            raise RuntimeError("Private Secret Service failed to start")


def main():
    with tempfile.TemporaryDirectory(prefix="atrium-keyring-") as tmp:
        client = Path(tmp) / "probe"
        subprocess.run(["blood", "--frozen", "build", "--dev", "atrium.keyring.main", "-o", client],
                       cwd=Path(__file__).resolve().parents[1], check=True)
        test_id = secrets.token_hex(16).encode()
        with private_keyring(tmp) as env:
            for action in ("store", "reopen", "removed", "absent-bus"):
                if action == "absent-bus":
                    env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={tmp}/missing"
                subprocess.run([client, action], input=test_id, env=env,
                               cwd=tmp, check=True, timeout=45)
    print("Secret Service: binary round trip across processes, replacement, deletion and unavailable bus")


if __name__ == "__main__":
    main()
