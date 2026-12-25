"""Where Whisper hears the film of any web page: from what its own player asked for."""
import pytest

from app import webaudio

PAGE = "https://films.example/watch/7"
MASTER = """#EXTM3U
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="English",LANGUAGE="en",DEFAULT=YES,URI="audio/en.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="Français",LANGUAGE="fr-FR",URI="audio/fr.m3u8?k=1,2"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="s",NAME="English",LANGUAGE="en",URI="subs.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=3000000,CODECS="avc1.640028,mp4a.40.2",AUDIO="a"
high.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=500000,CODECS="avc1.640028,mp4a.40.2",AUDIO="a"
low.m3u8
"""
MIXED = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=3000000,CODECS="avc1.640028,mp4a.40.2",RESOLUTION=1920x1080
high.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=90000,CODECS="avc1.640028",RESOLUTION=320x180
mute.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=500000,CODECS="avc1.640028,mp4a.40.2",RESOLUTION=640x360
/v/low.m3u8
#EXT-X-I-FRAME-STREAM-INF:BANDWIDTH=10000,URI="iframes.m3u8"
"""
FILM = "#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\ns0.ts\n#EXT-X-ENDLIST\n"


def _heard(media, texts=None, lang="en", public=lambda u: True):
    texts = texts or {}
    return webaudio.sources(media, PAGE, "UA/1", lang, get=lambda u, h: texts.get(u), public=public)


@pytest.mark.parametrize("lang, want", [
    ("fr", "https://cdn.example/f/audio/fr.m3u8?k=1,2"),
    ("en", "https://cdn.example/f/audio/en.m3u8"),
    ("ca", "https://cdn.example/f/audio/en.m3u8")])       # not dubbed: the default one
def test_the_audio_in_the_language_you_study(lang, want):
    url = "https://cdn.example/f/master.m3u8"
    assert [str(s) for s in _heard([url], {url: MASTER}, lang)] == [want]


def test_with_the_audio_inside_the_lightest_that_sounds():
    url = "https://cdn.example/f/master.m3u8"
    assert [str(s) for s in _heard([url], {url: MIXED})] == ["https://cdn.example/v/low.m3u8"]


def test_the_film_itself_goes_as_it_is_with_the_pages_headers():
    lst, mp4 = "https://cdn.example/film.m3u8?t=1", "https://cdn.example/film.mp4?sig=x"
    got = _heard([lst, mp4], {lst: FILM})
    assert [str(s) for s in got] == [lst, mp4]
    # sites that only serve it to their own player look at these
    assert got[1].headers == {"User-Agent": "UA/1", "Referer": PAGE, "Origin": "https://films.example"}


@pytest.mark.parametrize("key", [
    '#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x",KEYFORMAT="com.apple.streamingkeydelivery"',
    '#EXT-X-SESSION-KEY:METHOD=SAMPLE-AES-CTR,KEYFORMAT="urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed",URI="data:x"',
    '#EXT-X-KEY:METHOD=AES-128,URI="https://x/k",KEYFORMAT="com.microsoft.playready"'])
def test_a_protected_film_is_never_touched(key):
    url, mp4 = "https://cdn.example/f/master.m3u8", "https://cdn.example/film.mp4"
    with pytest.raises(webaudio.Protected):
        _heard([mp4, url], {url: FILM.replace("#EXTINF", key + "\n#EXTINF", 1)})
    # also if only the version it would hear says so
    low = "https://cdn.example/v/low.m3u8"
    with pytest.raises(webaudio.Protected):
        _heard([url], {url: MIXED, low: FILM.replace("#EXTINF", key + "\n#EXTINF", 1)})


def test_a_dash_list():
    url = "https://cdn.example/d/film.mpd"
    mpd = """<?xml version="1.0"?><MPD xmlns="urn:mpeg:dash:schema:mpd:2011"><Period>
      <AdaptationSet mimeType="video/mp4"><Representation id="v" bandwidth="9"><BaseURL>v.mp4</BaseURL></Representation></AdaptationSet>
      <AdaptationSet contentType="audio" lang="es"><Representation id="a" bandwidth="5"><BaseURL>es.m4a</BaseURL></Representation></AdaptationSet>
      <AdaptationSet contentType="audio" lang="en"><Representation id="a" bandwidth="9"><BaseURL>en-hi.m4a</BaseURL></Representation>
        <Representation id="b" bandwidth="5"><BaseURL>en.m4a</BaseURL></Representation></AdaptationSet></Period></MPD>"""
    assert [str(s) for s in _heard([url], {url: mpd})] == ["https://cdn.example/d/en.m4a"]
    with pytest.raises(webaudio.Protected):
        _heard([url], {url: mpd.replace('lang="en">', 'lang="en"><ContentProtection schemeIdUri="urn:x"/>')})
    assert _heard([url], {url: mpd.replace("BaseURL", "Other")}) == []      # in pieces: yt-dlp's turn
    bomb = '<!DOCTYPE x [<!ENTITY a "aaaa">]>' + mpd[mpd.index("<MPD"):]
    assert _heard([url], {url: bomb}) == []


def test_addresses_a_page_must_not_bring():
    """A page chooses these: nothing of this computer or its network, nor files."""
    public = lambda u: "192.168" not in u                    # noqa: E731
    bad = ["file:///etc/passwd", "ftp://x/y.mp4", "http://192.168.1.1/film.mp4", "https://cdn.example/a\r\nX: y.mp4", "", None]
    assert _heard(bad, public=public) == []
    # nor through a list
    url = "https://cdn.example/f/master.m3u8"
    assert _heard([url], {url: MIXED.replace("/v/low", "http://192.168.1.1/low").replace("high.m3u8", "file:///x")}, public=public) == []
    assert _heard([url], {url: FILM.replace("s0.ts", "http://192.168.1.1/s0.ts")}, public=public) == []


def test_the_address_of_the_page_cannot_carry_headers_of_its_own():
    [one] = webaudio.sources(["https://cdn.example/a.mp4"], "https://x.example/\r\nCookie: a=b", "UA", "en",
                             public=lambda u: True, get=lambda u, h: "")
    assert "Cookie" not in str(one.headers)


def test_a_redirect_does_not_get_around_it():
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            to = {"/a": "/b", "/x": "http://192.168.1.1/"}.get(self.path)
            self.send_response(302 if to else 200)
            if to:
                self.send_header("Location", to)
            self.end_headers()
            if not to:
                self.wfile.write(b"#EXTM3U")

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    try:
        assert webaudio._get(base + "/a", {}, lambda u: True) == "#EXTM3U"
        assert webaudio._get(base + "/x", {}, lambda u: "192.168" not in u) is None
    finally:
        srv.shutdown()


def test_a_list_that_cannot_be_read_leaves_the_others():
    a, b = "https://cdn.example/a.m3u8", "https://cdn.example/b.mp4"
    assert [str(s) for s in _heard([a, b])] == [b]
    assert [str(s) for s in _heard([a, b], {a: "<html>no</html>"})] == [b]
    assert len(_heard([f"https://cdn.example/{i}.mp4" for i in range(30)])) == 6
