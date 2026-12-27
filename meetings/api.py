"""Private ASGI interface. Only the owner can import, play media or admit the meeting guest."""

import asyncio
import hmac
import json
import logging
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from .live import Live
from .recovery import MAX_PART, pending
from .archive import JSON_LIMIT, LIMIT, Problem, kind, tab_limit

STATIC = Path(__file__).parent / "static"
# Browsers share loopback cookies across ports. Keep this standalone archive
# independent of other local Voice editions.
COOKIE = "kestir_voice_local"
ROOT = "/meetings/"
ASSETS = {
    "index.html",
    "tab.js",
    "sample.wav",
    "voice.js",
    "voice.css",
    "fonts/KESTIR.woff2",
    "icon.png",
    "meetings.js",
    "meetings.css",
    "login.js",
    "login.html",
    "fonts/Geist-latin.woff2",
    "fonts/Geist-latin-ext.woff2",
}
SECURITY = {
    "Cache-Control": "private, no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Robots-Tag": "noindex,nofollow",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; media-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
}


class MediaResponse(StreamingResponse):
    """Close the encrypted file even when the player cancels a range to seek."""

    def __init__(self, chunks, **kwargs):
        self.chunks = chunks
        super().__init__(chunks, **kwargs)

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Starlette's threadpool iterator can outlive a disconnected client.
            # Waiting for garbage collection keeps the archive locked on Windows.
            self.chunks.close()


def interval(header, size):
    if not header:
        return 0, size - 1
    match = re.fullmatch(r"bytes=(\d{0,16})-(\d{0,16})", header)
    if not match or not any(match.groups()):
        raise ValueError()
    a, b = match.groups()
    if not a:
        lo, hi = max(0, size - int(b)), size - 1
    else:
        lo, hi = int(a), min(size - 1, int(b) if b else size - 1)
    if not 0 <= lo <= hi < size:
        raise ValueError()
    return lo, hi


def ticket(key):
    seed = str(int(time.time())) + "-" + secrets.token_hex(16)
    return seed + "-" + hmac.digest(key.encode(), seed.encode(), "sha256").hex()


def login(store, key, value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{10}-[a-f0-9]{32}-[a-f0-9]{64}", value):
        raise Problem("forbidden", 403)
    seed, sig = value.rsplit("-", 1)
    if not (
        0 <= time.time() - int(seed[:10]) <= 60
        and hmac.compare_digest(sig, hmac.digest(key.encode(), seed.encode(), "sha256").hex())
    ):
        raise Problem("forbidden", 403)
    token = secrets.token_hex(32)
    with store.db(True) as db:
        db.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        if not db.execute(
            "INSERT OR IGNORE INTO sessions VALUES(?,?)", ("used:" + store.digest(sig), time.time() + 90)
        ).rowcount:
            raise Problem("forbidden", 403)
        db.execute("INSERT INTO sessions VALUES(?,?)", (store.digest(token), time.time() + 12 * 3600))
        store.audit(db, "owner", "login")
    return token


async def small_json(request):
    body = bytearray()
    async for b in request.stream():
        if len(body) + len(b) > 8192:
            raise Problem("too_large", 413)
        body.extend(b)
    try:
        doc = json.loads(body)
    except (ValueError, RecursionError):
        raise Problem()
    if not isinstance(doc, dict):
        raise Problem()
    return doc


def build(store, key, live=None):
    live = live or Live(store)
    upload_lock = asyncio.Lock()

    async def dispatch(req):
        path = req.path_params["path"]
        post = req.method == "POST"
        h = req.headers
        if not re.fullmatch(r"(127[.]0[.]0[.]1|localhost)(:[0-9]{1,5})?", h.get("host", "")):
            raise Problem("forbidden", 403)
        if path.startswith("api/") and (
            h.get("sec-fetch-site") in ("cross-site", "same-site")
            or h.get("origin", "http://" + h["host"]) != "http://" + h["host"]
        ):
            raise Problem("forbidden", 403)
        if post and (
            h.get("x-meetings") != "1"
            or h.get("sec-fetch-site", "same-origin") != "same-origin"
            or h.get("origin", "http://" + h["host"]) != "http://" + h["host"]
        ):
            raise Problem("forbidden", 403)
        if path == "login" and post:
            token = login(store, key, (await small_json(req)).get("ticket"))
            response = JSONResponse({"ok": True})
            response.set_cookie(COOKIE, token, max_age=43200, httponly=True, samesite="strict", path=ROOT)
            return response
        sid = store.digest(req.cookies.get(COOKIE, ""))
        with store.db() as db:
            owner = bool(db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>?", (sid, time.time())).fetchone())
        if not owner:
            if not post and path in (
                "",
                "login.html",
                "login.js",
                "meetings.css",
                "icon.png",
                "fonts/Geist-latin.woff2",
                "fonts/Geist-latin-ext.woff2",
            ):
                return FileResponse(STATIC / (path or "login.html"))
            raise Problem("forbidden", 401)
        actor = "owner"
        if path == "api/live":
            result = await live.action(await small_json(req)) if post else live.state()
            return JSONResponse(result)
        if post and path == "api/checkpoint":
            index = h.get("x-voice-index", "")
            length = h.get("content-length", "")
            if not re.fullmatch("[0-9]{1,6}", index) or not re.fullmatch("[0-9]{1,12}", length):
                raise Problem()
            if int(length) > MAX_PART:
                raise Problem("too_large", 413)
            data = bytearray()
            async for chunk in req.stream():
                if len(data) + len(chunk) > int(length):
                    raise Problem("too_large", 413)
                data.extend(chunk)
            if len(data) != int(length):
                raise Problem()
            await live.checkpoint(h.get("x-voice-lease"), int(index), bytes(data))
            return JSONResponse({"ok": True})
        if not post and (path or "index.html") in ASSETS:
            return FileResponse(STATIC / (path or "index.html"))
        if post and path == "logout":
            with store.db(True) as db:
                db.execute("DELETE FROM sessions WHERE id=?", (sid,))
                store.audit(db, actor, "logout")
            res = JSONResponse({"ok": True})
            res.delete_cookie(COOKIE, path=ROOT)
            return res
        q = req.query_params
        if path == "api/list" and not post:
            query = q.get("q", "")
            if len(query) > 180:
                raise Problem()
            with store.db() as db:
                store.audit(db, actor, "search" if query else "list")
            items = await run_in_threadpool(store.search, query)
            drafts = await run_in_threadpool(pending, store, live.protected())
            return JSONResponse(dict(items=items, upload=True, low_disk=store.low(), drafts=drafts,
                                     sample=(STATIC / "sample.wav").is_file()))
        if path == "api/import" and post:
            filename = q.get("filename", "")
            ext = kind(filename)
            if len(filename) > 400 or not filename or "\x00" in filename:
                raise Problem()
            tab = q.get("tab") == "1"
            cap = tab_limit(filename) if tab else (JSON_LIMIT if ext == "json" else LIMIT)
            length = h.get("content-length", "")
            if not length.isdecimal() or len(length) > 12:
                raise Problem()
            length = int(length)
            if length > cap:
                raise Problem("too_large", 413)
            if upload_lock.locked():
                raise Problem("conflict", 409)
            if store.low(length):
                raise Problem("low_disk", 507)
            async with upload_lock:
                with tempfile.TemporaryFile(dir=os.environ.get("MEET_TMP", None)) as f:
                    async for chunk in req.stream():
                        if f.tell() + len(chunk) > length:
                            raise Problem("too_large", 413)
                        f.write(chunk)
                    if f.tell() != length:
                        raise Problem()
                    ref = await run_in_threadpool(
                        store.ingest_tab if tab else store.ingest,
                        f,
                        filename,
                        q.get("language", "auto"),
                        q.get("title", ""),
                        q.get("firm", ""),
                        partial=q.get("partial") == "1",
                    )
                    return JSONResponse({"id": ref})
        match = re.fullmatch(r"api/(item|media|retry)/([a-f0-9]{32})", path)
        if not match:
            raise Problem("not_found", 404)
        op, ref = match.groups()
        if post != (op == "retry"):
            raise Problem("invalid", 405)
        with store.db(True) as db:
            m = store.item(db, ref)
            store.audit(db, actor, op, ref)
            if op == "item":
                return JSONResponse(store.public(m))
            if op == "retry":
                if m["status"] != "failed" or not m["media"]:
                    raise Problem("conflict", 409)
                m.update(status="queued", attempts=0)
                m.pop("error", None)
                store.save(db, m)
                return JSONResponse({"id": ref})
        if not m["media"]:
            raise Problem("not_found", 404)
        size = m["size"]
        try:
            lo, hi = interval(h.get("range"), size)
        except ValueError:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        headers = {"Accept-Ranges": "bytes", "Content-Length": str(hi - lo + 1), "Content-Type": m["type"]}
        if h.get("range"):
            headers["Content-Range"] = f"bytes {lo}-{hi}/{size}"
        code = 206 if h.get("range") else 200
        if req.method == "HEAD":
            return Response(status_code=code, headers=headers)
        return MediaResponse(store.chunks(m, lo, hi), status_code=code, headers=headers)

    async def safe(req):
        post = req.method == "POST"
        if post:
            app.state.mutations += 1
        try:
            if app.state.closing:
                raise Problem("unavailable", 503)
            result = await dispatch(req)
        except Problem as ex:
            result = JSONResponse({"error": ex.code}, ex.status)
        except Exception as ex:
            logging.error("Voice request failed: %s", type(ex).__name__)
            result = JSONResponse({"error": "unavailable"}, 503)
        finally:
            if post:
                app.state.mutations -= 1
        result.headers.update(SECURITY)
        return result

    app = Starlette(routes=[Route(ROOT + "{path:path}", safe, methods=["GET", "POST"])])
    app.state.recording = live
    app.state.upload = upload_lock
    app.state.mutations = 0
    app.state.closing = False
    return app
