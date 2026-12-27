"""Run the extension transport in a temporary home. No browser or user data."""
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import tempfile
import time
import unittest

from companion.manifest import install, manifest, ROOT
from companion.native import ORIGIN


class HostTests(unittest.TestCase):
    def test_registration_is_repeatable_and_preserves_other_installs(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "hosts"
            target = install(folder)
            self.assertEqual(target.name, "co.kestir.voice.local.json")
            self.assertEqual(json.loads(target.read_bytes()), manifest())
            self.assertEqual(install(folder), target)
            target.write_text("{}")
            with self.assertRaises(SystemExit):
                install(folder)
            self.assertEqual(target.read_text(), "{}")

    def test_application_status_and_offline_recovery(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        env = dict(os.environ, HOME=tmp.name)
        config = manifest()
        self.assertEqual(config["allowed_origins"], [ORIGIN])
        payload = json.dumps(dict(action="status", url="https://meet.google.com/abc-defg-hij")).encode()

        def request():
            reply = subprocess.check_output([config["path"], ORIGIN],
                                            input=struct.pack("=I", len(payload)) + payload,
                                            env=env, timeout=8)
            self.assertEqual(struct.unpack("=I", reply[:4])[0], len(reply) - 4)
            return json.loads(reply[4:])

        self.assertEqual(request()["error"], "offline")
        # No OPEN or join command, only synthetic-room status and shutdown.
        with subprocess.Popen([sys.executable, "-B", "-m", "meetings.local", "--desktop"],
                              cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as app:
            try:
                self.assertTrue(select.select([app.stdout], [], [], 12)[0])
                self.assertEqual(app.stdout.readline(), b"READY\n")
                for _ in range(20):
                    answer = request()
                    if answer.get("ok"):
                        break
                    time.sleep(.1)
                self.assertTrue(answer["prompt"])
                self.assertEqual(answer["mode"], "ask")
                self.assertEqual(answer["status"], "idle")
                app.stdin.write(b"QUIT\n")
                app.stdin.flush()
                self.assertEqual(app.wait(timeout=10), 0)
            finally:
                if app.poll() is None:
                    app.kill()
        self.assertEqual(request()["error"], "offline")
