"""Actualización de la app: git fetch/pull sobre el propio checkout.

El bootstrap instala clonando el repo, así que actualizar = git pull. La
instalada en Windows con LinguaMiner-Setup.exe no lleva git: baja el
instalador de la versión nueva y lo ejecuta. Si no es ninguna de las dos (zip
suelto), se informa y no se toca nada.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import requests

REPO_DIR = Path(__file__).resolve().parent.parent
LATEST = "https://api.github.com/repos/thecopybookhare-cmd/lingua-miner/releases/latest"
SETUP_EXE = "LinguaMiner-Setup.exe"


def _git(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO_DIR,
                          capture_output=True, text=True, timeout=timeout)


def is_git_checkout() -> bool:
    return (REPO_DIR / ".git").exists()


def is_installed() -> bool:
    """¿La instaló LinguaMiner-Setup.exe? Deja su desinstalador en la carpeta."""
    return sys.platform.startswith("win") and (REPO_DIR / "unins000.exe").exists()


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _latest_setup() -> tuple[str, dict | None]:
    """(versión publicada, su instalador). El .exe se adjunta unos minutos
    después de publicar: hasta entonces, None."""
    r = requests.get(LATEST, timeout=30, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    data = r.json()
    asset = next((a for a in data.get("assets", []) if a["name"] == SETUP_EXE), None)
    return data["tag_name"].lstrip("v"), asset


def _check_installed() -> dict:
    from . import diagnostics
    current = diagnostics._version()
    try:
        latest, asset = _latest_setup()
    except (requests.RequestException, KeyError, ValueError) as e:
        return {"git": True, "error": str(e)[:200]}
    new = asset is not None and _numbers(latest) > _numbers(current)
    return {"git": True, "current": current, "behind": int(new), "latest": latest}


def _apply_installed() -> dict:
    """Baja el instalador nuevo, comprueba que es el publicado y lo lanza.

    La app se cierra: tiene cargados los archivos que el instalador cambia.
    Él espera a que termine (/UPDATE=1) y la vuelve a abrir."""
    try:
        latest, asset = _latest_setup()
        if asset is None:
            return {"error": f"la versión {latest} aún no trae el instalador"}
        kind, _, want = (asset.get("digest") or "").partition(":")
        if kind != "sha256" or not want:
            return {"error": "GitHub no da la huella del instalador"}
        exe = Path(tempfile.mkdtemp(prefix="linguaminer-")) / SETUP_EXE
        got = hashlib.sha256()
        r = requests.get(asset["browser_download_url"], stream=True, timeout=60)
        r.raise_for_status()
        with exe.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                got.update(chunk)
                f.write(chunk)
        if got.hexdigest() != want.lower():
            exe.unlink()
            return {"error": "el instalador llegó dañado; vuelve a intentarlo"}
        subprocess.Popen([str(exe), "/SILENT", "/NORESTART", "/UPDATE=1"])
    except (requests.RequestException, OSError, KeyError, ValueError) as e:
        return {"error": str(e)[:300]}
    close_app()
    return {"ok": True, "closing": True, "deps_changed": False, "deps_installed": False,
            "deps_error": None, "current": latest}


def close_app() -> None:
    """Cierra la app cuando la ventana ya recibió la respuesta."""
    def bye():
        try:
            import webview
            for w in list(webview.windows):
                w.destroy()
        except Exception:                                # noqa: BLE001
            pass                              # sin ventana (modo navegador)
        time.sleep(3)
        os._exit(0)
    threading.Timer(1.5, bye).start()


def is_shallow() -> bool:
    """El bootstrap clona con --depth 1. En un clon superficial la historia
    está cortada, y ahí `rev-list HEAD..origin/main` puede fallar en vez de
    contar."""
    r = _git("rev-parse", "--is-shallow-repository")
    return r.stdout.strip() == "true"


def check() -> dict:
    """¿Hay algo nuevo publicado? Compara SHAs, no cuenta commits.

    Antes esto hacía `git fetch` + `rev-list --count HEAD..origin/main` y se
    quedaba con stdout sin mirar el código de salida. En un clon superficial
    —que es como instala el bootstrap— rev-list falla, stdout viene vacío,
    int("" or 0) da 0, y la app anunciaba «estás al día» a alguien que iba
    dos versiones por detrás. Comparar el SHA local con el que publica
    ls-remote no necesita historia conectada, ni fetch, ni refs de
    seguimiento: funciona igual en un clon superficial y en uno completo.
    """
    if is_installed():
        return _check_installed()
    if not is_git_checkout():
        return {"git": False}
    head = _git("rev-parse", "HEAD")
    if head.returncode != 0:
        return {"git": True, "error": (head.stderr.strip() or "git rev-parse falló")[:200]}
    local = head.stdout.strip()
    try:
        ls = _git("ls-remote", "origin", "refs/heads/main", timeout=60)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"git": True, "error": str(e)[:200]}
    if ls.returncode != 0 or not ls.stdout.strip():
        return {"git": True,
                "error": (ls.stderr.strip() or "no pude consultar el remoto")[:200]}
    remote = ls.stdout.split()[0]
    return {
        "git": True,
        "current": local[:7],
        "behind": 0 if remote == local else 1,   # hay algo nuevo, sí o no
        "latest": remote[:7],
    }


def apply() -> dict:
    """git pull --ff-only. Avisa si cambiaron las dependencias (reinstalar)."""
    if is_installed():
        return _apply_installed()
    if not is_git_checkout():
        return {"error": "la instalación no es un checkout de git"}
    # Un clon superficial no puede hacer fast-forward contra una historia que
    # no tiene. Se completa una vez —tarda unos segundos— y a partir de ahí
    # las actualizaciones son un pull normal.
    if is_shallow():
        u = _git("fetch", "--unshallow", "origin", "main", timeout=300)
        if u.returncode != 0:
            _git("fetch", "origin", "main", timeout=120)
    try:
        p = _git("pull", "--ff-only", "origin", "main", timeout=120)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"error": str(e)[:300]}
    if p.returncode != 0:
        return {"error": (p.stderr or p.stdout).strip()[:300]}
    diff = _git("diff", "--name-only", "HEAD@{1}..HEAD").stdout
    deps_changed = "pyproject.toml" in diff or "uv.lock" in diff
    deps_error = None
    if deps_changed:
        deps_error = ("en Windows hace falta el instalador, con la app cerrada"
                      if sys.platform.startswith("win") else install_deps())
    return {"ok": True, "deps_changed": deps_changed,
            "deps_installed": deps_changed and deps_error is None,
            "deps_error": deps_error,
            "current": _git("rev-parse", "--short", "HEAD").stdout.strip()}


def _uv() -> str | None:
    """uv, aunque no esté en el PATH: abierta con doble clic, la app no hereda
    el de la terminal, y los instaladores lo dejan en ~/.local/bin. La
    instalada con el .exe trae el suyo en su carpeta."""
    own = REPO_DIR / "uv.exe"
    if own.exists():
        return str(own)
    found = shutil.which("uv")
    if found:
        return found
    home = Path.home()
    for c in (home / ".local" / "bin" / "uv", home / ".cargo" / "bin" / "uv",
              Path("/opt/homebrew/bin/uv"), Path("/usr/local/bin/uv")):
        if c.exists():
            return str(c)
    return None


def install_deps() -> str | None:
    """Instala lo que pide el pyproject nuevo en el venv de la app.

    Antes, cualquier cambio de dependencias obligaba a cada usuario a volver a
    ejecutar el instalador a mano, que es justo donde se pierde quien no es
    técnico, y el arreglo habitual cuando YouTube rompe yt-dlp es subirle la
    versión. None si fue bien; si no, el error, y la app pide el instalador
    como antes. No se usa en Windows: bloquea los paquetes compilados que la
    app tiene cargados y la instalación podría quedar a medias."""
    uv = _uv()
    if not uv:
        return "no encontré uv"
    # Las versiones exactas de uv.lock, como los instaladores: la combinación
    # probada, no lo último de hoy. --inexact conserva los paquetes que la app
    # instala en el venv (los que piden los modelos de spaCy de japonés, chino
    # y ruso: app/spacy_models.py); UV_PROJECT_ENVIRONMENT apunta al venv que
    # está corriendo, sea cual sea.
    try:
        r = subprocess.run([uv, "sync", "--frozen", "--inexact", "--no-dev"],
                           cwd=REPO_DIR, capture_output=True, text=True, timeout=900,
                           env={**os.environ, "UV_PROJECT_ENVIRONMENT": sys.prefix})
    except (subprocess.TimeoutExpired, OSError) as e:
        return str(e)[:300]
    return None if r.returncode == 0 else (r.stderr or r.stdout).strip()[-300:]


def installer_hint() -> str:
    """Qué ejecutar cuando hay dependencias nuevas y la app no puede
    instalarlas sola. En Windows, el instalador de doble clic con su ruta
    completa: «ejecuta install.ps1» no le dice nada a quien no usa la
    terminal, y el .cmd está en la carpeta de la app."""
    if sys.platform.startswith("win"):
        return str(REPO_DIR / "LinguaMiner-Setup.cmd")
    return "./install.sh"
