"""One LinguaMiner at a time on the same data.

Two copies tread on each other: each cleans on start-up what the other is using,
sends the same waiting cards to Anki and downloads the same dictionary over the
other's. So whoever serves holds the data folder, and the next one brings the
first one's window up instead (desktop.py).

The folder is held with a lock of the operating system, which ends with the
process, however it ends. The file stays behind and means nothing by itself: a
copy that crashed never stops the next one.
"""
import errno
import logging
import os
import sys
import threading

from . import config

_FD: int | None = None            # the open file, while this process holds the folder
_GUARD = threading.Lock()

# the window of this copy, if it has one, and whether it is on its way (the server
# answers a little before the window is there): desktop.py leaves them here
WINDOW = None
OPENING = False


def _lock(fd: int) -> None:
    """Fails with one of _TAKEN if another process has it."""
    if sys.platform == "win32":
        import msvcrt
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)       # from the position, which is 0
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


_TAKEN = {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK}


def hold() -> bool:
    """Takes the data folder for this process, until it ends. False if another one
    has it. A disk without locks (some network folders) counts as free."""
    global _FD
    with _GUARD:
        if _FD is not None:
            return True
        try:
            # the programs the app starts don't inherit it: an ffmpeg that outlives
            # the app doesn't keep the folder
            fd = os.open(config.APP_DIR / "open.lock", os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return True
        try:
            _lock(fd)
        except OSError as e:
            os.close(fd)
            return e.errno not in _TAKEN
        _FD = fd
        return True


def release() -> None:
    """For whoever took it and isn't going to serve in the end."""
    global _FD
    with _GUARD:
        if _FD is not None:
            os.close(_FD)
            _FD = None


def show_window() -> str:
    """Brings this copy's window to the front: "shown". "none" if it has no window
    (browser, Docker), "opening" if it is on its way and "closing" if it was closed
    a moment ago."""
    if WINDOW is None:
        return "opening" if OPENING else "none"
    if WINDOW.events.closed.is_set():
        return "closing"
    try:
        WINDOW.show()
        if sys.platform == "win32":
            # restore() would also shrink a maximised window
            import ctypes
            handle = WINDOW.native.Handle.ToInt64()
            if ctypes.windll.user32.IsIconic(handle):
                ctypes.windll.user32.ShowWindowAsync(handle, 9)          # SW_RESTORE
        else:
            WINDOW.restore()
    except Exception:                                # noqa: BLE001
        logging.getLogger("desktop").exception("could not bring the window up")
        return "none"
    return "shown"
