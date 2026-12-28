"""What yt-dlp finds to listen to in a web page, without asking for anything else."""
import pytest

from app import failures, stream

HLS = {"protocol": "m3u8_native", "acodec": "mp4a", "http_headers": {"User-Agent": "X"}}
MP4 = {"protocol": "https", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "http_headers": {"Referer": "https://p.example/"}}


@pytest.fixture
def heard(monkeypatch):
    def run(*formats, lang="en"):
        asked = []

        def extract(url, args=None, via=""):
            asked.append((url, via))
            return {"title": "Film", "formats": list(formats)}
        monkeypatch.setattr(stream, "_extract", extract)
        import requests
        monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("nothing else is asked for"))
        got = stream.heard("https://films.example/1", lang, "http://127.0.0.1:5")
        assert asked == [("https://films.example/1", "http://127.0.0.1:5")]
        return got
    return run


def test_the_lightest_that_sounds_well(heard):
    got = heard({**HLS, "url": "https://c.example/144.m3u8", "height": 144, "vcodec": "avc1"}, {**HLS, "url": "https://c.example/360.m3u8", "height": 360, "vcodec": "avc1"},
                {**MP4, "url": "https://c.example/240.mp4", "height": 240}, {**MP4, "url": "https://c.example/1080.mp4", "height": 1080})
    assert [u for u, _ in got] == ["https://c.example/360.m3u8", "https://c.example/240.mp4"]
    assert got[0][1]["User-Agent"] == "X" and got[1][1]["Referer"] == "https://p.example/"


def test_only_sound_and_in_the_language(heard):
    a = {**HLS, "vcodec": "none", "url": "https://c.example/fr.m3u8", "language": "fr"}
    b = {**HLS, "vcodec": "none", "url": "https://c.example/en.m3u8", "language": "en-US"}
    assert [u for u, _ in heard(b, a, lang="en")][0] == "https://c.example/en.m3u8"
    assert [u for u, _ in heard(b, a, lang="fr")][0] == "https://c.example/fr.m3u8"
    assert [u for u, _ in heard({"protocol": "https", "ext": "mp3", "vcodec": "none", "acodec": "mp3", "url": "https://c.example/a.mp3"})] == ["https://c.example/a.mp3"]


def test_nothing_to_listen_to(heard, monkeypatch):
    assert heard() == [] and heard({**MP4, "url": "https://c.example/v.mp4", "height": 240, "acodec": "none"}) == []

    def fail(*a, **k):
        raise ValueError("Unable to extract player")
    monkeypatch.setattr(stream, "_extract", fail)
    assert stream.heard("https://films.example/1", "en") == []


def test_a_page_yt_dlp_does_not_know_is_not_a_breakdown(monkeypatch):
    """The notice «yt-dlp found nothing to listen to» stayed over the next film, that had
    its subtitles (26 Dec 2026). What was asked for already says why it couldn't be."""
    said = "ERROR: Unsupported URL: https://films.example/1"

    def fail(*a, **k):
        raise ValueError(said)
    monkeypatch.setattr(stream, "_extract", fail)
    monkeypatch.setattr(stream.ytdlp, "youtube_attempts", lambda url: [None])
    monkeypatch.setattr(stream, "_resolve_with", fail)
    monkeypatch.setattr(failures, "_SEEN", {})
    assert stream.heard("https://films.example/1", "en") == [] and stream.resolve("https://films.example/1") == {}
    assert failures.active() == []
    said = "Unable to extract player"            # yt-dlp has fallen behind: this one does matter
    stream.resolve("https://films.example/1")
    assert len(failures.active()) == 1
