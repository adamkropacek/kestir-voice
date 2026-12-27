"""Pure rules for a single occurrence. No media or external I/O."""
import hashlib
import re

ROOM = re.compile(r"https://meet[.]google[.]com/[a-z]{3}-[a-z]{4}-[a-z]{3}")
MODES = ("ask", "selected", "all", "never")
REPORTED = {"ready", "discarded", "failed", "joining", "recording", "busy", "skipped", "processing"}


def valid_event(item):
    return (type(item) is dict and type(item.get("id")) is str and re.fullmatch("[a-f0-9]{32}", item["id"])
            and type(item.get("fingerprint")) is str and re.fullmatch("[a-f0-9]{64}", item["fingerprint"])
            and type(item.get("url")) is str and ROOM.fullmatch(item["url"])
            and type(item.get("title")) is str and type(item.get("selected")) is bool
            and type(item.get("start")) is int and type(item.get("end")) is int
            and 0 < item["end"] - item["start"] <= 4 * 3600)


def room_key(url):
    return hashlib.sha256(url.encode("ascii")).hexdigest()


def schedule(snapshot, requested, now):
    events = snapshot.get("items")
    if (snapshot.get("mode") not in MODES or snapshot.get("calendar_ok") is not True
            or not isinstance(events, list) or not 0 <= now - requested <= 20
            or not all(valid_event(e) for e in events)):
        return []
    return sorted(events, key=lambda e: e["start"])


def due(event, mode, requested, now):
    """Require a fresh read after start. Stale data never starts a guest."""
    return (mode in ("selected", "all") and event["selected"] and not event.get("changed")
            and event.get("status") not in REPORTED
            and event["start"] <= requested <= now < min(event["start"] + 120, event["end"]))
