"""One private Google Meet guest job. The local app owns consent and deduplication."""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .filelock import lock_exclusive
else:  # Keep the standalone capture.py --job entry point.
    from filelock import lock_exclusive

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NAMES = {
    "cs": "KESTIR Voice | Záznam",
    "en": "KESTIR Voice | Recording",
    "sk": "KESTIR Voice | Záznam",
    "de": "KESTIR Voice | Aufnahme",
    "auto": "KESTIR Voice Záznam/Recording",
    "multi": "KESTIR Voice Záznam/Recording",
}


_ROOT = Path(__file__).parent
_LIMIT = 1024**3
_ADMISSION = 120
_ALONE = 60
_SILENCE = 60
_MISSING_CONTROLS = 3
_DURATION = 6 * 3600
_MEET = re.compile(r"https://meet\.google\.com/(?:meet/)?([a-z]{3}-[a-z]{4}-[a-z]{3})/?(?:\?[^#\s]*)?", re.I)
_NAME = re.compile(r"^(?:(?:enter )?your name|(?:zadejte )?(?:vaše|své) jméno)$", re.I)
_JOIN = re.compile(
    r"^(?:ask to join(?: the meeting)?|request to join|join now|požádat o (?:připojení|vstup)|připojit se(?: hned)?)$",
    re.I,
)
_MUTE = re.compile(r"^(?:turn off microphone|mute microphone|ztlumit mikrofon|vypnout mikrofon)\b", re.I)
_MUTED = re.compile(
    r"^(?:turn on microphone|unmute microphone|zapnout mikrofon|zrušit ztlumení mikrofonu)\b", re.I
)
_LEAVE = re.compile(r"^(?:leave (?:call|meeting)|opustit (?:hovor|schůzku)|ukončit hovor)\b", re.I)
_DENIED = re.compile(
    r"(?:can't|can’t|cannot|not allowed to) join|request to join was denied|you were removed|"
    r"nelze se připojit|nemůžete se připojit|žádost byla zamítnuta|připojení bylo zamítnuto",
    re.I,
)


class CaptureError(Exception):
    """Only fixed diagnostic codes are allowed in service logs."""


def _state(job, state):
    out = tempfile.NamedTemporaryFile(dir=job, delete=False)
    try:
        with out:
            out.write(state.encode("ascii"))
            out.flush()
            os.fsync(out.fileno())
        # Close the source before renaming. On Windows a reader may
        # briefly prevent replacement of the previous state.
        for attempt in range(11):
            try:
                os.replace(out.name, job / "state")
                return
            except PermissionError:
                if os.name != "nt" or attempt == 10:
                    raise
                time.sleep(0.01)
    except BaseException:
        Path(out.name).unlink(missing_ok=True)
        raise


def _settings(data, fixture):
    if not isinstance(data, dict):
        raise CaptureError("invalid_job")
    language, url = data.get("language"), data.get("url")
    if not isinstance(language, str) or language not in _NAMES or not isinstance(url, str):
        raise CaptureError("invalid_job")
    if fixture:
        if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}/fixture", url):
            raise CaptureError("invalid_fixture")
        return url, _NAMES[language]
    match = _MEET.fullmatch(url)
    if not match:
        raise CaptureError("invalid_meeting")
    return "https://meet.google.com/" + match[1].lower(), _NAMES[language]


def _devices(folder):
    camera, mic = folder / "logo.y4m", folder / "silence.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-f",
            "png_pipe",
            "-i",
            str(_ROOT / "bot.png"),
            "-vf",
            "scale=320:320,pad=640:360:160:20:black",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "5",
            "-frames:v",
            "1",
            "-f",
            "yuv4mpegpipe",
            str(camera),
        ],
        check=True,
        timeout=10,
        stderr=subprocess.DEVNULL,
        creationflags=_NO_WINDOW,
    )
    with wave.open(str(mic), "wb") as silence:
        silence.setnchannels(1)
        silence.setsampwidth(2)
        silence.setframerate(48000)
        silence.writeframes(bytes(96000))
    return [
        "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-video-capture={camera}",
        f"--use-file-for-fake-audio-capture={mic}",
    ]


async def _launch(pw, folder, title):
    if sys.platform == "darwin" and os.getenv("CODEX_SANDBOX") == "seatbelt":
        raise CaptureError("browser_not_allowed")
    binary = os.getenv("MEET_CHROME")
    options = {"executable_path": binary} if binary else {"channel": "chrome"}
    args = [
        "--enable-usermedia-screen-capturing",
        f"--auto-select-tab-capture-source-by-title={title}",
        "--autoplay-policy=no-user-gesture-required",
        "--disable-background-networking",
        "--disable-renderer-backgrounding",
        "--disable-background-timer-throttling",
        "--disable-backgrounding-occluded-windows",
        *_devices(folder),
    ]
    # Playwright's default --mute-audio also silences the recorded tab.
    return await pw.chromium.launch(
        **options,
        headless=True,
        chromium_sandbox=True,
        args=args,
        ignore_default_args=["--mute-audio"],
        timeout=15000,
    )


# Read only visible meeting controls. A number in a chat message is not a head count.
_COUNT = r"""() => {
  const visible = node => node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden'
  for (const node of document.querySelectorAll('button, [role=button]')) {
    if (!visible(node)) continue
    const name = node.getAttribute('aria-label') || node.getAttribute('data-tooltip') || ''
    if (!/^(show everyone|show (?:all )?(?:people|participants)|people|zobrazit (všechny|účastníky)|účastníci)\b/i.test(name)) continue
    const match = (name + ' ' + node.innerText).match(/\b(\d{1,4})\b/)
    if (match) return Number(match[1])
    for (const child of node.parentElement.children) {
      if (visible(child) && /^\d{1,4}$/.test(child.innerText?.trim())) return Number(child.innerText)
    }
  }
  const ids = [...document.querySelectorAll('[data-participant-id]')].filter(visible)
    .map(node => node.getAttribute('data-participant-id')).filter(Boolean)
  return new Set(ids).size || null
}"""


def _button(page, name):
    return page.get_by_role("button", name=name).first


async def _join(page, url, name):
    await page.goto(url, wait_until="domcontentloaded", timeout=25000)
    field = page.get_by_role("textbox", name=_NAME).or_(page.get_by_placeholder(_NAME)).first
    asked = muted = False
    while True:
        if page.url.split("?", 1)[0] != url:
            raise CaptureError("unexpected_navigation")
        if await page.get_by_text(_DENIED).first.is_visible():
            raise CaptureError("admission_denied")
        if asked:
            if await _button(page, _LEAVE).is_visible():
                if await _button(page, _MUTE).is_visible():
                    raise CaptureError("microphone_not_muted")
                if await _button(page, _MUTED).is_visible() and (await page.evaluate(_COUNT) or 0) >= 2:
                    return
        elif await field.is_visible():
            if await field.input_value() != name:
                await field.fill(name)
            if not muted and await _button(page, _MUTE).is_visible():
                await _button(page, _MUTE).click()
                muted = True
            if (
                await _button(page, _MUTED).is_visible()
                and await _button(page, _JOIN).is_visible()
                and await field.input_value() == name
            ):
                await _button(page, _JOIN).click()
                asked = True
        await asyncio.sleep(0.25)


def _check_tracks(path):
    # WebM tracks carry DURATION tags, not MP4 duration/nb_frames fields.
    # Count the actual packets, so a header without payload cannot pass.
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-f",
            "webm",
            "-count_packets",
            "-show_entries",
            "stream=codec_name,nb_read_packets,start_time:stream_tags=duration:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        check=True,
        timeout=30,
        creationflags=_NO_WINDOW,
    )
    if probe.stderr:
        raise CaptureError("unreadable_media")
    try:
        info = json.loads(probe.stdout)
        streams = info["streams"]
        length = float(info["format"]["duration"])
        ends = {}
        for track in streams:
            hours, minutes, seconds = track["tags"]["DURATION"].split(":")
            end = 3600 * int(hours) + 60 * int(minutes) + float(seconds)
            start = float(track["start_time"])
            if int(track["nb_read_packets"]) > 0 and -1 < start < end < _DURATION + 30:
                ends[track["codec_name"]] = end
    except (ValueError, KeyError, TypeError):
        raise CaptureError("missing_media_track") from None
    if len(streams) != 2 or set(ends) != {"vp8", "opus"} or not 0 < length < _DURATION + 30:
        raise CaptureError("missing_media_track")
    if (
        min(ends.values()) < length - 3
        or max(ends.values()) > length + 3
        or any(float(track["start_time"]) > 3 for track in streams)
    ):
        raise CaptureError("incomplete_media_track")


class _Encoder:
    """Remux the tab's VP8 and Opus into indexed WebM without a second live encode."""

    def __init__(self, path):
        self.path = path
        self.seq = 0
        self.received = 0
        self.near_limit = False
        self.process = None

    async def start(self):
        self.process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-n",
            "-protocol_whitelist",
            "pipe",
            "-f",
            "webm",
            "-i",
            "pipe:0",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c",
            "copy",
            "-fs",
            str(_LIMIT),
            "-f",
            "webm",
            str(self.path),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            creationflags=_NO_WINDOW,
        )

    async def put(self, source, seq, encoded):
        if (
            seq != self.seq
            or len(encoded) > 8 * 1024**2
            or self.process.returncode is not None
            or shutil.disk_usage(self.path.parent).free < 128 * 1024**2
        ):
            raise CaptureError("invalid_chunk_or_capacity")
        chunk = base64.b64decode(encoded, validate=True)
        self.received += len(chunk)
        # Keep room for the browser queue, final packet, mux overhead and seek index.
        if self.received >= _LIMIT - 32 * 1024**2:
            self.near_limit = True
        self.process.stdin.write(chunk)
        await asyncio.wait_for(self.process.stdin.drain(), 8)
        self.seq += 1

    async def close(self):
        if self.process is None:
            return
        self.process.stdin.close()
        try:
            code = await asyncio.wait_for(self.process.wait(), 30)
        except asyncio.TimeoutError:
            self.process.kill()
            await self.process.wait()
            raise CaptureError("encoder_timeout") from None
        if code != 0 or not self.seq:
            raise CaptureError("encoder_failed")
        size = self.path.stat().st_size
        if not 0 < size < _LIMIT:
            raise CaptureError("recording_limit")
        # FlushFileBuffers on Windows requires a writable handle.
        with self.path.open("r+b") as media:
            os.fsync(media.fileno())
        await asyncio.to_thread(_check_tracks, self.path)


async def _controller(context, page, title, encoder):
    control = await context.new_page()
    address = "http://127.0.0.1/" + secrets.token_hex(16)

    # Intercept the local control page in memory. There is no HTTP listener.
    async def serve(route):
        if route.request.url == address:
            await route.fulfill(content_type="text/html", body="<title>Recorder</title>")
        else:
            await route.abort()

    await control.route("**/*", serve)
    await control.goto(address)
    await control.expose_binding("persistChunk", encoder.put)
    await control.evaluate((_ROOT / "capture.js").read_text(encoding="utf-8"))
    if len(context.pages) != 2:
        raise CaptureError("unexpected_tab")
    old = await page.title()
    await page.evaluate("name => { document.title = name }", title)
    await asyncio.sleep(0.2)
    if await page.title() != title:
        raise CaptureError("wrong_source")
    await encoder.start()
    await control.evaluate("() => capture.begin()")
    await page.evaluate("name => { document.title = name }", old)
    # The guest receives the foreground video layout in this isolated headless browser.
    await page.bring_to_front()
    return control


async def _record(job, page, control, url, encoder):
    _state(job, "recording")
    started = time.monotonic()
    others = controls = started
    silent = False
    while True:
        if encoder.near_limit is True:
            (job / "partial").touch()
            break
        if (job / "stop").exists() or time.monotonic() - started >= _DURATION:
            break
        if page.url.split("?", 1)[0] != url:
            break
        # A transient toolbar rerender must not end the entire meeting.
        if await _button(page, _LEAVE).is_visible():
            controls = time.monotonic()
        elif time.monotonic() - controls >= _MISSING_CONTROLS:
            break
        if await _button(page, _MUTE).is_visible():
            raise CaptureError("microphone_not_muted")
        if (await page.evaluate(_COUNT) or 0) >= 2:
            others = time.monotonic()
        if time.monotonic() - others >= _ALONE:
            break
        health = await asyncio.wait_for(
            control.evaluate("() => capture.healthy() ? capture.silentFor() : null"), 5
        )
        if encoder.process.returncode is not None or health is None:
            raise CaptureError("recording_interrupted")
        if silent != (health >= _SILENCE):
            silent = not silent
            _state(job, "silent" if silent else "recording")
        await asyncio.sleep(0.8)
    # Stop tracks synchronously, then disconnect the guest before waiting for
    # the last local chunk and the encoder. No hang-up dialog can delay exit.
    await asyncio.wait_for(control.evaluate("() => { window.done = capture.finish() }"), 3)
    _state(job, "processing")
    await page.close()
    finished = await asyncio.wait_for(control.evaluate("() => window.done"), 12)
    if not finished:
        raise CaptureError("final_chunk_failed")


async def _until_stop(job, operation, timeout):
    task = asyncio.create_task(operation)
    deadline = time.monotonic() + timeout
    try:
        while not task.done():
            if (job / "stop").exists():
                raise CaptureError("cancelled")
            if time.monotonic() >= deadline:
                raise CaptureError("timeout")
            await asyncio.wait({task}, timeout=0.2)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def _session(job, folder, url, name, fixture):
    from playwright.async_api import async_playwright

    marker = "KestirCapture" + secrets.token_hex(16)
    encoder = _Encoder(folder / "output.webm")
    async with async_playwright() as pw:
        browser = await _launch(pw, folder, marker)
        context = None
        try:
            context = await browser.new_context(
                viewport={"width": 1280, "height": 720},
                locale="en-US",
                accept_downloads=False,
                service_workers="block",
            )
            context.set_default_timeout(3000)
            if fixture:

                async def local_only(route):
                    if route.request.url == url:
                        await route.continue_()
                    else:
                        await route.abort()

                await context.route("**/*", local_only)
            authority = urlsplit(url)
            await context.grant_permissions(
                ["microphone", "camera"], origin=f"{authority.scheme}://{authority.netloc}"
            )
            page = await context.new_page()
            if not fixture:

                async def meeting_only(route):
                    req = route.request
                    if (
                        req.is_navigation_request()
                        and req.frame == page.main_frame
                        and req.url.split("?", 1)[0] != url
                    ):
                        await route.abort()
                    else:
                        await route.continue_()

                await page.route("**/*", meeting_only)
            await _until_stop(job, _join(page, url, name), _ADMISSION)
            try:
                control = await _until_stop(job, _controller(context, page, marker, encoder), 30)
            except CaptureError as exc:
                if str(exc) == "timeout":
                    raise CaptureError("capture_timeout") from None
                raise
            try:
                await _record(job, page, control, url, encoder)
            except Exception as exc:
                # Salvage only an admitted, started capture with previous chunks.
                # Encoder.close below still has to finalize and validate both tracks.
                if (
                    not encoder.seq
                    or (job / "revoked").exists()
                    or (isinstance(exc, CaptureError) and str(exc) == "microphone_not_muted")
                ):
                    raise
                (job / "partial").touch()
                _state(job, "processing")
                print("capture: interrupted, validating partial", file=sys.stderr)
        finally:
            # Preserve the primary admission/capture exception on an empty pipe.
            interrupted = sys.exc_info()[0] is not None
            if context is not None:
                with suppress(Exception):
                    await asyncio.wait_for(context.close(), 3)
            closed = await asyncio.gather(encoder.close(), browser.close(), return_exceptions=True)
            if not interrupted:
                for error in closed:
                    if isinstance(error, BaseException):
                        raise error
    if (job / "revoked").exists():
        raise CaptureError("cancelled")
    # Publish only a validated recording and never overwrite an existing one.
    # Windows rename is exclusive and also works on volumes without hard links.
    if os.name == "nt":
        encoder.path.rename(job / "meeting.webm")
    else:
        os.link(encoder.path, job / "meeting.webm")


async def run_job(job, *, fixture=False):
    """Production CLI accepts only canonical Meet links. Fixture tests stay on loopback."""
    job = Path(job).absolute()
    if job.is_symlink() or (os.name == "nt" and job.is_junction()) or not job.is_dir():
        return 1
    try:
        with (job / "job.json").open("rb") as source:
            try:
                lock_exclusive(source, blocking=False)
            except BlockingIOError:
                return 1
            if (job / "meeting.webm").exists() or (job / "state").exists():
                return 1
            try:
                _state(job, "joining")
                if (job / "stop").exists():
                    raise CaptureError("cancelled")
                if not fixture and os.getenv("MEET_ENABLE_JOIN") != "1":
                    raise CaptureError("joining_disabled")
                raw = source.read(4097)
                if len(raw) > 4096:
                    raise CaptureError("invalid_job")
                url, name = _settings(json.loads(raw), fixture)
                with tempfile.TemporaryDirectory(dir=job, prefix=".capture-") as working:
                    await _session(job, Path(working), url, name, fixture)
                _state(job, "ready")
                return 0
            except Exception as exc:
                if isinstance(exc, CaptureError) and str(exc) in ("admission_denied", "timeout", "unexpected_navigation", "capture_timeout"):
                    (job / "reason").write_text(str(exc), encoding="ascii")
                _state(job, "failed")
                print(
                    "capture:",
                    str(exc) if isinstance(exc, CaptureError) else type(exc).__name__,
                    file=sys.stderr,
                )
                return 1
    except OSError:
        return 1


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", type=Path, required=True)
    raise SystemExit(asyncio.run(run_job(parser.parse_args().job)))
