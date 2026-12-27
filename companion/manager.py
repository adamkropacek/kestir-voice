"""State shared by the Mac app and extension. Persist no calendar titles or URLs."""
import json
import os
import time
from pathlib import Path
from .decisions import ROOM, MODES, REPORTED, room_key, schedule, due
from meetings.archive import Problem


class Manager:
    def __init__(self, live, folder, clock=time.time):
        self.live, self.clock = live, clock
        self.events, self.updated = [], 0
        self.reports = {}
        self.bound = self.tracked = None
        self.file = Path(folder) / "assistant.json"
        self.data = json.loads(self.file.read_bytes()) if self.file.exists() else {}
        self.mode = self.get("mode") or "ask"

    def get(self, key):
        expiry, value = self.data.get(key, (0, None))
        return value if expiry > self.clock() else None

    def save(self):
        now = self.clock()
        self.data = {k: v for k, v in self.data.items() if v[0] > now}
        tmp = self.file.with_suffix(".pending")
        with tmp.open("w") as f:
            json.dump(self.data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.file)

    def event(self, url):
        now = self.clock()
        return next((e for e in self.events if e["url"] == url and e["start"] - 900 <= now < e["end"]), None)

    def remember(self, url, event, state):
        until = event["end"] if event else self.clock() + 14400
        self.data[room_key(url)] = (until, state)
        if event:
            self.data[event["id"]] = (until, state)
            if state in REPORTED:
                self.reports[event["id"]] = dict(id=event["id"], fingerprint=event["fingerprint"], status=state)
        self.save()

    def observe(self):
        """Also track the desktop's manual guest, using its current session ID."""
        current = self.live.state()
        ident = current.get("id")
        url = self.live.room
        if not url or not ident:
            return
        if self.tracked != ident:
            self.tracked = ident
            self.bound = self.event(url)
            self.remember(url, self.bound, "joining")
        status = {"silent": "recording", "stopping": "processing"}.get(current["status"], current["status"])
        if self.bound and self.get(self.bound["id"]) != status and self.bound["end"] > self.clock():
            self.remember(url, self.bound, status)

    def view(self, url):
        self.observe()
        event = self.event(url)
        receipt = self.get(room_key(url))
        scheduled = bool(event and event["selected"] and self.mode in ("all", "selected")
                         and self.clock() - self.updated <= 100 and not receipt)
        result = dict(ok=True, mode=self.mode, status="idle", prompt=False, scheduled=scheduled)
        state = self.live.state()
        if self.live.room == url and state.get("id") and (receipt or self.live.busy()):
            result.update({k: state[k] for k in ("status", "id", "error") if k in state})
        elif self.live.busy():
            result["status"] = "busy"
        elif not receipt and self.mode == "ask":
            result["prompt"] = True
        return result

    async def join(self, url, event):
        title = event["title"] if event else "Google Meet"
        await self.live.action(dict(action="join", consent=True, url=url, title=title, language="auto"))
        self.observe()

    async def request(self, data):
        if type(data) is not dict or type(data.get("url")) is not str or not ROOM.fullmatch(data["url"]):
            raise Problem("invalid_meeting")
        url, op = data["url"], data.get("action")
        if op == "status":
            return self.view(url)
        if op == "join":
            if data.get("consent") is not True:
                raise Problem("forbidden", 403)
            if self.live.busy():
                raise Problem("busy", 409)
            await self.join(url, self.event(url))
        elif op == "skip":
            if self.live.room == url and self.live.busy():
                raise Problem("busy", 409)
            self.remember(url, self.event(url), "skipped")
        elif op in ("discard", "finish"):
            if self.live.room != url or not data.get("id") or data["id"] != self.live.state().get("id"):
                raise Problem("conflict", 409)
            await self.live.action({"action": op, "id": data["id"]})
        else:
            raise Problem("invalid")
        return self.view(url)

    async def update(self, snapshot, requested):
        mode = snapshot.get("mode")
        if mode in MODES and mode != self.mode:
            self.data["mode"] = (2**40, mode)
            self.save()
            self.mode = mode
        now = self.clock()
        self.events = schedule(snapshot, requested, now)
        self.updated = now
        self.observe()
        for event in self.events:
            if not due(event, self.mode, requested, now):
                continue
            url = event["url"]
            if self.get(event["id"]) or self.get(room_key(url)):
                continue
            if self.live.busy():
                self.remember(url, event, "busy")
                continue
            # Reserve this occurrence durably before any external side effect.
            self.remember(url, event, "joining")
            try:
                await self.join(url, event)
            except Exception:
                self.remember(url, event, "failed")

    def delay(self):
        delay = 8 if self.live.busy() or self.reports else 45
        now = self.clock()
        for e in self.events:
            if e["selected"] and e["start"] > self.updated:
                delay = min(delay, max(.5, e["start"] - now + .15))
        return delay
