"""Loopback-only desktop companion. The native launcher controls it over private pipes."""
import argparse
import asyncio
import logging
import os
import secrets
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn

from . import api, worker
from .filelock import lock_exclusive
if os.name == "nt":
    from . import speech as decoder, win_desktop
else:
    from . import mac_speech as decoder
from .archive import Store


def private_folder(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.is_symlink() or (folder.is_junction() if os.name == "nt" else folder.stat().st_mode & 0o077):
        raise PermissionError("Private directory required")


def archive(folder):
    private_folder(folder)
    path = folder / "archive.key"
    if not path.exists():
        if (folder / "archive.db").exists():
            raise FileNotFoundError("Missing archive key")
        with path.open("xb") as f:
            if os.name != "nt":
                os.fchmod(f.fileno(), 0o600)
            f.write(secrets.token_bytes(32))
            f.flush()
            os.fsync(f.fileno())
    if path.is_symlink() or (os.name != "nt" and path.stat().st_mode & 0o077):
        raise PermissionError("Private key required")
    return Store(folder, path.read_bytes())


async def transcribe(store):
    while True:
        try:
            if await asyncio.to_thread(worker.run_one, store, decoder.transcribe):
                continue
        except Exception as exc:
            logging.error("Voice queue failed: %s", type(exc).__name__)
        await asyncio.sleep(.8)


def unfinished(app, store):
    with store.db() as db:
        pending = db.execute("SELECT 1 FROM items WHERE state IN ('transcribing','queued') LIMIT 1").fetchone()
    return bool(pending or app.state.mutations or app.state.upload.locked() or app.state.recording.busy())


async def desktop(folder, check, replies):
    os.environ["MEET_TMP"] = str(folder)
    os.environ["MEET_ENABLE_JOIN"] = "0" if check else "1"
    os.environ.pop("MEET_CHROME", None)
    os.environ.pop("MEET_VOICES", None)
    os.environ["HF_HUB_OFFLINE"] = "1"
    private_folder(folder)
    with (folder / "instance.lock").open("ab") as lock, socket.socket() as sock:
        lock_exclusive(lock, blocking=False)
        store = archive(folder)
        key = secrets.token_hex(32)
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/meetings/"
        app = api.build(store, key)
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error",
                                               server_header=False, proxy_headers=False, ws="none"))
        web = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started:
            if web.done():
                raise RuntimeError("Could not start Voice")
            await asyncio.sleep(.025)
        jobs = asyncio.create_task(transcribe(store))
        controller = transport = None
        try:
            extension = None
            if os.name == "nt":
                extension = win_desktop.Extension(app.state.recording, folder, check)
                reader = win_desktop.Commands()
            elif not check:
                from companion.assistant_mac import serve
                controller = asyncio.create_task(serve(app.state.recording, folder))
            if os.name != "nt":
                reader = asyncio.StreamReader()
                transport, _ = await asyncio.get_running_loop().connect_read_pipe(
                    lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
            print("READY", file=replies, flush=True)
            while not web.done():
                command = asyncio.create_task(reader.readline())
                tasks = [web, command]
                if controller:
                    tasks.append(controller)
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                if controller and controller.done():
                    command.cancel()
                    await controller
                    raise RuntimeError("Extension listener stopped")
                if web.done():
                    command.cancel()
                    raise RuntimeError("Local server stopped")
                line = command.result().decode("ascii")
                if not line:
                    break
                if extension and line.startswith("EXT "):
                    print(await extension.dispatch(line), file=replies, flush=True)
                if line.strip() == "OPEN":
                    print("URL " + url + "login.html#" + api.ticket(key), file=replies, flush=True)
                if line.strip() == "QUIT":
                    if unfinished(app, store):
                        print("BUSY", file=replies, flush=True)
                    else:
                        break
        finally:
            app.state.closing = True
            if transport:
                transport.close()
            if controller:
                controller.cancel()
                await asyncio.gather(controller, return_exceptions=True)
            await app.state.recording.interrupt()
            server.should_exit = True
            await web
            jobs.cancel()
            await asyncio.gather(jobs, return_exceptions=True)


if __name__ == "__main__":
    # The desktop launcher expects a strict line protocol, even when native
    # decoders or third-party libraries print progress on descriptor 1.
    replies = os.fdopen(os.dup(1), "w", encoding="ascii", buffering=1)
    os.dup2(2, 1)
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--desktop", required=True, action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if os.name == "nt":
        win_desktop.configure()
    if args.check:
        with tempfile.TemporaryDirectory() as work:
            asyncio.run(desktop(Path(work), True, replies))
    else:
        folder = (win_desktop.archive_path() if os.name == "nt" else
                  Path.home() / "Library/Application Support/KESTIR Voice Local")
        asyncio.run(desktop(folder, False, replies))
