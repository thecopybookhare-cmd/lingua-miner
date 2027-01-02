"""App update: git fetch/pull on its own checkout.

On Linux, and on Macs installed the old way, the bootstrap clones the repo:
updating = git pull. The other two don't have git. The Windows one
(LinguaMiner-Setup.exe) downloads the new version's installer and runs it; the
Mac one downloads the new code and its launcher installs it
(installer/mac/launcher.swift). If it is neither (loose zip), it says so and
touches nothing.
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
# For the Mac, without the API: it has a limit per hour and per connection.
MAC_RELEASE = (os.environ.get("LINGUAMINER_RELEASE")          # for tests only
               or "https://github.com/thecopybookhare-cmd/lingua-miner/releases/latest/download")
MAC_SRC = "LinguaMiner-src.tar.gz"


def _git(*args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO_DIR,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def is_git_checkout() -> bool:
    return (REPO_DIR / ".git").exists()


def is_installed() -> bool:
    """Was it installed by LinguaMiner-Setup.exe? It leaves its uninstaller in the folder."""
    return sys.platform.startswith("win") and (REPO_DIR / "unins000.exe").exists()


def is_mac_app() -> bool:
    """Was it installed by LinguaMiner.app? Its launcher leaves this mark, with the
    version, when the code and the libraries are complete."""
    return sys.platform == "darwin" and (REPO_DIR / ".mac-app").exists()


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def _latest_setup() -> tuple[str, dict | None]:
    """(published version, its installer). The .exe is attached a few minutes
    after publishing: until then, None."""
    r = requests.get(LATEST, timeout=30, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    data = r.json()
    asset = next((a for a in data.get("assets", []) if a["name"] == SETUP_EXE), None)
    return data["tag_name"].lstrip("v"), asset


def _download(url: str, sha256: str, dest: Path) -> bool:
    """Downloads `url` to `dest`. If it isn't the published file, deletes it and returns
    False."""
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
    """Downloads the new installer, checks it is the published one and launches it.

    The app closes: it has loaded the files the installer changes. The installer
    waits for it to finish (/UPDATE=1) and opens it again."""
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
    """(published version, hash of its code), or None if the latest release doesn't
    have the Mac files: they are attached a few minutes after publishing."""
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
    """Downloads the new code, checks it is the published one and closes. The
    launcher installs it when the app is opened again, with its progress window:
    it prepares the new version separately, and if something fails the current
    one stays intact."""
    from . import diagnostics
    app = os.environ.get("LINGUAMINER_APP", "")         # set by the launcher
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
        config.put_in_place(part, folder / f"{latest}.tar.gz")       # the launcher looks for this name
        # While the app is still open, `open` would only bring it to the front. And
        # just after closing, macOS sometimes still thinks it is open and fails:
        # it is repeated once.
        subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.3; done; '
                          'open "$2" || { sleep 2; open "$2"; }', "sh", str(os.getpid()), app],
                         start_new_session=True)
    except (requests.RequestException, OSError) as e:
        return {"error": str(e)[:300]}
    close_app()
    return {"ok": True, "closing": True, "deps_changed": False, "deps_installed": False,
            "deps_error": None, "current": latest}


def close_app() -> None:
    """Closes the app once the window has received the response."""
    def bye():
        try:
            import webview
            for w in list(webview.windows):
                w.destroy()
        except Exception:                                # noqa: BLE001
            pass                              # no window (browser mode)
        time.sleep(3)
        os._exit(0)
    threading.Timer(1.5, bye).start()


def is_shallow() -> bool:
    """The bootstrap clones with --depth 1. In a shallow clone the history is cut
    off, and there `rev-list HEAD..origin/main` can fail instead of counting."""
    r = _git("rev-parse", "--is-shallow-repository")
    return r.stdout.strip() == "true"


def check() -> dict:
    """Is there anything new published? Compares SHAs, doesn't count commits.

    This used to do `git fetch` + `rev-list --count HEAD..origin/main` and took
    stdout without looking at the exit code. In a shallow clone (which is how
    the bootstrap installs) rev-list fails, stdout comes back empty,
    int("" or 0) gives 0, and the app told someone two versions behind that they
    were "up to date". Comparing the local SHA with the one ls-remote publishes
    needs no connected history, no fetch and no tracking refs: it works the same
    in a shallow clone and in a full one.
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
        "behind": 0 if remote == local else 1,   # something new, yes or no
        "latest": remote[:7],
    }


# ---------- the notice of a new version ----------
DAY = 86400
WEEK = 7 * DAY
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


def _read_note() -> dict:
    """What GitHub said last, and when the person left it for later."""
    try:
        note = json.loads((config.APP_DIR / "update-check.json").read_text(encoding="utf-8"))
        return {"checked": float(note["checked"]), "latest": str(note["latest"]),
                **({"later": float(note["later"])} if "later" in note else {})}
    except (OSError, ValueError, TypeError, KeyError):
        return {"checked": 0.0, "latest": ""}


def _write_note(note: dict) -> None:
    (config.APP_DIR / "update-check.json").write_text(json.dumps(note), encoding="utf-8")


def _within(since: float, span: float) -> bool:
    """A clock set back would leave `since` in the future: it doesn't count."""
    return 0 <= time.time() - since < span


def notice() -> dict:
    """{"latest": "1.47.0"} if there is a newer version, {} if there isn't.
    With "later": True, the person has already said "not now" this week.

    It asks GitHub once a day and remembers the answer. A failure is silent and
    isn't remembered: the next time the app opens, it asks again."""
    from . import diagnostics
    if not _follows_releases():
        return {}
    with _NOTICE_LOCK:                  # two windows: one question
        note = _read_note()
        if not _within(note["checked"], DAY):
            try:
                found = _published()
                if found:
                    if found != note["latest"]:
                        note.pop("later", None)         # that was about another version
                    note.update(checked=time.time(), latest=found)
                    _write_note(note)
            except (requests.RequestException, OSError, KeyError, ValueError):
                pass
    if _numbers(note["latest"]) <= _numbers(diagnostics._version()):
        return {}
    return {"latest": note["latest"], **({"later": True} if _within(note.get("later", 0.0), WEEK) else {})}


def later() -> None:
    """Not now: the window stays away for a week; the line in the sidebar stays."""
    with _NOTICE_LOCK:
        note = _read_note()
        if note["latest"]:
            _write_note({**note, "later": time.time()})


def apply() -> dict:
    """git pull --ff-only. Warns if the dependencies changed (reinstall)."""
    if is_installed():
        return _apply_installed()
    if is_mac_app():
        return _apply_mac()
    if not is_git_checkout():
        return {"error": "la instalación no es un checkout de git"}
    # A shallow clone can't fast-forward against history it doesn't have. It is
    # completed once (takes a few seconds) and from then on updates are a normal
    # pull.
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
    """uv, even if it isn't on the PATH: opened with a double click, the app doesn't
    inherit the terminal's, and the installers leave it in ~/.local/bin. The one
    installed with the .exe brings its own in its folder, and the Mac one inside
    the .app."""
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
    """Installs what the new pyproject asks for into the app's venv.

    Before, any change of dependencies forced every user to run the installer
    again by hand, which is exactly where non-technical people get lost, and the
    usual fix when YouTube breaks yt-dlp is bumping its version. None if it went
    well; otherwise, the error, and the app asks for the installer as before.
    Not used on Windows: it locks the compiled packages the app has loaded and
    the installation could be left half done."""
    uv = _uv()
    if not uv:
        return "no encontré uv"
    # The exact versions in uv.lock, like the installers: the tested combination,
    # not today's latest. --inexact keeps the packages the app installs into the
    # venv (the ones the Japanese, Chinese and Russian spaCy models require:
    # app/spacy_models.py); UV_PROJECT_ENVIRONMENT points at the venv that is
    # running, whichever it is.
    try:
        r = subprocess.run([uv, "sync", "--frozen", "--inexact", "--no-dev"],
                           cwd=REPO_DIR, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                           env={**os.environ, "UV_PROJECT_ENVIRONMENT": sys.prefix})
    except (subprocess.TimeoutExpired, OSError) as e:
        return str(e)[:300]
    return None if r.returncode == 0 else (r.stderr or r.stdout).strip()[-300:]


def installer_hint() -> str:
    """What to run when there are new dependencies and the app can't install them
    by itself. On Windows, the double-click installer with its full path: "run
    install.ps1" means nothing to someone who doesn't use the terminal, and the
    .cmd is in the app folder."""
    if sys.platform.startswith("win"):
        return str(REPO_DIR / "LinguaMiner-Setup.cmd")
    return "./install.sh"
