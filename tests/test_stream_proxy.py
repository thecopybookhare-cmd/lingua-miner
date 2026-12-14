"""Streams que el CDN solo sirve al navegador con que se extrajeron (ok.ru).

Medido el 14-dic con una película de ok.ru: yt-dlp saca seis mp4 sin altura
ni códecs, firmados para el navegador de la extracción (srcAg=CHROME en la
URL), y un HLS sin cabecera CORS. Con el User-Agent de Chrome el mp4 da 206;
con el de Safari, 400. El reproductor de la app en macOS es Safari (WKWebView)
y ffmpeg se presenta como «Lavf»: la sesión se abría y el vídeo se quedaba
negro en 0:00, sin ningún error. Ahora la app pide el archivo en su nombre.
"""
import time
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient

import app.main as main
from app import media, stream

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36")
_HDRS = {"User-Agent": _UA, "Accept": "*/*"}
_FULL = "https://vd433.okcdn.ru/?expires=1&id=7&type=5&srcAg=CHROME&sig=x"
_PAGE = "https://ok.ru/video/6807033416290"

# Lo que yt-dlp devuelve de ok.ru (recortado)
_OKRU = {"title": "Dans Paris", "duration": 5383.0, "http_headers": _HDRS,
         "formats": [
             {"format_id": "sd", "protocol": "https", "ext": "mp4",
              "url": "https://vd433.okcdn.ru/?id=7&type=2&srcAg=CHROME",
              "http_headers": _HDRS},
             {"format_id": "full", "protocol": "https", "ext": "mp4",
              "url": _FULL, "http_headers": _HDRS},
             {"format_id": "hls-1080", "protocol": "m3u8_native", "ext": "mp4",
              "height": 1080, "url": "https://vd433.okcdn.ru/video.m3u8",
              "manifest_url": "https://vd433.okcdn.ru/master.m3u8",
              "http_headers": _HDRS}]}


@pytest.fixture(autouse=True)
def _fresh():
    stream._CACHE.clear()
    stream._UPSTREAM.clear()
    yield
    stream._CACHE.clear()
    stream._UPSTREAM.clear()


class _Probe:
    def __init__(self, status):
        self.status_code = status

    def close(self):
        pass


def _fake_cdn(monkeypatch, status_for):
    """requests.get falso: el código depende de las cabeceras recibidas."""
    seen = []

    def get(url, headers=None, **k):
        seen.append(dict(headers or {}))
        return _Probe(status_for(headers or {}))
    monkeypatch.setattr(requests, "get", get)
    return seen


# ── detectar el archivo atado al navegador ───────────────────────────────

@pytest.mark.real_probe
def test_file_signed_for_chrome_is_agent_bound(monkeypatch):
    seen = _fake_cdn(monkeypatch, lambda h: 206 if "Chrome" in h.get("User-Agent", "") else 400)
    assert stream._agent_bound(_FULL, _HDRS) is True
    assert all(h.get("Range") == "bytes=0-0" for h in seen), "solo un byte"
    assert "Safari" in seen[0]["User-Agent"] and "Chrome" not in seen[0]["User-Agent"], (
        "primero como el reproductor de la app (WKWebView)")
    assert seen[1]["User-Agent"] == _UA, "luego con las cabeceras de la extracción"


@pytest.mark.real_probe
@pytest.mark.parametrize("safari,extraction", [(206, 206), (200, 200),
                                               (400, 400), (403, 403)])
def test_file_that_answers_everyone_alike_is_not_agent_bound(monkeypatch, safari, extraction):
    _fake_cdn(monkeypatch, lambda h: extraction if h.get("User-Agent") == _UA else safari)
    assert stream._agent_bound(_FULL, _HDRS) is False


@pytest.mark.real_probe
def test_agent_bound_check_offline_leaves_the_file_alone(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("sin red")
    monkeypatch.setattr(requests, "get", boom)
    assert stream._agent_bound(_FULL, _HDRS) is False


def test_okru_file_is_marked_to_go_through_the_app(monkeypatch):
    monkeypatch.setattr(stream, "_extract", lambda u: _OKRU)
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)   # sin CORS
    calls = []
    monkeypatch.setattr(stream, "_agent_bound",
                        lambda u, h: calls.append((u, h)) or True)
    r = stream.resolve(_PAGE)
    assert r["best_url"] == _FULL and r["is_hls"] is False
    assert r["proxy"] is True
    assert calls == [(_FULL, _HDRS)]
    assert stream.upstream(_PAGE) == (_FULL, _HDRS)


def test_refreshing_a_failed_link_extracts_again_despite_the_cache(monkeypatch):
    """Si la URL guardada deja de valer, la caché de 4 min de resolve() tiene
    esa misma URL: refrescar tiene que volver a extraer."""
    calls = []
    monkeypatch.setattr(stream, "_extract", lambda u: calls.append(u) or _OKRU)
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)
    stream.upstream(_PAGE)
    stream.upstream(_PAGE)
    assert len(calls) == 1, "se reusa la que funciona"
    stream.upstream(_PAGE, fresh=True)
    assert len(calls) == 2


def test_ordinary_file_is_played_straight_from_the_site(monkeypatch):
    monkeypatch.setattr(stream, "_extract", lambda u: _OKRU)
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)
    r = stream.resolve(_PAGE)
    assert r["proxy"] is False


def test_hls_is_not_probed_for_the_agent(monkeypatch):
    monkeypatch.setattr(stream, "_extract", lambda u: _OKRU)
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: True)    # con CORS
    monkeypatch.setattr(stream, "_unlabeled_video", lambda info: [])
    monkeypatch.setattr(stream, "_agent_bound",
                        lambda u, h: pytest.fail("el HLS no se sirve por la app"))
    r = stream.resolve(_PAGE)
    assert r["is_hls"] is True and r["proxy"] is False


# ── la app sirve el archivo al reproductor ───────────────────────────────

def _client(tmp_path):
    main.CON = main.db.connect(tmp_path / "t.db")
    return TestClient(main.app)


def _wait(jid):
    t0 = time.time()
    while time.time() - t0 < 10:
        j = main.jobs.get(jid)
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.05)
    raise TimeoutError


def _session(c, monkeypatch, proxy):
    res = {"title": "Dans Paris", "duration": 5383.0,
           "formats": [{"height": 0, "label": "MP4", "url": _FULL}],
           "best_url": _FULL, "best_height": 0, "is_hls": False,
           "is_audio": False, "subs_url": "", "subs_auto": False,
           "proxy": proxy, "headers": _HDRS}
    monkeypatch.setattr(stream, "resolve", lambda u: res)
    j = _wait(c.post("/api/sessions/stream", json={"url": _PAGE}).json()["job_id"])
    assert j["status"] == "done", j.get("message")
    return j["result"]["session_id"]


def test_player_is_pointed_at_the_app_for_agent_bound_files(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True)
    u = c.get(f"/api/sessions/{sid}/stream-url").json()
    assert u["url"] == f"/api/sessions/{sid}/media?height=0"
    assert u["is_hls"] is False


def test_player_gets_the_site_url_for_ordinary_files(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=False)
    assert c.get(f"/api/sessions/{sid}/stream-url").json()["url"] == _FULL


def _site(monkeypatch, get):
    """El sitio de origen, visto por la sesión HTTP con que la app lo pide."""
    monkeypatch.setattr(main, "_http", lambda: SimpleNamespace(get=get))


class _Upstream:
    def __init__(self, status, body=b"", headers=None):
        self.status_code = status
        self.body = body
        self.headers = headers or {}
        self.closed = False

    def iter_content(self, n):
        yield self.body

    def close(self):
        self.closed = True


def test_media_is_fetched_with_the_extraction_headers_and_the_range(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True)
    sent = []

    def get(url, headers=None, **k):
        sent.append((url, dict(headers or {})))
        return _Upstream(206, b"\x00\x01", {
            "Content-Type": "video/mp4", "Content-Length": "2",
            "Content-Range": "bytes 0-1/2882898126", "Accept-Ranges": "bytes",
            "Set-Cookie": "okcdn=1"})
    _site(monkeypatch, get)
    r = c.get(f"/api/sessions/{sid}/media?height=0", headers={"Range": "bytes=0-1"})
    assert r.status_code == 206
    assert r.content == b"\x00\x01"
    assert r.headers["content-range"] == "bytes 0-1/2882898126"
    assert r.headers["content-type"] == "video/mp4"
    assert r.headers["accept-ranges"] == "bytes"
    assert "set-cookie" not in r.headers, "solo las cabeceras del archivo"
    url, h = sent[0]
    assert url == _FULL
    assert h["User-Agent"] == _UA and h["Range"] == "bytes=0-1"
    assert h["Accept-Encoding"] == "identity", "el cuerpo pasa tal cual"


def test_media_refreshes_a_link_that_stopped_working(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True)
    stream._UPSTREAM[(_PAGE, 0)] = ("https://vd433.okcdn.ru/caducada", _HDRS)
    sent = []

    def get(url, headers=None, **k):
        sent.append(url)
        return _Upstream(400 if "caducada" in url else 200, b"ok",
                         {"Content-Type": "video/mp4"})
    _site(monkeypatch, get)
    r = c.get(f"/api/sessions/{sid}/media")
    assert r.status_code == 200 and r.content == b"ok"
    assert sent == ["https://vd433.okcdn.ru/caducada", _FULL]
    assert stream._UPSTREAM[(_PAGE, 0)] == (_FULL, _HDRS), "se recuerda la buena"


def test_media_reuses_the_link_that_works(tmp_path, monkeypatch):
    """Las URL de ok.ru valen 24 h, y volver a extraer a cada salto del vídeo
    hace que ok.ru deje de contestar («Unable to extract player»)."""
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True)
    _site(monkeypatch, lambda url, **k: _Upstream(206, b"x"))
    c.get(f"/api/sessions/{sid}/media")
    monkeypatch.setattr(stream, "resolve", lambda u: pytest.fail("no re-extraer"))
    assert c.get(f"/api/sessions/{sid}/media").status_code == 206


def test_media_says_the_link_is_gone_when_nothing_works(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True)
    _site(monkeypatch, lambda url, **k: _Upstream(403))
    r = c.get(f"/api/sessions/{sid}/media")
    assert r.status_code == 502
    assert r.json()["error_key"] == "err.link_gone"


def test_media_reuses_the_connection_to_the_site():
    """ok.ru está lejos: con una conexión nueva por petición, cada trozo
    tardaba ~1,7 s en empezar; reusándola, ~0,4 s. El reproductor pide el
    vídeo en decenas de trozos: el vídeo tardaba 16 s en arrancar."""
    assert isinstance(main._http(), requests.Session)
    assert main._http() is main._http()


def test_media_is_only_for_stream_sessions(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/sessions/nope/media").status_code == 404


# ── ffmpeg (tarjetas, audio condensado) ──────────────────────────────────

def test_mining_reads_agent_bound_files_with_the_extraction_headers(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True)
    src = main._stream_src(main.db.get_session(main.CON, sid))
    assert src == _FULL
    assert src.headers == _HDRS


def test_mining_reads_ordinary_files_as_before(tmp_path, monkeypatch):
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=False)
    src = main._stream_src(main.db.get_session(main.CON, sid))
    assert src == _FULL
    assert not getattr(src, "headers", None)


def test_library_thumbnail_of_agent_bound_file_uses_the_extraction_headers(tmp_path, monkeypatch):
    """La miniatura de la biblioteca también la saca ffmpeg: sin las cabeceras,
    la tarjeta de la película se quedaba sin imagen."""
    c = _client(tmp_path)
    _session(c, monkeypatch, proxy=True)
    shots = []
    monkeypatch.setattr(main.media, "snapshot", lambda src, ts, out: shots.append(src))
    c.get("/api/sessions")
    assert shots == [_FULL]
    assert shots[0].headers == _HDRS


def test_mining_a_local_file_uses_its_path():
    s = {"source_type": "file", "media_path": "/videos/a.mp4", "page_url": ""}
    assert main._stream_src(s) == "/videos/a.mp4"


@pytest.mark.parametrize("build", [
    lambda src: media.audio_cmd(src, 1.0, 2.0, "o.mp3"),
    lambda src: media.frame_cmd(src, 1.0, "o.jpg"),
    lambda src: media.clip_cmd(src, 1.0, 2.0, "o.gif"),
])
def test_ffmpeg_sends_the_headers_before_the_input(build):
    cmd = build(media.Remote(_FULL, _HDRS))
    i = cmd.index("-i")
    assert cmd[i + 1] == _FULL
    assert cmd[i - 2] == "-headers"
    assert cmd[i - 1] == f"User-Agent: {_UA}\r\nAccept: */*\r\n"


@pytest.mark.parametrize("call", [
    lambda src: media.download_window(src, 1.0, 2.0, "w.mp4"),
    lambda src: media.condensed_audio(src, [(1.0, 2.0)], "c.mp3"),
])
def test_ffmpeg_jobs_send_the_headers_too(monkeypatch, call):
    ran = []
    monkeypatch.setattr(media, "_run", lambda cmd, timeout=0: ran.append(cmd))
    call(media.Remote(_FULL, _HDRS))
    cmd = ran[0]
    assert cmd[cmd.index("-i") - 2] == "-headers"


def test_ffmpeg_without_headers_is_unchanged():
    cmd = media.frame_cmd(_FULL, 1.0, "o.jpg")
    assert "-headers" not in cmd
    assert cmd[cmd.index("-i") + 1] == _FULL
