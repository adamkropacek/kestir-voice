"""Opt-in acceptance test of the packaged UI. No external meeting or real device."""
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
import time
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
RESOURCES = (Path(sys.executable).resolve().parents[1] / "app" if os.name == "nt"
             else ROOT / "KESTIR Voice Local.app/Contents/Resources")


@unittest.skipUnless(
    os.getenv("MEET_CAPTURE_E2E") == "1" and os.getenv("VOICE_INTERACTIVE_QA") == "1"
    and ((sys.stdin is not None and sys.stdin.isatty())
         or (os.name == "nt" and os.getenv("VOICE_WINDOWS_QA") == "1"))
    and os.getenv("CODEX_SANDBOX") != "seatbelt",
    "Opt-in isolated Chrome test",
)
class LocalBrowserTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue((RESOURCES / "meetings/local.py").exists(), "Run ./setup.sh first")
        self.server = subprocess.Popen(
            [sys.executable, "-B", "-m", "meetings.local", "--desktop", "--check"],
            cwd=RESOURCES, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            env={**os.environ, "PYTHONPATH": "", "HF_HUB_OFFLINE": "1"},
        )
        reads = self.enterContext(ThreadPoolExecutor(max_workers=1))
        self.addCleanup(self.shutdown)
        self.assertEqual(reads.submit(self.server.stdout.readline).result(25).strip(), b"READY")
        self.server.stdin.write(b"OPEN\n")
        self.server.stdin.flush()
        url = reads.submit(self.server.stdout.readline).result(8).decode().strip()[4:]
        self.assertTrue(url.startswith("http://127.0.0.1:"))
        origin = url.split("/meetings/")[0]
        title = "VoiceFixture" + secrets.token_hex(12)
        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(
            channel="chrome", headless=True, chromium_sandbox=True, ignore_default_args=["--mute-audio"], args=[
                "--enable-usermedia-screen-capturing", "--auto-select-tab-capture-source-by-title=" + title,
                "--autoplay-policy=no-user-gesture-required", "--disable-background-networking",
                "--disable-renderer-backgrounding", "--disable-background-timer-throttling",
                "--disable-backgrounding-occluded-windows", "--use-fake-device-for-media-stream",
            ],
        )
        self.addCleanup(browser.close)
        ctx = browser.new_context(service_workers="block")
        ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/")
                  else route.abort())
        source = ctx.new_page()
        # An artificial tone and changing colors provide real browser media tracks.
        source.route(origin + "/fixture", lambda route: route.fulfill(content_type="text/html", body=f"""
          <!doctype html><title>{title}</title><body>Voice test
          <script>
            let n = 0;
            setInterval(() => document.body.style.background = n++ % 2 ? '#234' : '#ddc', 400);
            const ac = new AudioContext(), osc = ac.createOscillator(), gain = ac.createGain();
            gain.gain.value = 0; window.tone = gain;
            osc.connect(gain).connect(ac.destination);
            osc.start();
          </script>"""))
        source.goto(origin + "/fixture")
        self.source = source
        self.page = ctx.new_page()
        self.page.set_default_timeout(20000)
        self.checkpoints = []
        self.page.on("response", lambda r: self.checkpoints.append(r.status)
                     if r.url.endswith("/api/checkpoint") else None)
        self.page.goto(url)
        self.page.wait_for_selector("#open-import:enabled")

    def shutdown(self):
        self.server.stdin.close()
        try:
            self.server.wait(timeout=25)
        except subprocess.TimeoutExpired:
            self.server.kill()
            self.server.wait()
            self.fail("Desktop service did not stop")
        finally:
            self.server.stdout.close()

    def start_capture(self, video):
        self.checkpoints.clear()
        page = self.page
        page.bring_to_front()
        page.click("#start-tab")
        page.fill("#live-title", "Synthetic recording")
        if not video:
            page.check("#tab-audio")
        page.check("#consent")
        page.click("#confirm")
        page.wait_for_selector("#finish")
        self.source.evaluate("tone.gain.value = 0.02")
        deadline = time.monotonic() + 16
        while len(self.checkpoints) < 3 and time.monotonic() < deadline:
            page.wait_for_timeout(150)
        self.assertEqual(self.checkpoints[:3], [200] * 3, page.locator("body").inner_text()[:600])

    def archive(self):
        return self.page.evaluate("fetch('api/list').then(r=>r.json())")

    def test_tab_recovery_discard_and_retry(self):
        page = self.page
        self.start_capture(True)
        page.reload()
        page.wait_for_selector("#drafts .primary")
        self.assertEqual(len(self.archive()["drafts"]), 1)
        self.assertFalse(self.archive()["items"])
        page.click("#drafts .primary")
        video = page.locator("#item video")
        video.evaluate("v=>v.play()")
        page.wait_for_timeout(400)
        self.assertTrue(video.evaluate("v=>v.videoWidth>0 && v.duration>1 && v.currentTime>0"))
        self.assertTrue(self.archive()["items"][0]["partial"])
        self.assertFalse(self.archive()["drafts"])
        page.click("#back")
        self.start_capture(False)
        with page.expect_response(lambda r: r.url.endswith("/api/live") and r.request.method == "POST"
                                  and r.request.post_data_json.get("action") == "release") as released:
            page.click("#discard")
        self.assertEqual(released.value.status, 200)
        self.assertEqual(len(self.archive()["items"]), 1)
        self.assertFalse(self.archive()["drafts"])
        self.start_capture(False)
        page.route("**/api/import?*", lambda r: r.fulfill(
            status=507, content_type="application/json", body='{"error":"low_disk"}'), times=1)
        page.click("#finish")
        page.wait_for_selector("#ongoing .secondary:not(.stop)")
        page.click("#ongoing .primary")
        page.wait_for_selector("#item audio")
        self.assertTrue(page.locator("audio").evaluate(
            "a=>a.readyState ? a.duration>1 : new Promise(ok=>a.onloadedmetadata=()=>ok(a.duration>1))"))
        self.assertEqual(len(self.archive()["items"]), 2)
        self.assertFalse(self.archive()["drafts"])
        page.click("#logout")
        page.wait_for_selector("#login")
        self.assertEqual(page.evaluate("fetch('api/list').then(r=>r.status)"), 401)
