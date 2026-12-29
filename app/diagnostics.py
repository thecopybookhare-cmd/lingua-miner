"""Diagnostics report for reporting problems.

Nothing is sent by itself. This only WRITES the report; opening it on GitHub
and pressing send is up to the user, who can read and edit it first. The app
is advertised as having no telemetry, and that includes not sending errors on
the quiet.

The home directory is redacted: paths carry the user name and it has no need to
end up in a public issue.
"""
import collections
import logging
import platform
import re
import sys
from pathlib import Path

from . import config

REPO = "https://github.com/thecopybookhare-cmd/lingua-miner"

# what really helps to diagnose; the rest is noise
_PKGS = ("pywebview", "fastapi", "uvicorn", "faster-whisper", "ctranslate2",
         "spacy", "wordfreq", "yt-dlp", "yt-dlp-ejs", "deno", "pyobjc-core")



# The report was written only from desktop.log, which only exists if you
# started through the launcher. Whoever uses ./run.sh or uvicorn sent issues
# with «(sin desktop.log)» and not a single clue. This captures the log whatever
# happens, and keeps errors in their own queue so that start-up noise, such as
# pyglossary's warnings, never pushes them out.
_FMT = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
_RING: collections.deque = collections.deque(maxlen=400)
_ERRS: collections.deque = collections.deque(maxlen=15)


class _Capture(logging.Handler):
    def emit(self, record):
        try:
            line = self.format(record)
        except Exception:                             # noqa: BLE001
            return
        if record.levelno >= logging.ERROR:
            _ERRS.append(line)
        if _interesting(line):
            _RING.append(line)


_INSTALLED = False


def install():
    """Hook into the root log. Idempotent: it can be called more than needed."""
    global _INSTALLED
    if _INSTALLED:
        return
    h = _Capture()
    h.setFormatter(_FMT)
    root = logging.getLogger()
    root.addHandler(h)
    if root.level == logging.NOTSET or root.level > logging.INFO:
        root.setLevel(logging.INFO)
    _INSTALLED = True


def _redact(text: str) -> str:
    home = str(Path.home())
    if not home or home == "/":
        return text
    # On Windows it also comes with doubled backslashes (a command printed by
    # Python) and with "/" (a file:// address), in any case
    for way in {home, home.replace("\\", "\\\\"), home.replace("\\", "/")}:
        text = re.sub(re.escape(way), "~", text, flags=re.I if "\\" in home else 0)
    return text


def _short_links(text: str) -> str:
    """Links without what comes after the "?": YouTube's carry the public IP
    address of whoever is watching, and others a key. Of a YouTube page, the
    video stays."""
    def cut(m):
        video = re.search(r"(?:^|&)(v=[\w-]{11})(?=&|$)", m[2])
        return m[1] + (video[1] + "&" if video else "") + "…"
    # YouTube's playlists have it in the path instead
    text = re.sub(r"""(https?://[\w.-]*googlevideo\.com/[\w-]+)/[^\s'"<>)]+""", r"\1/…", text)
    return re.sub(r"""(https?://[^\s?'"<>]+\?)([^\s'"<>)]+)""", cut, text)


def app_version() -> str:
    try:
        import tomllib
        root = Path(__file__).resolve().parent.parent
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        return data["project"]["version"]
    except Exception:
        return "?"


def _packages() -> list[str]:
    import importlib.metadata as md
    out = []
    for p in _PKGS:
        try:
            out.append(f"{p} {md.version(p)}")
        except Exception:
            out.append(f"{p} (not installed)")
    return out


def _interesting(line: str) -> bool:
    """A log full of `GET /media/thumb-… 200` diagnoses nothing.

    Successful accesses are removed and errors, warnings and tracebacks are
    kept, which is the only thing that helps to understand what failed.
    """
    if "uvicorn.access" in line and (" 200" in line or " 304" in line):
        return False
    # pyglossary warns of a skipped plugin for every format that needs lxml:
    # seven identical lines on every start that filled the whole report.
    if "skipping plugin" in line or "not found in" in line:
        return False
    return True


def _log_tail(n: int = 40) -> str:
    log = config.APP_DIR / "desktop.log"
    raw: list[str] = []
    try:
        raw = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        pass
    except Exception as e:                            # noqa: BLE001
        return f"(could not read the log: {e})"
    if raw:
        lines = [ln for ln in raw if _interesting(ln)]
        skipped = len(raw) - len(lines)
        note = f"({skipped} routine lines omitted)\n" if skipped else ""
    else:
        lines, note = list(_RING), "(captured in memory — no desktop.log)\n"
    if not lines:
        return "(no warnings or errors logged)"
    return note + "\n".join(lines[-n:])


def _last_errors() -> str:
    """The last errors with their traceback, apart from the tail.

    It is the only thing really needed to fix a bug, and it was exactly what
    didn't arrive: the tail was eaten by start-up warnings.
    """
    return "\n".join(_ERRS) if _ERRS else ""


def _commit() -> str:
    """The short hash, to tell at a glance whether the report comes from an
    already fixed version. Two of the first five reports came from people who
    had not updated, and there was no way to notice."""
    try:
        from . import update
        if update.is_git_checkout():
            return update._git("rev-parse", "--short", "HEAD").stdout.strip()
    except Exception:                                 # noqa: BLE001
        pass
    return ""


def _right_now() -> list[str]:
    """What the app was doing when the report was requested.

    "The video stutters" is impossible to diagnose without this: the usual
    suspect is a Whisper transcription eating the CPU in the background, and
    that did not show anywhere in the report."""
    out = []
    try:
        from . import jobs
        run = [f"{j.get('label') or '?'} at {round((j.get('progress') or 0) * 100)}%"
               for j in jobs.JOBS.values() if j.get("status") == "running"]
        out.append(f"background jobs: {', '.join(run) if run else 'none'}")
    except Exception:                                 # noqa: BLE001
        pass
    try:
        from . import transcribe
        loaded = list(getattr(transcribe, "_MODELS", {}))
        out.append(f"whisper loaded in memory: {', '.join(loaded) if loaded else 'none'}")
    except Exception:                                 # noqa: BLE001
        pass
    import os
    out.append(f"cpu cores: {os.cpu_count()}")
    return out


def _degraded() -> list[str]:
    from . import failures
    return failures.details()


def report(extra: str = "") -> str:
    """Plain-text report, ready to paste into an issue."""
    from . import languages
    try:
        lang, base = languages.active_code(), languages.base_code()
    except Exception:
        lang = base = "?"
    bloques = [
        "### What happened\n\n"
        # An HTML comment here looks empty on GitHub, so people wrote INSIDE it
        # and their description stayed invisible in the issue (it happened to
        # Rene-V in #4). Plain text doesn't have that problem.
        f"{extra.strip() or '_Describe what you did and what you expected._'}\n",
        "### Environment\n",
        "```",
        f"LinguaMiner {app_version()}" + (f"  ·  commit {_commit()}" if _commit() else ""),
        f"{platform.platform()}",
        f"{platform.machine()}  ·  Python {sys.version.split()[0]}",
        f"studying {lang} → {base}",
        "",
        *_packages(),
        "```\n",
        "### Right now\n",
        "```",
        *_right_now(),
        "```\n",
        *(["### Degraded right now\n", "```",
           *map(_short_links, _degraded()), "```\n"] if _degraded() else []),
        *(["### Last errors (with traceback)\n", "```",
           _short_links(_last_errors()), "```\n"] if _last_errors() else []),
        "### Log (last 40 lines)\n",
        "```",
        _short_links(_log_tail()),
        "```",
    ]
    return _redact("\n".join(bloques))


def issue_url(extra: str = "", title: str = "") -> str:
    """GitHub URL with the issue already written.

    GitHub cuts very long URLs, so the body is trimmed: the user can always
    paste the full log by hand, and the notice says so.
    """
    import urllib.parse
    body = report(extra)
    limit = 5500
    if len(body) > limit:
        body = (body[:limit].rstrip()
                + "\n```\n\n_(log truncated — the full one is in the path shown"
                  " in the app)_")
    q = urllib.parse.urlencode({
        # "Bug: " was sent as it was and an issue arrived with no title (#5).
        # Empty forces GitHub to ask for one before letting you publish.
        "title": title or "",
        "body": body,
        "labels": "bug",
    })
    return f"{REPO}/issues/new?{q}"
