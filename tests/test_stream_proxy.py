"""Streams that the CDN only serves to the browser they were extracted with (ok.ru).

Measured on 14 Dec with an ok.ru film: yt-dlp gets six mp4s with no height or
codecs, signed for the extraction browser (srcAg=CHROME in the URL), and an HLS
without a CORS header. With Chrome's User-Agent the mp4 gives 206; with
Safari's, 400. The app's player on macOS is Safari (WKWebView) and ffmpeg
identifies itself as "Lavf": the session opened and the video stayed black at
0:00, with no error. Now the app requests the file on its behalf.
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

# What yt-dlp returns for ok.ru (trimmed)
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
    """Fake requests.get: the code depends on the headers received."""
    seen = []

    def get(url, headers=None, **k):
        seen.append(dict(headers or {}))
        return _Probe(status_for(headers or {}))
    monkeypatch.setattr(requests, "get", get)
    return seen


# ── detecting the file tied to the browser ───────────────────────────────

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
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)   # without CORS
    calls = []
    monkeypatch.setattr(stream, "_agent_bound",
                        lambda u, h: calls.append((u, h)) or True)
    r = stream.resolve(_PAGE)
    assert r["best_url"] == _FULL and r["is_hls"] is False
    assert r["proxy"] is True
    assert calls == [(_FULL, _HDRS)]
    assert stream.upstream(_PAGE) == (_FULL, _HDRS)


def test_refreshing_a_failed_link_extracts_again_despite_the_cache(monkeypatch):
    """If the saved URL stops working, resolve()'s 4 min cache has that same URL:
    refreshing has to extract again."""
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
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: True)    # with CORS
    monkeypatch.setattr(stream, "_unlabeled_video", lambda info: [])
    monkeypatch.setattr(stream, "_agent_bound",
                        lambda u, h: pytest.fail("el HLS no se sirve por la app"))
    r = stream.resolve(_PAGE)
    assert r["is_hls"] is True and r["proxy"] is False


# ── the app serves the file to the player ────────────────────────────────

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


def _session(c, monkeypatch, proxy, formats=None, listen=None):
    res = {"title": "Dans Paris", "duration": 5383.0,
           "formats": formats or [{"height": 0, "label": "MP4", "url": _FULL}],
           "best_url": _FULL, "best_height": 0, "is_hls": False,
           "is_audio": False, "subs_url": "", "subs_auto": False,
           "proxy": proxy, "headers": _HDRS, "listen": listen}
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
    """The origin site, as seen by the HTTP session the app requests it with."""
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
    """ok.ru URLs are valid for 24 h, and extracting again on every seek in the
    video makes ok.ru stop answering («Unable to extract player»)."""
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
    """ok.ru is far away: with a new connection per request, each chunk took ~1.7 s
    to start; reusing it, ~0.4 s. The player requests the video in dozens of
    chunks: the video took 16 s to start."""
    assert isinstance(main._http(), requests.Session)
    assert main._http() is main._http()


def test_media_is_only_for_stream_sessions(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/sessions/nope/media").status_code == 404


# ── ffmpeg (cards, condensed audio) ──────────────────────────────────────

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
    """ffmpeg also takes the library thumbnail: without the headers, the film's card
    was left with no picture."""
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


def test_listen_cmd_cuts_a_window_around_the_input():
    cmd = media.listen_cmd(media.Remote(_FULL, _HDRS), "o.wav", start=1800, length=315)
    assert cmd[cmd.index("-ss") + 1] == "1800.000"
    assert cmd.index("-ss") < cmd.index("-headers") < cmd.index("-i")
    assert cmd[cmd.index("-t") + 1] == "315.000"
    assert cmd.index("-i") < cmd.index("-t") < cmd.index("-vn")
    plain = media.listen_cmd(_FULL, "o.wav")
    assert "-ss" not in plain and "-t" not in plain


@pytest.mark.parametrize("build", [
    lambda src: media.audio_cmd(src, 1.0, 2.0, "o.mp3"),
    lambda src: media.frame_cmd(src, 1.0, "o.jpg"),
    lambda src: media.clip_cmd(src, 1.0, 2.0, "o.gif"),
    lambda src: media.listen_cmd(src, "o.wav"),
    lambda src: media.listen_cmd(src, "o.wav", start=1800, length=315),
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


# ── which version of ok.ru is which ──────────────────────────────────────

_MOBILE = "https://vd433.okcdn.ru/?id=7&type=4&srcAg=CHROME"
_LOWEST = "https://vd433.okcdn.ru/?id=7&type=0&srcAg=CHROME"


def _okru_with_hls_twins():
    """As yt-dlp really gives it (14 Dec): the mp4s carry no height, but each one
    has the same `quality` as its HLS version, which does carry it."""
    def mp4(fid, q, url):
        return {"format_id": fid, "protocol": "https", "ext": "mp4",
                "quality": q, "url": url, "http_headers": _HDRS}

    def hls(h, q):
        return {"format_id": f"hls-{h}", "protocol": "m3u8_native", "ext": "mp4",
                "height": h, "quality": q, "url": f"https://vd433.okcdn.ru/{h}.m3u8",
                "manifest_url": "https://vd433.okcdn.ru/master.m3u8",
                "http_headers": _HDRS}
    return {"title": "Dans Paris", "duration": 5383.0, "http_headers": _HDRS,
            "formats": [mp4("mobile", 0, _MOBILE), hls(144, 0),
                        mp4("lowest", 1, _LOWEST), hls(240, 1),
                        mp4("full", 5, _FULL), hls(1080, 5)]}


def test_okru_files_take_the_height_of_their_hls_twin(monkeypatch):
    monkeypatch.setattr(stream, "_extract", lambda u: _okru_with_hls_twins())
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)
    r = stream.resolve(_PAGE)
    assert [(f["height"], f["url"]) for f in r["formats"]] == [
        (144, _MOBILE), (240, _LOWEST), (1080, _FULL)]
    assert [f["label"] for f in r["formats"]] == ["144p", "240p", "1080p"]
    assert r["best_url"] == _FULL and r["best_height"] == 1080


def test_whisper_listens_to_okru_through_its_hls(monkeypatch):
    """The ok.ru mp4 arrives at playback speed after the first 25 MB: a film's audio
    took an hour. The HLS, which its own web player requests in chunks, arrived
    at 11× real time (measured 14 Dec)."""
    monkeypatch.setattr(stream, "_extract", lambda u: _okru_with_hls_twins())
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)
    r = stream.resolve(_PAGE)
    assert r["listen"] == {"url": "https://vd433.okcdn.ru/240.m3u8", "headers": _HDRS}


@pytest.mark.parametrize("strip", ["hls", "audio"])
def test_no_hls_with_audio_means_nothing_to_listen_to_there(monkeypatch, strip):
    info = _okru_with_hls_twins()
    if strip == "hls":
        info["formats"] = [f for f in info["formats"] if "m3u8" not in f["protocol"]]
    else:                                   # HLS video with the audio apart
        for f in info["formats"]:
            if "m3u8" in f["protocol"]:
                f["acodec"] = "none"
    monkeypatch.setattr(stream, "_extract", lambda u: info)
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)
    assert stream.resolve(_PAGE)["listen"] is None


def test_bare_files_without_a_twin_keep_only_the_best(monkeypatch):
    """RTVE outside its area: mp4 with no height and no HLS alongside. As before."""
    info = _okru_with_hls_twins()
    info["formats"] = [f for f in info["formats"] if "m3u8" not in f["protocol"]]
    monkeypatch.setattr(stream, "_extract", lambda u: info)
    r = stream.resolve(_PAGE)
    assert [(f["height"], f["url"]) for f in r["formats"]] == [(0, _FULL)]


@pytest.mark.parametrize("heights,expected", [
    ([144, 240, 1080], 240),     # 144p: audio at 32 kbps, Whisper was losing words
    ([360, 720], 360),
    ([144], 144),
    ([0], 0),                     # no heights (podcast, RTVE outside its area)
])
def test_whisper_listens_to_the_lightest_version_with_decent_audio(monkeypatch, heights, expected):
    fmts = [{"height": h, "label": f"{h}p", "url": f"https://x/{h}"} for h in heights]
    monkeypatch.setattr(stream, "resolve", lambda u: {"formats": fmts})
    assert stream.listen_height(_PAGE) == expected


# ── Whisper on a stream ──────────────────────────────────────────────────

_THREE = [{"height": 144, "label": "144p", "url": _MOBILE},
          {"height": 240, "label": "240p", "url": _LOWEST},
          {"height": 1080, "label": "1080p", "url": _FULL}]


def _transcribe(c, sid):
    return _wait(c.post(f"/api/sessions/{sid}/transcribe",
                        json={"model": "small"}).json()["job_id"])


def _extract_fake(fetched, fail=lambda src: False):
    """Faked extract_audio: records where from and which stretch is requested."""
    import subprocess
    from pathlib import Path

    def extract(src, out, duration=0, progress=None, timeout=3600,
                start=0.0, length=0.0, stop=None):
        fetched.append((src, start, length))
        Path(out).write_bytes(b"RIFF")
        if fail(src):
            raise subprocess.CalledProcessError(1, "ffmpeg")
    return extract


def test_whisper_hears_a_stream_through_a_local_copy_of_its_audio(tmp_path, monkeypatch):
    """Whisper opened the URL saved at import time, without headers: ok.ru answered
    400 and the job failed after 4 s. Now the app first downloads the audio of
    the light version, with the headers, and Whisper reads that file
    (one per window, deleted when it is done with it)."""
    from pathlib import Path

    from app import transcribe as T
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True, formats=_THREE)
    fetched, heard = [], []

    def whisper(model, path, offset, language=None, on_seg=None):
        heard.append((path, Path(path).is_file()))
        return [{"start": offset + 1.0, "end": offset + 2.0, "text": "Bonjour",
                 "words": [], "tokens": []}]
    monkeypatch.setattr(main.media, "extract_audio", _extract_fake(fetched))
    monkeypatch.setattr(T, "transcribe_window", whisper)
    monkeypatch.setattr(T, "_model", lambda *a, **k: None)
    j = _transcribe(c, sid)
    assert j["status"] == "done", j.get("message")
    assert {f[0] for f in fetched} == {_LOWEST}, "la versión de 240p, no la de 1080p"
    assert fetched[0][0].headers == _HDRS
    assert len(fetched) == len(heard) > 1, "una descarga y una escucha por ventana"
    assert all(existed and not path.startswith("http") for path, existed in heard)
    assert not any(Path(path).exists() for path, _ in heard), "el audio temporal se borra"
    s = main.db.get_session(main.CON, sid)
    assert s["srt_source"] == "whisper"


_HLS240 = "https://vd433.okcdn.ru/240.m3u8"


def test_whisper_fetches_the_audio_from_the_hls_when_there_is_one(tmp_path, monkeypatch):
    from app import transcribe as T
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True, formats=_THREE,
                   listen={"url": _HLS240, "headers": _HDRS})
    fetched = []
    monkeypatch.setattr(main.media, "extract_audio", _extract_fake(fetched))
    monkeypatch.setattr(T, "transcribe_window", lambda *a, **k: [])
    monkeypatch.setattr(T, "_model", lambda *a, **k: None)
    assert _transcribe(c, sid)["status"] == "done"
    assert {f[0] for f in fetched} == {_HLS240} and fetched[0][0].headers == _HDRS
    assert fetched[0][1:] == (0.0, 315.0) and fetched[1][1] == 300.0


def test_whisper_falls_back_to_the_file_if_the_hls_fails(tmp_path, monkeypatch):
    from app import transcribe as T
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True, formats=_THREE,
                   listen={"url": _HLS240, "headers": _HDRS})
    fetched = []
    monkeypatch.setattr(main.media, "extract_audio",
                        _extract_fake(fetched, fail=lambda src: src == _HLS240))
    monkeypatch.setattr(T, "transcribe_window", lambda *a, **k: [])
    monkeypatch.setattr(T, "_model", lambda *a, **k: None)
    assert _transcribe(c, sid)["status"] == "done"
    assert [f[0] for f in fetched[:2]] == [_HLS240, _LOWEST]
    assert {f[0] for f in fetched[2:]} == {_LOWEST}, "la que funcionó se queda"


def test_whisper_cuts_windows_from_a_local_file_itself(tmp_path, monkeypatch):
    from app import transcribe as T
    c = _client(tmp_path)
    sid = main.db.create_session(
        main.CON, language="fr", title="local", source_type="file",
        media_path="/videos/a.mp4", srt_source="", model_size="-",
        duration_secs=10, transcript_json="[]")
    fetched = []
    monkeypatch.setattr(main.media, "extract_audio", _extract_fake(fetched))
    monkeypatch.setattr(main.stream, "resolve",
                        lambda u: pytest.fail("un archivo local no se resuelve"))
    heard = []
    monkeypatch.setattr(T, "transcribe_window",
                        lambda model, path, offset, language=None, on_seg=None: heard.append(offset) or [])
    monkeypatch.setattr(T, "_model", lambda *a, **k: None)
    assert _transcribe(c, sid)["status"] == "done"
    assert fetched == [("/videos/a.mp4", 0.0, 10.0)] and heard == [0.0]


def test_whisper_says_when_the_audio_could_not_be_fetched(tmp_path, monkeypatch):
    import os

    from app import transcribe as T
    c = _client(tmp_path)
    sid = _session(c, monkeypatch, proxy=True, formats=_THREE,
                   listen={"url": _HLS240, "headers": _HDRS})
    outs = []

    def extract(src, out, duration=0, progress=None, timeout=3600,
                start=0.0, length=0.0, stop=None):
        import subprocess
        outs.append(out)
        open(out, "wb").write(b"medio")
        raise subprocess.CalledProcessError(1, "ffmpeg")
    monkeypatch.setattr(main.media, "extract_audio", extract)
    monkeypatch.setattr(T, "transcribe_window", lambda *a, **k: pytest.fail("no hay audio"))
    monkeypatch.setattr(T, "_model", lambda *a, **k: None)
    j = _transcribe(c, sid)
    assert j["status"] == "error" and j["key"] == "err.audio_fetch"
    assert len(outs) == 4, "el HLS y el archivo, y otra vez con la URL de nuevo"
    assert not any(os.path.exists(o) for o in outs), "no queda el audio a medias"


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="no ffmpeg")
def test_extract_audio_makes_a_16k_mono_wav_and_reports_progress(tmp_path):
    import json
    import subprocess
    src = tmp_path / "a.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=3", "-ac", "2", str(src)], check=True)
    seen = []
    media.extract_audio(str(src), str(tmp_path / "o.wav"), duration=3.0,
                        progress=seen.append)
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels",
         "-of", "json", str(tmp_path / "o.wav")], capture_output=True, text=True, encoding="utf-8").stdout)
    assert probe["streams"][0] == {"sample_rate": "16000", "channels": 1}
    assert seen and seen[-1] == 1.0
    assert seen == sorted(seen) and all(0 <= p <= 1 for p in seen)


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="no ffmpeg")
def test_extract_audio_cuts_a_window(tmp_path):
    import json
    import subprocess
    src = tmp_path / "a.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=10", "-ac", "2", str(src)], check=True)
    media.extract_audio(str(src), str(tmp_path / "o.wav"), duration=3.0,
                        start=2.0, length=3.0)
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels:format=duration",
         "-of", "json", str(tmp_path / "o.wav")], capture_output=True, text=True, encoding="utf-8").stdout)
    assert probe["streams"][0] == {"sample_rate": "16000", "channels": 1}
    assert abs(float(probe["format"]["duration"]) - 3.0) <= 0.05
