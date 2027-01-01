#!/usr/bin/env python3
"""Build and run one synthetic X11 desktop audio fixture in private storage.

Usage in an isolated loopback-only media environment (no displays, buses,
audio endpoints or device nodes):
  python3 -IB scripts/test-desktop-audio.py calls
  python3 -IB scripts/test-desktop-audio.py voice

Copies workspace.blood, package.lock, sdk/, bench/ and app/ source files into
a temporary directory, adds the selected test macro to the copied Linux
c_flags in app/package.blood, builds a release binary offline with a fresh
sibling BLOOD_CACHE_DIR (clearing BLOOD_DB and BLOOD_OBJ_CACHE while keeping
the prefetched package cache as input), runs the matching marker-guarded
scenario script, and removes the temporary directory on exit.
"""

import argparse
from contextlib import suppress
import os
from pathlib import Path
import resource
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
MEMBERS = ("sdk", "app", "bench")
ROOT_FILES = ("workspace.blood", "package.lock")
TARGETS = {
    "calls": ("-DATRIUM_TEST_CALL_X11", "test-desktop-calls.py"),
    "voice": ("-DATRIUM_TEST_VOICE_X11", "test-desktop-voice.py"),
}
ALL_FLAGS = tuple(flag for flag, _ in TARGETS.values())
OLD_LINUX_FLAGS = (
    "        linux: Link {\n"
    '            c_sources: ["native/linux_secret.c", "native/linux_desktop.c"]\n'
    '            c_flags: ["-std=c11", "-Wall", "-Wextra"]\n'
)
FORBIDDEN_ENV = (
    "DISPLAY",
    "WAYLAND_DISPLAY",
    "DBUS_SESSION_BUS_ADDRESS",
    "DBUS_SYSTEM_BUS_ADDRESS",
    "PULSE_SERVER",
    "PULSE_COOKIE",
    "PULSE_RUNTIME_PATH",
    "PIPEWIRE_REMOTE",
    "PIPEWIRE_NODE",
    "ALSA_CONFIG_PATH",
    "ALSA_CONFIG_DIR",
    "JACK_DEFAULT_SERVER",
)


def interrupted(signum, _frame):
    raise SystemExit(128 + signum)


def _raise_error(error):
    raise error


def check_isolation():
    if [name for _, name in socket.if_nameindex()] != ["lo"]:
        raise RuntimeError("Requires loopback-only network isolation.")
    for name in FORBIDDEN_ENV:
        if os.environ.get(name):
            raise RuntimeError(f"Requires {name} to be unset.")
    dev = Path("/dev")
    device_paths = [dev / "snd", dev / "dri"]
    for pattern in ("video*", "dsp*", "audio*", "mixer*"):
        device_paths.extend(dev.glob(pattern))
    if any(os.path.lexists(path) for path in device_paths):
        raise RuntimeError("Requires an environment without audio, video or GPU device nodes.")
    for path in (Path("/run/dbus/system_bus_socket"), Path("/var/run/dbus/system_bus_socket")):
        if os.path.lexists(path):
            raise RuntimeError("Requires an environment without a system D-Bus socket.")
    x11_dir = Path("/tmp/.X11-unix")
    if x11_dir.exists() and any(x11_dir.iterdir()):
        raise RuntimeError("Requires an environment without existing X11 displays.")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        runtime_dir = Path(runtime)
        if runtime_dir.is_dir():
            for entry in runtime_dir.iterdir():
                if (entry.name in ("bus", "pulse")
                        or entry.name.startswith(("wayland-", "pipewire-", "jack"))):
                    raise RuntimeError("Requires an environment without display, bus or audio sockets.")


def resolve_pkg_cache(environ):
    explicit_pkg = environ.get("BLOOD_PKG_CACHE", "")
    if explicit_pkg:
        if not os.path.isabs(explicit_pkg):
            raise RuntimeError("BLOOD_PKG_CACHE must be an absolute path.")
        pkg_cache, source = Path(explicit_pkg), "BLOOD_PKG_CACHE"
    else:
        orig_cache = environ.get("BLOOD_CACHE_DIR", "")
        if orig_cache:
            if not os.path.isabs(orig_cache):
                raise RuntimeError("BLOOD_CACHE_DIR must be an absolute path.")
            pkg_cache, source = Path(orig_cache) / "v1" / "pkgs", "BLOOD_CACHE_DIR/v1/pkgs"
        else:
            xdg_cache = environ.get("XDG_CACHE_HOME", "")
            if xdg_cache and os.path.isabs(xdg_cache):
                pkg_cache, source = Path(xdg_cache) / "blood" / "v1" / "pkgs", "XDG_CACHE_HOME/blood/v1/pkgs"
            else:
                home = environ.get("HOME", "")
                if not home or not os.path.isabs(home):
                    raise RuntimeError(
                        "Cannot locate Blood package cache: set BLOOD_PKG_CACHE, "
                        "BLOOD_CACHE_DIR, XDG_CACHE_HOME or HOME to an absolute path."
                    )
                pkg_cache, source = Path(home) / ".cache" / "blood" / "v1" / "pkgs", "HOME/.cache/blood/v1/pkgs"
    if not pkg_cache.is_dir():
        raise RuntimeError(
            f"Blood package cache not found ({source}): {pkg_cache}. "
            "Run 'blood pkg fetch' before using offline audio fixtures."
        )
    return pkg_cache


def isolated_env(environ, cache):
    pkg_cache = resolve_pkg_cache(environ)
    env = dict(environ)
    env.pop("BLOOD_DB", None)
    env.pop("BLOOD_OBJ_CACHE", None)
    env["BLOOD_CACHE_DIR"] = str(cache)
    env["BLOOD_PKG_CACHE"] = str(pkg_cache)
    env["BLOOD_OFFLINE"] = "1"
    return env


def check_temp_root(repo_root, temp_root):
    resolved = temp_root.resolve()
    for member in MEMBERS:
        member_dir = (repo_root / member).resolve()
        if resolved == member_dir or resolved.is_relative_to(member_dir):
            raise RuntimeError(f"Temporary directory must not be inside {member}/.")


def copy_regular_file(source, target, rel):
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise RuntimeError(f"Expected a regular file: {rel}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(fd, "rb") as src_file:
            fd = -1
            with target.open("wb") as dst_file:
                shutil.copyfileobj(src_file, dst_file)
    finally:
        if fd >= 0:
            os.close(fd)


def copy_sources(repo_root, dest):
    for rel in ROOT_FILES:
        copy_regular_file(repo_root / rel, dest / rel, rel)
    for member in MEMBERS:
        src_root = repo_root / member
        if not stat.S_ISDIR(os.lstat(src_root).st_mode):
            raise RuntimeError(f"Expected a directory: {member}")
        for dirpath, dirnames, filenames in os.walk(src_root, onerror=_raise_error, followlinks=False):
            current = Path(dirpath)
            kept = []
            for name in sorted(dirnames):
                if name.startswith(".") or name == "__pycache__":
                    continue
                child = current / name
                st = os.lstat(child)
                if stat.S_ISLNK(st.st_mode):
                    raise RuntimeError(f"Unexpected symlink in source tree: {child.relative_to(repo_root)}")
                if not stat.S_ISDIR(st.st_mode):
                    raise RuntimeError(f"Unexpected directory entry: {child.relative_to(repo_root)}")
                kept.append(name)
            dirnames[:] = kept
            for name in sorted(filenames):
                if name.startswith("."):
                    continue
                child = current / name
                rel = child.relative_to(repo_root)
                st = os.lstat(child)
                if stat.S_ISLNK(st.st_mode):
                    raise RuntimeError(f"Unexpected symlink in source tree: {rel}")
                allowed = (
                    child.suffix == ".blood"
                    or (rel.parts[:2] == ("app", "native") and child.suffix in (".c", ".h", ".m"))
                )
                if allowed:
                    if not stat.S_ISREG(st.st_mode):
                        raise RuntimeError(f"Expected a regular file: {rel}")
                    copy_regular_file(child, dest / rel, rel)


def patch_manifest(src, flag):
    manifest = src / "app" / "package.blood"
    text = manifest.read_text(encoding="utf-8")
    if any(existing in text for existing in ALL_FLAGS):
        raise RuntimeError("app/package.blood already contains an X11 audio test macro.")
    if text.count(OLD_LINUX_FLAGS) != 1:
        raise RuntimeError("Unexpected app/package.blood Linux c_flags layout.")
    if not OLD_LINUX_FLAGS.endswith('"]\n'):
        raise RuntimeError("Unexpected app/package.blood Linux c_flags layout.")
    patched_block = OLD_LINUX_FLAGS[:-len('"]\n')] + f'", "{flag}"]\n'
    patched = text.replace(OLD_LINUX_FLAGS, patched_block, 1)
    if patched.count(flag) != 1 or any(other in patched for other in ALL_FLAGS if other != flag):
        raise RuntimeError("Failed to apply exclusive X11 audio test macro.")
    manifest.write_text(patched, encoding="utf-8")


def run_child(cmd, *, cwd, env):
    with subprocess.Popen(cmd, cwd=cwd, env=env, start_new_session=True) as proc:
        try:
            rc = proc.wait()
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            raise
    return 128 - rc if rc < 0 else rc


def main():
    parser = argparse.ArgumentParser(
        description="Build and run one synthetic X11 desktop audio fixture in private storage."
    )
    parser.add_argument("target", choices=tuple(TARGETS), help="Audio fixture to build and run.")
    args = parser.parse_args()
    check_isolation()
    resolve_pkg_cache(os.environ)
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupted)
    flag, script_name = TARGETS[args.target]
    with tempfile.TemporaryDirectory(prefix=f"atrium-audio-{args.target}-") as tmp:
        root = Path(tmp).resolve()
        check_temp_root(ROOT, root)
        src = root / "src"
        cache = root / "blood-cache"
        out = root / "out"
        for directory in (src, cache, out):
            directory.mkdir(mode=0o700)
        binary = out / f"atrium-test-{args.target}"
        env = isolated_env(os.environ, cache)
        copy_sources(ROOT, src)
        patch_manifest(src, flag)
        build_rc = run_child(
            ["blood", "--frozen", "build", "atrium.main", "--release", "-o", str(binary)],
            cwd=src,
            env=env,
        )
        if build_rc != 0:
            return build_rc
        if not binary.is_file() or binary.is_symlink():
            raise RuntimeError("Build completed without producing a regular binary.")
        return run_child(
            [sys.executable, "-IB", str(SCRIPTS / script_name), str(binary)],
            cwd=root,
            env=env,
        )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as error:
        sys.exit(f"Desktop audio fixture setup failed: {error.strerror or type(error).__name__}.")
    except RuntimeError as error:
        sys.exit(str(error))
