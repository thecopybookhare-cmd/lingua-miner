"""What made the app slow or wasteful without failing: found measuring it on 24
December 2026, with a 76-minute video, 1,500-line episodes and a novel."""
import io
import json
import logging
import shutil
import subprocess
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import config, db, dictionary, forms, languages, main, media, nlp, translate

SRT = "\n".join(f"{i + 1}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\nBon dia, Maria.\n" for i in range(20))


@pytest.fixture
def c(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    config.MEDIA_DIR.mkdir()
    main.CON = main.db.connect(tmp_path / "t.db")
    client = TestClient(main.app)
    client.post("/api/settings", json={"language": "ca"})
    return client


# ---------- the card's moving image ----------

def test_the_gif_only_reads_its_line():
    """`-t` after `-i` limits what is written, not what is read: the palette waits
    for the end of the file, and a card at minute 1 of 76 took 70 seconds."""
    cmd = media.clip_cmd("/v.mp4", 10.0, 12.5, "/out.gif")
    assert cmd.index("-t") < cmd.index("-i") and cmd[cmd.index("-t") + 1] == "2.5"
    assert cmd.count("-t") == 1


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="no ffmpeg")
def test_the_gif_lasts_what_its_line_lasts(tmp_path):
    src, out = tmp_path / "v.mp4", tmp_path / "o.gif"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=8:d=20",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    media.animated_clip(str(src), 5.0, 7.5, str(out))
    n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames",
                        "-of", "csv=p=0", str(out)], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    assert int(n.strip().strip(",")) in (20, 21)


# ---------- analysing the text ----------

def test_the_settings_are_read_once_per_text(monkeypatch):
    """They were read from disk for every word: 32,825 times per episode."""
    from app.transcribe import tokens_for_existing
    reads, real = [], config.read_settings
    monkeypatch.setattr(config, "read_settings", lambda: reads.append(1) or real())
    segs = tokens_for_existing([{"start": i, "end": i + 1, "text": "Avui plou molt."} for i in range(50)])
    assert len(segs) == 50 and segs[0]["tokens"]
    assert len(reads) <= 2


def test_a_new_session_is_not_analysed_again_on_opening(c, monkeypatch):
    """The text had just been analysed, but the session didn't say with which
    version: a novel took 7 seconds more the first time."""
    r = c.post("/api/sessions/text", files={"file": ("a.txt", b"Bon dia, Maria. Avui plou molt.")})
    jid = r.json()["job_id"]
    for _ in range(200):
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] != "running":
            break
        time.sleep(0.05)
    sid = j["result"]["session_id"]
    assert db.get_session(main.CON, sid)["tok_version"] == nlp.TOK_VERSION
    calls = []
    real = nlp.tokenize
    monkeypatch.setattr(nlp, "tokenize", lambda t: calls.append(t) or real(t))
    assert c.get(f"/api/sessions/{sid}").status_code == 200
    assert calls == []


@pytest.mark.parametrize("path", ["/api/sessions/upload", "/api/sessions/{sid}/subtitles"])
def test_heavy_uploads_have_their_own_thread(path):
    """An `async` route runs in the server's only loop: while it analysed an .srt,
    nothing else answered for 3 seconds, not even the video."""
    import inspect
    route = next(r for r in main.app.routes if getattr(r, "path", "") == path)
    assert not inspect.iscoroutinefunction(route.endpoint)


def test_subtitles_still_upload(c):
    sid = db.create_session(main.CON, title="x", source_type="local", media_path="/x.mp4", srt_source="none",
                            model_size="-", duration_secs=60, transcript_json="[]")
    r = c.post(f"/api/sessions/{sid}/subtitles", files={"file": ("a.srt", SRT.encode())})
    assert r.json() == {"segments": 20}
    assert len(json.loads(db.get_session(main.CON, sid)["transcript_json"])) == 20


# ---------- loading the models ----------

def _at_once(f, n=4):
    out = []
    ts = [threading.Thread(target=lambda: out.append(f())) for _ in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out


def test_the_language_model_loads_once(monkeypatch):
    """Three words looked up at once on starting loaded three copies: 1,180 MB
    instead of 597."""
    from app import spacy_models
    loads = []

    def load(*a, **k):
        loads.append(1)
        time.sleep(0.05)
        return None
    monkeypatch.setattr(spacy_models, "load", load)
    monkeypatch.setattr(nlp, "_NLPS", {})
    _at_once(nlp._spacy)
    assert len(loads) == 1


def test_the_translator_loads_once(monkeypatch):
    made = []

    class Engine:
        def __init__(self, *a, **k):
            made.append(1)
            time.sleep(0.05)

        def translate(self, text):
            return "hola"
    monkeypatch.setattr(translate, "_Engine", Engine)
    monkeypatch.setattr(translate, "_ENGINES", {})
    monkeypatch.setattr(translate, "_FAILED_AT", {})
    assert _at_once(lambda: translate._run(("ca", "es"), {"dir": "x"}, "hola", lambda: None)) == ["hola"] * 4
    assert len(made) == 1


def test_starting_warms_up_what_the_first_word_needs(monkeypatch):
    seen = []
    monkeypatch.setattr(translate, "is_downloaded", lambda *a: False)
    monkeypatch.setattr(main, "_gc_media", lambda: None)
    monkeypatch.setattr(nlp, "tokenize", lambda t: seen.append("text") or [])
    monkeypatch.setattr(nlp, "zipf", lambda w: seen.append("frequency") or 0.0)
    monkeypatch.setattr(main.expressions, "in_sentence", lambda s, b=None: seen.append("expressions") or [])
    main._warm_models()
    assert seen == ["text", "frequency", "expressions"]


# ---------- the dictionary ----------

BIDIX = ('<?xml version="1.0" encoding="UTF-8"?><dictionary><section id="main" type="standard">'
         + "".join(f'<e><p><l>casa{i}<s n="n"/></l><r>ca\u00e7a<b/>{i}<s n="n"/></r></p></e>' for i in range(3000))
         + "</section></dictionary>")


def test_the_dictionary_is_read_without_keeping_the_whole_file(tmp_path):
    """The whole XML tree stayed in memory while reading it: 127 MB more."""
    import tracemalloc
    path = tmp_path / "d.dix"
    path.write_text(BIDIX, encoding="utf-8")
    tracemalloc.start()
    with path.open(encoding="utf-8") as f:
        index = dictionary.read_bidix(f)
    kept, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(index) == 3000 and index["ca\u00e7a 7"] == [("casa7", "n")]
    assert index == dictionary.parse_bidix(BIDIX)
    assert peak < kept * 1.6


def test_a_dictionary_cut_short_is_an_error():
    with pytest.raises(Exception, match="."):
        dictionary.read_bidix(io.StringIO(BIDIX[:5000]))


def _no_net(*a, **k):
    raise OSError("no network")


class _Answer:
    text = BIDIX

    def raise_for_status(self):
        pass


def test_download_tries_again_what_failed_without_a_connection(tmp_path, monkeypatch):
    """A word looked up offline left the dictionary empty until restarting: Download
    said "done" and hadn't asked for anything."""
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(main, "_DICTS", {})
    prof = languages.profile()
    monkeypatch.setattr(dictionary.requests, "get", _no_net)
    assert main._dict().lookup("casa") == []
    monkeypatch.setattr(dictionary.requests, "get", lambda *a, **k: _Answer())
    main._forget_failed_dictionaries()
    main._dict()
    assert (tmp_path / prof["bidix_file"]).exists()
    assert len(main._dict()._index) > 0
    assert not list(tmp_path.glob("*.part")), "no halves left"


def test_the_forms_are_tried_again_too(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(forms, "_TXT_PATH", tmp_path / "f.txt")
    monkeypatch.setattr(forms, "_DB_PATH", tmp_path / "f.sqlite")
    monkeypatch.setattr(forms, "_CON", None)
    monkeypatch.setattr(forms, "_TRIED", False)
    monkeypatch.setattr(forms, "_LANG", None)
    monkeypatch.setattr(forms.requests, "get", _no_net)
    with languages.held("ca"):
        assert forms.lookup("plou") == []
        answer = _Answer()
        answer.text = "plou ploure VMIP3S00\n"
        monkeypatch.setattr(forms.requests, "get", lambda *a, **k: answer)
        assert forms.lookup("plou") == []
        forms.forget_failure()
        assert forms.lookup("plou") == [("ploure", "VERB")]


def test_a_dictionary_left_halfway_is_downloaded_again(tmp_path, monkeypatch):
    """Cut halfway by an earlier version, it passed for installed for ever."""
    monkeypatch.setattr(config, "MODELS_DIR", tmp_path)
    monkeypatch.setattr(main, "_DICTS", {})
    with languages.held("ca"):
        path = tmp_path / languages.profile()["bidix_file"]
        path.write_text(BIDIX[:5000], encoding="utf-8")
        monkeypatch.setattr(dictionary.requests, "get", lambda *a, **k: _Answer())
        assert main._dict().empty
        main._forget_failed_dictionaries()
        assert not main._dict().empty


# ---------- Whisper's memory ----------

def test_whisper_leaves_with_the_last_one_using_it(monkeypatch):
    """Its hundreds of MB stayed taken until the app was closed."""
    from app import transcribe as T
    monkeypatch.setattr(T, "_MODELS", {("ca", "small"): object()})
    with T.in_use():
        with T.in_use():
            pass
        assert T._MODELS, "another video is still using it"
    assert not T._MODELS


def test_the_transcription_job_releases_whisper(c, monkeypatch):
    from app import transcribe as T
    seen = []
    monkeypatch.setattr(T, "_MODELS", {("ca", "small"): object()})
    monkeypatch.setattr(main, "_transcribe_work", lambda *a: seen.append(bool(T._MODELS)) or {"segments": 0})
    sid = db.create_session(main.CON, title="x", source_type="local", media_path="/x.mp4", srt_source="none",
                            model_size="-", duration_secs=60, transcript_json="[]")
    jid = c.post(f"/api/sessions/{sid}/transcribe", json={"model": "small"}).json()["job_id"]
    for _ in range(100):
        if c.get(f"/api/jobs/{jid}").json()["status"] != "running":
            break
        time.sleep(0.02)
    assert seen == [True] and not T._MODELS


# ---------- the library ----------

def test_the_library_does_not_wait_for_links_that_do_not_answer(c, monkeypatch):
    """Two dead links left the library blank for 90 seconds."""
    go, asked = threading.Event(), []

    def snapshot(src, ts, out):
        asked.append(src)
        assert go.wait(10)
        raise OSError("timed out")
    monkeypatch.setattr(media, "snapshot", snapshot)
    monkeypatch.setattr(main, "_THUMBS_WAIT", 0.1)
    for i in range(3):
        db.create_session(main.CON, title=str(i), source_type="url", media_path=f"https://x.test/{i}.mp4",
                          srt_source="none", model_size="-", duration_secs=60, transcript_json="[]")
    t0 = time.monotonic()
    first = c.get("/api/sessions").json()
    assert len(first) == 3 and all(s["thumb"] is None for s in first)
    c.get("/api/sessions")
    assert time.monotonic() - t0 < 2
    threads = list(main._THUMBS_NOW.values())
    go.set()
    [t.join(5) for t in threads]
    assert len(asked) == 3, "each link once, however many times the library is opened"
    assert len(list(config.MEDIA_DIR.glob("thumb-*.failed"))) == 3 and not main._THUMBS_NOW


def test_your_own_videos_have_their_picture_the_first_time(c, monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(media, "snapshot", lambda src, ts, out: Path(out).write_bytes(b"jpg"))
    sid = db.create_session(main.CON, title="x", source_type="local", media_path="/x.mp4", srt_source="none",
                            model_size="-", duration_secs=60, transcript_json="[]")
    assert c.get("/api/sessions").json()[0]["thumb"] == f"/media/thumb-{sid}.jpg"
    assert [p.name for p in config.MEDIA_DIR.iterdir()] == [f"thumb-{sid}.jpg"]


# ---------- the log ----------

def test_the_log_keeps_the_errors_and_not_every_request():
    """It filled up in 9 hours with requests that had gone well, and the errors were
    lost with them."""
    from app import desktop

    def kept(status):
        r = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                              ("127.0.0.1:1", "GET", "/api/x", "1.1", status), None)
        return desktop.only_failed_requests(r)
    assert not kept(200) and not kept(206) and not kept(304)
    assert kept(404) and kept(500)


# ---------- deleting a session ----------

@pytest.fixture
def downloads(tmp_path, monkeypatch):
    d = tmp_path / "dl"
    d.mkdir()
    monkeypatch.setattr(config, "DL_DIR", d)
    return d


def _files(folder, *names):
    for n in names:
        (folder / n).write_bytes(b"x")


def _session(path, kind="local"):
    return db.create_session(main.CON, title="x", source_type=kind, media_path=str(path), srt_source="none",
                             model_size="-", duration_secs=60, transcript_json="[]")


def _left(folder):
    return sorted(p.name for p in folder.iterdir())


def test_deleting_a_session_takes_the_original_too(c, downloads):
    """An imported .mkv is converted to .mp4: only the .mp4 went, and the original
    stayed for ever taking the same space again."""
    _files(downloads, "a1b2c3-Film 1.5.mkv", "a1b2c3-Film 1.5.mp4", "a1b2c3-Film 1.5.ca.srt",
           "a1b2c3-Film 1.mkv", "a1b2c3-Film 1.5.part2.mp4", "d4e5f6-Film 1.5.mkv")
    sid = _session(downloads / "a1b2c3-Film 1.5.mp4")
    _files(config.MEDIA_DIR, f"condensed-{sid}.mp3", "condensed-other.mp3", "card.mp3")
    assert c.delete(f"/api/sessions/{sid}").json() == {"ok": True}
    assert _left(downloads) == ["a1b2c3-Film 1.5.part2.mp4", "a1b2c3-Film 1.mkv", "d4e5f6-Film 1.5.mkv"]
    assert _left(config.MEDIA_DIR) == ["card.mp3", "condensed-other.mp3"]


def test_deleting_a_book_takes_its_copy(c, downloads):
    _files(downloads, "a1b2c3-Novel.epub")
    c.delete(f"/api/sessions/{_session(downloads / 'a1b2c3-Novel.epub', 'text')}")
    assert _left(downloads) == []


def test_a_video_another_session_uses_stays(c, downloads):
    """The same YouTube video imported twice is one file: deleting one session left
    the other without its video."""
    _files(downloads, "Clip-abc.webm", "Clip-abc.mp4", "Clip-abc.ca.vtt")
    one, two = (_session(downloads / "Clip-abc.mp4", "youtube") for _ in range(2))
    c.delete(f"/api/sessions/{one}")
    assert len(_left(downloads)) == 3
    c.delete(f"/api/sessions/{two}")
    assert _left(downloads) == []


def test_your_own_file_is_never_touched(c, downloads, tmp_path):
    """Only the copies in the downloads folder, even if it is reached by a link."""
    yours = tmp_path / "Videos"
    yours.mkdir()
    _files(yours, "Film.mkv", "Film.mp4", "Film.srt")
    (downloads / "Film.mp4").symlink_to(yours / "Film.mp4")
    for path in (yours / "Film.mp4", downloads / "Film.mp4"):
        c.delete(f"/api/sessions/{_session(path)}")
    assert _left(yours) == ["Film.mkv", "Film.mp4", "Film.srt"]


# ---------- the data folder, renamed or moved ----------

def test_the_videos_follow_the_data_folder(c, tmp_path):
    """The app renamed its folder (CatalaMiner -> LinguaMiner) and the sessions kept
    looking in the old one: the videos were there, and none opened."""
    new, old = tmp_path / "LinguaMiner", tmp_path / "CatalaMiner"
    (new / "downloads").mkdir(parents=True)
    _files(new / "downloads", "a1b2c3-Film.mp4", "here.mp4")
    moved = _session(old / "downloads" / "a1b2c3-Film.mp4")
    gone = _session(old / "downloads" / "deleted.mp4")
    here = _session(new / "downloads" / "here.mp4")
    yours = _session(tmp_path / "Videos" / "a1b2c3-Film.mp4")
    link = _session("https://x.test/downloads/a1b2c3-Film.mp4", "url")
    before = {s: db.get_session(main.CON, s) for s in (gone, here, yours, link)}
    assert db.follow_folder(main.CON, new) == [moved]
    assert db.get_session(main.CON, moved)["media_path"] == str(new / "downloads" / "a1b2c3-Film.mp4")
    assert {s: db.get_session(main.CON, s) for s in before} == before
    assert c.get(f"/media-file/{moved}").status_code == 200
    assert db.follow_folder(main.CON, new) == []


def test_a_missing_video_is_not_a_server_error(c, tmp_path):
    assert c.get(f"/media-file/{_session(tmp_path / 'gone.mp4')}").status_code == 404


def test_the_pictures_that_failed_for_it_are_tried_again(c, tmp_path, monkeypatch):
    monkeypatch.setattr(main.db, "follow_folder", lambda con, d: ["abc"])
    _files(config.MEDIA_DIR, "thumb-abc.failed", "thumb-other.failed")
    main._follow_folder()
    assert _left(config.MEDIA_DIR) == ["thumb-other.failed"]


# ---------- the tests themselves ----------

def test_no_test_can_download_anything():
    """The models folder of whoever runs them is linked: a test that translated
    into English put 143 MB there, just after they had deleted them."""
    import requests
    from huggingface_hub import constants
    with pytest.raises(requests.ConnectionError):
        requests.get("https://example.com", timeout=5)
    assert constants.HF_HUB_OFFLINE
