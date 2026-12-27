"""The app installed with LinguaMiner-Setup.exe: no black windows, and it updates
by downloading the new installer.

The other installations are a git clone and update with git pull. The .exe
doesn't ship git: whoever uses it doesn't have it.
"""
import hashlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import desktop, diagnostics, update

ROOT = Path(__file__).resolve().parents[1]
SETUP = b"MZ instalador nuevo"
DIGEST = "sha256:" + hashlib.sha256(SETUP).hexdigest()


def _release(tag="v9.0.0", name="LinguaMiner-Setup.exe", digest=DIGEST):
    return {"tag_name": tag, "assets": [
        {"name": "LinguaMiner-Setup.cmd", "digest": "sha256:0", "browser_download_url": "https://x/cmd"},
        {"name": name, "digest": digest, "browser_download_url": "https://x/exe"}]}


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """A .exe install; returns what it launches and whether it asked to close."""
    (tmp_path / "unins000.exe").write_bytes(b"")
    monkeypatch.setattr(update, "REPO_DIR", tmp_path)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(diagnostics, "_version", lambda: "1.45.2")
    seen = SimpleNamespace(release=_release(), body=SETUP, ran=[], closed=[])

    def get(url, **k):
        if url == update.LATEST:
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: seen.release)
        return SimpleNamespace(raise_for_status=lambda: None,
                               iter_content=lambda n: iter([seen.body]))
    monkeypatch.setattr(update.requests, "get", get)
    monkeypatch.setattr(update.subprocess, "Popen", lambda cmd, **k: seen.ran.append(cmd))
    monkeypatch.setattr(update, "close_app", lambda: seen.closed.append(True))
    return seen


# ---------- update ----------

def test_a_new_version_is_offered(installed):
    assert update.check() == {"git": True, "current": "1.45.2", "behind": 1, "latest": "9.0.0"}


@pytest.mark.parametrize("tag", ["v1.45.2", "v1.45.1", "v1.9.0"])
def test_same_or_older_is_up_to_date(installed, tag):
    installed.release = _release(tag)
    assert update.check()["behind"] == 0


def test_a_release_without_the_exe_is_not_offered(installed):
    """The .exe is attached minutes after the release is published."""
    installed.release = _release(name="otra-cosa.zip")
    assert update.check()["behind"] == 0


def test_no_connection_is_an_error_not_up_to_date(installed, monkeypatch):
    def boom(*a, **k):
        raise update.requests.ConnectionError("sin red")
    monkeypatch.setattr(update.requests, "get", boom)
    assert "error" in update.check() and "error" in update.apply()


def test_apply_runs_the_new_installer_and_closes_the_app(installed):
    r = update.apply()
    assert r["ok"] and r["closing"] and r["current"] == "9.0.0"
    (cmd,) = installed.ran
    assert cmd[0].endswith("LinguaMiner-Setup.exe") and "/SILENT" in cmd and "/UPDATE=1" in cmd
    assert open(cmd[0], "rb").read() == SETUP
    assert installed.closed == [True]


@pytest.mark.parametrize("digest", ["sha256:" + "0" * 64, None, ""])
def test_a_file_that_is_not_the_published_one_never_runs(installed, digest):
    installed.release = _release(digest=digest)
    assert "error" in update.apply()
    assert installed.ran == [] and installed.closed == []


def test_a_git_copy_on_windows_still_uses_git(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "REPO_DIR", tmp_path)
    monkeypatch.setattr(sys, "platform", "win32")
    assert update.is_installed() is False
    assert update.check() == {"git": False}


def test_the_uv_it_ships_with_is_the_one_it_uses(installed, monkeypatch, tmp_path):
    (tmp_path / "uv.exe").write_bytes(b"")
    monkeypatch.setattr(update.shutil, "which", lambda n: "C:/otro/uv.exe")
    assert update._uv() == str(tmp_path / "uv.exe")


# ---------- the window ----------

def test_no_black_windows(monkeypatch):
    """With no console of its own (pythonw), every ffmpeg opened a black window."""
    flags = []
    monkeypatch.setattr(subprocess.Popen, "__init__",
                        lambda self, *a, creationflags=0, **k: flags.append(creationflags))
    monkeypatch.setattr(subprocess.Popen, "__del__", lambda self, **k: None)
    monkeypatch.setattr(sys, "platform", "win32")
    desktop._hide_consoles()
    subprocess.Popen(["ffmpeg"])
    subprocess.Popen(["ffmpeg"], creationflags=0x00000008)       # DETACHED_PROCESS
    assert flags == [0x08000000, 0x00000008]


def test_other_systems_keep_their_popen(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    before = subprocess.Popen.__init__
    desktop._hide_consoles()
    assert subprocess.Popen.__init__ is before


def test_without_a_console_print_does_not_break(monkeypatch):
    """pythonw leaves sys.stdout and sys.stderr as None: a model's download bar
    writes there."""
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    desktop._need_output()
    sys.stdout.write("x")
    sys.stderr.write("x")


def test_both_happen_before_the_server_starts():
    import inspect
    src = inspect.getsource(desktop.main)
    assert src.index("_need_output()") < src.index("_hide_consoles()") < src.index("_serve")


# ---- the window fits on the screen ----

@pytest.mark.parametrize("area, maximized", [
    ((1280, 672), True),      # 1920×1080 at 150 %, minus the taskbar
    ((1366, 720), True),
    ((1920, 1032), False),
    (None, False),            # Mac and Linux: as until now
])
def test_the_window_never_opens_bigger_than_the_screen(monkeypatch, area, maximized):
    monkeypatch.setattr(desktop, "_work_area", lambda: area)
    size = desktop._window_size()
    assert (size["width"], size["height"]) == (1280, 860)
    assert size.get("maximized", False) is maximized


def test_work_area_is_only_asked_on_windows(monkeypatch):
    monkeypatch.setattr(desktop.sys, "platform", "darwin")
    assert desktop._work_area() is None


# ---------- the installer itself ----------

def test_python_downloads_without_administrator_rights():
    """uv leaves a folder link next to Python, and Inno Setup's RedirectionGuard, on
    by default since 6.7.0, passes to uv and doesn't let it through one made by a
    normal user: «untrusted mount point (os error 448)», and nothing got installed."""
    iss = (ROOT / "installer/windows/LinguaMiner.iss").read_text(encoding="utf-8-sig")
    assert "\nPrivilegesRequired=lowest\n" in iss
    assert "\n#if Ver >= EncodeVer(6, 7, 0)\nRedirectionGuard=no\n#endif\n" in iss
