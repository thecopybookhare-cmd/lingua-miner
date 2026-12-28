"""Whisper over the film of any web page: what it hears, and in which order.

The page's player, Whisper, ffmpeg and yt-dlp are always faked."""
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, stream, webaudio
from tests.test_transcribe_live import _Fake, _run, _sess, _wait

PAGE = "https://films.example/watch/1"
LIST = "https://cdn.example/film.m3u8?key=secret"
CHROME = "Mozilla/5.0 (Macintosh) Chrome/159.0"


@pytest.fixture
def env(tmp_path, monkeypatch):
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(config, "DL_DIR", tmp_path)
    monkeypatch.setattr(main, "_WEB_MEDIA", {})
    main._TR_FOCUS.clear()
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "en"})
    return c


@pytest.fixture
def found(monkeypatch):
    """What webaudio is asked, and what it answers."""
    f = {"asked": [], "gives": ["https://cdn.example/audio.m3u8"]}

    def sources(addresses, page, agent, lang, *, public, duration, via):
        f["asked"].append((addresses, page, agent, lang, public, duration, via))
        if isinstance(f["gives"], Exception):
            raise f["gives"]
        return list(f["gives"])
    monkeypatch.setattr(webaudio, "sources", sources)
    return f


@pytest.fixture
def ytdlp(monkeypatch):
    y = {"asked": [], "formats": []}

    def heard(page, lang, via=""):
        y["asked"].append(page)
        y["via"] = via
        return [(f["url"], {"Referer": PAGE}) for f in y["formats"]]
    monkeypatch.setattr(stream, "heard", heard)
    monkeypatch.setattr(stream, "resolve", lambda url: pytest.fail("that one asks for more things, and by itself"))
    monkeypatch.setattr(main.door, "url", lambda: "http://127.0.0.1:5")
    monkeypatch.setattr(stream, "is_public", lambda u: "192.168" not in u)
    return y


def film(c, **kw):
    return c.post("/api/streaming/film", headers={"User-Agent": CHROME}, json={
        "episode": "k3v9x", "title": "Film", "page": PAGE, "duration": 700.0, "media": [LIST]} | kw).json()["session_id"]


def test_it_hears_what_the_page_was_playing(env, found, ytdlp, monkeypatch):
    fake = _Fake(monkeypatch)
    sid = film(env)
    j = _run(env, sid, start=300.0)
    assert j["status"] == "done", j
    assert found["asked"] == [([LIST], PAGE, CHROME, "en", stream.is_public, 700.0, "http://127.0.0.1:5")], "once, with the browser's own name"
    assert {c[0] for c in fake.cuts} == {"https://cdn.example/audio.m3u8"}
    assert fake.cuts[0][1] <= 300.0 < fake.cuts[0][1] + fake.cuts[0][2], "from where the film is"
    s = _sess(sid)
    assert s["srt_source"] == "whisper" and s["transcript"]
    assert main._streaming_site(s) == "web", "still the film of that page"
    assert ytdlp["asked"] == []


@pytest.mark.parametrize("done", ["[[0, 700]]", "[[0, 300]]"], ids=["whole", "half"])
def test_it_can_be_done_again_from_scratch(env, found, ytdlp, monkeypatch, done):
    """What they had been moved by was for the lines of before."""
    _Fake(monkeypatch)
    sid = film(env)
    old = [{"start": 1.0, "end": 2.0, "text": "Old.", "tokens": []}]
    main.db.save_whisper(main.CON, sid, main.json.dumps(old), "small", done, 1)
    env.post(f"/api/sessions/{sid}/sync", json={"offset": -9.9})
    assert _run(env, sid, start=300.0, again=True)["status"] == "done"
    s = _sess(sid)
    assert "Old." not in [x["text"] for x in s["transcript"]] and s["sub_offset"] == 0
    assert main.progressive.gap_at(main.json.loads(s["whisper_done"]), 0, 700) is None


def test_what_the_page_does_not_say_is_left_to_ytdlp(env, found, ytdlp, monkeypatch):
    fake = _Fake(monkeypatch)
    found["gives"] = []
    ytdlp["formats"] = [{"height": 240, "label": "240p", "url": "https://cdn.example/low.mp4"}]
    assert _run(env, film(env))["status"] == "done"
    assert ytdlp["asked"] == [PAGE], "a single extraction"
    assert {c[0] for c in fake.cuts} == {"https://cdn.example/low.mp4"}


def test_an_address_that_does_not_answer_is_left_to_ytdlp_too(env, found, ytdlp, monkeypatch):
    fake = _Fake(monkeypatch, fail=lambda src, start: "audio.m3u8" in src)
    ytdlp["formats"] = [{"height": 240, "label": "240p", "url": "https://cdn.example/low.mp4"}]
    assert _run(env, film(env))["status"] == "done"
    assert ytdlp["asked"] == [PAGE]
    assert len(found["asked"]) == 1
    assert [c[0] for c in fake.cuts].count("https://cdn.example/audio.m3u8") == 1, "not tried again"


def test_what_ytdlp_finds_goes_out_by_the_same_door(env, found, ytdlp, monkeypatch):
    fake, srcs = _Fake(monkeypatch), []
    monkeypatch.setattr(main.media, "extract_audio", lambda src, *a, **k: srcs.append(src) or fake.extract(src, *a, **k))
    found["gives"] = []
    ytdlp["formats"] = [{"url": "http://192.168.1.1/x.mp4"}, {"url": "https://cdn.example/low.mp4"}]
    assert _run(env, film(env))["status"] == "done"
    assert ytdlp["via"] == "http://127.0.0.1:5"
    assert {(str(x), x.via, x.headers["Referer"]) for x in srcs} == {("https://cdn.example/low.mp4", "http://127.0.0.1:5", PAGE)}


def test_a_piece_that_does_not_come_is_asked_for_again_and_then_let_go(env, found, ytdlp, monkeypatch):
    fake = _Fake(monkeypatch)

    def extract(src, out, *a, start=0.0, **k):
        fake.extract(src, out, *a, start=start, **k)
        if start > 200:
            raise main.media.Gap("lost")
    monkeypatch.setattr(main.media, "extract_audio", extract)
    assert _run(env, film(env))["status"] == "done"
    starts = [c[1] for c in fake.cuts]
    assert all(starts.count(a) == (2 if a > 200 else 1) for a in starts)
    assert ytdlp["asked"] == [] and len(fake.windows) == len(set(starts))


def test_ytdlp_is_asked_a_single_time(env, found, ytdlp, monkeypatch):
    """ok.ru stops answering if it is extracted often."""
    _Fake(monkeypatch, fail=lambda src, start: True)
    found["gives"] = []
    ytdlp["formats"] = [{"height": 240, "label": "240p", "url": "https://cdn.example/low.mp4"}]
    assert _run(env, film(env))["key"] == "err.web_audio"
    assert ytdlp["asked"] == [PAGE]


def test_when_nothing_can_be_heard_it_says_so(env, found, ytdlp, monkeypatch):
    fake = _Fake(monkeypatch)
    found["gives"] = []
    j = _run(env, film(env))
    assert (j["status"], j["key"]) == ("error", "err.web_audio")
    assert j["args"] == ["films.example"]
    assert ytdlp["asked"] == [PAGE], "without insisting"
    assert fake.windows == []


def test_a_protected_film_is_not_touched(env, found, ytdlp, monkeypatch):
    fake = _Fake(monkeypatch)
    found["gives"] = webaudio.Protected()
    j = _run(env, film(env))
    assert (j["status"], j["key"]) == ("error", "err.web_protected")
    assert ytdlp["asked"] == [] and fake.cuts == []


def test_a_film_of_unknown_length_goes_in_one_piece(env, found, ytdlp, monkeypatch):
    from app import transcribe as T
    fake = _Fake(monkeypatch)
    heard = []
    monkeypatch.setattr(T, "transcribe", lambda jid, src, model, dur: heard.append(src) or [
        {"start": 1.0, "end": 2.0, "text": "one", "words": [], "tokens": []}])
    sid = film(env, duration=0)
    assert _run(env, sid)["status"] == "done"
    assert [c[0] for c in fake.cuts] == ["https://cdn.example/audio.m3u8"]
    assert heard and heard[0].endswith(".wav")
    assert [x["text"] for x in _sess(sid)["transcript"]] == ["one"]


def test_the_app_forgot_the_addresses(env, found, ytdlp, monkeypatch):
    """The app was closed in between: only the page's address is left."""
    _Fake(monkeypatch)
    sid = film(env)
    main._WEB_MEDIA.clear()
    found["gives"] = []
    ytdlp["formats"] = [{"height": 240, "label": "240p", "url": "https://cdn.example/low.mp4"}]
    assert _run(env, sid)["status"] == "done"
    assert found["asked"][0][:2] == ([], PAGE)


@pytest.mark.parametrize("site", ["netflix", "disney"])
def test_a_film_of_a_protected_site_is_refused_outright(env, monkeypatch, site):
    fake = _Fake(monkeypatch)
    sid = main.db.create_session(main.CON, title="x", source_type="asbplayer", media_path=f"{site}:81", srt_source=site,
                                 model_size="-", duration_secs=700, transcript_json="[]", language="en")
    r = env.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"})
    assert (r.status_code, r.json()["error_key"]) == (409, "err.web_protected")
    assert fake.cuts == []


def test_the_address_of_the_film_stays_out_of_the_log(env, found, ytdlp, monkeypatch, caplog):
    import subprocess

    def fail(src, out, *a, **k):
        raise subprocess.CalledProcessError(1, "ffmpeg", stderr=f"{LIST}: Server returned 403 Forbidden")
    _Fake(monkeypatch)
    monkeypatch.setattr(main.media, "extract_audio", fail)
    found["gives"] = [LIST]
    j = _wait(env.post(f"/api/sessions/{film(env)}/transcribe", json={"model": "small"}).json()["job_id"])
    assert j["status"] == "error"
    assert "secret" not in caplog.text and "403" in caplog.text


def test_nor_as_requests_tells_it(env, found, ytdlp, monkeypatch, caplog):
    def fail(src, out, *a, **k):
        raise OSError("HTTPSConnectionPool(host='cdn.example', port=443): Max retries exceeded with url: /film.m3u8?key=secret (Caused by X)")
    _Fake(monkeypatch)
    monkeypatch.setattr(main.media, "extract_audio", fail)
    found["gives"] = [LIST]
    _wait(env.post(f"/api/sessions/{film(env)}/transcribe", json={"model": "small"}).json()["job_id"])
    assert "secret" not in caplog.text and "Max retries" in caplog.text


def test_a_file_of_the_persons_stops_the_transcription(env, found, ytdlp, monkeypatch):
    """Dropped on the video while it was being transcribed: it is the one that stays."""
    def drop(offset):
        if offset < 1:
            r = env.post("/api/streaming/open", json={"site": "web", "episode": "k3v9x", "title": "Film", "lang": "en", "format": "vtt", "own": True,
                                                      "text": "WEBVTT\n\n00:01.000 --> 00:02.000\nMine.\n"})
            assert r.status_code == 200
    fake = _Fake(monkeypatch, on_window=drop)
    sid = film(env, duration=3000)
    _run(env, sid)
    s = _sess(sid)
    assert [x["text"] for x in s["transcript"]] == ["Mine."] and s["srt_source"] == "srt"
    assert len(fake.windows) == 1


@pytest.mark.parametrize("page", ["https://a<img src=x onerror=alert(1)>/x", "https://films.example\\@evil.example/"])
def test_a_page_whose_site_is_not_a_site(env, page):
    s = _sess(film(env, page=page, title=""))
    assert s["page_url"] == "" and "<" not in s["title"]


def test_a_transcription_left_halfway_is_known(env, found, ytdlp, monkeypatch):
    ask = "/api/streaming/session?site=web&episode=k3v9x"
    _Fake(monkeypatch, fail=lambda src, start: start > 200)
    ytdlp["formats"] = []
    sid = film(env)
    assert _run(env, sid)["status"] == "error"
    assert env.get(ask).json() == {"session_id": sid, "own": True, "unfinished": "small"}
    _Fake(monkeypatch)
    assert _run(env, sid)["status"] == "done"
    assert env.get(ask).json()["unfinished"] == ""


def test_the_first_lines_come_soon(env, found, ytdlp, monkeypatch):
    """Whoever presses it is watching the film: the first windows are short, and grow."""
    fake = _Fake(monkeypatch)
    _run(env, film(env, duration=3000), start=1000.0)
    assert [(a, n) for _, a, n in fake.cuts][:4] == [(998.0, 45.0), (1028.0, 75.0), (1088.0, 135.0), (1208.0, 255.0)]


# ---------- what the bar says meanwhile ----------

@pytest.fixture
def slow(monkeypatch):
    """A site that takes a while to answer and then gives the sound little by little, and a
    Whisper that says how far it has listened. Everything the bar said is kept."""
    monkeypatch.setattr(main.feed, "PATIENCE", 0.1)
    monkeypatch.setattr(main.feed, "_LOOK", 0.01)
    s = {"said": [], "asked": [], "heard": [], "think": 0.1, "step": 0.01}
    told = main.jobs.set_progress

    def keep(jid, p, message="", key="", args=()):
        told(jid, p, message, key, args)
        if not s["said"] or s["said"][-1] != (key, p, list(args)):
            s["said"].append((key, p, list(args)))
    monkeypatch.setattr(main.jobs, "set_progress", keep)

    def extract(src, out, duration=0, progress=None, timeout=0, start=0.0, length=0.0, stop=None):
        s["asked"].append((start, length))
        stop.wait(s["think"])
        with open(out, "wb", buffering=0) as f:
            f.write(b"RIFF    WAVEdata    ")
            for n in range(round(length)):
                f.write(b"\0" * 32000)
                progress((n + 1) / length)
                if stop.wait(s["step"]):
                    return

    def window(model, wav, a, language=None, on_seg=None):
        secs = (main.Path(wav).stat().st_size - 20) // 32000
        s["heard"].append((a, secs))
        for n in range(5, secs, 5):
            on_seg(a + n)
        return [{"start": a + n, "end": a + n + 3.0, "text": "x", "words": [], "tokens": []} for n in range(0, secs - 4, 5)]
    monkeypatch.setattr(main.media, "extract_audio", extract)
    from app import transcribe
    monkeypatch.setattr(transcribe, "transcribe_window", window)
    monkeypatch.setattr(transcribe, "_model", lambda *a, **k: None)
    return s


def test_the_bar_says_what_it_does_and_never_stands_still(env, found, slow):
    j = _run(env, film(env, duration=160.0), start=30.0)
    assert j["status"] == "done", j
    keys = list(dict.fromkeys(k for k, _, _ in slow["said"]))
    assert keys == ["job.model", "job.asking", "job.first_sound", "job.first_listen", "job.live"]
    first = [p for k, p, _ in slow["said"] if k.startswith("job.first")]
    assert first == sorted(first) and len(first) > 10 and first[-1] > 0.75
    live = [p for k, p, _ in slow["said"] if k == "job.live"]
    assert live == sorted(live) and live[-1] == 1.0
    assert max(b - a for a, b in zip(live, live[1:], strict=False)) < 0.15, "no leaps"
    assert all(a == [round(p * 100)] for k, p, a in slow["said"] if k in ("job.live", "job.first_sound", "job.first_listen"))


def test_before_the_first_sound_there_is_no_figure(env, found, slow):
    """An invented 0 % looks like something hung."""
    _run(env, film(env, duration=60.0))
    assert ("job.asking", -1, ["films.example"]) in slow["said"]


def test_a_slow_site_gives_its_first_lines_with_what_has_come(env, found, slow):
    _run(env, film(env, duration=160.0), start=50.0)
    a, secs = slow["heard"][0]
    assert a == 48.0 and 15 <= secs < 45, "without waiting for the 45 s"
    assert len(slow["asked"]) < len(slow["heard"]), "one download feeds many windows"


def test_a_jump_is_attended_to_while_the_sound_comes(env, found, slow):
    slow["think"] = 5
    sid = film(env, duration=160.0)
    jid = env.post(f"/api/sessions/{sid}/transcribe", json={"model": "small", "start": 0.0}).json()["job_id"]
    while not slow["asked"]:
        main.time.sleep(0.01)
    slow["think"] = 0
    env.post(f"/api/sessions/{sid}/transcribe/focus", json={"t": 120.0})
    assert _wait(jid)["status"] == "done"
    assert slow["heard"][0][0] == 118.0


def test_no_sound_is_left_on_disk(env, found, slow, tmp_path):
    _run(env, film(env, duration=60.0))
    assert not list(tmp_path.glob("whisper-*"))
