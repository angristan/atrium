"""Offline packaging checks. The temporary PATH contains no Apple tools."""

import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

TEAM = "AB12345678"
IDENTITY = f"Developer ID Application: Example Company ({TEAM})"
ARGS = ["1.2.0", "42", TEAM, IDENTITY]
SUBMIT = ["--notarize", "example-profile"]
APP = "Atrium.app"
INFO = "Contents/Info.plist"


def mock(tool, args):
    with open("calls", "a") as log:
        print(json.dumps([tool, *args]), file=log)
    fault = os.environ.get("FAULT")
    if tool == "uname":
        print("Darwin")
    elif tool == "blood":
        Path(args[-1]).touch()
    elif tool == "lipo":
        assert args[1:] == ["-verify_arch", "arm64"]
    elif tool == "xcrun":
        if args[0] == "vtool":
            print("minos 15.0")
        elif args[0] == "notarytool":
            assert args[1] == "submit" and Path(args[2]).is_file()
            assert args[3:] == ["--keychain-profile", SUBMIT[1], "--wait", "--output-format", "plist"]
            status = "Invalid" if fault == "reject" else "Accepted"
            sys.stdout.buffer.write(plistlib.dumps({"status": status}))
        elif args[1] == "staple":
            (Path(args[2]) / "ticket").touch()
        else:
            assert args[:2] == ["stapler", "validate"]
            assert (Path(args[2]) / "ticket").exists()
    elif tool == "plutil":
        path = Path(args[-1])
        data = plistlib.loads(path.read_bytes())
        if args[0] == "-replace":
            data[args[1]] = args[3]
            path.write_bytes(plistlib.dumps(data))
        elif args[0] == "-extract":
            print(data[args[1]])
    elif tool == "codesign" and args[0] == "--display":
        print("Authority=" + (IDENTITY if fault != "signer" else "Other"))
        print("TeamIdentifier=" + (TEAM if fault != "team" else "OTHER"))
        if fault != "runtime":
            print("CodeDirectory v=20500 size=123 flags=0x10000(runtime) hashes=1")
        if fault != "timestamp":
            print("Timestamp=Example")
    elif tool == "codesign" and args[0] == "--verify":
        if fault == "verify" and "/check/" in args[-1]:
            sys.exit(1)
    elif tool == "ditto":
        src, dst = map(Path, args[-2:])
        if args[0] == "-c":
            with zipfile.ZipFile(dst, "w") as archive:
                for path in src.rglob("*"):
                    archive.write(path, path.relative_to(src.parent))
        elif args[0] == "-x":
            with zipfile.ZipFile(src) as archive:
                archive.extractall(dst)
        else:
            shutil.copytree(src, dst)
    elif tool == "spctl" and fault == "directory":
        Path("Atrium-1.2.0-42-arm64.zip").mkdir()
    elif tool == "spctl" and fault == "assessment":
        sys.exit(1)


class Packaging(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="mac release ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("package-macos.sh", "build-app.sh"):
            shutil.copy(Path(__file__).with_name(name), scripts)
        app = Path(__file__).resolve().parents[1] / "app"
        (self.root / "app").mkdir()
        shutil.copy(app / "package.blood", self.root / "app")
        (self.root / "assets").mkdir()
        (self.root / "assets/Atrium.icns").touch()
        system_path = "/bin:/usr/bin" if sys.platform == "darwin" else None
        for name in "bash dirname mktemp rm mkdir cp chmod cat touch awk grep ln link".split():
            (scripts / name).symlink_to(shutil.which(name, path=system_path))
        for name in "uname blood lipo xcrun codesign ditto plutil syspolicy_check spctl".split():
            path = scripts / name
            path.write_text(f'#!/usr/bin/env bash\nexec "{sys.executable}" -IB "{Path(__file__).resolve()}" --mock {name} "$@"\n')
            path.chmod(0o700)

    def package(self, args, fault="", success=False, existing=False):
        calls = self.root / "calls"
        calls.write_text("")
        result = subprocess.run(
            ["bash", "scripts/package-macos.sh", *args], cwd=self.root,
            env={"PATH": str(self.root / "scripts"), "FAULT": fault, "ATRIUM_SIGN_IDENTITY": "wrong"},
            text=True, capture_output=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        self.assertFalse(list(self.root.glob(".atrium-release.*")))
        if not success:
            self.assertNotIn("Verified ", result.stdout)
        if not success and not existing:
            self.assertFalse(list(self.root.glob("*.zip")))
        return [json.loads(line) for line in calls.read_text().splitlines()]

    def test_invalid_before_build(self):
        for args in [[], ["../1", *ARGS[1:]], ["1" * 29 + ".2.3", *ARGS[1:]], [ARGS[0], "0", *ARGS[2:]],
                     [*ARGS[:2], "ZZ12345678", IDENTITY], [*ARGS[:3], "-"],
                     ARGS + ["--notarize", "--password"], ARGS + ["--submit", "profile"]]:
            with self.subTest(args=args):
                self.assertEqual(self.package(args), [])

    def test_existing_output(self):
        target = self.root / "previous"
        target.write_text("keep")
        (self.root / "Atrium-1.2.0-42-arm64.zip").symlink_to(target)
        calls = self.package(ARGS + SUBMIT, existing=True)
        self.assertEqual(calls, [["uname", "-s"]])
        self.assertEqual(target.read_text(), "keep")

    def test_incompatible_link_stops_before_build(self):
        link = self.root / "scripts/link"
        link.unlink()
        link.write_text('#!/usr/bin/env bash\nexec ln "$@"\n')
        link.chmod(0o700)
        self.assertEqual(self.package(ARGS + SUBMIT), [["uname", "-s"]])

    def test_output_becomes_directory(self):
        calls = self.package(ARGS + SUBMIT, "directory", existing=True)
        self.assertEqual(calls[-1][0], "spctl")
        self.assertEqual(list((self.root / "Atrium-1.2.0-42-arm64.zip").iterdir()), [])

    def test_offline_build(self):
        manifest = self.root / "app/package.blood"
        version = re.search(r'^\s*version: "([^"]+)"', manifest.read_text(), re.M)[1]
        settings = Path(__file__).resolve().parents[1] / "app/settings.blood"
        self.assertIn(f'priv const SOURCE_VERSION: str = "{version}"', settings.read_text())
        manifest.write_text(manifest.read_text().replace(f'"{version}"', '"2.3.4"'))
        for mode in ("--dev", "--release"):
            with self.subTest(mode=mode):
                calls = self.root / "calls"
                calls.write_text("")
                subprocess.run(
                    ["scripts/build-app.sh", mode], cwd=self.root, check=True,
                    env={"PATH": str(self.root / "scripts"), "ATRIUM_SIGN_IDENTITY": "-"},
                    stdout=subprocess.PIPE,
                )
                info = plistlib.loads((self.root / APP / INFO).read_bytes())
                self.assertEqual(info["CFBundleShortVersionString"], "2.3.4")
                commands = [json.loads(line) for line in calls.read_text().splitlines()]
                self.assertEqual(commands[0][:5], ["blood", "--frozen", "build", "atrium.main", mode])
                self.assertEqual([c[:-1] for c in commands if c[0] == "codesign"], [
                    ["codesign", "--force", "--deep", "--sign", "-"],
                    ["codesign", "--verify", "--strict", "--deep"],
                ])
                self.assertEqual(any(c[:2] == ["xcrun", "vtool"] for c in commands), mode == "--release")

    def test_signed_only(self):
        calls = self.package(ARGS, success=True)
        self.assertFalse(any(c[0] in ("spctl", "syspolicy_check") for c in calls))
        self.assertEqual([c[1] for c in calls if c[0] == "xcrun"], ["vtool"])
        self.assertTrue((self.root / "Atrium-1.2.0-42-arm64-signed-only.zip").exists())

    def test_submission(self):
        calls = self.package(ARGS + SUBMIT, success=True)
        signs = [c[1:-1] for c in calls if c[:2] == ["codesign", "--force"]]
        self.assertEqual(signs, [["--force", "--deep", "--sign", "-"],
                                 ["--force", "--options", "runtime", "--timestamp", "--sign", IDENTITY]])
        steps = [c for c in calls if c[0] in ("ditto", "syspolicy_check", "spctl") or
                 c[:2] in (["xcrun", "notarytool"], ["xcrun", "stapler"]) or "-R" in c]
        self.assertEqual([c[1] for c in steps[1:]], [
            "--verify", "-c", "notarytool", "stapler", "-c", "-x", "--verify", "stapler", "distribution", "--assess"])
        requirement = (
            '=anchor apple generic and identifier "dev.atrium.matrix" and '
            'certificate 1[field.1.2.840.113635.100.6.2.6] exists and '
            'certificate leaf[field.1.2.840.113635.100.6.1.13] exists and '
            f'certificate leaf[subject.OU] = "{TEAM}"'
        )
        for verify in (steps[1], steps[7]):
            self.assertEqual(verify[:-2], ["codesign", "--verify", "--strict", "--deep", "-R"])
            self.assertEqual(" ".join(verify[-2].split()), requirement)
        checked = steps[6][-1] + "/" + APP
        self.assertEqual(steps[-2], ["syspolicy_check", "distribution", checked])
        self.assertEqual(steps[-1], ["spctl", "--assess", "--type", "execute", "--verbose=4", checked])
        self.assertEqual(steps[2][-1], steps[3][3])
        self.assertEqual(steps[5][-1], steps[6][-2])
        for step in steps[-4:]:
            self.assertEqual(step[-1], steps[6][-1] + "/" + APP)
        with zipfile.ZipFile(self.root / "Atrium-1.2.0-42-arm64.zip") as archive:
            self.assertIn(APP + "/ticket", archive.namelist())
            info = plistlib.loads(archive.read(APP + "/" + INFO))
            self.assertEqual([info["CFBundleShortVersionString"], info["CFBundleVersion"]], ARGS[:2])

    def test_failure_cleanup(self):
        for fault in ("signer", "team", "runtime", "timestamp", "reject", "verify", "assessment"):
            with self.subTest(fault=fault):
                calls = self.package(ARGS + SUBMIT, fault)
                if fault in ("signer", "team", "runtime", "timestamp"):
                    self.assertFalse(any(c[:2] == ["xcrun", "notarytool"] for c in calls))
                if fault == "reject":
                    self.assertFalse(any(c[:2] == ["xcrun", "stapler"] for c in calls))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--mock"]:
        sys.argv.pop(1)
        mock(sys.argv[1], sys.argv[2:])
    else:
        unittest.main()
