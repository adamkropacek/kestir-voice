"""Loopback-only test harness. No production service or calendar credentials are read."""

import asyncio
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from meetings import capture


class JobTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)
        self.data = {"url": "https://meet.google.com/abc-defg-hij?authuser=1", "language": "cs"}

    def test_allowed_hosts_and_names(self):
        for language, name in (
            ("cs", "KESTIR Voice | Záznam"),
            ("en", "KESTIR Voice | Recording"),
            ("sk", "KESTIR Voice | Záznam"),
            ("de", "KESTIR Voice | Aufnahme"),
            ("auto", "KESTIR Voice Záznam/Recording"),
            ("multi", "KESTIR Voice Záznam/Recording"),
        ):
            url, guest = capture._settings(dict(self.data, language=language), False)
            self.assertEqual((url, guest), ("https://meet.google.com/abc-defg-hij", name))
        for url in [
            "http://127.0.0.1:6123/fixture",
            "https://meet.google.com.evil.example/abc-defg-hij",
            "https://meet.google.com@outside.example/abc-defg-hij",
            "https://meet.google.com/",
        ]:
            with self.assertRaises(capture.CaptureError):
                capture._settings(dict(self.data, url=url), False)
        with self.assertRaises(capture.CaptureError):
            capture._settings(self.data, True)

    def test_partial_audio_cannot_pass_as_a_complete_meeting(self):
        tracks = [
            {
                "codec_name": "vp8",
                "tags": {"DURATION": "00:01:00.000"},
                "start_time": "0",
                "nb_read_packets": "900",
            },
            {
                "codec_name": "opus",
                "tags": {"DURATION": "00:00:33.000"},
                "start_time": "0",
                "nb_read_packets": "550",
            },
        ]
        info = {"streams": tracks, "format": {"duration": "60"}}
        with patch.object(capture.subprocess, "run") as run:
            run.return_value.stderr = b""
            run.return_value.stdout = json.dumps(info)
            with self.assertRaisesRegex(capture.CaptureError, "incomplete_media_track"):
                capture._check_tracks(self.job / "candidate.webm")
            tracks[1].update(tags=tracks[0]["tags"], nb_read_packets="0")
            run.return_value.stdout = json.dumps(info)
            with self.assertRaisesRegex(capture.CaptureError, "missing_media_track"):
                capture._check_tracks(self.job / "candidate.webm")
            run.return_value.stderr = b"corrupt"
            with self.assertRaisesRegex(capture.CaptureError, "unreadable_media"):
                capture._check_tracks(self.job / "candidate.webm")

    async def test_approaching_file_limit_finalizes_and_marks_partial(self):
        encoder = capture._Encoder(self.job / "tmp.webm")
        encoder.process = Mock(returncode=None)
        encoder.process.stdin.drain = AsyncMock()
        encoder.received = capture._LIMIT - 32 * 1024**2 - 2
        with patch.object(capture.shutil, "disk_usage", return_value=Mock(free=2**31)):
            await encoder.put(None, 0, "YWJj")
        self.assertTrue(encoder.near_limit)
        page, controller = AsyncMock(), AsyncMock()
        controller.evaluate.return_value = True
        await capture._record(self.job, page, controller, "url", encoder)
        page.close.assert_awaited_once()
        self.assertTrue((self.job / "partial").exists())
        self.assertEqual((self.job / "state").read_text(), "processing")

    async def test_cancelled_and_stale_jobs_never_launch(self):
        (self.job / "job.json").write_text(json.dumps(self.data))
        (self.job / "stop").touch()
        with patch.object(capture, "_session") as session:
            self.assertEqual(await capture.run_job(self.job), 1)
            self.assertEqual((self.job / "state").read_text(), "failed")
            (self.job / "stop").unlink()
            self.assertEqual(await capture.run_job(self.job), 1)
            session.assert_not_called()

    async def test_disabled_worker_blocks_direct_jobs(self):
        (self.job / "job.json").write_text(json.dumps(self.data))
        with patch.dict(os.environ, {"MEET_ENABLE_JOIN": "0"}), patch.object(capture, "_session") as session:
            self.assertEqual(await capture.run_job(self.job), 1)
            session.assert_not_called()
            self.assertEqual((self.job / "state").read_text(), "failed")

    async def test_leave_empty_room_before_local_finalization(self):
        page, controller = AsyncMock(), AsyncMock()
        page.url = "https://meet.google.com/abc-defg-hij"
        page.evaluate.return_value = 1
        controller.evaluate.return_value = True
        leave = Mock(is_visible=AsyncMock(return_value=True))
        unmuted = Mock(is_visible=AsyncMock(return_value=False))
        with (
            patch.object(capture, "_ALONE", 0),
            patch.object(capture, "_button", side_effect=[leave, unmuted]),
        ):
            await capture._record(self.job, page, controller, page.url, Mock())
        page.close.assert_awaited_once()
        self.assertEqual((self.job / "state").read_text(), "processing")
        self.assertEqual(controller.evaluate.await_count, 2)

    async def test_a_single_ui_rerender_does_not_end_recording(self):
        page, controller = AsyncMock(), AsyncMock()
        page.url = "https://meet.google.com/abc-defg-hij"
        page.evaluate.return_value = 2
        controller.evaluate.return_value = True
        leave = Mock(is_visible=AsyncMock(side_effect=[False, True]))
        unmuted = Mock(is_visible=AsyncMock(return_value=False))

        async def next_poll(_):
            if leave.is_visible.await_count == 2:
                (self.job / "stop").touch()

        with (
            patch.object(capture.asyncio, "sleep", next_poll),
            patch.object(capture, "_button", side_effect=[leave, unmuted, leave, unmuted]),
        ):
            await capture._record(self.job, page, controller, page.url, Mock(process=Mock(returncode=None)))
        self.assertEqual(leave.is_visible.await_count, 2)
        page.close.assert_awaited_once()

    async def test_waiting_room_stop_and_timeout(self):
        with self.assertRaisesRegex(capture.CaptureError, "timeout"):
            await capture._until_stop(self.job, asyncio.sleep(10), 0.1)
        asyncio.get_running_loop().call_later(0.1, (self.job / "stop").touch)
        with self.assertRaisesRegex(capture.CaptureError, "cancelled"):
            await asyncio.wait_for(capture._until_stop(self.job, asyncio.sleep(10), 90), 2)


_FIXTURE = r"""<!doctype html><meta charset="utf-8"><title>Local room</title>
<style>body{margin:0}canvas{width:100%;height:85vh}button,input{font-size:20px}</style>
<input placeholder="Your name"><button id="mic" aria-label="Turn off microphone">Mic</button>
<button id="join">Ask to join</button><div id="status"></div>
<script>
const nameField = document.querySelector('input')
const mic = document.querySelector('#mic'), join = document.querySelector('#join')
const statusText = document.querySelector('#status')
mic.onclick = () => mic.setAttribute('aria-label','Turn on microphone')
join.onclick = async () => {
  join.disabled = true
  if (nameField.value !== 'KESTIR Voice | Záznam' || mic.getAttribute('aria-label') !== 'Turn on microphone')
    throw Error('unlabeled or unmuted guest')
  if (DENIED) { statusText.innerText = 'You cannot join this call'; return }
  // Sample the fake camera and microphone before admitting the guest.
  const media = await navigator.mediaDevices.getUserMedia({video:true, audio:true})
  const video = document.createElement('video')
  video.muted = true; video.srcObject = media; await video.play()
  const check = document.createElement('canvas')
  check.width = 160; check.height = 90
  const pixels = check.getContext('2d')
  const ac = new AudioContext(), meter = ac.createAnalyser()
  ac.createMediaStreamSource(media).connect(meter)
  await new Promise(resolve => setTimeout(resolve, 750))
  pixels.drawImage(video,0,0,160,90)
  const frame = pixels.getImageData(0,0,160,90).data
  let black=0, white=0
  for (let i=0; i<frame.length; i+=4) {
    if (frame[i] < 30 && frame[i+1] < 30 && frame[i+2] < 30) black++
    if (frame[i] > 220 && frame[i+1] > 220 && frame[i+2] > 220) white++
  }
  const signal = new Float32Array(meter.fftSize); meter.getFloatTimeDomainData(signal)
  media.getTracks().forEach(t => t.stop())
  if (black < 11000 || white < 40 || Math.max(...signal) > .001) {
    statusText.innerText = 'You cannot join, invalid virtual devices'; return
  }
  nameField.remove(); join.remove()
  document.body.insertAdjacentHTML('beforeend', '<button aria-label="Leave call">Leave call</button><button aria-label="Show everyone">2</button><canvas width="640" height="360"></canvas>')
  const ctx = document.querySelector('canvas').getContext('2d')
  let tick=0
  setInterval(() => {
    ctx.fillStyle = tick++ % 2 ? '#f02015' : '#1020f2'; ctx.fillRect(0,0,640,360)
    ctx.fillStyle = 'white'; ctx.fillRect(30+tick*5,10,20,20)
  },350)
  // Start the artificial tone only after the control tab has selected this source.
  let marked=false
  const observer = new MutationObserver(() => {
    if (document.title.startsWith('KestirCapture')) marked=true
    if (marked && document.title === 'Local room') {
      observer.disconnect()
      const osc=ac.createOscillator(), gain=ac.createGain()
      osc.frequency.value=660; gain.gain.value=.12
      osc.connect(gain).connect(ac.destination); osc.start()
    }
  })
  observer.observe(document.querySelector('title'),{childList:true})
}
</script>"""


@unittest.skipUnless(
    os.getenv("MEET_CAPTURE_E2E") == "1"
    and ((sys.stdin is not None and sys.stdin.isatty())
         or (os.name == "nt" and os.getenv("VOICE_WINDOWS_QA") == "1"))
    and os.getenv("VOICE_INTERACTIVE_QA") == "1"
    and not (sys.platform == "darwin" and os.getenv("CODEX_SANDBOX") == "seatbelt"),
    "Opt-in isolated Chrome test",
)
class LocalBrowserTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)
        self.denied = False
        self.silent = False
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path != "/fixture":
                    self.send_error(404)
                    return
                body = _FIXTURE.replace("DENIED", "true" if fixture.denied else "false").encode()
                if fixture.silent:
                    body = body.replace(b"gain.gain.value=.12", b"gain.gain.value=0")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/fixture"
        (self.job / "job.json").write_text(json.dumps({"url": url, "language": "cs"}))

    async def run_fixture(self):
        self.stages = []
        save = capture._state

        def observe(job, state):
            save(job, state)
            self.stages.append(((job / "state").read_text(), time.monotonic()))
            if state == "recording":
                asyncio.get_running_loop().call_later(4.5, (job / "stop").touch)

        with patch.object(capture, "_state", side_effect=observe), patch.object(capture, "_ADMISSION", 15):
            return await asyncio.wait_for(capture.run_job(self.job, fixture=True), 65)

    async def test_digital_silence_warns_without_discarding(self):
        self.silent = True
        with patch.object(capture, "_SILENCE", 2):
            self.assertEqual(await self.run_fixture(), 0)
        self.assertIn("silent", [s for s, _ in self.stages])
        self.assertTrue((self.job / "meeting.webm").exists())

    async def test_interruption_preserves_only_validated_partial(self):
        record = capture._record

        async def disconnect(*args):
            page = args[1]
            asyncio.get_running_loop().call_later(4.5, lambda: asyncio.create_task(page.close()))
            await record(*args)

        with patch.object(capture, "_record", disconnect), patch.object(capture, "_ADMISSION", 28):
            self.assertEqual(await asyncio.wait_for(capture.run_job(self.job, fixture=True), 75), 0)
        self.assertTrue((self.job / "partial").exists())
        self.assertTrue((self.job / "meeting.webm").exists())
        capture._check_tracks(self.job / "meeting.webm")

    async def test_denial_writes_no_media(self):
        self.denied = True
        self.assertEqual(await self.run_fixture(), 1)
        self.assertEqual([s for s, _ in self.stages], ["joining", "failed"])
        self.assertFalse((self.job / "meeting.webm").exists())

    async def test_loopback_audio_video_and_stop(self):
        with patch.object(capture, "_SILENCE", 2):
            self.assertEqual(await self.run_fixture(), 0, self.stages)
        self.assertEqual([s for s, _ in self.stages], ["joining", "recording", "processing", "ready"])
        self.assertLess(self.stages[2][1] - self.stages[1][1], 6)
        path = self.job / "meeting.webm"
        media = path.read_bytes()
        self.assertTrue(media.startswith(b"\x1aE\xdf\xa3"))
        self.assertIn(b"\x1c\x53\xbb\x6b", media)  # Matroska Cues
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_streams",
                    "-show_format",
                    "-of",
                    "json",
                    str(path),
                ]
            )
        )
        self.assertEqual({s["codec_name"] for s in probe["streams"]}, {"vp8", "opus"})
        self.assertTrue(3 < float(probe["format"]["duration"]) < 7)
        frames = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-vf",
                "fps=5,scale=1:1",
                "-pix_fmt",
                "rgb24",
                "-f",
                "rawvideo",
                "-",
            ]
        )
        colors = list(zip(frames[::3], frames[1::3], frames[2::3]))
        self.assertTrue(any(r > b + 90 for r, g, b in colors), colors)
        self.assertTrue(any(b > r + 90 for r, g, b in colors), colors)
        pcm = array(
            "h",
            subprocess.check_output(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    "1",
                    "-i",
                    str(path),
                    "-t",
                    "1",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-f",
                    "s16le",
                    "-",
                ]
            ),
        )
        rms = math.sqrt(sum(x * x for x in pcm) / len(pcm))
        crossings = sum(a < 0 <= b for a, b in zip(pcm, pcm[1:]))
        self.assertGreater(rms, 500)
        self.assertAlmostEqual(crossings, 660, delta=10)
