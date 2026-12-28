"""The macOS translator (26 or later): free, no quota and no internet.

It translates the whole line better than the app's model, but it is only there
if both languages have already been downloaded in System Settings; the app does
not download them. Any failure returns '' and the usual model translates.

Apple only offers it to Swift programs: app/bin/macos-translate, which is built
with scripts/build_macos_translate.sh.
"""
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

from . import failures

HELPER = Path(__file__).resolve().parent / "bin" / "macos-translate"
RECHECK = 30.0            # the languages can be downloaded while the app is open
_PAUSE = 60.0             # after a failure, don't make every word wait
_STATUS: dict = {}        # (from, to) -> (status, when it was checked)
_PAUSED = {"until": 0.0}


def _supported_mac() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        return int(platform.mac_ver()[0].split(".")[0]) >= 26 and HELPER.exists()
    except ValueError:
        return False


def _pair() -> tuple[str, str]:
    from . import languages
    return languages.active_code(), languages.base_code()


def _run(args: list[str], text: str | None = None) -> str:
    r = subprocess.run([str(HELPER), *args], input=text, capture_output=True,
                       text=True, encoding="utf-8", timeout=15)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def status() -> str:
    """'installed', 'supported' (languages still to be downloaded) or '' if this
    machine or this language pair doesn't have it."""
    if not _supported_mac():
        return ""
    pair = _pair()
    known, at = _STATUS.get(pair, ("", None))
    if at is not None and (known != "supported" or time.monotonic() - at < RECHECK):
        return known
    try:
        out = _run(["status", *pair]).strip()
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        failures.warn_once("apple-status", "el traductor de macOS no arranca; "
                           "sigue el de la app", e)
        out = ""
    out = out if out in ("installed", "supported") else ""
    _STATUS[pair] = (out, time.monotonic())
    return out


def translate(text: str) -> str:
    """The translated line, or '' if the Mac can't."""
    if (not text.strip() or time.monotonic() < _PAUSED["until"]
            or status() != "installed"):
        return ""
    try:
        out = json.loads(_run(list(_pair()), json.dumps([text])))
        return out[0].strip()
    except (OSError, RuntimeError, ValueError, IndexError, AttributeError,
            subprocess.SubprocessError) as e:
        _PAUSED["until"] = time.monotonic() + _PAUSE
        _STATUS.pop(_pair(), None)          # were the languages removed?
        failures.warn_once("apple-translate", "el traductor de macOS ha fallado; "
                           "sigue el de la app", e)
        return ""
