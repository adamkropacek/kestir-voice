"""Only simulated guests and local files. No calendar credentials, Chrome or recording."""
import asyncio
import io
import json
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock

from meetings import live, local
from meetings.archive import Problem
from companion.manager import Manager
from companion.assistant_mac import serve
from companion import native

URL = "https://meet.google.com/abc-defg-hij"
OTHER = "https://meet.google.com/xyz-abcd-efg"
NOW = 1770000000
EVENT = dict(id="1"*32, fingerprint="a"*64, title="Synthetic call", start=NOW, end=NOW+3600, url=URL, selected=True)


def snapshot(mode="selected", **changes):
    return dict(mode=mode, calendar_ok=True, items=[dict(EVENT, **changes)])


class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        store = local.archive(self.folder)
        self.calls = []
        self.end = asyncio.Event()
        async def fake(job):
            self.calls.append(json.loads((job / "job.json").read_bytes()))
            (job / "state").write_text("recording")
            await self.end.wait()
            (job / "reason").write_text("admission_denied")
            return 1
        self.live = live.Live(store, runner=fake)
        self.now = NOW
        self.manager = Manager(self.live, self.folder, lambda: self.now)
        self.addAsyncCleanup(self.finish)

    async def finish(self):
        self.end.set()
        if self.live.task:
            await self.live.task

    async def test_skip_reopen_no_retry(self):
        m = self.manager
        self.assertTrue(m.view(URL)["prompt"])
        await m.request(dict(action="skip", url=URL))
        m = Manager(self.live, self.folder, lambda: self.now)
        self.assertFalse(m.view(URL)["prompt"])
        await m.update(snapshot(), NOW)
        self.assertFalse(self.live.busy())
        self.now += 14401
        await m.update(snapshot("ask"), self.now)
        self.assertTrue(m.view(URL)["prompt"])
        self.assertNotIn(URL, m.file.read_text())

    async def test_only_fresh_matching_decisions_may_join(self):
        m = self.manager
        for rejected in [snapshot("never"), snapshot("ask"), snapshot("other"),
                         snapshot(selected=False), snapshot(changed=True), snapshot(status="skipped"),
                         snapshot(url=URL+".outside"), snapshot(start=NOW+1), snapshot(start=NOW-125),
                         dict(snapshot(), calendar_ok=False), snapshot(end=NOW-1)]:
            await m.update(rejected, NOW)
            self.assertFalse(self.live.busy(), rejected)
        await m.update(snapshot(), NOW-1)
        self.assertFalse(self.live.busy())
        await m.update(snapshot("all"), NOW)
        await asyncio.sleep(0)
        self.assertEqual(self.calls, [{"url":URL, "language":"auto"}])
        self.assertEqual(m.view(URL)["status"], "recording")
        self.assertEqual(m.view(OTHER)["status"], "busy")
        await self.finish()
        await m.update(snapshot("all"), NOW)
        self.assertEqual(m.view(URL)["error"], "admission_denied")
        self.assertEqual(m.reports[EVENT["id"]]["status"], "failed")
        self.assertNotIn(EVENT["title"], m.file.read_text())
        m2 = Manager(self.live, self.folder, lambda: self.now)
        await m2.update(snapshot(), NOW)
        self.assertFalse(self.live.busy())
        self.assertEqual(len(self.calls), 1)

    async def test_controls_bound_to_guest(self):
        m = self.manager
        for q in [dict(action="join", url=URL), dict(action="join", consent=1, url=URL),
                  dict(action="join", consent=True, url=URL+"?x"), dict(action="OPEN", url=URL)]:
            with self.assertRaises(Problem):
                await m.request(q)
        req = dict(action="join", consent=True, url=URL)
        result = await m.request(req)
        await asyncio.sleep(0)
        for q in [req, dict(action="discard", id=result["id"], url=OTHER),
                  dict(action="finish", id="unrelated", url=URL)]:
            with self.assertRaises(Problem):
                await m.request(q)
        await m.request(dict(action="finish", id=result["id"], url=URL))
        self.assertTrue((self.live.job / "stop").exists())
        await m.request(dict(action="discard", id=result["id"], url=URL))
        await self.finish()
        self.assertEqual(m.view(URL)["status"], "discarded")

    async def test_real_native_transport_fake_guest(self):
        started = asyncio.Event()
        async def hold(manager):
            started.set()
            await self.end.wait()
        task = asyncio.create_task(serve(self.live, self.folder, hold))
        try:
            await asyncio.wait_for(started.wait(), 2)
            path = self.folder / "assistant.sock"
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            def call(op, origin=native.ORIGIN, **kw):
                raw = json.dumps(dict(action=op,url=URL,**kw)).encode()
                return native.request(origin, io.BytesIO(native.LENGTH.pack(len(raw))+raw), path)
            self.assertFalse(call("status", "chrome-extension://other/")["ok"])
            self.assertFalse(call("OPEN")["ok"])
            self.assertTrue((await asyncio.to_thread(call, "status"))["prompt"])
            state = await asyncio.to_thread(call,"join", consent=True)
            self.assertEqual(state["status"],"joining")
            self.assertEqual((await asyncio.to_thread(call,"status"))["status"],"recording")
            self.assertTrue((await asyncio.to_thread(call,"discard", id=state["id"]))["ok"])
        finally:
            self.end.set()
            await task

    def test_native_framing(self):
        for raw in [native.LENGTH.pack(2049), native.LENGTH.pack(9)+b"{}", b"", native.LENGTH.pack(1)+b"x"]:
            self.assertFalse(native.request(native.ORIGIN,io.BytesIO(raw))["ok"])
