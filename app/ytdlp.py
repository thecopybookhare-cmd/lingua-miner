"""Options every yt-dlp call has to carry.

Since late 2025, yt-dlp needs a JavaScript engine to solve YouTube's challenge.
Without one it warns (and the app silenced it with no_warnings) and carries on,
but without the only format a <video> plays directly (18, progressive mp4).
"Watch online" then fell back to YouTube's HLS, which sends no CORS headers, and
the browser stayed at 0:00 without any error.

yt-dlp[default] brings yt-dlp-ejs (the scripts that solve the challenge) and the
official deno package from PyPI brings the binary. The path has to be passed to
it: the app starts the venv's python without activating it, so deno isn't on the
PATH.
"""
import re
import shutil

from . import failures


def deno_path() -> str | None:
    try:
        import deno
        found = deno.find_deno_bin()
        if found:
            return str(found)
    except Exception:  # noqa: BLE001 — an older install, without the package
        pass
    return shutil.which("deno")


# No YouTube client works everywhere. Measured on 13 Nov 2026 with yt-dlp
# 2026.10.26 and the same video:
#
#                    default      tv_simply   web
#   GitHub (USA)     403          206         206
#   Munich (PR #16)  206          206         "No video formats found"
#
# Pinning "web" (issue #9) fixed it for some and broke it for others, and pinning
# any other would do the same as soon as YouTube changes. So none is pinned: they
# are tried in order and the one that worked on this machine is remembered.
YOUTUBE_CLIENTS: tuple = (None, ("tv_simply",), ("web",))   # None = yt-dlp's own
_YOUTUBE = re.compile(r"(^|[/.])(youtube\.com|youtu\.be)/", re.I)
_yt_good = 0            # index of the last client that worked


def is_youtube(url: str) -> bool:
    return bool(_YOUTUBE.search(url or ""))


def _yt_args(i: int) -> dict | None:
    c = YOUTUBE_CLIENTS[i]
    return {"youtube": {"player_client": list(c)}} if c else None


def youtube_attempts(url: str) -> list[dict | None]:
    """The extractor_args to try, in order: first the one that worked last time.
    Outside YouTube there is a single attempt, with no arguments."""
    if not is_youtube(url):
        return [None]
    order = [_yt_good] + [i for i in range(len(YOUTUBE_CLIENTS)) if i != _yt_good]
    return [_yt_args(i) for i in order]


def youtube_worked(args: dict | None) -> None:
    """Remembers the client that has just worked: the next video starts with it and
    doesn't repeat the failed attempts."""
    global _yt_good
    for i in range(len(YOUTUBE_CLIENTS)):
        if _yt_args(i) == args:
            _yt_good = i


def base_opts() -> dict:
    opts: dict = {}
    path = deno_path()
    if path:
        opts["js_runtimes"] = {"deno": {"path": path}}
        return opts
    failures.warn_once(
        "ytdlp-no-js",
        "no hay Deno: YouTube pierde formatos y «Ver online» puede quedarse "
        "en 0:00. Vuelve a ejecutar el instalador para traerlo.")
    return opts


# Fallback text (Spanish) of the err.geo_blocked error; the browser translates
# it by the key.
BLOCKED_MSG = ("El sitio no deja reproducir este vídeo desde tu conexión "
               "(error 403). Suele pasar con programas que solo se pueden ver "
               "en algunos países: prueba con otro. Si te pasa con todos, "
               "actualiza LinguaMiner (Ajustes → Buscar actualizaciones).")

_BLOCKED = ("http error 403", "http error 451", "geo restriction",
            "geo-restrict", "available in your country",
            "available from your location")


def is_blocked(exc: BaseException) -> bool:
    """Did it fail because the site doesn't let this connection watch the video?

    Country block (GeoRestrictedError, which extract_info wraps in a
    DownloadError) or a 403/451 when requesting the file: RTVE outside its
    region gives the mp4 URLs and then answers 403 when they are requested."""
    inner = (getattr(exc, "exc_info", None) or (None, None))[1]
    if any(type(e).__name__ == "GeoRestrictedError" for e in (exc, inner) if e):
        return True
    msg = str(exc).lower()
    return any(s in msg for s in _BLOCKED)
