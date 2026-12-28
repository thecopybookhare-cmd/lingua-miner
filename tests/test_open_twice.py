"""Opening LinguaMiner when it is already open.

The second copy used to start a server on the same data: before finding the port
taken it had already done the start-up cleaning, which deletes the audio of a
transcription, and begun to download the same dictionaries as the first one. And
if another program had the port, its page opened in LinguaMiner's window.
"""
import errno
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import desktop, instance, main

ROOT = Path(__file__).resolve().parent.parent
PAGE = b"<!doctype html><html><head><title>LinguaMiner</title>"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """A data folder of its own, that no copy has open."""
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setattr(instance.config, "APP_DIR", d)
    monkeypatch.setattr(instance, "_FD", None)
    monkeypatch.setattr(instance, "WINDOW", None)
    monkeypatch.setattr(instance, "OPENING", False)
    monkeypatch.setattr(main, "_STARTED", False)
    yield d
    instance.release()


def _other_copy(folder, then="time.sleep(60)"):
    """Another process that takes the folder, as another copy of the app would."""
    p = subprocess.Popen(
        [sys.executable, "-c", "import subprocess, sys, time\nfrom app import instance\n"
         f"print(instance.hold(), flush=True)\n{then}"],
        cwd=ROOT, env={**os.environ, "LINGUAMINER_DIR": str(folder)}, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    return p, p.stdout.readline().strip()


def _end(p) -> None:
    p.kill()                    # no time to tidy up, like a crash or a power cut
    p.wait()


def _soon(what, secs=10) -> bool:
    """On Windows the Python of a venv is started by another process: when that one
    ends, the real one takes a moment."""
    t0 = time.time()
    while not what() and time.time() - t0 < secs:
        time.sleep(0.1)
    return what()


# ---------- the lock on the data folder ----------

def test_only_one_process_holds_the_folder(folder):
    first, got = _other_copy(folder)
    try:
        assert got == "True"
        assert instance.hold() is False
    finally:
        _end(first)


def test_a_copy_that_died_does_not_block_the_next_one(folder):
    first, _ = _other_copy(folder)
    _end(first)
    assert list(folder.iterdir()), "the file stays behind, and it has to mean nothing"
    assert _soon(instance.hold)


def test_a_program_the_dead_copy_started_does_not_block_it_either(folder):
    """An ffmpeg can outlive the app for a while."""
    first, _ = _other_copy(folder, then=(
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
        "print(p.pid, flush=True)\ntime.sleep(60)"))
    child = int(first.stdout.readline())
    _end(first)
    try:
        assert _soon(instance.hold)
    finally:
        os.kill(child, 9)


def test_the_same_process_can_ask_again(folder):
    """The window takes it, then the server; and share mode is a second server."""
    assert instance.hold() is True
    assert instance.hold() is True
    second, got = _other_copy(folder, then="")
    second.wait()
    assert got == "False"
    instance.release()
    second, got = _other_copy(folder, then="")
    second.wait()
    assert got == "True"


class _Msvcrt:
    """Windows' byte locks: they belong to the handle, and end when it is closed."""
    LK_NBLCK = 2

    def __init__(self, error=errno.EACCES):
        self.error, self.taken, self.asked = error, False, []

    def locking(self, fd, mode, nbytes):
        self.asked.append((mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)))
        if self.taken:
            raise OSError(self.error, "Permission denied")


def test_on_windows_it_is_a_byte_lock(folder, monkeypatch):
    win = _Msvcrt()
    monkeypatch.setitem(sys.modules, "msvcrt", win)
    monkeypatch.setattr(sys, "platform", "win32")
    assert instance.hold() is True
    # the same byte every time, whatever is in the file: position 0
    assert win.asked == [(win.LK_NBLCK, 1, 0)]
    instance.release()
    win.taken = True
    assert instance.hold() is False


def test_a_disk_without_locks_does_not_stop_the_app(folder, monkeypatch):
    """Some network and Docker folders have none: it opens as it always did."""
    win = _Msvcrt(error=errno.EINVAL)
    win.taken = True
    monkeypatch.setitem(sys.modules, "msvcrt", win)
    monkeypatch.setattr(sys, "platform", "win32")
    assert instance.hold() is True


# ---------- a second server ----------

def _old_audio(folder) -> Path:
    wav = folder / "downloads" / "whisper-ab-0.wav"
    wav.parent.mkdir(exist_ok=True)
    wav.write_bytes(b"x")
    os.utime(wav, (time.time() - 7200,) * 2)
    return wav


def test_a_second_server_on_the_same_data_does_not_start(folder):
    """uvicorn by hand, on another port, with the app open."""
    wav = _old_audio(folder)
    assert instance.hold()
    r = subprocess.run(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", "0"], cwd=ROOT,
        env={**os.environ, "LINGUAMINER_DIR": str(folder)}, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode != 0
    assert "already open with this data folder" in r.stderr
    assert wav.exists(), "it cleaned the audio of the copy that is open"


def test_the_app_can_be_imported_while_it_is_open(folder):
    """The installers do it to check that it starts."""
    assert instance.hold()
    r = subprocess.run([sys.executable, "-c", "from app.main import app"], cwd=ROOT,
                       env={**os.environ, "LINGUAMINER_DIR": str(folder)}, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr


def test_share_mode_does_not_clean_again(folder, monkeypatch):
    """Its server is a second start-up of the same process."""
    monkeypatch.setattr(main.config, "DL_DIR", folder / "downloads")
    monkeypatch.setattr(main, "_warm_models", lambda: None)
    with TestClient(main.app):
        wav = _old_audio(folder)
        with TestClient(main.app):
            pass
        assert wav.exists()


# ---------- the window of the copy that is open ----------

class _Window:
    def __init__(self, closed=False):
        self.did = []
        self.events = SimpleNamespace(closed=SimpleNamespace(is_set=lambda: closed))
        self.native = SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: 77))

    def show(self):
        self.did.append("show")

    def restore(self):
        self.did.append("restore")


def _ask():
    return TestClient(main.app).post("/api/window/show").json()["window"]


def test_it_brings_its_window_up_when_asked(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    w = _Window()
    monkeypatch.setattr(instance, "WINDOW", w)
    assert _ask() == "shown"
    assert w.did == ["show", "restore"]


def test_without_a_window_it_says_so():
    """run.sh, Docker, or a computer with no webview."""
    assert _ask() == "none"


def test_a_window_on_its_way_is_not_taken_for_none(monkeypatch):
    """The server answers before the window is there: two clicks in a row gave two
    windows."""
    monkeypatch.setattr(instance, "OPENING", True)
    assert _ask() == "opening"


def test_a_window_that_was_just_closed_is_not_shown(monkeypatch):
    monkeypatch.setattr(instance, "WINDOW", _Window(closed=True))
    assert _ask() == "closing"


@pytest.mark.parametrize("minimised", [True, False])
def test_on_windows_a_maximised_window_stays_maximised(monkeypatch, minimised):
    """pywebview's restore() leaves it at its normal size."""
    import ctypes
    calls = []
    user32 = SimpleNamespace(IsIconic=lambda h: minimised,
                             ShowWindowAsync=lambda h, how: calls.append((h, how)))
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    w = _Window()
    monkeypatch.setattr(instance, "WINDOW", w)
    assert instance.show_window() == "shown"
    assert w.did == ["show"]
    assert calls == ([(77, 9)] if minimised else [])


def test_guests_cannot_move_the_windows_of_the_host():
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert guest.post("/api/window/show").status_code == 403


# ---------- who is there ----------

@pytest.fixture
def server():
    """A program on a port: its page, and what it answers when asked for its window."""
    running = []

    def start(page=PAGE, window="shown"):
        class H(BaseHTTPRequestHandler):
            def _send(self, status, body):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._send(200, page)

            def do_POST(self):
                srv.asked.append(self.path)
                if window is None:
                    self._send(404, b"{}")
                else:
                    self._send(200, json.dumps({"window": window}).encode())

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), H)
        srv.asked = []
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        running.append(srv)
        return srv
    yield start
    for srv in running:
        srv.shutdown()
        srv.server_close()


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_nobody_there_goes_ahead_and_keeps_the_folder(folder):
    assert desktop._who_is_open(_free_port()) == ""
    second, got = _other_copy(folder, then="")
    second.wait()
    assert got == "False"


def test_the_one_that_is_open_shows_its_window(folder, server):
    first, _ = _other_copy(folder)
    try:
        assert desktop._who_is_open(server().server_address[1]) == "shown"
    finally:
        _end(first)


@pytest.mark.parametrize("window", ["none", None])
def test_the_one_that_is_open_may_have_no_window(server, window):
    """None: a version from before, which doesn't know the question."""
    assert desktop._who_is_open(server(window=window).server_address[1]) == "none"
    assert instance._FD is None, "it isn't going to serve: the folder stays free"


def test_another_program_on_the_port_is_not_linguaminer(server):
    srv = server(page=b"<title>Another program</title>")
    t0 = time.time()
    assert desktop._who_is_open(srv.server_address[1]) == "port"
    assert time.time() - t0 < 10
    assert srv.asked == [], "nothing is sent to a program that isn't ours"
    assert instance._FD is None


def test_two_clicks_in_a_row_wait_for_the_first_one(folder, server, monkeypatch):
    """The first one takes seconds to answer: it isn't an error, and no second
    server starts."""
    first, _ = _other_copy(folder)
    port = _free_port()
    asked = []

    def answers(p):
        asked.append(p)
        return "shown" if len(asked) > 2 else ""
    monkeypatch.setattr(desktop, "_ask_for_window", answers)
    try:
        assert desktop._who_is_open(port) == "shown"
    finally:
        _end(first)


def test_opening_it_again_while_it_closes_starts_it(folder, server):
    first, _ = _other_copy(folder, then="time.sleep(1.5)")
    srv = server(window="closing")

    def finish():
        first.wait()
        srv.shutdown()
        srv.server_close()
    threading.Thread(target=finish, daemon=True).start()
    assert desktop._who_is_open(srv.server_address[1]) == ""


class _Closing:
    """One that takes its time to close: at `folder` seconds it leaves the folder, at
    `port`, the port. Each question to it takes `asking` seconds. With a clock of its own."""

    def __init__(self, monkeypatch, folder, port, asking=0.0):
        self.now = 0.0

        def ask(p):
            self.now += asking
            return "closing"
        monkeypatch.setattr(desktop, "time", SimpleNamespace(time=lambda: self.now, sleep=self.wait))
        monkeypatch.setattr(instance, "hold", lambda: self.now >= folder)
        monkeypatch.setattr(desktop, "_port_taken", lambda p: self.now < port)
        monkeypatch.setattr(desktop, "_ask_for_window", ask)

    def wait(self, secs):
        self.now += secs


@pytest.mark.parametrize("folder_at, port_at, asking", [(10, 11, 0.0), (1.5, 3.0, 2.0), (0, 3.0, 4.0)],
                         ids=["slow to close", "slow to answer", "it left while being asked"])
def test_one_that_closes_slowly_is_not_another_program(monkeypatch, folder_at, port_at, asking):
    """The wait for the port counts from when the folder is free, and it is looked at
    again before blaming another program: on Windows this was seen."""
    _Closing(monkeypatch, folder_at, port_at, asking)
    assert desktop._who_is_open(1) == ""


def test_one_that_never_answers_is_told_apart(folder):
    first, _ = _other_copy(folder)
    try:
        assert desktop._who_is_open(_free_port(), secs=1) == "silent"
    finally:
        _end(first)


# ---------- what the person sees ----------

@pytest.fixture
def opened(monkeypatch, folder):
    """Runs the app with a pretend window library and says what it did."""
    seen = SimpleNamespace(windows=[], browser=[], served=[], found="", works=True, ready=True)

    class W(_Window):
        def __init__(self, title, url=None, html=None, **k):
            super().__init__()
            seen.windows.append(url or html)

    def start(**k):
        if not seen.works:
            raise RuntimeError("no webview engine")
    monkeypatch.setitem(sys.modules, "webview",
                        SimpleNamespace(settings={}, create_window=W, start=start))
    monkeypatch.setitem(sys.modules, "webbrowser", SimpleNamespace(open=seen.browser.append))
    for name in ("_need_output", "_setup_logging", "_hide_consoles", "_tell_windows", "_name_the_app"):
        monkeypatch.setattr(desktop, name, lambda: None)
    monkeypatch.setattr(desktop, "_serve", lambda: seen.served.append(True))
    def ready(port, secs=0):
        seen.on_the_way = instance.OPENING
        return seen.ready
    monkeypatch.setattr(desktop, "_wait_ready", ready)
    monkeypatch.setattr(desktop, "_who_is_open", lambda port: seen.found)

    def run(found, **k):
        seen.found = found
        desktop.main(**k)
        return seen
    seen.run = run
    return seen


URL = f"http://127.0.0.1:{instance.config.PORT}"


def test_the_first_time_it_serves_and_opens_its_window(opened):
    s = opened.run("")
    assert s.served and s.windows == [URL] and s.browser == []
    assert s.on_the_way and instance.WINDOW is not None


def test_the_second_time_only_the_first_window_shows(opened):
    s = opened.run("shown")
    assert (s.served, s.windows, s.browser) == ([], [], [])


def test_if_the_first_has_no_window_it_gets_one(opened):
    s = opened.run("none")
    assert s.served == [] and s.windows == [URL]


def test_another_program_on_the_port_gets_a_message_not_its_page(opened):
    s = opened.run("port")
    assert s.served == [] and len(s.windows) == 1
    assert "Another program is already using port" in s.windows[0]


def test_one_that_does_not_answer_gets_its_own_message(opened):
    s = opened.run("silent")
    assert s.served == []
    assert "already open" in s.windows[0] and "Another program" not in s.windows[0]


@pytest.mark.parametrize("found, says", [("port", "Another program"), ("silent", "already open")])
def test_without_a_window_the_message_opens_in_the_browser(opened, folder, found, says):
    opened.works = False
    s = opened.run(found)
    assert s.served == [] and len(s.browser) == 1
    assert s.browser[0].startswith("file:")
    (page,) = folder.glob("*.html")
    assert says in page.read_text(encoding="utf-8")


def test_a_slow_first_start_can_still_be_shown(opened):
    """The window with the error loads the app if the server ends up answering."""
    opened.ready = False
    assert "didn't start" in opened.run("").windows[0]
    assert instance.show_window() == "shown"


def test_a_computer_with_no_webview_says_it_has_no_window(opened):
    """Otherwise the second one would wait for a window that never comes."""
    opened.works = opened.ready = False
    opened.run("")
    assert instance.show_window() == "none"


def test_with_the_browser_the_second_time_is_another_tab(opened):
    s = opened.run("none", browser=True)
    assert s.served == [] and s.windows == []
    # localhost, as always: the browser keeps the page's own settings by address
    assert s.browser == [f"http://localhost:{instance.config.PORT}"]


def test_with_the_browser_the_first_time_serves(opened):
    s = opened.run("", browser=True)
    assert s.served and s.windows == []


def test_a_server_that_did_not_start_lets_the_next_try(folder, monkeypatch):
    """Its window stays open with the error: opening it again has to work."""
    def boom(*a, **k):
        raise SystemExit(1)
    assert instance.hold()
    monkeypatch.setitem(sys.modules, "uvicorn", SimpleNamespace(run=boom))
    with pytest.raises(SystemExit):
        desktop._serve()
    desktop.SERVER_ERROR.clear()
    second, got = _other_copy(folder, then="")
    second.wait()
    assert got == "True"


@pytest.mark.parametrize("name", ["run.sh", "run.bat"])
def test_the_browser_launchers_look_before_opening(name):
    """They opened the page without knowing whose it was, and started a server that
    cleaned before finding the port taken."""
    src = (ROOT / name).read_text(encoding="utf-8")
    assert "-m app.desktop --browser" in src
    assert "uvicorn" not in src
