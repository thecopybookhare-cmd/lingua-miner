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


# ---------- films in pieces ----------

MPD = """<?xml version="1.0"?><MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT0H0M50.5S"><BaseURL>d/</BaseURL><Period>
  <AdaptationSet mimeType="video/mp4"><SegmentTemplate media="v$Number$.m4s" duration="1"/><Representation id="v" bandwidth="1"/></AdaptationSet>
  <AdaptationSet contentType="audio" lang="en"><Accessibility schemeIdUri="urn:tva:metadata:cs:AudioPurposeCS:2007" value="1"/><SegmentTemplate media="x$Number$.m4s" duration="1"/><Representation id="ad" bandwidth="1"/></AdaptationSet>
  <AdaptationSet mimeType="audio/mp4" lang="en-GB">BODY</AdaptationSet></Period></MPD>"""
NUMBERED = """<SegmentTemplate timescale="1000" duration="10000" startNumber="5" initialization="$RepresentationID$/init.mp4" media="$RepresentationID$/$Bandwidth$-$Number%03d$.m4s"/>
  <Representation id="hi" bandwidth="96000"/><Representation id="lo" bandwidth="48000"/>"""
TIMELINE = """<Representation id="a" bandwidth="48000"><SegmentTemplate timescale="10" initialization="init.mp4" media="t$Time$.m4s" presentationTimeOffset="1000">
  <SegmentTimeline><S t="1000" d="100" r="1"/><S d="50"/><S t="1300" d="200" r="-1"/></SegmentTimeline></SegmentTemplate></Representation>"""
LISTED = """<Representation id="a" bandwidth="48000"><SegmentList timescale="1" duration="25"><Initialization sourceURL="all.mp4" range="0-99"/>
  <SegmentURL media="all.mp4" mediaRange="100-499"/><SegmentURL media="all.mp4" mediaRange="500-900"/></SegmentList></Representation>"""


def _pieces(body, **kw):
    url = "https://cdn.example/f/film.mpd"
    return _heard([url], {url: MPD.replace("BODY", body)}, **kw)


@pytest.mark.parametrize("body, first, pieces", [
    (NUMBERED, ("lo/init.mp4", None), [(f"lo/48000-{n:03}.m4s", None, (n - 5) * 10.0, 10.0) for n in range(5, 11)]),
    (TIMELINE, ("init.mp4", None), [("t1000.m4s", None, 0.0, 10.0), ("t1100.m4s", None, 10.0, 10.0), ("t1200.m4s", None, 20.0, 5.0),
                                    ("t1300.m4s", None, 30.0, 20.0), ("t1500.m4s", None, 50.0, 20.0)]),
    (LISTED, ("all.mp4", "0-99"), [("all.mp4", "100-499", 0.0, 25.0), ("all.mp4", "500-900", 25.0, 25.0)]),
])
def test_a_dash_film_in_pieces(body, first, pieces):
    [one] = _pieces(body)
    base = "https://cdn.example/f/d/"
    assert one.first == (base + first[0], first[1])
    assert one.pieces == [(base + u, r, a, n) for u, r, a, n in pieces]


def test_a_dash_film_that_cannot_be_followed_is_left_to_ytdlp():
    url = "https://cdn.example/f/film.mpd"
    for change in [lambda x: x.replace('type="static"', 'type="dynamic"'),                      # live
                   lambda x: x.replace("</Period>", '</Period><Period id="2"></Period>'),       # with ads in between
                   lambda x: x.replace('duration="10000"', 'duration="0"'),
                   lambda x: x.replace('duration="10000"', 'duration="1"')]:                    # 50,500 pieces
        assert _heard([url], {url: change(MPD.replace("BODY", NUMBERED))}) == []
    assert _pieces(NUMBERED, public=lambda u: "/lo/" not in u) == [], "each piece is looked at"
    with pytest.raises(webaudio.Protected):
        _pieces(NUMBERED + "<ContentProtection/>")


def test_an_hls_film_is_also_followed_by_hand():
    """ffmpeg refuses the pieces whose name doesn't end like a film's."""
    url = "https://cdn.example/f/film.m3u8"
    text = """#EXTM3U
#EXT-X-MAP:URI="init",BYTERANGE="50@0"
#EXTINF:6.0,
#EXT-X-BYTERANGE:100@50
all
#EXTINF:4.5,title
#EXT-X-BYTERANGE:200
all
#EXTINF:3,
https://other.example/last?x=1
#EXT-X-ENDLIST
"""
    ours, by_hand = _heard([url], {url: text})
    assert str(ours) == url and not hasattr(ours, "pieces")
    base = "https://cdn.example/f/"
    assert by_hand.first == (base + "init", "0-49")
    assert by_hand.pieces == [(base + "all", "50-149", 0.0, 6.0), (base + "all", "150-349", 6.0, 4.5), ("https://other.example/last?x=1", None, 10.5, 3.0)]
    # with a key, or two different beginnings, only ffmpeg
    key = '#EXT-X-KEY:METHOD=AES-128,URI="k"\n#EXTINF:6.0,'
    assert len(_heard([url], {url: text.replace("#EXTINF:6.0,", key)})) == 1
    assert len(_heard([url], {url: text.replace("#EXTINF:3,", '#EXT-X-MAP:URI="another"\n#EXTINF:3,')})) == 1
    assert len(_heard([url], {url: text.replace("#EXT-X-ENDLIST\n", "")})) == 1, "live"


def test_the_description_for_the_blind_is_not_the_film():
    url = "https://cdn.example/f/master.m3u8"
    text = MIXED.replace("#EXT-X-STREAM-INF", """#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="AD",LANGUAGE="en",DEFAULT=YES,CHARACTERISTICS="public.accessibility.describes-video",URI="described.m3u8"
#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="English",LANGUAGE="en",URI="english.m3u8"
#EXT-X-STREAM-INF""", 1)
    assert "english.m3u8" in str(_heard([url], {url: text})[0])


class Site:
    """Gives each address its own bytes, and notes what it was asked."""
    def __init__(self, monkeypatch, status=200):
        self.asked = []

        def stream(url, headers, public, session):
            self.asked.append((url.rsplit("/", 1)[-1], headers.get("Range")))
            if status != 200:
                raise OSError(f"{status} {url}")
            yield url.rsplit("/", 1)[-1].encode() + b";"
        monkeypatch.setattr(webaudio, "_bytes", stream)


def test_only_the_pieces_of_the_stretch_are_asked_for(monkeypatch, tmp_path):
    site = Site(monkeypatch)
    [one] = _pieces(NUMBERED)
    out = tmp_path / "part"
    assert one.save(out, 22.0, 10.0) == 20.0, "where the file starts"
    assert out.read_bytes() == b"init.mp4;48000-007.m4s;48000-008.m4s;"
    assert one.save(out, 0.0, 0.0) == 0.0 and out.read_bytes().count(b";") == 7, "everything"
    assert one.save(out, 49.0, 30.0) == 40.0 and out.read_bytes() == b"init.mp4;48000-009.m4s;48000-010.m4s;"
    with pytest.raises(OSError):
        one.save(out, 500.0, 10.0)
    [one] = _pieces(LISTED)
    site.asked.clear()
    one.save(out, 26.0, 5.0)
    assert site.asked == [("all.mp4", "bytes=0-99"), ("all.mp4", "bytes=500-900")]


def test_the_stretch_is_cut_from_the_pieces(monkeypatch, tmp_path):
    from app import media
    seen = {}

    class Part(str):
        def save(self, out, start, length):
            out.write_bytes(b"x")
            seen["part"] = out
            return 20.0

    class P:
        returncode, stdout = 0, []

        def __init__(self, cmd, **k):
            seen["cmd"] = cmd

        def communicate(self):
            return "", ""

        def wait(self):
            return 0

        def kill(self):
            pass
        stderr = __import__("io").StringIO("")
    monkeypatch.setattr(media.subprocess, "Popen", P)
    media.extract_audio(Part("film"), str(tmp_path / "w.wav"), start=22.5, length=10.0)
    cmd = seen["cmd"]
    assert cmd[cmd.index("-ss") + 1] == "2.500" and cmd[cmd.index("-t") + 1] == "10.000"
    assert cmd[cmd.index("-i") + 1] == str(seen["part"]) and not seen["part"].exists()


def test_a_piece_that_does_not_come_leaves_nothing_behind(monkeypatch, tmp_path):
    from app import media
    Site(monkeypatch, status=403)
    [one] = _pieces(NUMBERED)
    (tmp_path / "w").mkdir()
    with pytest.raises(OSError):
        media.extract_audio(one, str(tmp_path / "w" / "w.wav"), start=0.0, length=10.0)
    assert list((tmp_path / "w").iterdir()) == []
