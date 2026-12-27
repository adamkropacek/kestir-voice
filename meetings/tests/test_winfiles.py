"""Portable recording checks. No browser, network, microphone or user data."""
import base64
import errno
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from meetings import capture, filelock


class RecordingFiles(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="Záznam hovoru ")
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)

    def test_lock_survives_until_close_without_modifying_files(self):
        for mode, data in [("ab", b""), ("rb", b'{"language":"cs"}')]:
            path = self.folder / mode
            path.write_bytes(data)
            with path.open(mode) as other:
                with path.open(mode) as owner:
                    filelock.lock_exclusive(owner)
                    if mode == "rb":
                        self.assertEqual(owner.read(), data)
                    with self.assertRaises(BlockingIOError):
                        filelock.lock_exclusive(other, blocking=False)
                filelock.lock_exclusive(other, blocking=False)
            self.assertEqual(path.read_bytes(), data)

    def test_windows_lock_distinguishes_contention_from_io_errors(self):
        busy = PermissionError(errno.EACCES, "busy")
        broken = OSError(errno.EBADF, "bad handle")
        crt = SimpleNamespace(LK_NBLCK=2, locking=Mock(side_effect=[busy, busy, None, broken]))
        with (
            (self.folder / "instance.lock").open("ab") as lock,
            patch.object(filelock, "os", SimpleNamespace(name="nt")),
            patch.dict(sys.modules, msvcrt=crt),
            patch.object(filelock.time, "sleep") as pause,
        ):
            lock.write(b"existing")
            with self.assertRaises(BlockingIOError):
                filelock.lock_exclusive(lock, blocking=False)
            pause.assert_not_called()
            filelock.lock_exclusive(lock)
            pause.assert_called_once()
            crt.locking.assert_called_with(lock.fileno(), crt.LK_NBLCK, 1)
            self.assertEqual(lock.tell(), len(b"existing"))
            with self.assertRaises(OSError) as exc:
                filelock.lock_exclusive(lock)
            self.assertEqual(exc.exception.errno, errno.EBADF)

    async def test_only_one_guest_can_claim_manifest(self):
        path = self.folder / "job.json"
        data = {"language": "cs", "url": "http://127.0.0.1:1234/fixture"}
        path.write_text(json.dumps(data), encoding="utf-8")
        with patch.object(capture, "_session") as session:
            with path.open("rb") as source:
                filelock.lock_exclusive(source)
                self.assertEqual(await capture.run_job(self.folder, fixture=True), 1)
                self.assertFalse((self.folder / "state").exists())
                session.assert_not_called()
            self.assertEqual(await capture.run_job(self.folder, fixture=True), 0)
            session.assert_awaited_once()

    def test_replace_retries_windows_sharing_violation_and_keeps_old_state_on_error(self):
        capture._state(self.folder, "joining")
        target = self.folder / "state"
        retry = SimpleNamespace(name="nt", fsync=os.fsync, replace=Mock(side_effect=PermissionError))
        with patch.object(capture, "os", retry), patch.object(capture.time, "sleep"):
            with self.assertRaises(PermissionError):
                capture._state(self.folder, "recording")
        self.assertGreater(retry.replace.call_count, 1)
        self.assertEqual(list(self.folder.iterdir()), [target])
        self.assertEqual(target.read_bytes(), b"joining")

    async def test_guest_encoder_flushes_and_validates_both_tracks(self):
        capture._devices(self.folder)
        self.assertTrue((self.folder / "logo.y4m").read_bytes().startswith(b"YUV4MPEG2"))
        raw = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x96:rate=5:duration=1",
            "-f", "lavfi", "-i", "sine=duration=1", "-c:v", "libvpx", "-c:a", "libopus",
            "-f", "webm", "pipe:1",
        ], timeout=15)
        encoder = capture._Encoder(self.folder / "output.webm")
        await encoder.start()
        try:
            await encoder.put(None, 0, base64.b64encode(raw).decode("ascii"))
        finally:
            await encoder.close()
        # A Windows rename fails if the encoder or probe still holds the file.
        saved = encoder.path.rename(self.folder / "meeting.webm")
        self.assertTrue(saved.read_bytes().startswith(b"\x1aE\xdf\xa3"))
