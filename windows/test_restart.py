"""Exercise the unpacked Windows service twice with a disposable user archive."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from contextlib import contextmanager

from playwright.sync_api import sync_playwright


@contextmanager
def archive(profile):
    env = {**os.environ, "LOCALAPPDATA": str(profile)}
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", "-m", "meetings.local", "--desktop"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as child:
        try:
            assert child.stdout.readline().strip() == b"READY"
            child.stdin.write(b"OPEN\n")
            child.stdin.flush()
            url = child.stdout.readline().decode().strip()[4:]
            assert url.startswith("http://127.0.0.1:")
            yield url
            child.stdin.write(b"QUIT\n")
            child.stdin.flush()
            assert not child.stdout.readline().strip()
        finally:
            child.stdin.close()
            assert child.wait(timeout=45) == 0


def open_archive(browser, url):
    ctx = browser.new_context(service_workers="block", locale="cs-CZ")
    origin = url.partition("/meetings/")[0]
    ctx.route(
        "**/*", lambda r: r.continue_() if r.request.url.startswith((origin + "/", "blob:")) else r.abort()
    )
    page = ctx.new_page()
    page.goto(url)
    page.wait_for_selector("#open-import:enabled", timeout=25000)
    return page


def main():
    if os.name != "nt":
        raise SystemExit("Use the Python runtime from the Windows ZIP.")
    with tempfile.TemporaryDirectory(prefix="Voice uživatel ") as tmp, sync_playwright() as pw:
        profile = Path(tmp).resolve()
        b = pw.chromium.launch(
            channel="chrome", headless=True, chromium_sandbox=True, args=["--disable-background-networking"]
        )
        try:
            with archive(profile) as url:
                page = open_archive(b, url)
                page.click(".sample button")
                page.wait_for_selector("#item .segments .segment", timeout=240000)
                item = page.locator("#item").inner_text().lower()
                assert "korun" in item and "monday" in item
                print("PASS first run, synthetic bilingual demo, local transcription", flush=True)
                page.context.close()
            root = profile / "KESTIR Voice Local"
            assert (root / "archive.key").stat().st_size == 32
            assert len(list(root.glob("*.enc"))) == 1
            assert not list(root.glob("*.wav"))
            assert b"contract on Monday" not in (root / "archive.db").read_bytes()
            with archive(profile) as url:
                page = open_archive(b, url)
                page.fill("#search", "monday")
                page.locator(".hit").first.click()
                page.wait_for_selector("#item .exports")
                assert "korun" in page.locator("#item").inner_text().lower()
                for index in (0, 1):
                    with page.expect_download() as downloaded:
                        page.locator("#item .exports button").nth(index).click()
                    payload = downloaded.value.path().read_text(encoding="utf-8")
                    assert "monday" in payload.lower() and "korun" in payload.lower()
                    if index:
                        assert len(json.loads(payload)["segments"]) >= 2
                page.context.close()
            print("PASS encrypted archive reopened after restart, search, TXT and JSON exports", flush=True)
        finally:
            b.close()


if __name__ == "__main__":
    main()
