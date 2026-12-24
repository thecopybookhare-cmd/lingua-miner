"""La app de Mac instalada con una línea: se actualiza bajando el código nuevo,
que instala su lanzador con la app cerrada.

Las copias hechas con git siguen con git pull (test_update.py), y la de Windows
baja su instalador (test_windows_exe.py).
"""
import hashlib
import io
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import diagnostics, update

ROOT = Path(__file__).resolve().parent.parent
SRC = b"el codigo nuevo"


def _sums(version="9.0.0", src=SRC, name="LinguaMiner-src.tar.gz"):
    return (f"# LinguaMiner {version}\n"
            f"{'a' * 64}  LinguaMiner-mac.zip\n"
            f"{hashlib.sha256(src).hexdigest()}  {name}\n")


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """Una instalación de Mac; devuelve lo que publica GitHub y lo que pasó."""
    code, app = tmp_path / "code", tmp_path / "LinguaMiner.app"
    code.mkdir()
    (code / ".mac-app").write_text("1.45.2", encoding="utf-8")
    (app / "Contents" / "MacOS").mkdir(parents=True)
    monkeypatch.setattr(update, "REPO_DIR", code)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(diagnostics, "_version", lambda: "1.45.2")
    monkeypatch.setenv("LINGUAMINER_APP", str(app))
    seen = SimpleNamespace(sums=_sums(), body=SRC, status=200, ran=[], closed=[],
                           app=app, waiting=tmp_path / "update")

    def get(url, **k):
        def check():
            if seen.status >= 400:
                raise update.requests.HTTPError(str(seen.status))
        return SimpleNamespace(status_code=seen.status, raise_for_status=check, text=seen.sums,
                               iter_content=lambda n: iter([seen.body]))
    monkeypatch.setattr(update.requests, "get", get)
    monkeypatch.setattr(update.subprocess, "Popen", lambda cmd, **k: seen.ran.append(cmd))
    monkeypatch.setattr(update, "close_app", lambda: seen.closed.append(True))
    return seen


# ---------- actualizar desde la app ----------

def test_a_new_version_is_offered(mac):
    assert update.check() == {"git": True, "current": "1.45.2", "behind": 1, "latest": "9.0.0"}


@pytest.mark.parametrize("version", ["1.45.2", "1.45.1", "1.9.0"])
def test_same_or_older_is_up_to_date(mac, version):
    mac.sums = _sums(version)
    assert update.check()["behind"] == 0
    assert "error" in update.apply()
    assert not mac.waiting.exists() and mac.closed == []


def test_a_release_without_the_mac_file_is_not_offered(mac):
    """Los archivos se adjuntan minutos después de publicar la versión."""
    mac.status = 404
    assert update.check() == {"git": True, "current": "1.45.2", "behind": 0, "latest": "1.45.2"}
    assert "error" in update.apply()
    mac.status, mac.sums = 200, _sums(name="otra-cosa.zip")
    assert update.check()["behind"] == 0
    assert "error" in update.apply() and mac.closed == []


def test_no_connection_is_an_error_not_up_to_date(mac, monkeypatch):
    mac.status = 503
    assert "error" in update.check() and "error" in update.apply()

    def boom(*a, **k):
        raise update.requests.ConnectionError("sin red")
    monkeypatch.setattr(update.requests, "get", boom)
    assert "error" in update.check() and "error" in update.apply()


def test_apply_leaves_the_new_code_ready_and_reopens_the_app(mac):
    r = update.apply()
    assert r["ok"] and r["closing"] and r["current"] == "9.0.0"
    assert [p.name for p in mac.waiting.iterdir()] == ["9.0.0.tar.gz"]
    assert (mac.waiting / "9.0.0.tar.gz").read_bytes() == SRC
    (cmd,) = mac.ran                       # espera a que se cierre, y la abre
    assert cmd[-1] == str(mac.app) and str(update.os.getpid()) in cmd
    assert mac.closed == [True]


def test_a_damaged_download_is_rejected(mac):
    mac.body = b"medio archivo"
    assert "error" in update.apply()
    assert list(mac.waiting.iterdir()) == [] and mac.ran == [] and mac.closed == []


def test_without_the_app_that_reopens_it_nothing_closes(mac, monkeypatch, tmp_path):
    for gone in ("", str(tmp_path / "ya-no-esta.app")):
        monkeypatch.setenv("LINGUAMINER_APP", gone)
        assert "error" in update.apply()
    assert mac.closed == []


def test_a_git_copy_on_a_mac_still_uses_git(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "REPO_DIR", tmp_path)
    monkeypatch.setattr(sys, "platform", "darwin")
    assert update.is_mac_app() is False
    assert update.check() == {"git": False}


def test_the_uv_inside_the_app_is_the_one_it_uses(mac, monkeypatch):
    uv = mac.app / "Contents" / "MacOS" / "uv"
    uv.write_bytes(b"")
    monkeypatch.setattr(update.shutil, "which", lambda n: "/opt/homebrew/bin/uv")
    assert update._uv() == str(uv)


# ---------- el lanzador, con un uv y un Python de mentira ----------

LAUNCHER = ROOT / "installer" / "mac" / "launcher.swift"

FAKE_UV = """#!/bin/sh
echo "$1" >> "$HOME/uv.log"
if [ -e "$HOME/sin-internet" ]; then echo "error: no hay conexion"; exit 2; fi
if [ "$1" = venv ]; then mkdir -p .venv/bin; cp "$HOME/python" .venv/bin/python; fi
"""
# -c: la comprobación de que arranca. -m app.desktop: abrir la app.
FAKE_PYTHON = """#!/bin/sh
if [ "$1" = -c ]; then
  echo "$LINGUAMINER_DIR" > "$HOME/datos-prestados"
  if [ -e app/roto ]; then echo "ImportError: roto"; exit 1; fi
  exit 0
fi
echo "$(cat app/version) $* $(pwd) $LINGUAMINER_APP" > "$HOME/abierta"
"""


def _tar(path, version, broken=False):
    with tarfile.open(path, "w:gz") as t:
        for name in ("app/version", *(["app/roto"] if broken else [])):
            info = tarfile.TarInfo(name)
            info.size = len(version)
            t.addfile(info, io.BytesIO(version.encode()))


@pytest.fixture(scope="session")
def launcher(tmp_path_factory):
    if sys.platform != "darwin" or subprocess.run(
            ["xcrun", "--find", "swiftc"], capture_output=True).returncode:
        pytest.skip("hace falta un Mac con swiftc")
    exe = tmp_path_factory.mktemp("launcher") / "LinguaMiner"
    subprocess.run(["xcrun", "swiftc", "-swift-version", "5", str(LAUNCHER), "-o", str(exe)],
                   check=True)
    return exe


@pytest.fixture
def bundle(launcher, tmp_path):
    """LinguaMiner.app 1.46.0 en una carpeta personal vacía."""
    macos = tmp_path / "LinguaMiner.app" / "Contents" / "MacOS"
    macos.mkdir(parents=True)
    shutil.copy(launcher, macos)
    (macos / "uv").write_text(FAKE_UV, encoding="utf-8")
    (macos / "uv").chmod(0o755)
    (macos.parent / "Resources").mkdir()
    _tar(macos.parent / "Resources" / "src.tar.gz", "1.46.0")
    (macos.parent / "Info.plist").write_bytes(plistlib.dumps(
        {"CFBundleExecutable": "LinguaMiner", "CFBundleShortVersionString": "1.46.0",
         "CFBundleIdentifier": "app.linguaminer.pytest"}))
    home = tmp_path / "home"
    home.mkdir()
    (home / "python").write_text(FAKE_PYTHON, encoding="utf-8")
    (home / "python").chmod(0o755)
    program = home / "Library" / "Application Support" / "LinguaMinerProgram"

    def run(*args):
        return subprocess.run([str(macos / "LinguaMiner"), *args], capture_output=True, text=True,
                              encoding="utf-8", timeout=60,
                              env={"HOME": str(home), "PATH": "/usr/bin:/bin"})

    def opened():
        run()                       # sin nada que instalar, abre la app directamente
        return (home / "abierta").read_text(encoding="utf-8").strip()
    return SimpleNamespace(run=run, opened=opened, home=home, program=program,
                           code=program / "code", app=macos.parent.parent)


def _version(b):
    return (b.code / ".mac-app").read_text(encoding="utf-8")


def _offer(b, version, **k):
    (b.program / "update").mkdir(exist_ok=True)
    _tar(b.program / "update" / f"{version}.tar.gz", version, **k)


def test_first_install_and_open(bundle):
    r = bundle.run("--install")
    assert r.returncode == 0, r.stdout
    assert _version(bundle) == "1.46.0"
    code = bundle.code.resolve()
    assert bundle.opened() == f"1.46.0 -m app.desktop {code} {bundle.app}"
    assert (bundle.program / "install.log").read_text(encoding="utf-8")
    assert not (bundle.program / "code.new").exists()


def test_it_never_uses_the_data_folder(bundle):
    """Comprobar que arranca importa la app, y eso crea y migra la base de datos."""
    bundle.run("--install")
    assert sorted(p.name for p in bundle.program.parent.iterdir()) == ["LinguaMinerProgram"]
    lent = (bundle.home / "datos-prestados").read_text(encoding="utf-8").strip()
    assert lent and "LinguaMiner/" not in lent and not Path(lent).exists()


def test_without_internet_it_says_so_and_continues_later(bundle):
    (bundle.home / "sin-internet").touch()
    r = bundle.run("--install")
    assert r.returncode == 20 and "no hay conexion" in r.stdout
    assert not bundle.code.exists()
    (bundle.home / "sin-internet").unlink()
    assert bundle.run("--install").returncode == 0
    assert _version(bundle) == "1.46.0"


def test_the_downloaded_version_replaces_the_old_one(bundle):
    bundle.run("--install")
    (bundle.code / "app" / "sobra").touch()
    (bundle.code / ".venv" / "paquete").touch()
    _offer(bundle, "1.47.0")
    assert bundle.run("--install").returncode == 0
    assert _version(bundle) == "1.47.0" and bundle.opened().startswith("1.47.0 ")
    assert not (bundle.code / "app" / "sobra").exists()
    assert (bundle.code / ".venv" / "paquete").exists()     # solo se baja lo que cambia
    assert (bundle.home / "uv.log").read_text(encoding="utf-8").split() == ["venv", "sync", "sync"]
    assert not (bundle.program / "update").exists()


@pytest.mark.parametrize("why", ["sin-internet", "roto"])
def test_a_failed_update_leaves_the_old_version_working(bundle, why):
    bundle.run("--install")
    _offer(bundle, "1.47.0", broken=why == "roto")
    if why == "sin-internet":
        (bundle.home / why).touch()
    assert bundle.run("--install").returncode == 20
    assert _version(bundle) == "1.46.0"
    bundle.run("--open")                        # el botón «Abrir la versión que tengo»
    assert (bundle.home / "abierta").read_text(encoding="utf-8").startswith("1.46.0 ")
    assert not (bundle.program / "update").exists()         # y no vuelve a insistir
    assert bundle.opened().startswith("1.46.0 ")


def test_newer_code_is_never_replaced_by_older(bundle):
    """La .app no cambia al actualizar: la suya se queda más vieja que el código."""
    bundle.run("--install")
    _offer(bundle, "1.100.0")
    bundle.run("--install")
    _offer(bundle, "1.99.0")
    assert bundle.run("--install").returncode == 0
    assert _version(bundle) == "1.100.0" and bundle.opened().startswith("1.100.0 ")


def test_a_change_cut_in_half_is_finished_the_next_time(bundle):
    bundle.run("--install")
    bundle.code.rename(bundle.program / "code.new")         # se apagó entre los dos cambios
    assert bundle.opened().startswith("1.46.0 ")


def test_the_window_says_the_same_as_the_windows_installer():
    """Mismos textos, en los tres idiomas."""
    iss = (ROOT / "installer" / "windows" / "LinguaMiner.iss").read_text(encoding="utf-8-sig")
    swift = LAUNCHER.read_text(encoding="utf-8")
    for key in ("Downloading", "Checking"):
        for lang in ("en", "es", "ca"):
            text = re.search(rf"^{lang}\.{key}=(.+)$", iss, re.M)[1]
            assert text.replace("{#AppName}", "LinguaMiner") in swift, text
    rows = re.findall(r'^    "(\w+)": \[$(.+?)^    \]', swift, re.M | re.S)
    keys = [re.findall(r'^        "(\w+)":', body, re.M) for _, body in rows]
    assert [lang for lang, _ in rows] == ["en", "es", "ca"]
    assert keys[0] == keys[1] == keys[2] and len(keys[0]) > 8
