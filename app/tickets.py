"""Who else may put LinguaMiner inside a page.

The app says which websites may frame it, and Netflix and Disney+ are always on the
list (_EMBED_SITES in main.py). Any other page isn't: whoever frames the app can put
things over it and trick people into clicking.

So for any other page the extension, after a click on its icon, asks for a ticket.
It names the page and every frame around the video, and is good once and for a few
seconds. What the app answers with it can only be framed by those.
"""
import re
import secrets
import threading
import time

TTL = 30.0            # seconds: the extension uses it at once
MOST = 50             # waiting at the same time

# It goes into a header: only what an address starts with, and nothing around it.
_ORIGIN = re.compile(r"https?://[a-z0-9_-]+(?:\.[a-z0-9_-]+)*(?::\d{1,5})?")
_EXTENSION = re.compile(r"chrome-extension://[a-p]{32}")

_LOCK = threading.Lock()
_TICKETS: dict[str, tuple[float, tuple[str, ...]]] = {}


def from_extension(origin: str | None) -> bool:
    """The Origin header is written by the browser: a page can't pass for one."""
    return bool(origin and _EXTENSION.fullmatch(origin))


def good_origins(origins: list[str]) -> bool:
    return 0 < len(origins) <= 10 and all(
        len(o) <= 260 and _ORIGIN.fullmatch(o) for o in origins)


def issue(origins: list[str]) -> str:
    ticket = secrets.token_urlsafe(24)
    now = time.monotonic()
    with _LOCK:
        for old in [t for t, (at, _) in _TICKETS.items() if now - at > TTL]:
            del _TICKETS[old]
        while len(_TICKETS) >= MOST:
            del _TICKETS[next(iter(_TICKETS))]
        _TICKETS[ticket] = (now, tuple(dict.fromkeys(origins)))
    return ticket


def take(ticket: str | None) -> tuple[str, ...]:
    """The origins of that ticket, which is spent. Empty if it isn't good."""
    with _LOCK:
        at, origins = _TICKETS.pop(ticket or "", (0.0, ()))
    return origins if origins and time.monotonic() - at <= TTL else ()
