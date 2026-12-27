"""Windows-only desktop glue. No service ports for the extension or persisted login tickets."""
import asyncio
import base64
import json
import os
import sys
from pathlib import Path

from companion.manager import Manager
from .archive import Problem


def archive_path():
    root = Path(os.environ["LOCALAPPDATA"])
    if not root.is_absolute() or root.drive.startswith("\\\\"):
        raise PermissionError("Expected a local user profile")
    return root / "KESTIR Voice Local"


def configure():
    # The embedded runtime ignores PYTHONPATH. Resolve only bundled binaries and weights.
    bundle = Path(__file__).resolve().parents[2]
    model = bundle / "model"
    tools = bundle / "tools"
    if not all((model / name).is_file() for name in ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")):
        raise FileNotFoundError("Incomplete offline model")
    if not all((tools / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe")):
        raise FileNotFoundError("Incomplete media tools")
    os.environ["MEET_MODEL"] = str(model)
    os.environ["PATH"] = str(tools) + os.pathsep + os.environ["PATH"]
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"

    # Validate native dependencies on the main thread before signalling READY.
    # No model weights are loaded until the first speech segment.
    import av
    import faster_whisper
    import numpy
    import onnxruntime


class Commands:
    """Read synchronous Windows launcher pipes without holding a CRT lock in a thread."""

    def __init__(self):
        import msvcrt

        self.handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        self.pending = bytearray()

    async def readline(self):
        import _winapi

        try:
            while b"\n" not in self.pending:
                if len(self.pending) >= 4096:
                    return b""
                count, _ = _winapi.PeekNamedPipe(self.handle, 0)
                if not count:
                    await asyncio.sleep(.075)
                    continue
                data, error = _winapi.ReadFile(self.handle, min(count, 4096 - len(self.pending)))
                if error or not data:
                    return b""
                self.pending.extend(data)
        except OSError:
            return b""
        line, _, self.pending = self.pending.partition(b"\n")
        return bytes(line) + b"\n"


class Extension:
    def __init__(self, live, folder, check):
        self.manager = Manager(live, folder)
        self.check = check

    async def dispatch(self, line):
        try:
            raw = base64.b64decode(line[4:].strip(), validate=True)
            if not 0 < len(raw) <= 2048:
                raise ValueError
            msg = json.loads(raw)
            if not isinstance(msg, dict) or set(msg) - {"action", "url", "id", "consent"}:
                raise ValueError
            if self.check and msg.get("action") != "status":
                raise Problem("forbidden", 403)
            answer = await self.manager.request(msg)
        except Problem as exc:
            answer = {"ok": False, "error": exc.code}
        except Exception:
            answer = {"ok": False, "error": "invalid"}
        return "REPLY " + json.dumps(answer, ensure_ascii=True, separators=(",", ":"))
