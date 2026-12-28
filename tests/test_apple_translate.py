"""The macOS translator: used if the languages are already on the Mac; any
problem leaves the translating to the usual model."""
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from app import apple_translate, languages, translate

REAL_CHECK = apple_translate._supported_mac     # conftest switches it off in tests


@pytest.fixture
def mac(monkeypatch):
    """A Mac with a fake Apple program: keeps what it is asked."""
    calls = []
    state = SimpleNamespace(calls=calls, status="installed", code=0,
                            answer=lambda ts: [f"<{t}>" for t in ts])

    def run(cmd, **kw):
        calls.append(cmd[1:])
        if cmd[1] == "status":
            return SimpleNamespace(returncode=0, stdout=state.status + "\n", stderr="")
        out = json.dumps(state.answer(json.loads(kw["input"])))
        return SimpleNamespace(returncode=state.code, stdout=out, stderr="boom")

    monkeypatch.setattr(apple_translate, "_supported_mac", lambda: True)
    monkeypatch.setattr(apple_translate.subprocess, "run", run)
    monkeypatch.setattr(apple_translate, "_STATUS", {})
    monkeypatch.setattr(apple_translate, "_PAUSED", {"until": 0.0})
    monkeypatch.setattr(languages, "active_code", lambda: "fr")
    monkeypatch.setattr(languages, "base_code", lambda: "es")
    monkeypatch.setattr(translate, "translate", lambda t: f"[{t}]")
    return state


def test_a_line_goes_whole_to_the_mac(mac):
    line = "Pourquoi ? - C'est fini ! Je te jure !"
    assert translate.sentence(line) == f"<{line}>"
    assert mac.calls == [["status", "fr", "es"], ["fr", "es"]]


def test_the_languages_are_checked_once(mac):
    translate.sentence("Un.")
    translate.sentence("Deux.")
    assert mac.calls.count(["status", "fr", "es"]) == 1


@pytest.mark.parametrize("status", ["supported", "unsupported", ""])
def test_without_the_languages_the_app_translates(mac, status):
    mac.status = status
    assert translate.sentence("Bonjour.") == "[Bonjour.]"
    assert ["fr", "es"] not in mac.calls


def test_languages_downloaded_later_are_noticed(mac, monkeypatch):
    mac.status = "supported"
    now = [1000.0]
    monkeypatch.setattr(apple_translate.time, "monotonic", lambda: now[0])
    assert translate.sentence("Bonjour.") == "[Bonjour.]"
    mac.status = "installed"
    now[0] += apple_translate.RECHECK + 1
    assert translate.sentence("Bonjour.") == "<Bonjour.>"


def test_a_failure_pauses_it_and_the_app_translates(mac):
    mac.code = 1
    assert translate.sentence("Un.") == "[Un.]"
    n = len(mac.calls)
    assert translate.sentence("Deux.") == "[Deux.]"
    assert len(mac.calls) == n


def test_a_bad_answer_is_not_a_translation(mac):
    mac.answer = lambda ts: []
    assert translate.sentence("Un.") == "[Un.]"


def test_a_program_that_does_not_start(mac, monkeypatch):
    def run(cmd, **kw):
        raise OSError("Bad CPU type")
    monkeypatch.setattr(apple_translate.subprocess, "run", run)
    assert translate.sentence("Un.") == "[Un.]"
    assert apple_translate.status() == ""


def test_nothing_is_run_outside_a_recent_mac(monkeypatch):
    def run(*a, **k):
        raise AssertionError("no debía ejecutarse nada")
    monkeypatch.setattr(apple_translate.subprocess, "run", run)
    monkeypatch.setattr(apple_translate, "_STATUS", {})
    monkeypatch.setattr(apple_translate, "_supported_mac", REAL_CHECK)
    for plat, ver in (("win32", ""), ("linux", ""), ("darwin", "15.6")):
        monkeypatch.setattr(sys, "platform", plat)
        monkeypatch.setattr(apple_translate.platform, "mac_ver",
                            lambda v=ver: (v, ("", "", ""), ""))
        assert apple_translate.status() == ""
        assert apple_translate.translate("Bonjour.") == ""


def test_the_program_is_in_the_repo_and_can_run():
    """Without execute permission, git would deliver it and nobody could use it."""
    root = apple_translate.HELPER.parent.parent.parent
    out = subprocess.run(["git", "ls-files", "-s", "app/bin/macos-translate"],
                         cwd=root, capture_output=True, text=True, encoding="utf-8").stdout
    if not out:
        pytest.skip("sin repositorio git")
    assert out.startswith("100755 ")
