"""Private, single-owner store. Opaque keys and encrypted metadata, transcripts and seekable media."""

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import time
import unicodedata
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .filelock import lock_exclusive
from .speech import LANGS, LANGUAGES

CHUNK = 512 * 1024
LIMIT = 1024**3
JSON_LIMIT = 16 * 1024**2
TAB_VIDEO = "voice-tab-video.webm"
TAB_LIMITS = {"voice-tab.webm": 240 * 1024**2, TAB_VIDEO: 900 * 1024**2}
MIME = {
    "mp4": "video/mp4",
    "m4a": "audio/mp4",
    "webm": "video/webm",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
    "mov": "video/quicktime",
}
FLOOR = 1024**3


class Problem(Exception):
    def __init__(self, code="invalid", status=400):
        self.code, self.status = code, status
        super().__init__(code)


def folded(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c))


def iso(t=None):
    return datetime.fromtimestamp(time.time() if t is None else t, timezone.utc).isoformat()


def seconds(x):
    if isinstance(x, dict):
        x = float(x.get("seconds", 0)) + float(x.get("nanos", 0)) / 1e9
    t = float(x)
    if not math.isfinite(t) or t < 0 or t > 86400:
        raise Problem()
    return round(t, 3)


def parse(raw, filename, language):
    """Accept tldv_fetch.py word batches and segment-style exports. Never follow links."""
    try:
        doc = json.loads(raw)
        meta = doc if isinstance(doc, dict) else {}
        rows = meta.get("data", meta.get("segments", meta.get("transcript", doc)))
        if not isinstance(rows, list):
            raise Problem()
        result = []
        prev_word = False
        for group in rows:
            for r in group if isinstance(group, list) else [group]:
                if not isinstance(r, dict):
                    raise Problem()
                word = "word" in r
                text = r.get("word" if word else "text")
                if not isinstance(text, str):
                    raise Problem()
                gap = r.get("gap", False)
                if type(gap) is not bool or type(r.get("estimated", False)) is not bool:
                    raise Problem()
                if not text.strip() and not gap:
                    continue
                start = seconds(r.get("startTime", r.get("start")))
                end = seconds(r.get("endTime", r.get("end", start)))
                if end < start:
                    raise Problem()
                if gap:
                    if word or end <= start:
                        raise Problem()
                    result.append(dict(start=start, end=end, speaker="", text="", lang="und", gap=True))
                    prev_word = False
                    continue
                who = str(r.get("speaker") or r.get("providerSpeakerId") or "?")[:120]
                lang = (
                    str(r.get("lang") or r.get("language") or meta.get("language") or language)
                    .split("-")[0]
                    .lower()
                )
                if lang not in LANGUAGES:
                    lang = "und"
                last = result[-1] if result else None
                if (
                    word
                    and prev_word
                    and last
                    and who == last["speaker"]
                    and lang == last["lang"]
                    and last["start"] <= start <= last["end"] + 2.5
                    and start - last["start"] < 16
                    and not last["text"].endswith((".", "?", "!"))
                ):
                    last["text"] += ("" if text[0] in ",.!?:;)]" else " ") + text.strip()
                    last["end"] = max(end, last["end"])
                else:
                    result.append(dict(start=start, end=end, speaker=who, text=text.strip(), lang=lang))
                    if r.get("estimated"):
                        result[-1]["estimated"] = True
                prev_word = word
        if not any(not row.get("gap") for row in result) or type(meta.get("partial", False)) is not bool:
            raise Problem()
        stamp = meta.get("eventStartDate") or meta.get("date")
        if stamp:
            d = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            stamp = (
                d.astimezone(timezone.utc).isoformat()
                if d.tzinfo
                else d.replace(tzinfo=timezone.utc).isoformat()
            )
        return (
            sorted(result, key=lambda r: r["start"]),
            str(meta.get("name") or meta.get("title") or "")[:250],
            stamp,
            str(meta.get("meetingId") or meta.get("meeting_id") or ""),
            meta.get("partial", False),
        )
    except (ValueError, TypeError, AttributeError, RecursionError, OverflowError) as e:
        raise Problem() from e


def kind(name):
    ext = name.rsplit(".", 1)[-1].lower()
    if ext not in (*MIME, "json"):
        raise Problem()
    return ext


def tab_limit(filename):
    if filename not in TAB_LIMITS:
        raise Problem()
    return TAB_LIMITS[filename]


def check_media(header, ext):
    # Reject playlists, URLs and arbitrary files before any decoder.
    if not {
        "mp4": header[4:8] == b"ftyp",
        "m4a": header[4:8] == b"ftyp",
        "mov": header[4:8] in (b"ftyp", b"moov"),
        "webm": header.startswith(b"\x1aE\xdf\xa3"),
        "wav": header[:4] in (b"RIFF", b"RF64") and header[8:12] == b"WAVE",
        "ogg": header.startswith(b"OggS"),
        "flac": header.startswith(b"fLaC"),
        "mp3": header.startswith(b"ID3") or (len(header) > 2 and header[0] == 255 and header[1] & 224 == 224),
    }.get(ext):
        raise Problem()


class Store:
    def __init__(self, base, key):
        self.base = Path(base)
        self.base.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.key = key
        self.aead = AESGCM(self.key)
        with self.db() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, source TEXT UNIQUE, state TEXT, blob BLOB);
            CREATE TABLE IF NOT EXISTS log (at INTEGER, actor TEXT, action TEXT, ref TEXT);
            CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, expires INTEGER);
            CREATE TABLE IF NOT EXISTS sentinel (id INTEGER PRIMARY KEY, blob BLOB);
            """)
            db.execute("INSERT OR IGNORE INTO sentinel VALUES(1,?)", (self.seal("check", True),))
            self.open("check", db.execute("SELECT blob FROM sentinel").fetchone()[0])

    @contextmanager
    def db(self, write=False):
        with closing(sqlite3.connect(self.base / "archive.db", timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def low(self, extra=0):
        return shutil.disk_usage(self.base).free < FLOOR + extra

    def digest(self, s):
        return hmac.digest(self.key, s.encode(), "sha256").hex()

    def seal(self, ref, x):
        iv = os.urandom(12)
        return iv + self.aead.encrypt(
            iv, json.dumps(x, ensure_ascii=False, allow_nan=False).encode(), ref.encode()
        )

    def open(self, ref, raw):
        return json.loads(self.aead.decrypt(raw[:12], raw[12:], ref.encode()))

    def audit(self, db, actor, action, ref=""):
        db.execute("INSERT INTO log VALUES(?,?,?,?)", (int(time.time()), actor, action, ref))

    def item(self, db, ref):
        row = db.execute("SELECT blob FROM items WHERE id=?", (ref,)).fetchone()
        if not row:
            raise Problem("not_found", 404)
        return self.open("item:" + ref, row[0])

    def save(self, db, m):
        db.execute(
            "UPDATE items SET state=?,blob=? WHERE id=?",
            (m["status"], self.seal("item:" + m["id"], m), m["id"]),
        )

    @staticmethod
    def public(m, detail=True):
        fields = [
            "id",
            "title",
            "date",
            "firm",
            "language",
            "duration",
            "status",
            "media",
            "error",
            "type",
            "partial",
        ]
        if detail:
            fields.extend(["segments", "notes"])
        return {k: m[k] for k in fields if k in m}

    def search(self, q, allowed=None):
        words = folded(q).split()
        out = []
        with self.db() as db:
            for row in db.execute("SELECT id,blob FROM items"):
                if allowed is not None and row[0] not in allowed:
                    continue
                m = self.open("item:" + row[0], row[1])
                head = folded(m["title"] + " " + (m.get("firm") or ""))
                need = [w for w in words if w not in head]
                hits = []
                if words:
                    for i, s in enumerate(m["segments"]):
                        line = folded(s["speaker"] + " " + s["text"])
                        if all(w in line for w in (need or words)):
                            hits.append(dict(s, index=i))
                            if len(hits) >= 5:
                                break
                if not need or hits:
                    out.append(dict(self.public(m, False), hits=hits))
        return sorted(out, key=lambda r: r["date"], reverse=True)

    def media_path(self, ident):
        if not re.fullmatch("[a-f0-9]{32}", ident):
            raise Problem()
        return self.base / (ident + ".enc")

    def chunks(self, m, start=0, end=None):
        """Inclusive single byte range. Authenticate each requested chunk before yielding."""
        end = m["size"] - 1 if end is None else end
        with self.media_path(m["file"]).open("rb") as f:
            first = start // CHUNK
            f.seek(first * (CHUNK + 28))
            for i in range(first, end // CHUNK + 1):
                raw = f.read(CHUNK + 28)
                plain = self.aead.decrypt(raw[:12], raw[12:], f"{m['file']}:{i}".encode())
                yield plain[max(0, start - i * CHUNK) : end - i * CHUNK + 1]

    @contextmanager
    def _prepared_media(self, stream, size):
        # Do the slow copy outside SQLite's writer lock. Stop requests can
        # commit until the short transaction that publishes the finished media.
        if stream is None:
            yield None
            return
        with (self.base / "media.lock").open("ab") as lock:
            lock_exclusive(lock)
            if self.low(size + 28 * ((size + CHUNK - 1) // CHUNK)):
                raise Problem("low_disk", 507)
            file = secrets.token_hex(16)
            path = self.media_path(file)
            out = path.open("xb")
            try:
                with out:
                    i = 0
                    while chunk := stream.read(CHUNK):
                        iv = os.urandom(12)
                        out.write(iv + self.aead.encrypt(iv, chunk, f"{file}:{i}".encode()))
                        i += 1
                    if out.tell() != size + i * 28:
                        raise Problem("invalid")
                    out.flush()
                    os.fsync(out.fileno())
                yield file
            except BaseException:
                # The caller rolls back before we remove this unpublished file.
                path.unlink(missing_ok=True)
                raise

    def ingest_tab(self, stream, filename, language, title, firm, *, partial=False, date=None):
        # Chrome sends a live WebM without duration or seek index. Remux into
        # a seekable temporary file, retaining video only on explicit request.
        # Share handles via stdio. Windows cannot reopen a delete-on-close
        # file by name without explicitly sharing delete access.
        size = stream.seek(0, os.SEEK_END)
        if size > tab_limit(filename):
            raise Problem("too_large", 413)
        if self.low(size):
            raise Problem("low_disk", 507)
        stream.seek(0)
        check_media(stream.read(16), "webm")
        stream.seek(0)
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        video = filename == TAB_VIDEO
        # Preserve existing audio IDs. An audio-only copy of the same input
        # must never satisfy a subsequent request to save the video.
        source = ("tab-video:" if video else "tab:") + digest
        stream.seek(0)
        with tempfile.TemporaryFile(dir=self.base) as indexed:
            command = [
                "ffmpeg", "-v", "error", "-nostdin", "-protocol_whitelist", "fd",
                "-abort_on", "empty_output_stream", "-f", "webm", "-fd", "0", "-i", "fd:",
                *(["-map", "0:V:0"] if video else []),
                "-map", "0:a:0", "-c", "copy", "-map_chapters", "-1",
                "-map_metadata", "-1", "-fflags", "+bitexact", "-f", "webm", "-fd", "1", "fd:",
            ]
            try:
                subprocess.run(command, stdin=stream, stdout=indexed, stderr=subprocess.DEVNULL,
                               check=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except (subprocess.SubprocessError, OSError):
                raise Problem("tabError") from None
            return self.ingest(indexed, filename, language, title, firm, partial=partial,
                               source=source, audio_only=not video, date=date)

    def ingest(
        self,
        stream,
        filename,
        language="auto",
        title="",
        firm="",
        source="",
        date=None,
        speakers=None,
        *,
        publish=None,
        partial=False,
        audio_only=False,
    ):
        from .speech import notes

        ext = kind(filename)
        if language not in LANGS:
            raise Problem()
        stream.seek(0, 2)
        size = stream.tell()
        if size < 1:
            raise Problem()
        if size > (JSON_LIMIT if ext == "json" else LIMIT):
            raise Problem("too_large", 413)
        if self.low(size):
            raise Problem("low_disk", 507)
        stream.seek(0)
        segs = []
        name = stamp = mid = ""
        if ext == "json":
            try:
                segs, name, stamp, mid, incomplete = parse(stream.read(), filename, language)
            except Problem as ex:
                raise Problem("invalid_transcript") from ex
        else:
            check_media(stream.read(16), ext)
            media_duration = 0
            try:
                import av

                stream.seek(0)
                with av.open(stream, options={"protocol_whitelist": "none"}) as container:
                    if container.duration:
                        media_duration = seconds(container.duration / av.time_base)
            except (ImportError, ValueError, OSError, Problem):
                # If metadata is missing, let the offline worker determine duration.
                if ext == "webm":
                    try:
                        # Clear the Python read-ahead buffer before sharing
                        # the descriptor. ffprobe moves the underlying offset.
                        stream.seek(0, os.SEEK_END)
                        stream.seek(0)
                        raw = subprocess.check_output(
                            ["ffprobe", "-v", "error", "-protocol_whitelist", "pipe", "-f", "webm",
                             "-show_entries", "format=duration", "-of", "csv=p=0", "pipe:0"],
                            stdin=stream, stderr=subprocess.DEVNULL, timeout=10,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                        media_duration = seconds(raw.strip())
                    except (ValueError, OSError, Problem, subprocess.SubprocessError):
                        pass
                    finally:
                        stream.seek(0, os.SEEK_END)
                        stream.seek(0)
                elif ext == "wav":
                    import wave

                    try:
                        stream.seek(0)
                        with wave.open(stream, "rb") as wav:
                            media_duration = seconds(wav.getnframes() / wav.getframerate())
                    except (wave.Error, EOFError, ValueError, Problem):
                        pass
        stem = Path(filename).stem
        match = re.fullmatch(r"tldv_([\w-]{1,160})", stem)
        if not source and (mid or match):
            source = "tldv:" + (mid or match[1])
        stream.seek(0)
        key = self.digest(source or "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest())
        stream.seek(0)
        # Return early on ordinary duplicate imports. The writer also checks
        # after staging, since another import can finish in the meantime.
        if ext != "json" and publish is None:
            with self.db() as db:
                row = db.execute("SELECT id FROM items WHERE source=?", (key,)).fetchone()
                if row and self.item(db, row[0])["media"]:
                    return row[0]
        with self._prepared_media(None if ext == "json" else stream, size) as file, self.db(True) as db:
            row = db.execute("SELECT id FROM items WHERE source=?", (key,)).fetchone()
            if row:
                m = self.item(db, row[0])
                if (ext == "json" and m.get("imported")) or (ext != "json" and m["media"]):
                    if publish:
                        publish(db, m["id"])
                    if file:
                        self.media_path(file).unlink()
                    return m["id"]
            else:
                ref = secrets.token_hex(16)
                m = dict(
                    id=ref,
                    title=(title.strip() or name or stem)[:250],
                    firm=firm.strip()[:160] or None,
                    language=language,
                    date=date or stamp or iso(),
                    duration=0,
                    media=False,
                    segments=[],
                    notes={},
                    status="queued",
                )
                db.execute("INSERT INTO items(id,source) VALUES(?,?)", (ref, key))
            if ext == "json":
                if incomplete:
                    m["partial"] = True
                m.update(
                    segments=segs,
                    notes=notes(segs),
                    duration=m.get("media_duration") or max(s["end"] for s in segs),
                    status="ready",
                    imported=True,
                    date=stamp or m["date"],
                )
                m.pop("error", None)
                if title.strip() or name:
                    m["title"] = (title.strip() or name)[:250]
            else:
                if partial:
                    m["partial"] = True
                if media_duration:
                    m.update(duration=media_duration, media_duration=media_duration)
                m.update(media=True, file=file, size=size, type="audio/webm" if audio_only else MIME[ext], speakers=speakers or [])
            if m.get("imported") and m["media"] and m["duration"] - m["segments"][-1]["end"] > 2:
                m["segments"].append(
                    dict(
                        start=m["segments"][-1]["end"],
                        end=m["duration"],
                        speaker="",
                        text="",
                        lang="und",
                        gap=True,
                    )
                )
            if publish:
                publish(db, m["id"])
            self.save(db, m)
            self.audit(db, "owner" if not source.startswith("meet:") else "bot", "import", m["id"])
            return m["id"]
