"""Private, recoverable copies of in-flight recordings. Never reconnect to a call."""
import os
import re
import shutil
import struct
import tempfile

from cryptography.exceptions import InvalidTag

from .archive import Problem, iso, tab_limit
from .speech import LANGS

MAX_PART = 8 * 1024**2
_LENGTH = struct.Struct(">I")


class Draft:
    """The guest owns a validated WebM. A tab supplies encrypted, ordered fragments."""

    def __init__(self, store, ref):
        if not isinstance(ref, str) or not re.fullmatch("[0-9a-f]{32}", ref):
            raise Problem()
        self.store = store
        self.ref = ref
        self.path = store.base / ("pending-" + ref)
        if self.path.is_symlink() or (os.name == "nt" and self.path.is_junction()):
            raise Problem()
        self.meta = self.path / "info"
        self.video = self.path / "meeting.webm"
        self.parts = self.path / "parts"
        self.next = self.size = 0

    def create(self, filename, language, title, date=None):
        if language not in LANGS or not isinstance(title, str):
            raise Problem()
        info = dict(id=self.ref, filename=filename, language=language, title=title[:180], date=date or iso())
        self.path.mkdir(mode=0o700)
        try:
            with self.meta.open("xb") as f:
                f.write(self.store.seal("pending:" + self.ref, info))
                f.flush()
                os.fsync(f.fileno())
        except BaseException:
            self.clear()
            raise
        self.limit = tab_limit(filename) if filename != "meeting.webm" else None
        return self

    def available(self):
        return not (self.path / "revoked").exists() and (self.video.is_file() or self.parts.is_file())

    def info(self):
        if not self.available():
            raise Problem("not_found", 404)
        return self.store.open("pending:" + self.ref, self.meta.read_bytes())

    def append(self, index, data):
        if index != self.next:
            raise Problem("conflict", 409)
        if not data or len(data) > MAX_PART or self.size + len(data) > self.limit:
            raise Problem("too_large", 413)
        if self.store.low(len(data)):
            raise Problem("low_disk", 507)
        iv = os.urandom(12)
        payload = iv + self.store.aead.encrypt(iv, data, f"tab:{self.ref}:{index}".encode())
        with self.parts.open("ab") as f:
            f.write(_LENGTH.pack(len(payload)) + payload)
            f.flush()
            os.fsync(f.fileno())
        self.next += 1
        self.size += len(data)

    def restore(self, publish=None):
        info = self.info()
        filename, language, title = info["filename"], info["language"], info["title"]
        if filename == "meeting.webm":
            with self.video.open("rb") as f:
                return self.store.ingest(f, filename, language, title, source="meet:" + self.ref,
                                         date=info["date"], publish=publish, partial=(self.path / "partial").exists())
        if self.store.low(3 * self.parts.stat().st_size):
            raise Problem("low_disk", 507)
        # Keep plaintext in a delete-on-close file. The decoder inherits
        # this handle directly, without reopening the temporary path.
        with tempfile.TemporaryFile(dir=self.store.base) as out:
            self._unpack(filename, out)
            out.seek(0)
            return self.store.ingest_tab(out, filename, language, title, "", date=info["date"], partial=True)

    def _unpack(self, filename, out):
        with self.parts.open("rb") as src:
            index = 0
            while len(header := src.read(_LENGTH.size)) == _LENGTH.size:
                length, = _LENGTH.unpack(header)
                if not 28 < length <= MAX_PART + 28:
                    raise Problem("tabError")
                packet = src.read(length)
                if len(packet) < length:
                    break  # Only the last write can be incomplete after a crash.
                data = self.store.aead.decrypt(packet[:12], packet[12:], f"tab:{self.ref}:{index}".encode())
                if out.tell() + len(data) > tab_limit(filename):
                    raise Problem("too_large", 413)
                out.write(data)
                index += 1
            if not index:
                raise Problem("tabError")

    def clear(self):
        if self.path.is_dir():
            shutil.rmtree(self.path)


def pending(store, exclude):
    result = []
    for path in store.base.glob("pending-*"):
        ref = path.name[8:]
        if ref in exclude:
            continue
        try:
            draft = Draft(store, ref)
            if draft.available():
                info = draft.info()
                result.append({k: info[k] for k in ("id", "title", "date", "filename")})
        except (Problem, InvalidTag, OSError, ValueError, KeyError):
            # One unreadable draft must not disable access to the user's archive.
            continue
    return sorted(result, key=lambda x: x["date"], reverse=True)
