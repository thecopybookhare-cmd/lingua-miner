"""Where Whisper hears the film of any web page: from what its own player asked for."""
import shutil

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


def _heard(media, texts=None, lang="en", public=lambda u: True, heads=None, **more):
    texts = texts or {}
    return webaudio.sources(media, PAGE, "UA/1", lang, get=lambda u, h: texts.get(u), public=public,
                            head=lambda u, h, part: (heads or {}).get(u, b""), **more)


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
    got = _heard([lst, mp4], {lst: FILM}, via="http://127.0.0.1:5")
    assert [str(s) for s in got] == [lst, mp4]
    # sites that only serve it to their own player look at these. As a browser does:
    # another site isn't told which page it was
    assert got[1].headers == {"User-Agent": "UA/1", "Referer": "https://films.example/", "Origin": "https://films.example"}
    assert _heard(["https://films.example/a.mp4"])[0].headers["Referer"] == PAGE
    assert {s.via for s in got} == {"http://127.0.0.1:5"}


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


def test_a_protected_film_with_its_sound_in_the_clear():
    """The list of the audio doesn't say it: the picture's does."""
    url, low = "https://cdn.example/f/master.m3u8", "https://cdn.example/f/low.m3u8"
    key = '#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x",KEYFORMAT="com.apple.streamingkeydelivery"'
    assert _heard([url], {url: MASTER, low: FILM})
    with pytest.raises(webaudio.Protected):
        _heard([url], {url: MASTER, low: FILM.replace("#EXTINF", key + "\n#EXTINF", 1)})


@pytest.mark.parametrize("mark", [b"pssh", b"enca", b"encv"])
def test_a_file_that_says_inside_that_it_is_protected(mark):
    mp4, lst, init = "https://cdn.example/film.mp4", "https://cdn.example/f/film.m3u8", "https://cdn.example/f/init.mp4"
    with pytest.raises(webaudio.Protected):
        _heard([mp4], heads={mp4: b"\0\0\0\x20ftypmp42\0\0\0\x60" + mark + b"\0"})
    assert _heard([mp4], heads={mp4: b"\0\0\0\x20ftypmp42 title: encantada"}), "a word is not a mark"
    mark = b"\0\0\0\x60" + mark
    text = FILM.replace("#EXTINF", '#EXT-X-MAP:URI="init.mp4"\n#EXTINF', 1)
    assert _heard([lst], {lst: text})
    with pytest.raises(webaudio.Protected):
        _heard([lst], {lst: text}, heads={init: mark})
    with pytest.raises(webaudio.Protected):
        _pieces(NUMBERED, heads={"https://cdn.example/f/d/lo/init.mp4": mark})


# ---------- which of them is the film ----------

def _long(secs, name="s"):
    return "#EXTM3U\n" + "".join(f"#EXTINF:10,\n{name}{i}.ts\n" for i in range(secs // 10)) + "#EXT-X-ENDLIST\n"


def test_the_list_of_an_ad_is_not_the_film():
    ad, film, mp4 = (f"https://cdn.example/{x}" for x in ("ad.m3u8", "film.m3u8", "film.mp4"))
    texts = {ad: _long(20), film: _long(5400)}
    assert [str(s) for s in _heard([ad, film], texts, duration=5410)] == [film]
    assert [str(s) for s in _heard([mp4, ad], texts, duration=5410)] == [mp4]
    assert [str(s) for s in _heard([ad, mp4], texts, duration=5410)] == [mp4], "the only one left"
    assert [str(s) for s in _heard([ad, film], texts)] == [ad, film], "nobody knows how long it is"
    assert _pieces(NUMBERED, duration=5400) == [] and len(_pieces(NUMBERED, duration=50)) == 1


def test_a_version_of_a_list_goes_in_the_place_of_its_list():
    """The page asked for the list, and then for the versions in it, one of them mute."""
    old, url, high = "https://cdn.example/e1/film.m3u8", "https://cdn.example/f/master.m3u8", "https://cdn.example/f/high.m3u8"
    got = _heard([high, url, old], {high: FILM, url: MASTER, old: FILM})
    assert [str(s) for s in got] == ["https://cdn.example/f/audio/en.m3u8", old]
    assert [str(s) for s in _heard([high, url, old], {high: FILM, old: FILM})] == [high, old], "its list didn't answer"


# ---------- lists made to do harm ----------

def test_what_a_list_names_is_looked_at_too():
    public = lambda u: "192.168" not in u                    # noqa: E731
    url = "https://cdn.example/f/film.m3u8"
    for line in ('#EXT-X-KEY:METHOD=AES-128,URI="http://192.168.1.1/k"', '#EXT-X-MAP:URI="http://192.168.1.1/i"'):
        assert _heard([url], {url: FILM.replace("#EXTINF", line + "\n#EXTINF", 1)}, public=public) == []
    fine = '#EXT-X-KEY:METHOD=AES-128,URI="data:text/plain;base64,AAAA"'
    assert len(_heard([url], {url: FILM.replace("#EXTINF", fine + "\n#EXTINF", 1)}, public=public)) == 1
    # a list of lists inside a list: ffmpeg would open them without anyone looking
    top = "https://cdn.example/f/master.m3u8"
    assert _heard([top], {top: MIXED, "https://cdn.example/v/low.m3u8": MIXED.replace("high", "http://192.168.1.1/x")}, public=public) == []
    many = "#EXTM3U\n" + "".join(f"#EXTINF:6,\nhttps://h{i}.example/a.ts\n" for i in range(50)) + "#EXT-X-ENDLIST\n"
    assert _heard([url], {url: many}) == [], "each site is a question to the network"


@pytest.mark.parametrize("text", [
    "#EXTM3U\n#EXT-X-KEY:" + "A" * 2_900_000, "#EXTM3U\n" + "#EXT-X-KEY:" * 260_000, "#EXTM3U\n" + "a\n" * 1_400_000,
    "#EXTM3U\n#EXT-X-STREAM-INF:" + "A-" * 1_400_000 + "\nx.m3u8", "#EXTM3U\n#EXTINF:" + "9" * 2_900_000 + "\na\n#EXT-X-ENDLIST"],
    ids=["one key", "many keys", "many pieces", "a version", "a number"])
def test_a_list_made_to_hang_it(text):
    import time
    url, began = "https://cdn.example/f/film.m3u8", time.monotonic()
    try:
        _heard([url], {url: text})
    except webaudio.Protected:
        pass
    assert time.monotonic() - began < 3


@pytest.mark.parametrize("change", [("$Number%03d$", "$Number%0100000000d$"), ("$Number%03d$", "x" * 100_000 + "$Number$")], ids=["wide", "long"])
def test_a_dash_film_made_to_fill_the_memory(change):
    import tracemalloc
    tracemalloc.start()
    try:
        _pieces(NUMBERED.replace(*change).replace('duration="10000"', 'duration="10"'))
        assert tracemalloc.get_traced_memory()[1] < 50_000_000
    finally:
        tracemalloc.stop()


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
    assert [str(s) for s in _heard([b, a])] == [b], "what the video itself is playing comes first"
    # but not a loose file, if the list that says nothing may be the film's: it would be an ad
    assert _heard([a, b]) == []
    assert [str(s) for s in _heard([a, b], {a: "<html>no</html>"})] == [b]
    assert len(_heard([f"https://cdn.example/{i}.mp4" for i in range(30)])) == 8


@pytest.mark.parametrize("url", ["https://films.example/playlist/77?t=1", "https://films.example/api/stream.php?id=7",
                                 "https://films.example/hls/film.txt"])
def test_a_list_with_a_name_of_its_own(url):
    """It is known by how it begins. ffmpeg wants the usual name, so it goes also by hand."""
    ours, by_hand = _heard([url], {url: FILM}, heads={url: FILM.encode()})
    assert str(ours) == url and by_hand.pieces == [(url.rsplit("/", 1)[0] + "/s0.ts", None, 0.0, 6.0)]
    # and it is looked at as any other
    key = '#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x",KEYFORMAT="com.apple.streamingkeydelivery"\n#EXTINF'
    with pytest.raises(webaudio.Protected):
        _heard([url], {url: FILM.replace("#EXTINF", key)}, heads={url: FILM.encode()})


def test_a_dash_list_with_a_name_of_its_own():
    url = "https://films.example/manifest/77"
    text = MPD.replace("BODY", LISTED)
    assert _heard([url], {url: text}, heads={url: text.encode()})[0].pieces


def test_a_page_of_text_is_not_a_film():
    a, b = "https://films.example/playlist/mine", "https://cdn.example/film/7"
    got = _heard([a, b], {}, heads={a: b'{"songs": []}', b: b"\0\0\0 ftypisom"})
    assert [str(s) for s in got] == [b]


def test_what_a_site_answers_is_written_down(caplog):
    """Without its address, which can carry the person's session there."""
    import http.server
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(403)
            self.end_headers()

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert webaudio.sources([f"http://127.0.0.1:{srv.server_port}/a.m3u8?key=secret"], PAGE, "UA", "en", public=lambda u: True) == []
    finally:
        srv.shutdown()
    assert "127.0.0.1" in caplog.text and "403" in caplog.text and "secret" not in caplog.text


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


def test_a_film_joined_from_parts_is_followed_by_hand_first():
    url = "https://cdn.example/f/film.m3u8"
    text = "#EXTM3U\n#EXTINF:6.0,\na.ts\n#EXT-X-DISCONTINUITY\n#EXTINF:4.0,\nb.ts\n#EXT-X-ENDLIST\n"
    first, then = _heard([url], {url: text})
    assert [p[2] for p in first.pieces] == [0.0, 6.0] and str(then) == url and not hasattr(then, "pieces")
    (only,) = _heard([url], {url: text.replace("#EXT-X-DISCONTINUITY\n", "")})
    assert not hasattr(only, "pieces")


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
            assert session.proxies == ({"http": "http://127.0.0.1:5", "https": "http://127.0.0.1:5"} if session.proxies else {})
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


def test_a_stretch_does_not_fill_the_disk_nor_last_for_ever(monkeypatch, tmp_path):
    Site(monkeypatch)
    [one] = _pieces(NUMBERED)
    monkeypatch.setattr(webaudio, "WHOLE", 40)
    with pytest.raises(OSError):
        one.save(tmp_path / "part", 0.0, 0.0)
    monkeypatch.setattr(webaudio, "WHOLE", 4000)
    with pytest.raises(OSError):
        one.save(tmp_path / "part", 0.0, 0.0, timeout=-1)
    one.save(tmp_path / "part", 0.0, 0.0)


def test_the_pieces_say_how_many_have_come_and_can_be_left(monkeypatch, tmp_path):
    import threading
    site = Site(monkeypatch)
    [one] = _pieces(NUMBERED)
    said, stop = [], threading.Event()
    one.save(tmp_path / "part", 0.0, 0.0, told=said.append, stop=stop)
    assert said == sorted(said) and len(said) == 7 and said[-1] == 1.0
    site.asked.clear()
    with pytest.raises(OSError):
        one.save(tmp_path / "part", 0.0, 0.0, told=lambda p: stop.set(), stop=stop)
    assert len(site.asked) == 1


def test_the_stretch_is_cut_from_the_pieces(monkeypatch, tmp_path):
    from app import media
    seen = {}

    class Part(str):
        def save(self, out, start, length, timeout, **k):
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


@pytest.fixture
def odd_film(tmp_path):
    """A site whose film is in pieces with no surname, locked with the key its own list
    gives, under a list that isn't called like one either."""
    import subprocess
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    from app import media
    if not shutil.which(media._exe("ffmpeg")):
        pytest.skip("no ffmpeg")
    site = tmp_path / "site"
    site.mkdir()
    (site / "key").write_bytes(bytes(range(16)))
    (tmp_path / "info").write_text(f"key\n{site / 'key'}\n", encoding="utf-8")
    subprocess.run([media._exe("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "sine=440:duration=12", "-c:a", "aac",
                    "-hls_time", "4", "-hls_list_size", "0", "-hls_key_info_file", str(tmp_path / "info"),
                    "-hls_segment_filename", str(site / "p%d.ts"), str(site / "film.m3u8")], check=True)
    for piece in site.glob("p*.ts"):
        piece.rename(piece.with_suffix(""))
    text = (site / "film.m3u8").read_text(encoding="utf-8").replace(".ts", "")
    for name in ("film.m3u8", "playlist"):
        (site / name).write_text(text, encoding="utf-8")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("name", ["film.m3u8", "playlist"])
def test_pieces_with_no_surname_and_a_key_are_heard(odd_film, tmp_path, name):
    """ffmpeg 8 refused them by their name alone, and the app said that the site didn't
    give the sound. A browser never looks at that."""
    from app import media
    found = webaudio.sources([f"{odd_film}/{name}"], odd_film + "/watch", "Test", "en", public=lambda u: True)
    assert len(found) == 1
    out = tmp_path / "heard.wav"
    media.extract_audio(found[0], str(out), timeout=60)
    assert media._wav_secs(str(out)) == pytest.approx(12, abs=0.5)


def test_a_list_can_only_lead_to_the_internet(odd_film):
    """Whatever its pieces are called, none of them can be a file of this computer."""
    from app import media
    [one] = webaudio.sources([f"{odd_film}/film.m3u8"], odd_film + "/watch", "Test", "en", public=lambda u: True)
    cmd = media._input(one)
    allowed = cmd[cmd.index("-protocol_whitelist") + 1].split(",")
    assert "file" not in allowed and {"http", "https", "tls", "tcp", "crypto", "httpproxy"} <= set(allowed)
    assert cmd.index("-protocol_whitelist") < cmd.index("-i")


@pytest.mark.parametrize("knows", [True, False])
def test_an_ffmpeg_that_does_not_know_the_option_is_not_given_it(monkeypatch, knows):
    """The one that comes with the app is version 7: with an option it doesn't know, it
    doesn't open anything."""
    from app import media
    monkeypatch.setattr(media, "_picky", lambda: knows)
    assert ("-extension_picky" in media._input("https://films.example/a.m3u8?t=1")) is knows
    assert "-extension_picky" not in media._input("https://films.example/a.mp4")
    assert "-f" not in media._input("/videos/a.m3u8"), "a file of the person's own is left as it is"
