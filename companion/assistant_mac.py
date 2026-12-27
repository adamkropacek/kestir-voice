"""Per-user background Voice service. A private local socket, no browser on startup."""
import asyncio
import json
import os
from meetings.archive import Problem
from .manager import Manager


async def wait_for_shutdown(manager):
    await asyncio.Future()


async def serve(live, folder, polling=wait_for_shutdown):
    manager = Manager(live, folder)

    async def client(reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 3)
            if line == b"PING\n":
                reply = b"READY"
            else:
                try:
                    result = await manager.request(json.loads(line))
                except Problem as exc:
                    result = {"ok": False, "error": exc.code}
                except Exception:
                    result = {"ok": False, "error": "invalid"}
                reply = json.dumps(result).encode("ascii")
            writer.write(reply + b"\n")
            await writer.drain()
        except (ValueError, OSError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()

    socket_path = folder / "assistant.sock"
    async with await asyncio.start_unix_server(client, str(socket_path), limit=4096):
        os.chmod(socket_path, 0o600)
        await polling(manager)
