"""Offline release checks. No external writes or live GitHub credentials."""
from contextlib import chdir
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(self.root))
        self.version = "1.2.10"
        self.mac = self.root / release.MAC
        self.win = self.root / release.WIN
        self.sha = "a" * 40
        self.previous = "v1.2.9"

    def sources(self):
        for folder in ("mac", "windows", "extension"):
            Path(folder).mkdir()
        release.PLIST.write_bytes(plistlib.dumps(dict(CFBundleShortVersionString="1.2.9", CFBundleVersion="19")))
        Path("windows/Voice.cs").write_text('[assembly: AssemblyVersion("1.2.9.0")]')
        Path("windows/START.txt").write_text("KESTIR Voice Local 1.2.9 pro Windows x64")
        Path("extension/manifest.json").write_text('{"version": "1.2.9"}')

    def test_numeric_version_and_consistent_builds(self):
        self.sources()
        for version in ("1.2.8", "1.2.9"):
            self.assertEqual(release.next_version(version, "1.2.9"), self.version)
        self.assertEqual(release.next_version("1.3.0", "1.2.9"), "1.3.0")
        for version in ("1.2.10\nother=bad", "1.02.10", "1.2.8", "1.2.65535"):
            with self.assertRaises(ValueError):
                release.stamp(version)
        for _ in range(2):
            release.stamp(self.version)
        info = plistlib.loads(release.PLIST.read_bytes())
        self.assertEqual(info["CFBundleVersion"], "20")
        self.assertEqual(info["CFBundleShortVersionString"], self.version)
        self.assertIn('("1.2.10.0")', Path("windows/Voice.cs").read_text())
        self.assertIn(" 1.2.10 ", Path("windows/START.txt").read_text())
        self.assertEqual(json.loads(Path("extension/manifest.json").read_text())["version"], self.version)

    def test_only_unpublished_application_changes_trigger_a_build(self):
        self.sources()
        def git(*args):
            return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                            "-c", "commit.gpgsign=false", *args], text=True).strip()
        def commit():
            git("add", ".")
            git("commit", "-qm", "test")
            os.environ["GITHUB_SHA"] = git("rev-parse", "HEAD")
        output = self.root / "plan"
        self.enterContext(patch.dict(os.environ, GITHUB_REPOSITORY=release.REPO, GITHUB_REF="refs/heads/main",
                                     GITHUB_OUTPUT=str(output)))
        self.enterContext(patch.object(release, "latest", return_value=self.previous))
        git("init", "-q", "-b", "main")
        commit()
        git("tag", self.previous)
        for name in ("README.md", "windows/verify_release.ps1", "windows/test_recording.py",
                     "meetings/tests/test_local.py", "tools/release.py"):
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text("test")
        commit()
        release.plan()
        self.assertFalse(output.exists())
        Path("extension/panel.js").write_text("changed")
        commit()
        release.plan()
        self.assertEqual(output.read_text(), "version=1.2.10\nprevious=v1.2.9\n")
        os.environ["GITHUB_REF"] = "refs/heads/other"
        with self.assertRaises(ValueError):
            release.plan()

    def archives(self):
        def write(z, name, data=b"x", mode=0o644):
            entry = zipfile.ZipInfo(release.ROOT + name)
            entry.external_attr = mode << 16
            z.writestr(entry, data)
        manifest = json.dumps(dict(version=self.version))
        with zipfile.ZipFile(self.mac, "w") as z:
            write(z, "extension/manifest.json", manifest)
            write(z, "mac/Info.plist", plistlib.dumps(dict(CFBundleShortVersionString=self.version)))
            for name in ("setup.sh", "mac/build.sh", "companion/voice-host.sh"):
                write(z, name, mode=0o755)
            for name in ("mac/main.swift", "meetings/local.py", "requirements-dev.txt"):
                write(z, name)
        with zipfile.ZipFile(self.win, "w") as z:
            write(z, "extension/manifest.json", manifest)
            for name in ("KESTIR Voice.exe", "VoiceHost.exe", "python/python.exe", "tools/ffmpeg.exe",
                         "tools/ffprobe.exe"):
                write(z, name, b"MZ")
            for name in ("app/meetings/local.py", "model/model.bin", "co.kestir.voice.local.json"):
                write(z, name)
            write(z, "START.txt", f"KESTIR Voice Local {self.version} pro Windows")

    def test_missing_wrong_or_private_packages_fail_before_checksums(self):
        for name in ("../file", "local.key", "meeting.webm", "history.sqlite", ".venv/file", "SETUP.SH"):
            self.archives()
            with zipfile.ZipFile(self.mac, "a") as z:
                z.writestr(release.ROOT + name, "test")
            with self.assertRaises(ValueError, msg=name):
                release.prepare(self.root, self.version)
        self.archives()
        with self.assertRaises(ValueError):
            release.prepare(self.root, "1.3.0")
        self.win.rename("missing.zip")
        with self.assertRaises(ValueError):
            release.prepare(self.root, self.version)
        self.assertFalse(Path("SHA256SUMS.txt").exists())

    def stage(self):
        self.archives()
        self.files = release.prepare(self.root, self.version)
        self.assets = [dict(name=p.name, digest="sha256:" + release.checksum(p), state="uploaded")
                       for p in self.files]
        self.draft = dict(id=12, tag_name="v"+self.version, target_commitish=self.sha, draft=True, assets=[])
        self.enterContext(patch.object(release, "head", return_value=self.sha))
        self.enterContext(patch.object(release, "prepare", return_value=self.files))
        self.enterContext(patch.object(release.time, "sleep"))

    def test_digests_must_match_tested_files(self):
        self.stage()
        self.assertEqual([p.name for p in self.files], [release.MAC, release.WIN, "SHA256SUMS.txt"])
        self.assertEqual(len(self.files[2].read_text().splitlines()), 2)
        for bad in (self.assets[:-1], self.assets + self.assets[:1], [dict(a, digest="wrong") for a in self.assets]):
            with self.assertRaises(ValueError):
                release.verify_assets(dict(assets=bad), self.files)
        release.verify_assets(dict(assets=self.assets), self.files)

    def test_outdated_or_conflicting_release_never_uploads(self):
        self.stage()
        head, previous = dict(sha=self.sha), dict(tag_name=self.previous)
        for states in ([dict(sha="b"*40)], [head, dict(tag_name="v1.3.0")],
                       [head, previous, [dict(self.draft, target_commitish="b"*40)]],
                       [head, previous, [dict(self.draft, assets=[dict(self.assets[0], digest="wrong")])]]):
            with patch.object(release, "run", return_value="") as run, \
                 patch.object(release, "api", side_effect=states), self.assertRaises(ValueError):
                release.publish(self.version, self.previous)
            self.assertFalse(any(c.args[0] == "gh" for c in run.call_args_list))

    def test_changed_main_blocks_promotion_after_upload(self):
        self.stage()
        previous = dict(tag_name=self.previous)
        saved = dict(self.draft, assets=self.assets)
        states = [dict(sha=self.sha), previous, [saved], saved, previous, dict(sha="b"*40)]
        with patch.object(release, "run", return_value="") as run, \
             patch.object(release, "api", side_effect=states), self.assertRaises(ValueError):
            release.publish(self.version, self.previous)
        self.assertFalse(any("PATCH" in c.args for c in run.call_args_list))

    def test_lost_upload_response_and_delayed_release_visibility(self):
        self.stage()
        previous = dict(tag_name=self.previous)
        head = dict(sha=self.sha)
        public = dict(self.draft, draft=False, assets=self.assets, html_url="verified")
        observed = []
        def run(*cmd):
            if "POST" in cmd:
                return json.dumps(self.draft)
            if "upload" in cmd:
                observed.append(cmd[4])
                if len(observed) == 1:
                    raise subprocess.CalledProcessError(1, cmd)
            if "PATCH" in cmd:
                self.assertEqual(len(observed), 3)
                self.assertIn("repos/" + release.REPO + "/releases/12", cmd)
            return ""
        states = [head, previous, [], dict(self.draft, assets=self.assets[:1]), self.draft,
                  dict(self.draft, assets=self.assets), previous, head, previous, public]
        with patch.object(release, "run", side_effect=run), patch.object(release, "api", side_effect=states):
            release.publish(self.version, self.previous)
        self.assertEqual(observed, [str(p) for p in self.files])
