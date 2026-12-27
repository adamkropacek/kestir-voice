"""One explicitly authorised guest. No calendar credentials, extensions or account access."""
import asyncio
import json
import secrets
import threading
import time

from . import capture
from .archive import LIMIT, TAB_VIDEO, Problem, iso, tab_limit
from .recovery import Draft
from .speech import LANGS


class Live:
    def __init__(self, store, runner=None):
        self.store = store
        self.runner = runner or capture.run_job
        self.room = None
        self.current = None
        self.task = None
        self.lock = threading.Lock()
        self.tab = None
        self.tab_until = 0
        self.draft = None
        self.recovering = None
        self.writing = False

    def busy(self):
        return bool(self.writing or self.recovering or (self.task is not None and not self.task.done())
                    or self.tab_until > time.monotonic())

    def protected(self):
        refs = {self.recovering}
        if self.task and not self.task.done():
            refs.add(self.current["id"])
        if self.draft and (self.writing or self.tab_until > time.monotonic()):
            refs.add(self.draft.ref)
        return refs

    def _renew(self, lease):
        # A sleeping computer may miss its heartbeat. Only the original tab can
        # reclaim an expired reservation, and only before another owner steps in.
        if not self.tab or lease != self.tab or self.recovering or (self.task and not self.task.done()):
            raise Problem("conflict", 409)
        self.tab_until = time.monotonic() + 120

    async def checkpoint(self, lease, index, data):
        self._renew(lease)
        if self.writing or self.draft.next != index:
            raise Problem("conflict", 409)
        self.writing = True
        try:
            if not self.draft.path.exists():
                self.draft.create(*self.tab_info)
            await asyncio.to_thread(self.draft.append, index, data)
        finally:
            self.writing = False

    async def recover(self, ref, action):
        draft = Draft(self.store, ref)
        if self.busy():
            raise Problem("busy", 409)
        if action not in ("recover", "discard_draft"):
            raise Problem()
        draft.info()
        if self.draft and self.draft.ref == ref:
            self.tab = self.draft = None
        self.recovering = ref
        try:
            result = {"ok": True}
            if action == "recover":
                result["id"] = await asyncio.to_thread(draft.restore)
            draft.clear()
            if self.current and self.current["id"] == ref:
                self.current = None
            return result
        finally:
            self.recovering = None

    def state(self):
        if self.tab_until > time.monotonic():
            return {"status": "tab_busy"}
        if not self.current:
            return {"status": "idle"}
        d = self.current.copy()
        if self.busy() and d["status"] in ("joining", "recording", "silent"):
            try:
                status = (self.job / "state").read_text(encoding="ascii")
                if status in ("recording", "silent", "processing"):
                    d["status"] = status
            except (FileNotFoundError, PermissionError):
                pass
        return d

    async def action(self, data):
        op = data.get("action")
        if op in ("recover", "discard_draft"):
            return await self.recover(data.get("id"), op)
        if op == "tab":
            if data.get("consent") is not True:
                raise Problem("forbidden", 403)
            if self.busy():
                raise Problem("busy", 409)
            # Checkpoints, upload, indexed WebM and archive briefly coexist.
            filename = TAB_VIDEO if data.get("video") is True else "voice-tab.webm"
            language, title = data.get("language", "auto"), data.get("title", "")
            if language not in LANGS or not isinstance(title, str):
                raise Problem()
            if self.store.low(4 * tab_limit(filename)):
                raise Problem("low_disk", 507)
            with self.store.db() as db:
                self.store.audit(db, "owner", "tab_consent")
            self.tab = secrets.token_hex(16)
            self.draft = Draft(self.store, secrets.token_hex(16))
            self.tab_info = (filename, language, title.strip()[:180], iso())
            self.tab_until = time.monotonic() + 120
            return {"lease": self.tab}
        if op in ("renew", "release"):
            self._renew(data.get("lease"))
            if op == "release":
                if self.writing:
                    raise Problem("conflict", 409)
                if data.get("clear") is True or not self.draft.available():
                    self.draft.clear()
                self.tab = self.draft = None
                self.tab_until = 0
            return {"ok": True}
        if op == "join":
            if data.get("consent") is not True:
                raise Problem("forbidden", 403)
            if self.busy():
                raise Problem("busy", 409)
            if self.store.low(2 * LIMIT):
                raise Problem("low_disk", 507)
            try:
                url, name = capture._settings(data, False)
            except capture.CaptureError:
                raise Problem("invalid_meeting") from None
            if len(url) > 160 or not isinstance(data.get("title", ""), str):
                raise Problem()
            ref = secrets.token_hex(16)
            self.tab = self.draft = None
            title = data.get("title", "").strip()[:180] or "Google Meet"
            draft = Draft(self.store, ref).create("meeting.webm", data["language"], title)
            try:
                job = draft.path
                (job / "job.json").write_text(json.dumps(dict(url=url, language=data["language"])), encoding="utf-8")
                with self.store.db() as db:
                    self.store.audit(db, "owner", "join_consent", ref)
            except Exception:
                draft.clear()
                raise
            self.guest, self.job = draft, job
            self.room = url
            self.current = dict(id=ref, status="joining", title=title,
                                guest=name, language=data["language"], date=iso(), started=int(time.time()))
            self.revoked = self.committed = False
            self.task = asyncio.create_task(self._run())
        elif op == "dismiss":
            if self.busy() or not self.current or data.get("id") != self.current["id"]:
                raise Problem("conflict", 409)
            self.current = None
        elif op in ("finish", "discard"):
            if not self.current or data.get("id") != self.current["id"] or not self.task or self.task.done():
                raise Problem("conflict", 409)
            with self.lock:
                if self.committed or self.revoked:
                    raise Problem("conflict", 409)
                if op == "discard":
                    self.revoked = True
                    (self.job / "revoked").touch()
                elif self.state()["status"] not in ("recording", "silent"):
                    raise Problem("conflict", 409)
                (self.job / "stop").touch()
                self.current["status"] = "stopping" if self.revoked else "processing"
        else:
            raise Problem()
        return self.state()

    def _ingest(self):
        def publish(db, ref):
            # Reject a late cancellation even after encryption has started.
            with self.lock:
                if self.revoked:
                    raise Problem("cancelled", 409)
                self.committed = True
                self.store.audit(db, "owner", "recorded", ref)

        return self.guest.restore(publish)

    async def interrupt(self):
        if self.task and not self.task.done():
            with self.lock:
                if not self.committed and not self.revoked:
                    if not (self.job / "stop").exists():
                        (self.job / "partial").touch()
                    (self.job / "stop").touch()
            await self.task

    async def _run(self):
        try:
            code = await self.runner(self.job)
            if code or self.revoked:
                error = self.job / "reason"
                reason = error.read_text(encoding="ascii") if error.is_file() else "join_failed"
                if reason not in ("admission_denied", "timeout", "capture_timeout", "unexpected_navigation"):
                    reason = "join_failed"
                self.current.update(status="failed", error=reason)
            else:
                self.current["status"] = "processing"
                ref = await asyncio.to_thread(self._ingest)
                self.current.update(status="ready", item=ref)
        except Exception as exc:
            self.current.update(status="failed", error="low_disk" if isinstance(exc, Problem) and exc.code == "low_disk" else "join_failed")
        finally:
            (self.job / "job.json").unlink(missing_ok=True)
            if self.revoked:
                self.current.update(status="discarded")
                self.current.pop("error", None)
            if self.revoked or self.current["status"] == "ready" or not self.guest.available():
                self.guest.clear()
            else:
                self.current.update(status="failed", error="save_pending")
