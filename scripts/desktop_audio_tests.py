"""Fast, offline checks for test-desktop-audio.py. Run directly; outside CI."""

import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("test-desktop-audio.py")
audio = runpy.run_path(str(SCRIPT))


def make_repo(root):
    for member in ("sdk", "app", "bench"):
        (root / member).mkdir(parents=True)
    (root / "app" / "native").mkdir()
    (root / "workspace.blood").write_text("Workspace {}\n")
    (root / "package.lock").write_text("")
    (root / "sdk" / "a.blood").write_text("// ok\n")
    (root / "sdk" / "README.md").write_text("ignored\n")
    (root / "bench" / "b.blood").write_text("// ok\n")
    (root / "app" / "main.blood").write_text("// ok\n")
    (root / "app" / "native" / "voice.c").write_text("// ok\n")
    (root / "app" / "native" / "voice.o").write_text("artifact\n")
    (root / "app" / "package.blood").write_text(
        "Package {\n"
        "    ffi: Ffi {\n"
        "        linux: Link {\n"
        '            c_sources: ["native/linux_secret.c", "native/linux_desktop.c"]\n'
        '            c_flags: ["-std=c11", "-Wall", "-Wextra"]\n'
        "        }\n"
        "    }\n"
        "}\n"
    )


class EnvTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="atrium-audio-unit-")
        self.root = Path(self.tmp.name).resolve()
        self.private = self.root / "private-cache"
        self.private.mkdir()
        self.explicit_pkg = self.root / "explicit-pkgs"
        self.orig_cache_pkg = self.root / "orig-cache" / "v1" / "pkgs"
        self.xdg_pkg = self.root / "xdg" / "blood" / "v1" / "pkgs"
        self.home_pkg = self.root / "home" / ".cache" / "blood" / "v1" / "pkgs"
        for path in (self.explicit_pkg, self.orig_cache_pkg, self.xdg_pkg, self.home_pkg):
            path.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_explicit_pkg_cache_wins_and_clears_overrides(self):
        base = {
            "BLOOD_PKG_CACHE": str(self.explicit_pkg),
            "BLOOD_CACHE_DIR": str(self.root / "orig-cache"),
            "BLOOD_DB": str(self.root / "external-db"),
            "BLOOD_OBJ_CACHE": str(self.root / "external-obj"),
            "XDG_CACHE_HOME": str(self.root / "xdg"),
            "HOME": str(self.root / "home"),
            "ATRIUM_TEST_DROP_RESUMED": "1",
        }
        env = audio["isolated_env"](base, self.private)
        self.assertEqual(env["BLOOD_PKG_CACHE"], str(self.explicit_pkg))
        self.assertEqual(env["BLOOD_CACHE_DIR"], str(self.private))
        self.assertEqual(env["BLOOD_OFFLINE"], "1")
        self.assertEqual(env["ATRIUM_TEST_DROP_RESUMED"], "1")
        self.assertNotIn("BLOOD_DB", env)
        self.assertNotIn("BLOOD_OBJ_CACHE", env)

    def test_derives_original_blood_cache_dir_before_override(self):
        base = {
            "BLOOD_PKG_CACHE": "",
            "BLOOD_CACHE_DIR": str(self.root / "orig-cache"),
            "BLOOD_DB": str(self.root / "external-db"),
            "BLOOD_OBJ_CACHE": str(self.root / "external-obj"),
            "XDG_CACHE_HOME": str(self.root / "xdg"),
            "HOME": str(self.root / "home"),
        }
        env = audio["isolated_env"](base, self.private)
        self.assertEqual(env["BLOOD_PKG_CACHE"], str(self.orig_cache_pkg))
        self.assertEqual(env["BLOOD_CACHE_DIR"], str(self.private))
        self.assertNotIn("BLOOD_DB", env)
        self.assertNotIn("BLOOD_OBJ_CACHE", env)

    def test_xdg_cache_home_precedence(self):
        base = {
            "XDG_CACHE_HOME": str(self.root / "xdg"),
            "HOME": str(self.root / "home"),
        }
        env = audio["isolated_env"](base, self.private)
        self.assertEqual(env["BLOOD_PKG_CACHE"], str(self.xdg_pkg))

    def test_relative_xdg_cache_home_ignored_uses_home(self):
        base = {
            "XDG_CACHE_HOME": "relative/cache",
            "HOME": str(self.root / "home"),
        }
        env = audio["isolated_env"](base, self.private)
        self.assertEqual(env["BLOOD_PKG_CACHE"], str(self.home_pkg))

    def test_rejects_invalid_nonempty_overrides(self):
        with self.assertRaises(RuntimeError):
            audio["resolve_pkg_cache"]({
                "BLOOD_PKG_CACHE": "relative/pkgs",
                "BLOOD_CACHE_DIR": str(self.root / "orig-cache"),
            })
        with self.assertRaises(RuntimeError):
            audio["resolve_pkg_cache"]({
                "BLOOD_CACHE_DIR": "relative/cache",
                "HOME": str(self.root / "home"),
            })

    def test_missing_pkg_cache_mentions_prefetch(self):
        with self.assertRaisesRegex(RuntimeError, "blood pkg fetch"):
            audio["resolve_pkg_cache"]({
                "BLOOD_PKG_CACHE": str(self.root / "missing-pkgs"),
            })


class CopyAndManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="atrium-audio-unit-")
        self.root = Path(self.tmp.name).resolve()
        self.repo = self.root / "repo"
        make_repo(self.repo)
        self.dest = self.root / "dest"
        self.dest.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_copy_excludes_caches_and_non_source_files(self):
        cache = self.repo / "app" / ".blood"
        cache.mkdir()
        (cache / "escape").symlink_to("/etc/hosts")
        audio["copy_sources"](self.repo, self.dest)
        self.assertTrue((self.dest / "app" / "native" / "voice.c").is_file())
        self.assertFalse((self.dest / "app" / "native" / "voice.o").exists())
        self.assertFalse((self.dest / "sdk" / "README.md").exists())
        self.assertFalse((self.dest / "app" / ".blood").exists())

    def test_copy_rejects_symlink_and_fifo(self):
        (self.repo / "sdk" / "link.blood").symlink_to("/etc/hosts")
        with self.assertRaisesRegex(RuntimeError, "symlink"):
            audio["copy_sources"](self.repo, self.dest)
        (self.repo / "sdk" / "link.blood").unlink()
        os.mkfifo(self.repo / "sdk" / "pipe.blood")
        with self.assertRaisesRegex(RuntimeError, "regular file"):
            audio["copy_sources"](self.repo, self.dest)

    def test_copy_fails_closed_on_walk_error(self):
        def failing_walk(_path, *, onerror=None, followlinks=False):
            if onerror is not None:
                onerror(PermissionError("denied"))
            return iter(())

        with patch.object(os, "walk", side_effect=failing_walk):
            with self.assertRaises(PermissionError):
                audio["copy_sources"](self.repo, self.dest)

    def test_rejects_temp_root_inside_source_member(self):
        for member in ("app", "bench", "sdk"):
            nested = self.repo / member / "tmp-run"
            nested.mkdir()
            with self.assertRaisesRegex(RuntimeError, member):
                audio["check_temp_root"](self.repo, nested)

    def test_patch_manifest_guards_layout_and_exclusivity(self):
        audio["copy_sources"](self.repo, self.dest)
        manifest = self.dest / "app" / "package.blood"
        audio["patch_manifest"](self.dest, "-DATRIUM_TEST_CALL_X11")
        text = manifest.read_text()
        self.assertIn('"-std=c11", "-Wall", "-Wextra", "-DATRIUM_TEST_CALL_X11"', text)
        self.assertNotIn("ATRIUM_TEST_VOICE_X11", text)
        with self.assertRaisesRegex(RuntimeError, "already contains"):
            audio["patch_manifest"](self.dest, "-DATRIUM_TEST_VOICE_X11")
        manifest.write_text('        linux: Link { c_flags: ["-std=c11"] }\n')
        with self.assertRaisesRegex(RuntimeError, "Unexpected"):
            audio["patch_manifest"](self.dest, "-DATRIUM_TEST_CALL_X11")


class ChildAndCliTests(unittest.TestCase):
    def test_run_child_propagates_exit_and_signal_codes(self):
        env = dict(os.environ)
        self.assertEqual(
            audio["run_child"]([sys.executable, "-IB", "-c", "raise SystemExit(0)"], cwd=Path.cwd(), env=env),
            0,
        )
        self.assertEqual(
            audio["run_child"]([sys.executable, "-IB", "-c", "raise SystemExit(7)"], cwd=Path.cwd(), env=env),
            7,
        )
        rc = audio["run_child"](
            [sys.executable, "-IB", "-c", f"import os, signal; os.kill(os.getpid(), {int(signal.SIGTERM)})"],
            cwd=Path.cwd(),
            env=env,
        )
        self.assertEqual(rc, 128 + signal.SIGTERM)

    def test_cli_rejects_missing_and_unsupported_args(self):
        for args in ([], ["bogus"], ["calls", "--extra"]):
            proc = subprocess.run(
                [sys.executable, "-IB", str(SCRIPT), *args],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
