"""The weekly notice of a new version: when it asks, and when it stays quiet."""
import json
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

import app.main as main
from app import diagnostics, update

STATIC = Path(__file__).resolve().parent.parent / "static"
DAY = 86400


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The Mac app, version 1.46.0, with a clock and a fake GitHub."""
    class World:
        now, latest, asked, down = 1_800_000_000.0, "1.47.0", 0, False

        def release(self):
            self.asked += 1
            if self.down:
                raise requests.ConnectionError("no network")
            return (self.latest, "0" * 64) if self.latest else None
    w = World()
    monkeypatch.setattr(update.config, "APP_DIR", tmp_path)
    monkeypatch.setattr(update.time, "time", lambda: w.now)
    monkeypatch.setattr(update, "is_installed", lambda: False)
    monkeypatch.setattr(update, "is_mac_app", lambda: True)
    monkeypatch.setattr(update, "_mac_release", w.release)
    monkeypatch.setattr(diagnostics, "_version", lambda: "1.46.0")
    w.monkeypatch, w.folder = monkeypatch, tmp_path
    return w


def test_a_new_version_is_announced(world):
    assert update.notice() == {"latest": "1.47.0"}


def test_the_same_version_says_nothing(world):
    world.latest = "1.46.0"
    assert update.notice() == {}


def test_github_is_asked_once_a_week(world):
    for _ in range(3):
        assert update.notice() == {"latest": "1.47.0"}
        world.now += 2 * DAY
    assert world.asked == 1
    world.now += 2 * DAY
    world.latest = "1.48.0"
    assert update.notice() == {"latest": "1.48.0"} and world.asked == 2


def test_it_goes_away_after_updating(world):
    update.notice()
    world.monkeypatch.setattr(diagnostics, "_version", lambda: "1.47.0")
    assert update.notice() == {} and world.asked == 1


def test_without_internet_it_is_quiet_and_asks_again_next_time(world):
    world.down = True
    assert update.notice() == {}
    world.down = False
    assert update.notice() == {"latest": "1.47.0"}


def test_a_failed_check_keeps_what_was_known(world):
    update.notice()
    world.now += 8 * DAY
    world.down = True
    assert update.notice() == {"latest": "1.47.0"}


def test_a_release_without_its_files_yet_is_not_announced(world):
    world.latest = None                     # they arrive minutes after publishing
    assert update.notice() == {}
    world.latest = "1.47.0"
    assert update.notice() == {"latest": "1.47.0"}


@pytest.mark.parametrize("broken", ["", "{", "[]", '{"checked": "yesterday", "latest": 3}'])
def test_a_broken_note_is_ignored(world, broken):
    (world.folder / "update-check.json").write_text(broken, encoding="utf-8")
    assert update.notice() == {"latest": "1.47.0"}


def test_a_clock_set_back_does_not_silence_it(world):
    update.notice()
    world.now -= 400 * DAY
    world.latest = "1.48.0"
    assert update.notice() == {"latest": "1.48.0"}


def test_windows_waits_for_its_installer(world):
    world.monkeypatch.setattr(update, "is_mac_app", lambda: False)
    world.monkeypatch.setattr(update, "is_installed", lambda: True)
    world.monkeypatch.setattr(update, "_latest_setup", lambda: ("1.47.0", None))
    assert update.notice() == {}
    world.monkeypatch.setattr(update, "_latest_setup", lambda: ("1.47.0", {"name": update.SETUP_EXE}))
    assert update.notice() == {"latest": "1.47.0"}


def test_a_clone_is_told_only_on_main(world):
    """Whoever works on a branch, or tries one, is not on an old version."""
    world.monkeypatch.setattr(update, "is_mac_app", lambda: False)
    world.monkeypatch.setattr(update, "is_git_checkout", lambda: True)
    branch = {"name": "main"}
    world.monkeypatch.setattr(update, "_git", lambda *a, **k: update.subprocess.CompletedProcess(
        a, 0 if branch["name"] else 1, stdout=branch["name"] + "\n", stderr=""))
    assert update.notice() == {"latest": "1.47.0"}
    for other in ("feat/x", ""):            # "" is a detached checkout
        branch["name"] = other
        assert update.notice() == {}


def test_a_copy_that_cannot_update_itself_never_asks(world):
    """Docker, or a loose zip."""
    world.monkeypatch.setattr(update, "is_mac_app", lambda: False)
    world.monkeypatch.setattr(update, "is_git_checkout", lambda: False)
    assert update.notice() == {} and world.asked == 0


# ---------- the app ----------

@pytest.fixture
def app(world, monkeypatch):
    saved = {}
    monkeypatch.setattr(main.config, "read_settings", lambda: dict(saved))
    monkeypatch.setattr(main.config, "write_settings", lambda s: (saved.clear(), saved.update(s)))
    return TestClient(main.app)


def test_it_is_on_until_you_turn_it_off(world, app):
    assert app.get("/api/settings").json()["update_notice"] is True
    assert app.get("/api/update/notice").json() == {"latest": "1.47.0"}
    assert app.post("/api/settings", json={"update_notice": False}).status_code == 200
    world.now += 30 * DAY
    assert app.get("/api/update/notice").json() == {}
    assert world.asked == 1


def test_a_guest_on_the_network_gets_nothing(world, monkeypatch, app):
    monkeypatch.setattr(main, "_is_local_client", lambda request: False)
    assert app.get("/api/update/notice", headers={"host": "192.168.1.20"}).json() == {}
    assert world.asked == 0


def test_the_note_holds_nothing_about_the_user(world):
    update.notice()
    note = json.loads((world.folder / "update-check.json").read_text(encoding="utf-8"))
    assert set(note) == {"checked", "latest"}


def test_the_notice_and_its_switch_are_on_the_page():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    foot = html[html.index('class="side-foot"'):html.index("</nav>")]
    assert 'id="update-notice"' in foot and "hidden" in foot[foot.index('id="update-notice"'):].split(">")[0]
    section = html[html.index('id="update-section"'):html.index('id="report-section"')]
    assert 'id="set-update-notice"' in section
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    for key in ("nav.update", "set.upd_notice", "set.upd_notice_hint"):
        assert js.count(f'"{key}"') == 3, key
