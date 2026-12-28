"""Updater: check/apply on the checkout (git mocked)."""
import subprocess
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main
from app import update

LOCAL = "abc1234" + "0" * 33
REMOTE = "fed9876" + "0" * 33


def client(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def _cp(stdout="", returncode=0, stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


def _fake_git(outs, calls=None):
    """Fake _git. Looks up by the first two arguments first (so
    `rev-parse --is-shallow-repository` and `rev-parse HEAD` can answer
    differently) and otherwise by the subcommand."""
    def run(*a, **k):
        if calls is not None:
            calls.append(a)
        return outs[a[:2]] if a[:2] in outs else outs[a[0]]
    return run


def test_check_reports_behind(tmp_path):
    c = client(tmp_path)
    outs = {"rev-parse": _cp(LOCAL + "\n"),
            "ls-remote": _cp(f"{REMOTE}\trefs/heads/main\n")}
    with patch.object(update, "_git", side_effect=_fake_git(outs)):
        r = c.get("/api/update/check").json()
    assert r == {"git": True, "current": "abc1234", "behind": 1, "latest": "fed9876"}


def test_check_up_to_date(tmp_path):
    c = client(tmp_path)
    outs = {"rev-parse": _cp(LOCAL + "\n"),
            "ls-remote": _cp(f"{LOCAL}\trefs/heads/main\n")}
    with patch.object(update, "_git", side_effect=_fake_git(outs)):
        r = c.get("/api/update/check").json()
    assert r == {"git": True, "current": "abc1234", "behind": 0, "latest": "abc1234"}


def test_check_failure_is_an_error_not_up_to_date(tmp_path):
    # The v1.33.2 regression: if git fails, the answer can't be "you're up to
    # date". That left two users stuck on 1.32.0 for a week.
    c = client(tmp_path)
    outs = {"rev-parse": _cp(LOCAL + "\n"),
            "ls-remote": _cp("", returncode=128, stderr="fatal: unable to access")}
    with patch.object(update, "_git", side_effect=_fake_git(outs)):
        r = c.get("/api/update/check").json()
    assert "unable to access" in r.get("error", "")
    assert "behind" not in r


def test_check_without_git_checkout(tmp_path):
    c = client(tmp_path)
    with patch.object(update, "is_git_checkout", return_value=False):
        assert c.get("/api/update/check").json() == {"git": False}


def test_apply_pull_and_deps_hint(tmp_path):
    c = client(tmp_path)
    outs = {("rev-parse", "--is-shallow-repository"): _cp("false\n"),
            "diff": _cp("pyproject.toml\napp/main.py\n"), "pull": _cp("ok"),
            "rev-parse": _cp("def5678\n")}
    with patch.object(update, "_git", side_effect=_fake_git(outs)), \
         patch.object(update, "install_deps", return_value="sin uv"):
        r = c.post("/api/update/apply").json()
    assert r["ok"] and r["deps_changed"] and r["current"] == "def5678"
    assert r["installer"] == "./install.sh" or r["installer"].endswith("LinguaMiner-Setup.cmd")
    assert r["deps_installed"] is False


def test_apply_unshallows_a_shallow_clone_first(tmp_path):
    # The bootstrap clones with --depth 1: without completing the history, the
    # fast-forward has nothing to advance against.
    c = client(tmp_path)
    calls = []
    outs = {("rev-parse", "--is-shallow-repository"): _cp("true\n"),
            "fetch": _cp(), "pull": _cp("ok"), "diff": _cp(""),
            "rev-parse": _cp("def5678\n")}
    with patch.object(update, "_git", side_effect=_fake_git(outs, calls)):
        r = c.post("/api/update/apply").json()
    assert r["ok"]
    assert ("fetch", "--unshallow", "origin", "main") in calls
    subcmds = [a[0] for a in calls]
    assert subcmds.index("fetch") < subcmds.index("pull")


def test_apply_surfaces_pull_error(tmp_path):
    c = client(tmp_path)
    outs = {("rev-parse", "--is-shallow-repository"): _cp("false\n"),
            "diff": _cp(""),
            "pull": _cp("", returncode=1, stderr="error: local changes")}
    with patch.object(update, "_git", side_effect=_fake_git(outs)):
        r = c.post("/api/update/apply").json()
    assert "error" in r and "local changes" in r["error"]


def _pull_with_new_deps():
    return {("rev-parse", "--is-shallow-repository"): _cp("false\n"),
            "diff": _cp("pyproject.toml\n"), "pull": _cp("ok"),
            "rev-parse": _cp("def5678\n")}


def test_apply_installs_new_deps_itself(tmp_path, monkeypatch):
    # the button no longer tells you to run the installer again (Mac/Linux)
    c = client(tmp_path)
    monkeypatch.setattr(update.sys, "platform", "darwin")
    with patch.object(update, "_git", side_effect=_fake_git(_pull_with_new_deps())), \
         patch.object(update, "install_deps", return_value=None) as inst:
        r = c.post("/api/update/apply").json()
    inst.assert_called_once()
    assert r["deps_changed"] and r["deps_installed"] and r["deps_error"] is None


def test_apply_falls_back_to_installer_if_deps_fail(tmp_path, monkeypatch):
    c = client(tmp_path)
    monkeypatch.setattr(update.sys, "platform", "linux")
    with patch.object(update, "_git", side_effect=_fake_git(_pull_with_new_deps())), \
         patch.object(update, "install_deps", return_value="network down"):
        r = c.post("/api/update/apply").json()
    assert r["deps_installed"] is False and r["deps_error"] == "network down"


def test_apply_never_installs_deps_on_windows(tmp_path, monkeypatch):
    # Windows locks loaded compiled packages: half-done install
    c = client(tmp_path)
    monkeypatch.setattr(update.sys, "platform", "win32")
    with patch.object(update, "_git", side_effect=_fake_git(_pull_with_new_deps())), \
         patch.object(update, "install_deps") as inst:
        r = c.post("/api/update/apply").json()
    inst.assert_not_called()
    assert r["deps_installed"] is False


def test_install_deps_runs_uv_on_this_venv(monkeypatch):
    monkeypatch.setattr(update, "_uv", lambda: "/home/u/.local/bin/uv")
    seen = {}

    def fake_run(cmd, **k):
        seen["cmd"], seen["env"] = cmd, k.get("env") or {}
        return _cp("", 0)
    monkeypatch.setattr(update.subprocess, "run", fake_run)
    assert update.install_deps() is None
    # the lock's versions, without deleting what the app installed separately, in this
    # venv
    assert seen["cmd"] == ["/home/u/.local/bin/uv", "sync", "--frozen", "--inexact", "--no-dev"]
    assert seen["env"]["UV_PROJECT_ENVIRONMENT"] == update.sys.prefix


def test_install_deps_reports_uv_failure(monkeypatch):
    monkeypatch.setattr(update, "_uv", lambda: "uv")
    monkeypatch.setattr(update.subprocess, "run",
                        lambda *a, **k: _cp("", 2, "No solution found"))
    assert "No solution found" in update.install_deps()


def test_install_deps_without_uv(monkeypatch):
    monkeypatch.setattr(update, "_uv", lambda: None)
    assert update.install_deps() == "no encontré uv"


def test_uv_found_outside_path(tmp_path, monkeypatch):
    # opened with a double click, the app doesn't have ~/.local/bin on the PATH
    (tmp_path / ".local" / "bin").mkdir(parents=True)
    (tmp_path / ".local" / "bin" / "uv").write_text("", encoding="utf-8")
    monkeypatch.setattr(update.shutil, "which", lambda _: None)
    monkeypatch.setattr(update.Path, "home", lambda: tmp_path)
    assert update._uv() == str(tmp_path / ".local" / "bin" / "uv")


def test_windows_hint_is_the_double_click_installer(monkeypatch):
    monkeypatch.setattr(update.sys, "platform", "win32")
    hint = update.installer_hint()
    assert hint.endswith("LinguaMiner-Setup.cmd")
    assert (update.REPO_DIR / "LinguaMiner-Setup.cmd").is_file()   # the one cloned along with the app
