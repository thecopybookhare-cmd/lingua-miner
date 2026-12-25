"""A film heard over the internet can lose a piece on the way: what comes after it has
to stay in its place."""
import contextlib
import http.server
import shutil
import subprocess
import threading
import wave

import pytest

from app import media

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")


@pytest.fixture(scope="module")
def film(tmp_path_factory):
    """Ten seconds of a tone in pieces of two."""
    d = tmp_path_factory.mktemp("film")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=440:duration=10", "-c:a", "aac", "-f", "hls",
                    "-hls_time", "2", "-hls_playlist_type", "vod", "-hls_segment_filename", str(d / "s%d.ts"), str(d / "film.m3u8")],
                   check=True, timeout=30)
    return d


@pytest.fixture
def server(film):
    lost, asked = {}, []

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a):
            super().__init__(*a, directory=str(film))

        def do_GET(self):  # noqa: N802
            name = self.path.strip("/")
            asked.append(name)
            if lost.get(name, 0) > 0:
                lost[name] -= 1
                return self.send_error(404)
            super().do_GET()

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/film.m3u8", lost, asked
    srv.shutdown()
    srv.server_close()


def _loud(path) -> str:
    """One letter per second: whether it sounds."""
    with wave.open(str(path)) as w:
        n, out = w.getframerate(), ""
        while len(data := w.readframes(n)) >= n:
            middle = memoryview(data).cast("h")[n // 4: 3 * n // 4 if len(data) == 2 * n else None]
            out += "x" if max(map(abs, middle), default=0) > 500 else "."
        return out


def test_a_lost_piece_is_silence_and_is_said(server, tmp_path):
    url, lost, _ = server
    out = tmp_path / "w.wav"
    media.extract_audio(media.Remote(url, {}), str(out), length=10.0)
    assert _loud(out).rstrip(".") == "x" * 10
    lost["s2.ts"] = 99
    with pytest.raises(media.Gap):
        media.extract_audio(media.Remote(url, {}), str(out), length=10.0)
    assert _loud(out)[:10] == "xxxx..xxxx", "what comes after it stays in its place"


def test_the_end_that_does_not_come(server, tmp_path):
    url, lost, _ = server
    lost["s3.ts"] = lost["s4.ts"] = 99
    out = tmp_path / "w.wav"
    with pytest.raises(media.Gap):
        media.extract_audio(media.Remote(url, {}), str(out), start=2.0, length=8.0)
    assert _loud(out)[:4] == "xxxx"


def test_a_file_of_ones_own_may_end_before(film, tmp_path):
    out = tmp_path / "w.wav"
    media.extract_audio(str(film / "s0.ts"), str(out), length=30.0)
    assert _loud(out).startswith("x")


def test_a_download_can_be_left_halfway(tmp_path):
    """A site that thinks for ten minutes: jumping elsewhere doesn't wait for it."""
    import socket
    import time
    with socket.create_server(("127.0.0.1", 0)) as deaf:
        stop = threading.Event()
        threading.Timer(0.5, stop.set).start()
        t = time.monotonic()
        with pytest.raises(subprocess.CalledProcessError):
            media.extract_audio(media.Remote(f"http://127.0.0.1:{deaf.getsockname()[1]}/film.mp4", {}),
                                str(tmp_path / "w.wav"), length=10.0, stop=stop)
        assert time.monotonic() - t < 3


def test_what_has_come_is_on_disk_at_once(film, tmp_path):
    """ffmpeg keeps eight seconds to itself before writing them, and on a slow site those
    are eight seconds more without a line."""
    import time
    data, rest, stop = b"".join((film / f"s{n}.ts").read_bytes() for n in range(5)), threading.Event(), threading.Event()

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(data[:len(data) * 7 // 10])
            rest.wait(10)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    out = tmp_path / "w.wav"

    def hear():
        with contextlib.suppress(subprocess.CalledProcessError, OSError):
            media.extract_audio(media.Remote(f"http://127.0.0.1:{srv.server_port}/film.ts", {}), str(out), length=10.0, stop=stop)
    t = threading.Thread(target=hear)
    t.start()
    until = time.monotonic() + 8
    while time.monotonic() < until and not (out.exists() and out.stat().st_size > 4 * 32000):
        time.sleep(0.05)
    size = out.stat().st_size
    stop.set()
    rest.set()
    t.join()
    srv.shutdown()
    srv.server_close()
    assert size > 4 * 32000
