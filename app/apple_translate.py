"""El traductor de macOS (26 o posterior): gratis, sin cupo y sin internet.

Traduce la línea entera mejor que el modelo de la app, pero solo está si los
dos idiomas ya se descargaron en Ajustes del Sistema; la app no los descarga.
Cualquier fallo devuelve '' y traduce el modelo de siempre.

Apple solo lo ofrece a programas en Swift: app/bin/macos-translate, que se
compila con scripts/build_macos_translate.sh.
"""
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

from . import failures

HELPER = Path(__file__).resolve().parent / "bin" / "macos-translate"
RECHECK = 30.0            # los idiomas se pueden descargar con la app abierta
_PAUSE = 60.0             # tras un fallo, no hacer esperar a cada palabra
_STATUS: dict = {}        # (de, a) -> (estado, cuándo se miró)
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
    """'installed', 'supported' (falta descargar los idiomas) o '' si este
    equipo o este par de idiomas no lo tienen."""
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
    """La línea traducida, o '' si el Mac no puede."""
    if (not text.strip() or time.monotonic() < _PAUSED["until"]
            or status() != "installed"):
        return ""
    try:
        out = json.loads(_run(list(_pair()), json.dumps([text])))
        return out[0].strip()
    except (OSError, RuntimeError, ValueError, IndexError, AttributeError,
            subprocess.SubprocessError) as e:
        _PAUSED["until"] = time.monotonic() + _PAUSE
        _STATUS.pop(_pair(), None)          # ¿quitaron los idiomas?
        failures.warn_once("apple-translate", "el traductor de macOS ha fallado; "
                           "sigue el de la app", e)
        return ""
