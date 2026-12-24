"""Actualización de la app: git fetch/pull sobre el propio checkout.

En Linux, y en los Mac de antes, el bootstrap clona el repo: actualizar = git
pull. Las otras dos no llevan git. La de Windows (LinguaMiner-Setup.exe) baja el
instalador de la versión nueva y lo ejecuta; la de Mac baja el código nuevo y lo
instala su lanzador (installer/mac/launcher.swift). Si no es ninguna (zip
suelto), se informa y no se toca nada.
"""
import hashlib
import json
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

from . import config

REPO_DIR = Path(__file__).resolve().parent.parent
LATEST = "https://api.github.com/repos/thecopybookhare-cmd/lingua-miner/releases/latest"
SETUP_EXE = "LinguaMiner-Setup.exe"
# Para el Mac, sin la API: tiene un límite por hora y por conexión.
MAC_RELEASE = (os.environ.get("LINGUAMINER_RELEASE")          # solo para pruebas
               or "https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download")
MAC_SRC = "LinguaMiner-src.tar.gz"


def _git(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO_DIR,
                          capture_output=True, text=True, timeout=timeout)


def is_git_checkout() -> bool:
    return (REPO_DIR / ".git").exists()


def is_installed() -> bool:
    """¿La instaló LinguaMiner-Setup.exe? Deja su desinstalador en la carpeta."""
    return sys.platform.startswith("win") and (REPO_DIR / "unins000.exe").exists()


def is_mac_app() -> bool:
    """¿La instaló LinguaMiner.app? Su lanzador deja esta marca, con la versión,
    cuando el código y las librerías están completos."""
    return sys.platform == "darwin" and (REPO_DIR / ".mac-app").exists()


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


def _download(url: str, sha256: str, dest: Path) -> bool:
    """Baja `url` a `dest`. Si no es el archivo publicado, lo borra y da False."""
    got = hashlib.sha256()
    r = requests.get(url, stream=True, timeout=60)
    r.raise_for_status()
    with dest.open("wb") as f:
        for chunk in r.iter_content(1 << 20):
            got.update(chunk)
            f.write(chunk)
    if got.hexdigest() == sha256.lower():
        return True
    dest.unlink()
    return False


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
        if not _download(asset["browser_download_url"], want, exe):
            return {"error": "el instalador llegó dañado; vuelve a intentarlo"}
        subprocess.Popen([str(exe), "/SILENT", "/NORESTART", "/UPDATE=1"])
    except (requests.RequestException, OSError, KeyError, ValueError) as e:
        return {"error": str(e)[:300]}
    close_app()
    return {"ok": True, "closing": True, "deps_changed": False, "deps_installed": False,
            "deps_error": None, "current": latest}


def _mac_release() -> tuple[str, str] | None:
    """(versión publicada, huella de su código), o None si la última versión no
    trae los archivos del Mac: se adjuntan unos minutos después de publicar."""
    r = requests.get(f"{MAC_RELEASE}/SHA256SUMS", timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    version = re.search(r"^# LinguaMiner (\d[\d.]*)$", r.text, re.M)
    sha = re.search(rf"^([0-9a-f]{{64}})  {re.escape(MAC_SRC)}$", r.text, re.M)
    return (version[1], sha[1]) if version and sha else None


def _check_mac() -> dict:
    from . import diagnostics
    current = diagnostics._version()
    try:
        release = _mac_release()
    except requests.RequestException as e:
        return {"git": True, "error": str(e)[:200]}
    latest = release[0] if release else current
    return {"git": True, "current": current,
            "behind": int(_numbers(latest) > _numbers(current)), "latest": latest}


def _apply_mac() -> dict:
    """Baja el código nuevo, comprueba que es el publicado y se cierra. Lo
    instala el lanzador al volver a abrirse la app, con su ventana de progreso:
    prepara la versión nueva aparte, y si algo falla la de ahora sigue entera."""
    from . import diagnostics
    app = os.environ.get("LINGUAMINER_APP", "")         # la pone el lanzador
    if not app or not Path(app, "Contents").is_dir():
        return {"error": "abre LinguaMiner desde su icono y vuelve a intentarlo"}
    try:
        release = _mac_release()
        if release is None:
            return {"error": "la última versión aún no trae la app para Mac"}
        latest, sha = release
        if _numbers(latest) <= _numbers(diagnostics._version()):
            return {"error": "ya tienes la última versión"}
        folder = REPO_DIR.parent / "update"
        folder.mkdir(exist_ok=True)
        part = folder / "descarga"
        if not _download(f"{MAC_RELEASE}/{MAC_SRC}", sha, part):
            return {"error": "el archivo llegó dañado; vuelve a intentarlo"}
        part.replace(folder / f"{latest}.tar.gz")       # el lanzador busca este nombre
        # Mientras la app siga abierta, `open` solo la pondría delante. Y recién
        # cerrada, macOS a veces aún la da por abierta y falla: se repite una vez.
        subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.3; done; '
                          'open "$2" || { sleep 2; open "$2"; }', "sh", str(os.getpid()), app],
                         start_new_session=True)
    except (requests.RequestException, OSError) as e:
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
    if is_mac_app():
        return _check_mac()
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


# ---------- the weekly notice ----------
WEEK = 7 * 86400
_NOTICE_LOCK = threading.Lock()


def _published() -> str | None:
    """The latest version this copy could update to. None: ask again later."""
    if is_installed():
        latest, asset = _latest_setup()
        return latest if asset else None
    release = _mac_release()            # the same file serves a git clone
    return release[0] if release else None


def _follows_releases() -> bool:
    """A clone on another branch belongs to someone working on the app, or
    trying a version that isn't out: nothing to announce there."""
    if is_installed() or is_mac_app():
        return True
    return is_git_checkout() and _git("branch", "--show-current").stdout.strip() == "main"


def notice() -> dict:
    """{"latest": "1.47.0"} if there is a newer version, {} if there isn't.

    It asks GitHub once a week and remembers the answer. A failure is silent and
    isn't remembered: the next time the app opens, it asks again."""
    from . import diagnostics
    if not _follows_releases():
        return {}
    path = config.APP_DIR / "update-check.json"
    with _NOTICE_LOCK:                  # two windows: one question
        try:
            note = json.loads(path.read_text(encoding="utf-8"))
            checked, latest = float(note["checked"]), str(note["latest"])
        except (OSError, ValueError, TypeError, KeyError):
            checked, latest = 0.0, ""
        # a clock set back would leave `checked` in the future
        if not 0 <= time.time() - checked < WEEK:
            try:
                found = _published()
                if found:
                    latest = found
                    path.write_text(json.dumps({"checked": time.time(), "latest": latest}),
                                    encoding="utf-8")
            except (requests.RequestException, OSError, KeyError, ValueError):
                pass
    return {"latest": latest} if _numbers(latest) > _numbers(diagnostics._version()) else {}


def apply() -> dict:
    """git pull --ff-only. Avisa si cambiaron las dependencias (reinstalar)."""
    if is_installed():
        return _apply_installed()
    if is_mac_app():
        return _apply_mac()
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
    instalada con el .exe trae el suyo en su carpeta, y la de Mac dentro de la
    .app."""
    for own in (REPO_DIR / "uv.exe",
                Path(os.environ.get("LINGUAMINER_APP", ""), "Contents", "MacOS", "uv")):
        if own.is_file():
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
