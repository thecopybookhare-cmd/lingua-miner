"""La app de Mac instalada con una línea: se actualiza bajando el código nuevo,
que instala su lanzador con la app cerrada.

Las copias hechas con git siguen con git pull (test_update.py), y la de Windows
baja su instalador (test_windows_exe.py).
"""
import hashlib
import sys
from types import SimpleNamespace

import pytest

from app import diagnostics, update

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
