"""One restartable transcription worker. No network or original-file mutations."""

import logging
import os
import tempfile
from pathlib import Path

from .speech import notes, transcribe


def run_one(store, recognize=transcribe):
    with store.db(True) as db:
        row = db.execute(
            "SELECT id FROM items WHERE state IN ('transcribing','queued') ORDER BY rowid LIMIT 1"
        ).fetchone()
        if not row:
            return False
        ref = row[0]
        m = store.item(db, ref)
        m["attempts"] = m.get("attempts", 0) + 1
        if m["attempts"] > 3:
            m.update(status="failed", error="interrupted")
            store.save(db, m)
            store.audit(db, "worker", "interrupted", ref)
            return True
        m["status"] = "transcribing"
        store.save(db, m)
        store.audit(db, "worker", "start", ref)
    try:
        # Anonymous temporary file. Even an uncatchable process exit closes the final handle.
        with tempfile.TemporaryFile(dir=os.environ.get("MEET_TMP", None)) as f:
            for chunk in store.chunks(m):
                f.write(chunk)
            f.flush()
            f.seek(0)
            if os.name == "nt":
                # PyAV reads the existing delete-on-close handle without reopening a path.
                path = f
            else:
                path = "/proc/self/fd/" + str(f.fileno())
                if not Path(path).exists():
                    path = "/dev/fd/" + str(f.fileno())
            segs = recognize(path, m["language"], m["speakers"])
            if not any(s.get("text", "").strip() and not s.get("gap") for s in segs):
                raise ValueError("empty")
            duration = max(m.get("media_duration", 0), max(s["end"] for s in segs))
            try:
                import av

                f.seek(0)
                with av.open(f, options={"protocol_whitelist": "none"}) as media:
                    if media.duration:
                        duration = max(duration, media.duration / av.time_base)
            except Exception:
                pass
            changes = dict(status="ready", segments=segs, notes=notes(segs), duration=duration)
    except Exception as e:
        logging.warning("transcription %s failed: %s", ref, type(e).__name__)
        changes = dict(
            status="failed",
            error="no_speech" if isinstance(e, ValueError) and str(e) == "empty" else "transcription",
        )
    with store.db(True) as db:
        m = store.item(db, ref)
        # A manually supplied transcript wins over a concurrently running job.
        if m["status"] == "transcribing":
            m.update(changes)
            store.save(db, m)
            store.audit(db, "worker", m["status"], ref)
    return True
