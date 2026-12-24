"""yt-dlp with Deno, and "Watch online" without silent sessions stuck at 0:00."""
import sys
import types

import pytest
import requests
import yt_dlp

from app import stream, youtube, ytdlp


def _fake_deno(monkeypatch, path):
    mod = types.ModuleType("deno")
    mod.find_deno_bin = lambda: path
    monkeypatch.setitem(sys.modules, "deno", mod)


def test_deno_from_the_pypi_package(monkeypatch):
    _fake_deno(monkeypatch, "/venv/bin/deno")
    assert ytdlp.deno_path() == "/venv/bin/deno"
    assert ytdlp.base_opts()["js_runtimes"] == {"deno": {"path": "/venv/bin/deno"}}


def test_without_deno_it_says_so(monkeypatch):
    monkeypatch.setitem(sys.modules, "deno", None)        # import deno -> ImportError
    monkeypatch.setattr(ytdlp.shutil, "which", lambda _: None)
    monkeypatch.setattr(ytdlp.failures, "_SEEN", {})
    assert "js_runtimes" not in ytdlp.base_opts()
    assert "ytdlp-no-js" in ytdlp.failures._SEEN          # visible in the app, not just in the log


def test_youtube_client_is_not_forced():
    # Forcing "web" (issue #9) ended in "No video formats found" for every video:
    # yt-dlp chooses the clients
    assert "extractor_args" not in ytdlp.base_opts()


class _Captured(Exception):
    pass


def _capture_ytdl_opts(monkeypatch):
    seen = {}

    class Fake:
        def __init__(self, opts):
            seen.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, *a, **k):
            raise _Captured

    monkeypatch.setattr(yt_dlp, "YoutubeDL", Fake)
    return seen


def test_watch_online_gives_ytdlp_deno(monkeypatch):
    _fake_deno(monkeypatch, "/venv/bin/deno")
    seen = _capture_ytdl_opts(monkeypatch)
    with pytest.raises(_Captured):
        stream._extract("https://www.youtube.com/watch?v=x")
    assert seen["js_runtimes"] == {"deno": {"path": "/venv/bin/deno"}}


def test_download_gives_ytdlp_deno(monkeypatch):
    _fake_deno(monkeypatch, "/venv/bin/deno")
    seen = _capture_ytdl_opts(monkeypatch)
    with pytest.raises(_Captured):
        youtube.download("job", "https://www.youtube.com/watch?v=x")
    assert seen["js_runtimes"] == {"deno": {"path": "/venv/bin/deno"}}


class _Resp:
    def __init__(self, acao):
        self.ok = True
        self.headers = {"Access-Control-Allow-Origin": acao} if acao else {}

    def close(self):
        pass


@pytest.mark.parametrize("acao,ok", [
    ("*", True),
    ("http://localhost:8977", True),
    (None, False),                          # YouTube: 200, but without CORS
    ("https://www.youtube.com", False),
])
def test_hls_needs_cors_for_the_browser(monkeypatch, acao, ok):
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(acao))
    assert stream._browser_can_load("https://x/master.m3u8") is ok


def test_unreachable_hls_is_not_offered(monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("x")
    monkeypatch.setattr(requests, "get", boom)
    assert stream._browser_can_load("https://x/master.m3u8") is False


def test_youtube_hls_without_cors_sends_to_download(monkeypatch):
    # Without Deno, YouTube doesn't give format 18 and only its HLS is left, which
    # the browser can't load. Before, the session opened and stayed at 0:00.
    stream._CACHE.clear()
    info = {"title": "Rick", "duration": 213, "formats": [
        {"protocol": "m3u8_native", "height": 2160, "vcodec": "avc1", "acodec": "mp4a",
         "url": "https://manifest.googlevideo.com/v.m3u8",
         "manifest_url": "https://manifest.googlevideo.com/master.m3u8"},
        {"protocol": "https", "height": 1080, "vcodec": "vp9", "acodec": "none",
         "format_note": "1080p", "url": "https://rr/dash-video"}]}
    monkeypatch.setattr(stream, "_extract", lambda u: info)
    monkeypatch.setattr(stream, "_browser_can_load", lambda u: False)
    assert stream.resolve("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == \
        {"needs_download": True, "title": "Rick"}
    stream._CACHE.clear()


# ---------- YouTube client chain ----------
# Measured on 13 Nov 2026: from GitHub (USA) the default clients give 403 and
# "web" works; from Munich (PR #16) it is the reverse. Neither works as fixed.

def test_only_youtube_gets_several_attempts():
    assert ytdlp.youtube_attempts("https://www.rtve.es/play/videos/x/1/") == [None]
    assert ytdlp.youtube_attempts("https://www.youtube.com/watch?v=x") == [
        None, {"youtube": {"player_client": ["tv_simply"]}},
        {"youtube": {"player_client": ["web"]}}]
    assert len(ytdlp.youtube_attempts("https://youtu.be/x")) == 3
    assert ytdlp.youtube_attempts("https://notyoutube.com/x") == [None]


def test_the_client_that_worked_goes_first_next_time():
    web = {"youtube": {"player_client": ["web"]}}
    ytdlp.youtube_worked(web)
    assert ytdlp.youtube_attempts("https://www.youtube.com/watch?v=y")[0] == web
    assert len(ytdlp.youtube_attempts("https://www.youtube.com/watch?v=y")) == 3


_OK = {"title": "v", "duration": 9, "formats": [
    {"format_id": "18", "protocol": "https", "ext": "mp4", "height": 360,
     "vcodec": "avc1", "acodec": "mp4a", "url": "https://gv/ok.mp4"}]}


def test_watch_online_survives_a_client_that_cannot_extract(monkeypatch):
    """The Munich case: the first client raises "No video formats found"."""
    import yt_dlp
    stream._CACHE.clear()
    calls = []

    def fake(u, extractor_args=None):
        calls.append(extractor_args)
        if extractor_args is None:
            raise yt_dlp.utils.DownloadError("ERROR: [youtube] x: No video formats found!")
        return _OK
    monkeypatch.setattr(stream, "_extract", fake)
    r = stream.resolve("https://www.youtube.com/watch?v=x")
    assert r["best_url"] == "https://gv/ok.mp4"
    assert calls == [None, {"youtube": {"player_client": ["tv_simply"]}}]
    stream._CACHE.clear()
    calls.clear()
    stream.resolve("https://www.youtube.com/watch?v=z")
    assert calls == [{"youtube": {"player_client": ["tv_simply"]}}], "empieza por el que funcionó"
    stream._CACHE.clear()


def test_other_sites_are_tried_once(monkeypatch):
    stream._CACHE.clear()
    calls = []

    def boom(u):
        calls.append(u)
        raise RuntimeError("x")
    monkeypatch.setattr(stream, "_extract", boom)
    assert stream.resolve("https://www.rtve.es/play/videos/x/1/") == {}
    assert len(calls) == 1


def test_import_retries_youtube_with_the_next_client(monkeypatch, tmp_path):
    """The GitHub case: with the default clients the download gives 403."""
    import yt_dlp

    from app import config
    monkeypatch.setattr(config, "DL_DIR", tmp_path)
    tried = []

    class FakeYDL:
        def __init__(self, opts):
            self.args = opts.get("extractor_args")
            tried.append(self.args)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download):
            if self.args is None:
                raise yt_dlp.utils.DownloadError(
                    "ERROR: unable to download video data: HTTP Error 403: Forbidden")
            return {"title": "Vid", "duration": 5}

        def prepare_filename(self, info):
            return str(tmp_path / "vid.mp4")
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    out = youtube.download("job", "https://www.youtube.com/watch?v=x")
    assert out["title"] == "Vid"
    assert tried == [None, {"youtube": {"player_client": ["tv_simply"]}}]
    assert ytdlp.youtube_attempts("https://youtu.be/q")[0] == tried[-1]
