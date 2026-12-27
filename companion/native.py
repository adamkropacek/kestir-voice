"""Chrome native messaging. One bounded, room-scoped message per process."""
import json
import socket
import struct
import sys
from pathlib import Path

ORIGIN = "chrome-extension://gfifmejcdmcmehlkkdceladpihflfecm/"
SOCKET = Path.home() / "Library/Application Support/KESTIR Voice Local/assistant.sock"
LENGTH = struct.Struct("=I")


def request(origin, source, endpoint=SOCKET):
    if origin != ORIGIN:
        return {"ok": False, "error": "forbidden"}
    try:
        size, = LENGTH.unpack(source.read(4))
        if not 1 <= size <= 2048:
            raise ValueError
        raw = source.read(size)
        if len(raw) != size:
            raise ValueError
        msg = json.loads(raw)
        if (type(msg) is not dict or set(msg) - {"action", "url", "id", "consent"}
                or msg.get("action") not in ("status", "join", "skip", "finish", "discard")):
            raise ValueError
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(4)
            sock.connect(str(endpoint))
            sock.sendall(json.dumps(msg, separators=(",", ":")).encode("ascii") + b"\n")
            with sock.makefile("rb") as stream:
                return json.loads(stream.readline(2048))
    except (ValueError, RecursionError, struct.error):
        return {"ok": False, "error": "invalid"}
    except OSError:
        return {"ok": False, "error": "offline"}


if __name__ == "__main__":
    result = request(sys.argv[1] if len(sys.argv) > 1 else "", sys.stdin.buffer)
    reply = json.dumps(result).encode("ascii")
    sys.stdout.buffer.write(LENGTH.pack(len(reply)) + reply)
    sys.stdout.buffer.flush()
