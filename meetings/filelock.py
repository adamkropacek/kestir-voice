"""Exclusive locks shared by desktop instances, media imports and capture jobs."""
import errno
import os
import time


def lock_exclusive(file, blocking=True):
    """Lock an open file until close. Report contention as BlockingIOError."""
    if os.name != "nt":
        import fcntl

        fcntl.flock(file, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        return

    import msvcrt

    # Windows allows a range beyond EOF. Always use byte zero, even for
    # empty lockfiles and append handles. Do not write to the job manifest.
    offset = file.tell()
    file.seek(0)
    try:
        while True:
            try:
                # LK_LOCK times out after ten attempts. An import may take longer.
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if not blocking:
                    raise BlockingIOError(errno.EAGAIN, "File already locked") from exc
                time.sleep(0.05)
    finally:
        file.seek(offset)
