"""End-to-end tab capture and recovery. Synthetic local Chrome pages only."""

from pathlib import Path
import os, subprocess, sys, contextlib
from playwright.sync_api import sync_playwright

assert os.environ.get("CODEX_SANDBOX") != "seatbelt"
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
root = Path(sys.executable).resolve().parents[1]
pkg = root / "app"


def run():
    with (
        (out / "server-tab.log").open("w") as err,
        subprocess.Popen(
            [sys.executable, "-I", "-B", "-X", "utf8", "-m", "meetings.local", "--desktop", "--check"],
            cwd=pkg,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err,
            env={**os.environ, "PYTHONPATH": ""},
        ) as p,
    ):
        try:
            assert p.stdout.readline().strip() == b"READY"
            p.stdin.write(b"OPEN\n")
            p.stdin.flush()
            url = p.stdout.readline().decode().strip()[4:]
            assert url.startswith("http://127.0.0.1:")
            origin = url.split("/meetings/")[0]
            title = "SyntheticMeeting" + os.urandom(8).hex()
            with sync_playwright() as pw:
                b = pw.chromium.launch(
                    channel="chrome",
                    headless=True,
                    chromium_sandbox=True,
                    ignore_default_args=["--mute-audio"],
                    args=[
                        "--enable-usermedia-screen-capturing",
                        f"--auto-select-tab-capture-source-by-title={title}",
                        "--autoplay-policy=no-user-gesture-required",
                        "--disable-background-networking",
                        "--disable-renderer-backgrounding",
                        "--disable-background-timer-throttling",
                        "--disable-backgrounding-occluded-windows",
                        "--use-fake-device-for-media-stream",
                    ],
                )
                c = b.new_context(
                    viewport={"width": 1366, "height": 930}, service_workers="block", locale="cs-CZ"
                )
                c.route(
                    "**/*",
                    lambda r: (
                        r.continue_() if r.request.url.startswith((origin + "/", "blob:")) else r.abort()
                    ),
                )
                meeting = c.new_page()
                meeting.route(
                    origin + "/audio.wav",
                    lambda r: r.fulfill(
                        content_type="audio/wav", body=(pkg / "meetings/static/sample.wav").read_bytes()
                    ),
                )
                meeting.route(
                    origin + "/fixture",
                    lambda r: r.fulfill(
                        content_type="text/html",
                        body=f"""<!doctype html><title>{title}</title><body>Voice test
                <audio preload=auto src="/audio.wav"></audio>
                <script>var n=0;setInterval(()=>document.body.style.background=(n++%2?'#234':'#ddc'),400)</script>""",
                    ),
                )
                meeting.goto(origin + "/fixture")
                page = c.new_page()
                page.set_default_timeout(12000)
                errors = []
                responses = []
                page.on("pageerror", lambda e: errors.append(str(e)[:110]))
                page.on(
                    "response",
                    lambda r: (
                        responses.append((r.url.partition("?")[0].split("/")[-1], r.status))
                        if "/api/" in r.url
                        else None
                    ),
                )

                def click(s):
                    page.locator(s).first.click()

                def start(video, title):
                    page.bring_to_front()
                    click("#start-tab")
                    page.wait_for_selector("#permission[open]")
                    page.fill("#live-title", title)
                    if not video:
                        page.check("#tab-audio")
                    page.check("#consent")
                    assert page.evaluate("document.hasFocus()")
                    click("#confirm")
                    page.wait_for_selector("#finish", timeout=20000)
                    for i in range(90):
                        if responses.count(("checkpoint", 200)) >= 3:
                            break
                        page.wait_for_timeout(150)
                    assert responses.count(("checkpoint", 200)) >= 3, responses

                def listing():
                    return page.evaluate("fetch('api/list').then(r=>r.json())")

                try:
                    page.goto(url)
                    page.wait_for_selector(".sample button")
                    start(True, "synthetic video")
                    meeting.evaluate("document.querySelector('audio').play()")
                    meeting.wait_for_function("document.querySelector('audio').ended", timeout=38000)
                    page.wait_for_timeout(1450)
                    print("Recorded checkpoints", responses.count(("checkpoint", 200)), flush=True)
                    if os.environ.get("RECOVER_TEST"):
                        page.reload()
                        page.wait_for_selector("#drafts .primary", timeout=140000)
                        assert len(listing()["drafts"]) == 1 and not listing()["items"]
                        click("#drafts .primary")
                    else:
                        click("#finish")
                    page.wait_for_selector("#item video")
                    page.wait_for_function(
                        "() => { const v=document.querySelector('#item video'); return v && v.videoWidth>0 && v.duration>15 && Number.isFinite(v.duration) }",
                        timeout=25000,
                    )
                    print(
                        "Saved video",
                        page.locator("video").evaluate("v=>[v.duration,v.videoWidth]"),
                        flush=True,
                    )
                    raw = page.request.get(page.locator("video").evaluate("v=>v.src")).body()
                    (out / "recovered.webm").write_bytes(raw)
                    levels = subprocess.run(
                        [
                            str(root / "tools/ffmpeg.exe"),
                            "-hide_banner",
                            "-i",
                            str(out / "recovered.webm"),
                            "-vn",
                            "-af",
                            "volumedetect",
                            "-f",
                            "null",
                            "-",
                        ],
                        capture_output=True,
                        text=True,
                    )
                    print(
                        [l.partition("] ")[2] for l in levels.stderr.splitlines() if "volume:" in l],
                        flush=True,
                    )
                    page.wait_for_selector(
                        "#item .segments .segment, #item .task-state .status.red", timeout=150000
                    )
                    text = page.locator("#item").inner_text().lower()
                    assert "pátek" in text and "contract on monday" in text, text[:950]
                    assert len(listing()["items"]) == 1 and not listing()["drafts"]
                    print("Recognized", text[-580:], flush=True)
                    print(
                        "PASS captured Czech and English speech from a local video tab and transcribed both languages",
                        flush=True,
                    )
                    page.screenshot(path=out / "transcribed-video.png", full_page=True)
                    click("#back")
                    page.fill("#search", "Monday")
                    page.wait_for_selector(".hit")
                    click(".hit")
                    page.wait_for_selector("video")
                    for _ in range(60):
                        if page.locator("video").evaluate("v=>v.currentTime>=14 && !v.paused"):
                            break
                        page.wait_for_timeout(100)
                    else:
                        raise AssertionError("Playback did not seek")
                    print(
                        "PASS playback from search result.",
                        round(page.locator("video").evaluate("v=>v.currentTime"), 2),
                        flush=True,
                    )
                    page.locator("video").evaluate("v=>v.pause()")
                    assert not errors, errors
                except BaseException:
                    print("JS errors", errors, "recent responses", responses[-12:], flush=True)
                    print("state", page.locator("body").inner_text()[:850], flush=True)
                    page.screenshot(path=out / "failure-tab.png", full_page=True)
                    raise
                finally:
                    b.close()
            p.stdin.write(b"QUIT\n")
            p.stdin.flush()
            if p.stdout.readline().strip() == b"BUSY":
                p.stdin.close()
            assert p.wait(timeout=45) == 0
            print("PASS clean shutdown after media seek", flush=True)
        finally:
            if p.poll() is None:
                p.stdin.close()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p.wait(timeout=15)
                if p.poll() is None:
                    p.terminate()


if __name__ == "__main__":
    run()
