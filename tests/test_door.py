"""The way out for what a web page brings: to the internet, and to nothing else."""
import http.server
import shutil
import socket
import subprocess
import threading

import pytest
import requests

from app import door, media, stream


class _Site(http.server.BaseHTTPRequestHandler):
    seen: list = []

    def do_GET(self):  # noqa: N802
        self.seen.append((self.path, self.headers.get("Host"), self.headers.get("Referer")))
        if self.path == "/away":
            self.send_response(302)
            self.send_header("Location", f"http://router.example:{self.server.server_port}/secret")
            self.end_headers()
            return
        body = b"hello " + self.path.encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def site(monkeypatch):
    """films.example is this server, as if it were out there; router.example is at home."""
    _Site.seen = []
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True).start()
    monkeypatch.setattr(door, "_look_up", lambda host, port: {
        "films.example": ["93.184.216.34"], "router.example": ["192.168.1.1"], "both.example": ["93.184.216.34", "10.0.0.1"],
        "localhost": ["127.0.0.1"], "127.0.0.1": ["127.0.0.1"], "six.example": ["::ffff:127.0.0.1"]}.get(host, []))
    real = socket.create_connection
    went = []

    def connect(where, *a, **k):
        if where[0] == "93.184.216.34":
            went.append(where)
            where = ("127.0.0.1", srv.server_port)
        return real(where, *a, **k)
    monkeypatch.setattr(door.socket, "create_connection", connect)
    for name in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(door, "_theirs", dict)
    yield srv.server_port, went
    srv.shutdown()
    srv.server_close()


def _ask(url):
    with requests.Session() as s:
        s.trust_env = False
        return s.get(url, proxies={"http": door.url(), "https": door.url()}, timeout=5)


def test_out_to_the_internet(site):
    port, went = site
    r = _ask(f"http://films.example:{port}/a?b=1")
    assert (r.status_code, r.text) == (200, "hello /a?b=1")
    assert _Site.seen == [("/a?b=1", f"films.example:{port}", None)]
    assert went == [("93.184.216.34", port)], "to the address it looked at, not to the name again"


@pytest.mark.parametrize("host", ["router.example", "both.example", "localhost", "127.0.0.1", "six.example", "nowhere.example"])
def test_not_to_this_computer_nor_the_home_network(site, host):
    port, _ = site
    assert _ask(f"http://{host}:{port}/a").status_code in (403, 502)
    with pytest.raises(requests.exceptions.ProxyError):
        _ask(f"https://{host}:{port}/a")
    assert _Site.seen == []


def test_nor_by_a_redirect(site):
    port, _ = site
    assert _ask(f"http://films.example:{port}/away").status_code == 403
    assert [s[0] for s in _Site.seen] == ["/away"]


def test_it_is_not_a_page(site):
    """What a browser would say to it, sent there by some page."""
    port = int(door.url().rsplit(":", 1)[1])
    assert requests.get(f"http://127.0.0.1:{port}/api/settings", timeout=5).status_code == 400


def test_a_tunnel_for_https(site):
    """Whatever goes inside: it only sees bytes."""
    port, _ = site
    with socket.create_connection(("127.0.0.1", int(door.url().rsplit(":", 1)[1])), 5) as s:
        s.sendall(f"CONNECT films.example:{port} HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        assert s.recv(100).startswith(b"HTTP/1.1 200")
        s.sendall(b"GET /in HTTP/1.0\r\n\r\n")
        got = b""
        while part := s.recv(1000):
            got += part
        assert got.endswith(b"hello /in")


def test_with_a_proxy_of_their_own_it_stays_out_of_the_way(monkeypatch):
    monkeypatch.setattr(door, "_theirs", lambda: {"https": "http://proxy.work.example:3128"})
    assert door.url() == ""


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")
def test_ffmpeg_goes_through_it(site, tmp_path):
    port, _ = site
    for path, seen in ((f"http://films.example:{port}/a.m3u8", 1), (f"http://router.example:{port}/a.m3u8", 0)):
        _Site.seen = []
        with pytest.raises(subprocess.CalledProcessError):        # it isn't a film
            media.extract_audio(media.Remote(path, {"Referer": "https://films.example/"}, door.url()), str(tmp_path / "a.wav"), timeout=20)
        assert len(_Site.seen) >= seen and bool(_Site.seen) == bool(seen)


# ---------- the address itself ----------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8977\\@films.example/x", "http://films.example@127.0.0.1/x", "http://a:b@films.example/x",
    "http://films.example\\.x/", "http://a<img src=x onerror=alert(1)>/x", "http://films.example\t.x/"])
def test_an_address_with_two_readings(url, monkeypatch):
    monkeypatch.setattr(stream.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 0))])
    assert not stream.is_public(url)
    assert stream.is_public("http://films.example/x")


def test_the_site_of_an_address():
    assert stream.web_host("https://www.films.example:8080/a@b\\c") == "www.films.example"
    assert stream.web_host("http://[::1]:80/") == "::1"
    assert stream.web_host("https://a<img src=x onerror=alert(1)>/x") == ""
    assert stream.web_host("https://films.example\\@evil.example/") == ""
