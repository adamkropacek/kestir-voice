"""Loopback launcher protocol and in-memory HTTP tests. No real accounts or devices."""
import asyncio
import http.client
import json
import os
from pathlib import Path
import secrets
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx
from meetings import api, local, worker
from meetings.live import Live

WEBM = b'\x1aE\xdf\xa3' + b'synthetic' * 100
HEADERS = {'X-Meetings': '1'}


class LocalTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.enterContext(patch.dict(os.environ, {'MEET_TMP': temp.name, 'MEET_ENABLE_JOIN': '0'}))
        self.store = local.archive(self.folder)
        self.key = secrets.token_hex(32)
        self.live = Live(self.store)
        self.app = api.build(self.store, self.key, self.live)
        self.c = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), trust_env=False,
                                   base_url='http://127.0.0.1:8000/meetings/', headers=HEADERS)
        self.addAsyncCleanup(self.c.aclose)
        self.assertEqual((await self.c.get('api/list')).status_code, 401)
        token = {'ticket': api.ticket(self.key)}
        wrong = {'Origin': 'http://127.0.0.1:9000'}
        self.assertEqual((await self.c.post('login', json=token, headers=wrong)).status_code, 403)
        self.assertEqual((await self.c.post('login', json=token)).status_code, 200)
        self.assertEqual((await self.c.post('login', json=token)).status_code, 403)
        self.assertEqual((await self.c.get('api/list', headers=wrong)).status_code, 403)

    async def act(self, action, status=200, **opts):
        res = await self.c.post('api/live', json=dict(action=action, **opts))
        self.assertEqual(res.status_code, status)
        return res.json()

    async def test_seek_disconnect_releases_media_immediately(self):
        path = self.folder / "seek.enc"
        path.write_bytes(b"synthetic stream")
        files = []

        def chunks():
            with path.open("rb") as media:
                files.append(media)
                yield media.read(3)
                yield media.read()

        async def disconnect(msg):
            if msg["type"] == "http.response.body":
                raise OSError("player moved to a different position")

        from starlette.requests import ClientDisconnect
        response = api.MediaResponse(chunks())
        with self.assertRaises(ClientDisconnect):
            await response({"type": "http", "asgi": {"spec_version": "2.4"}}, None, disconnect)
        self.assertTrue(files[0].closed)

    async def test_video_disk_check_before_sharing(self):
        with patch.object(self.store, 'low', side_effect=lambda n: n > 1024**3):
            await self.act('tab', 507, consent=True, video=True)
            self.assertFalse(self.live.busy())
            lease = (await self.act('tab', consent=True, video=False))['lease']
            await self.act('release', lease=lease)

    async def test_leases(self):
        await self.act('tab', 403)
        self.live.current = {'status': 'ready', 'id': 'old'}
        a = (await self.act('tab', consent=True))['lease']
        self.assertTrue(local.unfinished(self.app, self.store))
        self.assertEqual((await self.c.get('api/live')).json(), {'status': 'tab_busy'})
        await self.act('tab', 409, consent=True)
        await self.act('join', 409, consent=True)
        await self.act('renew', 409, lease='other')
        await self.act('release', 409, lease='other')
        await self.act('renew', lease=a)
        self.live.tab_until = time.monotonic() - 1
        await self.act('renew', lease=a)
        self.assertTrue(self.live.busy())
        self.live.tab_until = time.monotonic() - 1
        b = (await self.act('tab', consent=True))['lease']
        await self.act('renew', 409, lease=a)
        await self.act('release', 409, lease=a)
        await self.act('release', lease=b)
        self.assertFalse(local.unfinished(self.app, self.store))

    async def test_roundtrip_gap_and_partial(self):
        body = dict(title="Review", partial=True, segments=[
            dict(start=0, end=1, text="Hello.", speaker="A", lang="en", estimated=True),
            dict(start=1, end=6, text="", speaker="", lang="und", gap=True),
        ])
        path = 'api/import?filename=call.json'
        ref = (await self.c.post(path, json=body)).json()['id']
        item = (await self.c.get('api/item/' + ref)).json()
        self.assertEqual(item['segments'], body['segments'])
        self.assertTrue(item['partial'])
        self.assertEqual(item['duration'], 6)
        for field in [dict(partial="no"), dict(segments=[body['segments'][1]])]:
            self.assertEqual((await self.c.post(path, json=body | field)).status_code, 400)

    async def test_checkpoint_recovery_after_restart(self):
        blob = subprocess.check_output([
            'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=4',
            '-c:a', 'libopus', '-f', 'webm', 'pipe:1'], timeout=15)
        lease = (await self.act('tab', consent=True, title='Synthetic call', language='en'))['lease']
        draft = self.live.draft
        async def send(key, index, data):
            res = await self.c.post('api/checkpoint', headers={
                'X-Voice-Lease':key, 'X-Voice-Index':str(index)}, content=data)
            return res.status_code
        self.assertEqual(await send('bad', 0, blob), 409)
        self.assertEqual(await send(lease, 1, blob), 409)
        self.assertEqual(await send(lease, 0, blob[:2048]), 200)
        self.assertEqual(await send(lease, 1, blob[2048:]), 200)
        self.assertNotIn(blob[:128], draft.parts.read_bytes())
        self.assertNotIn(b'Synthetic call', draft.meta.read_bytes())
        self.assertFalse((await self.c.get('api/list')).json()['drafts'])
        await self.act('recover', 409, id=draft.ref)
        # A partial final write must not damage earlier complete packets.
        with draft.parts.open('ab') as out:
            out.write(b'\x00\x00\x10\x00unfinished')
        reopened = Live(local.archive(self.folder))
        with patch.object(reopened.store, 'low', return_value=True):
            with self.assertRaisesRegex(api.Problem, 'low_disk'):
                await reopened.action(dict(action='recover', id=draft.ref))
        self.assertTrue(draft.parts.exists())
        ref = (await reopened.action(dict(action='recover', id=draft.ref)))['id']
        item = (await self.c.get('api/item/' + ref)).json()
        self.assertEqual((item['title'], item['language'], item['partial']), ('Synthetic call', 'en', True))
        self.assertAlmostEqual(item['duration'], 4, delta=.15)
        self.assertFalse(draft.path.exists())

    async def test_discard_and_stale_tab_drafts(self):
        for clear in (True, False):
            lease = (await self.act('tab', consent=True))['lease']
            await self.live.checkpoint(lease, 0, WEBM)
            draft = self.live.draft
            await self.act('release', lease=lease, clear=clear)
            pending = (await self.c.get('api/list')).json()['drafts']
            if not clear:
                self.assertEqual([x['id'] for x in pending], [draft.ref])
                await self.act('discard_draft', id=draft.ref)
            else:
                self.assertFalse(pending)
            self.assertFalse(draft.path.exists())

    async def test_guest_interrupt_and_failed_import_recovery(self):
        async def fake(job):
            (job/'state').write_text('recording')
            while not (job/'stop').exists():
                await asyncio.sleep(.01)
            (job/'meeting.webm').write_bytes(WEBM)
            return 0
        self.live.runner = fake
        info = await self.act('join', consent=True, url='https://meet.google.com/abc-defg-hij', language='cs')
        with patch.object(self.store, 'low', return_value=True):
            await asyncio.wait_for(self.live.interrupt(), 3)
        self.assertEqual(self.live.state()['error'], 'save_pending')
        self.assertFalse((self.live.job/'job.json').exists())
        pending = (await self.c.get('api/list')).json()['drafts']
        self.assertEqual([x['id'] for x in pending], [info['id']])
        reopened = Live(local.archive(self.folder))
        ref = (await reopened.action(dict(action='recover', id=info['id'])))['id']
        self.assertTrue((await self.c.get('api/item/' + ref)).json()['partial'])
        self.assertEqual((await self.c.get('api/media/' + ref)).content, WEBM)
        self.assertFalse(self.live.job.exists())

    async def test_requested_finish_survives_launcher_exit(self):
        ready = asyncio.Event()
        async def fake(job):
            (job/'state').write_text('recording')
            ready.set()
            while not (job/'stop').exists():
                await asyncio.sleep(.01)
            (job/'meeting.webm').write_bytes(WEBM)
            return 0
        self.live.runner = fake
        info = await self.act('join', consent=True, url='https://meet.google.com/abc-defg-hij', language='cs')
        await asyncio.wait_for(ready.wait(), 2)
        await self.act('finish', id=info['id'])
        await asyncio.wait_for(self.live.interrupt(), 3)
        self.assertEqual(self.live.state()['status'], 'ready')
        self.assertFalse(self.store.search('')[0].get('partial'))

    async def test_import_seek_retry_restart_logout(self):
        path = 'api/import?filename=tab.webm&partial=1&language=cs'
        self.assertEqual((await self.c.post(path, content=b'bad')).status_code, 400)
        with patch.object(self.store, 'low', return_value=True):
            self.assertEqual((await self.c.post(path, content=WEBM)).status_code, 507)
        ref = (await self.c.post(path, content=WEBM)).json()['id']
        self.assertEqual((await self.c.post(path, content=WEBM)).json()['id'], ref)
        self.assertTrue(local.unfinished(self.app, self.store))
        self.assertTrue((await self.c.get('api/item/'+ref)).json()['partial'])
        r = await self.c.get('api/media/'+ref, headers={'Range': 'bytes=4-11'})
        self.assertEqual((r.status_code, r.content), (206, WEBM[4:12]))
        with self.assertLogs(level='WARNING'):
            self.assertTrue(worker.run_one(self.store, lambda *_: []))
        self.assertEqual((await self.c.get('api/item/'+ref)).json()['error'], 'no_speech')
        self.assertEqual((await self.c.post('api/retry/'+ref)).status_code, 200)
        with self.store.db(True) as db:
            item = self.store.item(db, ref)
            item.update(status='transcribing', attempts=1)
            self.store.save(db, item)
        reopened = local.archive(self.folder)
        rows = [dict(start=0, end=2, speaker='A', text='Zkouška přepisu.', lang='cs')]
        self.assertTrue(worker.run_one(reopened, lambda *_: rows))
        self.assertFalse(local.unfinished(self.app, reopened))
        self.assertEqual((await self.c.get('api/item/'+ref)).json()['segments'], rows)
        self.assertEqual((await self.c.get('api/media/'+ref)).content, WEBM)
        self.assertEqual((await self.c.post('logout')).status_code, 200)
        self.assertEqual((await self.c.post(path, content=WEBM)).status_code, 401)

    async def test_discard(self):
        ready, release = asyncio.Event(), asyncio.Event()

        async def fake(job):
            (job/'meeting.webm').write_bytes(WEBM)
            (job/'state').write_text('recording')
            ready.set()
            await release.wait()
            return 0

        self.live.runner = fake
        info = await self.act('join', consent=True, url='https://meet.google.com/abc-defg-hij', language='cs')
        await asyncio.wait_for(ready.wait(), 2)
        await self.act('discard', 409, id='wrong')
        await self.act('discard', id=info['id'])
        self.assertTrue((self.live.job/'stop').exists())
        release.set()
        await asyncio.wait_for(self.live.task, 2)
        self.assertEqual(self.live.state()['status'], 'discarded')
        self.assertFalse(self.live.job.exists())
        self.assertFalse(self.store.search(''))

    async def test_indexed_tab_keeps_all_audio_after_probing(self):
        # Multiple 4 KiB input buffers and more than one encrypted chunk.
        with tempfile.TemporaryFile() as raw:
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=445:duration=55",
                 "-c:a", "libopus", "-b:a", "112k", "-f", "webm", "pipe:1"],
                check=True, stdout=raw, timeout=15,
            )
            raw.seek(0)
            blob = raw.read()
        res = await self.c.post('api/import?tab=1&filename=voice-tab.webm', content=blob)
        ref = res.json()['id']
        with self.store.db() as db:
            m = self.store.item(db, ref)
        self.assertEqual(m['type'], 'audio/webm')
        self.assertAlmostEqual(m['duration'], 55, delta=.2)
        data = (await self.c.get('api/media/'+ref)).content
        self.assertEqual(len(data), m['size'])
        self.assertGreater(len(data), 524288)
        frame = await self.c.get('api/media/'+ref, headers={'Range': 'bytes=524100-524490'})
        self.assertEqual(frame.content, data[524100:524491])
        self.assertIn(b'\x1c\x53\xbb\x6b', data)
        audio = subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000",
             "-f", "s16le", "pipe:1"], input=data, timeout=15,
        )
        self.assertAlmostEqual(len(audio) / 32000, 55, delta=.2)

    async def test_video_tab_remux_seek_and_retry(self):
        # A non-seekable output simulates Chrome MediaRecorder's live WebM.
        blob = subprocess.check_output(
            ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=128x96:rate=10:duration=4',
             '-f', 'lavfi', '-i', 'sine=frequency=445:duration=4', '-c:v', 'libvpx', '-g', '10',
             '-c:a', 'libopus', '-f', 'webm', 'pipe:1'], timeout=15,
        )
        audio_path = 'api/import?tab=1&filename=voice-tab.webm'
        video_path = 'api/import?tab=1&filename=voice-tab-video.webm&partial=1&language=cs'
        audio_ref = (await self.c.post(audio_path, content=blob)).json()['id']
        ref = (await self.c.post(video_path, content=blob)).json()['id']
        self.assertNotEqual(ref, audio_ref)
        self.assertEqual((await self.c.post(video_path, content=blob)).json()['id'], ref)
        item = (await self.c.get('api/item/'+ref)).json()
        self.assertEqual((item['type'], item['partial'], item['language']), ('video/webm', True, 'cs'))
        self.assertAlmostEqual(item['duration'], 4, delta=.2)
        for key, mime, codecs in [(audio_ref, 'audio/webm', {'opus'}), (ref, 'video/webm', {'vp8', 'opus'})]:
            media = await self.c.get('api/media/'+key)
            self.assertEqual(media.headers['content-type'], mime)
            streams = subprocess.check_output(
                ['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_name', '-of', 'csv=p=0', 'pipe:0'],
                input=media.content, timeout=10,
            )
            self.assertEqual(set(streams.decode().splitlines()), codecs)
        data = media.content
        self.assertIn(b'\x1c\x53\xbb\x6b', data)  # Matroska Cues
        tail = await self.c.get('api/media/'+ref, headers={'Range': 'bytes=-512'})
        self.assertEqual((tail.status_code, tail.content), (206, data[-512:]))
        with tempfile.TemporaryFile() as saved:
            saved.write(data)
            saved.seek(0)
            frame = subprocess.check_output(
                ['ffmpeg', '-v', 'error', '-ss', '3', '-fd', '0', '-i', 'fd:', '-frames:v', '1',
                 '-pix_fmt', 'yuv420p', '-f', 'rawvideo', 'pipe:1'], stdin=saved, timeout=10,
            )
            self.assertEqual(len(frame), 128 * 96 * 3 // 2)

    async def test_video_tab_requires_both_tracks(self):
        path = 'api/import?tab=1&filename=voice-tab-video.webm'
        for source, codec in [('sine=duration=1', 'libopus'), ('color=size=64x64:duration=1', 'libvpx')]:
            blob = subprocess.check_output(
                ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', source, '-c', codec, '-f', 'webm', 'pipe:1'],
                timeout=15,
            )
            result = await self.c.post(path, content=blob)
            self.assertEqual((result.status_code, result.json()['error']), (400, 'tabError'))
        self.assertFalse(self.store.search(''))
        self.assertFalse(list(self.store.base.glob('*.enc')))

    async def test_tab_upload_limits_before_body_and_remux(self):
        path = 'api/import?tab=1&filename='
        self.assertEqual((await self.c.post(path+'other.webm', content=WEBM)).status_code, 400)
        for filename, mib in [('voice-tab.webm', 240), ('voice-tab-video.webm', 900)]:
            limit = mib * 1024**2
            with patch.object(self.store, 'low', return_value=True) as low:
                for size, status in [(limit+1, 413), (limit, 507)]:
                    result = await self.c.post(path+filename, headers={'Content-Length': str(size)})
                    self.assertEqual(result.status_code, status)
                low.assert_called_once_with(limit)
            with tempfile.TemporaryFile() as stream:
                stream.truncate(limit+1)
                stream.seek(0)
                with self.assertRaises(api.Problem) as exc:
                    self.store.ingest_tab(stream, filename, 'auto', '', '')
                self.assertEqual(exc.exception.status, 413)

    async def test_no_new_work_during_shutdown(self):
        self.app.state.closing = True
        await self.act('tab', 503, consent=True)
        self.assertFalse(self.live.busy())


class DesktopTests(unittest.TestCase):
    def test_pipe_protocol_busy_and_reopen(self):
        startup = r'''
import os, runpy
from meetings import worker
def noisy(*args):
    print("decoder output", flush=True)
    os.write(1, b"native output\n")
    return False
worker.run_one = noisy
runpy.run_module("meetings.local",run_name="__main__")
'''
        with subprocess.Popen([sys.executable, '-B', '-c', startup, '--desktop', '--check'],
                              cwd=Path(__file__).resolve().parents[2], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, bufsize=0) as p:
            reads = self.enterContext(ThreadPoolExecutor(max_workers=1))

            def receive():
                return reads.submit(p.stdout.readline).result(45).decode('ascii').strip()

            def send(command):
                p.stdin.write(command.encode('ascii')+b'\n')

            def post(endpoint, data, sid=None):
                conn = http.client.HTTPConnection('127.0.0.1', address.port, timeout=5)
                try:
                    headers = dict(HEADERS)
                    if sid:
                        headers['Cookie'] = sid
                    conn.request('POST', '/meetings/'+endpoint, json.dumps(data), headers)
                    response = conn.getresponse()
                    payload = json.loads(response.read())
                    self.assertEqual(response.status, 200)
                    return payload, response.getheader('Set-Cookie', '').split(';')[0]
                finally:
                    conn.close()

            try:
                self.assertTrue(receive() == 'READY')
                send('OPEN')
                line = receive()
                self.assertTrue(line.startswith('URL http://127.0.0.1:'))
                address = urlsplit(line[4:])
                self.assertTrue(address.path == '/meetings/login.html' and not address.query)
                _, sid = post('login', {'ticket': address.fragment})
                lease = post('api/live', {'action': 'tab', 'consent': True}, sid)[0]['lease']
                send('QUIT')
                self.assertTrue(receive() == 'BUSY')
                send('OPEN')
                other = receive()
                self.assertTrue(other.startswith('URL http://127.0.0.1:') and other != line)
                post('api/live', {'action': 'release', 'lease': lease}, sid)
                send('QUIT')
                self.assertEqual(p.wait(timeout=10), 0)
                self.assertFalse(p.stdout.read())
                err = p.stderr.read().replace(b"\r\n", b"\n")
                self.assertTrue(b'native output' in err and b'decoder output' in err)
                self.assertFalse(address.fragment.encode() in err or sid.encode() in err)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
