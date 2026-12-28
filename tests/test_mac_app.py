"""The Mac app installed with one line: it updates by downloading the new code,
which its launcher installs with the app closed.

Copies made with git still use git pull (test_update.py), and the Windows one
downloads its installer (test_windows_exe.py).
"""
import hashlib
import io
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
    """A Mac install; returns what GitHub publishes and what happened."""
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


# ---------- update from the app ----------

def test_a_new_version_is_offered(mac):
    assert update.check() == {"git": True, "current": "1.45.2", "behind": 1, "latest": "9.0.0"}


@pytest.mark.parametrize("version", ["1.45.2", "1.45.1", "1.9.0"])
def test_same_or_older_is_up_to_date(mac, version):
    mac.sums = _sums(version)
    assert update.check()["behind"] == 0
    assert "error" in update.apply()
    assert not mac.waiting.exists() and mac.closed == []


def test_a_release_without_the_mac_file_is_not_offered(mac):
    """The files are attached minutes after the release is published."""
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
    (cmd,) = mac.ran                       # waits for it to close, and opens it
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


@pytest.mark.parametrize("value, port", [("8983", 8983), ("", 8977)])
def test_the_port_can_change_for_tests(value, port):
    """Testing the installed app can't touch one that someone has open."""
    out = subprocess.run([sys.executable, "-c", "from app import config; print(config.PORT)"],
                         cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
                         env={**os.environ, "LINGUAMINER_PORT": value}).stdout
    assert int(out) == port


# ---------- the launcher, with a fake uv and Python ----------

LAUNCHER = ROOT / "installer" / "mac" / "launcher.swift"

FAKE_UV = """#!/bin/sh
echo "$1" >> "$HOME/uv.log"
if [ -e "$HOME/sin-internet" ]; then echo "error: no hay conexion"; exit 2; fi
if [ "$1" = venv ]; then mkdir -p .venv/bin; cp "$HOME/python" .venv/bin/python; fi
"""
# -c: the check that it starts. -m app.desktop: open the app.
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
    """LinguaMiner.app 1.46.0 in an empty home folder."""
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
        run()                       # with nothing to install, opens the app straight away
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
    """Checking that it starts imports the app, and that creates and migrates the
    database."""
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
    assert (bundle.code / ".venv" / "paquete").exists()     # only what changes is downloaded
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
    bundle.run("--open")                        # the "Open the version I have" button
    assert (bundle.home / "abierta").read_text(encoding="utf-8").startswith("1.46.0 ")
    assert not (bundle.program / "update").exists()         # and doesn't ask again
    assert bundle.opened().startswith("1.46.0 ")


def test_newer_code_is_never_replaced_by_older(bundle):
    """The .app doesn't change on update: its copy stays older than the code."""
    bundle.run("--install")
    _offer(bundle, "1.100.0")
    bundle.run("--install")
    _offer(bundle, "1.99.0")
    assert bundle.run("--install").returncode == 0
    assert _version(bundle) == "1.100.0" and bundle.opened().startswith("1.100.0 ")


def test_a_change_cut_in_half_is_finished_the_next_time(bundle):
    bundle.run("--install")
    bundle.code.rename(bundle.program / "code.new")         # it was switched off between the two changes
    assert bundle.opened().startswith("1.46.0 ")


def test_the_window_opens_in_the_middle_of_the_screen(bundle, tmp_path):
    """It was centred before knowing its size, and came out cut off on the right."""
    r = bundle.run("--snapshot", str(tmp_path / "ventana.png"))
    assert r.returncode == 0, r.stderr
    x, width, screen_x, screen_width = map(float, r.stdout.split())
    assert width == 520
    assert abs((x + width / 2) - (screen_x + screen_width / 2)) <= 1


def test_the_window_says_the_same_as_the_windows_installer():
    """Same texts, in all three languages."""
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


# ---------- bootstrap.sh, with fake system commands ----------

FAKES = {
    "uname": 'if [ "${1:-}" = -m ]; then echo "$CHIP"; else echo "$SYSTEM"; fi',
    "sysctl": 'echo "$ARM"',
    "sw_vers": 'echo "$MACOS"',
    "defaults": 'printf \'(\n    "%s",\n    "fr-FR"\n)\n\' "$LANGUAGE_1"',
    "xcode-select": "exit 0",
    "open": 'echo "$1" >> "$HOME/open.log"',
    # clones an install.sh that only records it
    "git": ('echo "$*" >> "$HOME/git.log"; for d; do :; done; mkdir -p "$d/.git"; '
            'printf \'#!/bin/bash\\necho "install.sh en $(pwd)"\\n\' > "$d/install.sh"; '
            'chmod +x "$d/install.sh"'),
}


@pytest.fixture
def line(tmp_path):
    """The line from the guide, with a "latest release" served from here."""
    if sys.platform == "win32":
        pytest.skip("bash")
    fakes, home = tmp_path / "bin", tmp_path / "home"
    fakes.mkdir()
    home.mkdir()
    for name, body in FAKES.items():
        (fakes / name).write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
        (fakes / name).chmod(0o755)
    b = SimpleNamespace(home=home, files={}, asked=[], open_for=0, env={
        "SYSTEM": "Darwin", "CHIP": "arm64", "ARM": "1", "MACOS": "26.4", "LANGUAGE_1": "en-US"})

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            b.asked.append(self.path)
            body = b.files.get(self.path.lstrip("/"))
            if self.path == "/api/health" and b.open_for:
                b.open_for -= 1
                body = b"{}"
            status = body if isinstance(body, int) else 404 if body is None else 200
            self.send_response(status)
            self.end_headers()
            if status == 200:
                self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    b.url = f"http://127.0.0.1:{server.server_port}"

    def run(**env):
        script = (ROOT / "bootstrap.sh").read_bytes()
        r = subprocess.run(["bash"], input=script, capture_output=True, timeout=60, env={
            "HOME": str(home), "PATH": f"{fakes}:/usr/bin:/bin:/usr/sbin:/sbin",
            "LINGUAMINER_RELEASE": b.url, "LINGUAMINER_PORT": str(server.server_port),
            "TMPDIR": str(tmp_path), **b.env, **env})
        return SimpleNamespace(code=r.returncode, out=(r.stdout + r.stderr).decode("utf-8"))
    b.run = run
    b.app = home / "Applications" / "LinguaMiner.app"

    def publish(damaged=False):
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("LinguaMiner.app/Contents/version", "nueva")
        sha = hashlib.sha256(z.getvalue()).hexdigest()
        b.files = {"LinguaMiner-mac.zip": z.getvalue()[:50] if damaged else z.getvalue(),
                   "SHA256SUMS": f"# LinguaMiner 9.0.0\n{sha}  LinguaMiner-mac.zip\n".encode()}
    b.publish = publish
    yield b
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("language, says", [("en-US", "Intel. Nothing was installed"),
                                            ("es-CL", "Intel. No se ha instalado nada"),
                                            ("ca-ES", "Intel. No s'ha instal·lat res"),
                                            ("de-DE", "Intel. Nothing was installed")])
def test_an_intel_mac_is_told_before_downloading(line, language, says):
    line.publish()
    r = line.run(CHIP="x86_64", ARM="", LANGUAGE_1=language)
    assert r.code == 1 and says in r.out and "M1" in r.out
    assert line.asked == [] and list(line.home.iterdir()) == []


def test_an_old_macos_is_told_before_downloading(line):
    line.publish()
    r = line.run(MACOS="13.7.1")
    assert r.code == 1 and "macOS 14" in r.out and "13.7.1" in r.out
    assert line.asked == [] and list(line.home.iterdir()) == []


@pytest.mark.parametrize("files", [{}, {"SHA256SUMS": b"aaaa  otra-cosa.zip\n"},
                                   {"SHA256SUMS": b"aaaa  LinguaMiner-mac.zip\n"}])
def test_a_release_without_the_mac_app_uses_git_as_before(line, files):
    """The line runs from `main`: it also has to work with the
    releases published before the app existed."""
    line.files = files
    r = line.run()
    dest = line.home / "LinguaMiner"
    assert r.code == 0 and f"install.sh en {dest.resolve()}" in r.out
    assert (line.home / "git.log").read_text(encoding="utf-8") == (
        f"clone --depth 1 https://github.com/thecopybookhare-cmd/lingua-miner.git {dest}\n")


def test_who_already_has_the_app_is_not_moved_to_git(line):
    program = line.home / "Library" / "Application Support" / "LinguaMinerProgram" / "code"
    program.mkdir(parents=True)
    (program / ".mac-app").write_text("1.46.0", encoding="utf-8")
    r = line.run()
    assert r.code == 1 and "You already have LinguaMiner" in r.out
    assert not (line.home / "git.log").exists()


@pytest.mark.parametrize("broken", ["SHA256SUMS", "LinguaMiner-mac.zip"])
def test_a_failed_download_is_not_a_missing_app(line, broken):
    line.publish()
    line.files[broken] = 403
    r = line.run()
    assert r.code == 1 and "403" in r.out and "internet" in r.out
    assert not (line.home / "git.log").exists() and not line.app.exists()


def test_no_connection(line):
    r = line.run(LINGUAMINER_RELEASE="http://127.0.0.1:9")
    assert r.code == 1 and "internet connection" in r.out
    assert not (line.home / "git.log").exists()


def test_a_damaged_app_is_never_opened(line):
    line.publish(damaged=True)
    r = line.run()
    assert r.code == 1 and "damaged" in r.out
    assert not line.app.exists() and not (line.home / "open.log").exists()


@pytest.mark.skipif(sys.platform != "darwin", reason="ditto")
def test_it_installs_the_app_and_opens_it(line, tmp_path):
    line.publish()
    (line.app / "Contents" / "MacOS").mkdir(parents=True)       # that of a git copy
    line.open_for = 1                                           # and it's open
    r = line.run(LANGUAGE_1="es-ES")
    assert r.code == 0, r.out
    assert "Ciérrala y esto sigue solo" in r.out and "Listo." in r.out
    assert [p.name for p in (line.app / "Contents").iterdir()] == ["version"]
    assert (line.home / "open.log").read_text(encoding="utf-8").strip() == str(line.app)
    assert not (line.home / "git.log").exists()
    assert not list(tmp_path.glob("tmp.*")), "no deja la descarga por ahí"


def test_linux_stays_as_it_was(line):
    r = line.run(SYSTEM="Linux")
    dest = line.home / "LinguaMiner"
    assert r.code == 0 and line.asked == []
    assert r.out == ("== LinguaMiner — instalación de un comando ==\n"
                     f"-- Clonando en {dest} --\ninstall.sh en {dest.resolve()}\n")
    r = line.run(SYSTEM="Linux")
    assert f"-- Actualizando copia en {dest} --" in r.out


def test_a_script_cut_in_half_does_nothing():
    """`curl | bash` runs as it arrives: nothing outside functions except the last
    line."""
    lines = (ROOT / "bootstrap.sh").read_text(encoding="utf-8").rstrip().splitlines()
    assert lines[-1] == "main"
    top = [ln for ln in lines[:-1] if re.match(r"[a-z]", ln) and not re.match(r"\w+\(\) \{", ln)]
    assert top == ["set -euo pipefail"]


# ---------- install.sh and make-app.sh: Linux and people working on the code ----------

@pytest.mark.parametrize("env, says", [({"CHIP": "x86_64", "ARM": ""}, "M1 or later"),
                                       ({"MACOS": "13.7"}, "macOS 14 or later")])
def test_install_sh_also_checks_the_mac(line, tmp_path, env, says):
    copy = shutil.copy(ROOT / "install.sh", tmp_path)
    for name in ("curl", "uv", "brew"):             # if it doesn't stop, make it download nothing
        (tmp_path / "bin" / name).write_text("#!/bin/bash\nexit 9\n", encoding="utf-8")
        (tmp_path / "bin" / name).chmod(0o755)
    r = subprocess.run(["bash", copy], capture_output=True, text=True, encoding="utf-8", env={
        "HOME": str(line.home), "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", **line.env, **env})
    assert r.returncode == 1 and says in r.stdout + r.stderr


def test_make_app_replaces_the_installed_one_whole(tmp_path):
    """Mixed together they'd be left with a broken signature, and macOS would say it's
    damaged."""
    if sys.platform == "win32":
        pytest.skip("bash")
    shutil.copy(ROOT / "make-app.sh", tmp_path)
    shutil.copy(ROOT / "pyproject.toml", tmp_path)
    contents = tmp_path / "home" / "Applications" / "LinguaMiner.app" / "Contents"
    (contents / "_CodeSignature").mkdir(parents=True)
    r = subprocess.run(["bash", str(tmp_path / "make-app.sh")], capture_output=True, text=True,
                       encoding="utf-8", check=True,
                       env={"HOME": str(tmp_path / "home"), "PATH": "/usr/bin:/bin"})
    assert sorted(p.name for p in contents.iterdir()) == ["Info.plist", "MacOS", "Resources"]
    assert "Launchpad" not in r.stdout and "Launchpad" not in (ROOT / "install.sh").read_text(
        encoding="utf-8"), "macOS 26 lo quitó"
