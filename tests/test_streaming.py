"""The extension on its own, without asbplayer: it brings the episode's subtitles
(/api/streaming/open) and the recording of a line (/api/streaming/clip)."""
import base64
import json
import shutil
import struct
import subprocess

import pytest
from fastapi.testclient import TestClient

from app import anki, config, deepl, main, media

VTT = """WEBVTT

1
00:00:01.000 --> 00:00:03.000 position:50%
<c.white>Bon dia, Maria.</c>

2
00:00:04.000 --> 00:00:06.000
Avui plou molt.
"""
TTML = ('<tt xmlns="http://www.w3.org/ns/ttml"><body><div>'
        '<p begin="1s" end="3s">Bon dia, Maria.</p></div></body></tt>')
WEBP = b"RIFF" + struct.pack("<I", 22) + b"WEBPVP8X" + struct.pack("<I", 10) + bytes(
    [2, 0, 0, 0, 163, 1, 0, 235, 0, 0])                    # 420 × 236


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    config.MEDIA_DIR.mkdir()
    main.CON = main.db.connect(tmp_path / "t.db")
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "ca"})
    monkeypatch.setattr(anki, "find_port", lambda p=None: (None, {}))
    main._nf_reset()
    return c


def _open(env, **kw):
    body = {"site": "netflix", "episode": "81234567", "title": "Harness E1 Episodi 1",
            "lang": "ca", "format": "vtt", "text": VTT} | kw
    return env.post("/api/streaming/open", json=body)


def _segs(sid):
    return json.loads(main.db.get_session(main.CON, sid)["transcript_json"])


# ---------- the subtitles ----------

def test_the_episode_opens_with_its_lines(env):
    sid = _open(env).json()["session_id"]
    s = env.get(f"/api/sessions/{sid}").json()
    assert s["title"] == "Harness E1 Episodi 1"
    assert [(x["start"], x["text"]) for x in _segs(sid)] == [
        (1.0, "Bon dia, Maria."), (4.0, "Avui plou molt.")]
    assert all(x["tokens"] for x in _segs(sid))
    row = main.db.get_session(main.CON, sid)
    assert (row["source_type"], row["srt_source"], row["language"]) == ("asbplayer", "netflix", "ca")
    assert row["duration_secs"] == 6.0


def test_a_new_episode_is_not_analysed_again_on_opening(env):
    sid = _open(env).json()["session_id"]
    assert main.db.get_session(main.CON, sid)["tok_version"] == main.nlp.TOK_VERSION


def test_ttml_opens_too(env):
    sid = _open(env, format="ttml", text=TTML).json()["session_id"]
    assert [x["text"] for x in _segs(sid)] == ["Bon dia, Maria."]


def test_opening_it_again_is_the_same_session_and_keeps_what_was_recorded(env):
    sid = _open(env).json()["session_id"]
    segs = _segs(sid)
    segs[0]["audio_file"] = "asb-1.mp3"
    main.db.update_transcript(main.CON, sid, json.dumps(segs), "-", "netflix", "t")
    assert _open(env).json()["session_id"] == sid
    assert _segs(sid)[0]["audio_file"] == "asb-1.mp3"
    assert _open(env, episode="999").json()["session_id"] != sid


def _translated(sid):
    """Asks for the second line's translation, as the overlay does."""
    return main._segment_es_at(sid, 1, _segs(sid)[1]["start"], best=True)


def test_opening_it_again_keeps_the_translations(env, monkeypatch):
    """Every reload asked DeepL for the same lines, out of the month's allowance."""
    asked = []
    monkeypatch.setattr(deepl, "translate", lambda text, context="": asked.append(text) or "Hoy llueve mucho.")
    sid = _open(env).json()["session_id"]
    assert _translated(sid)[1:] == ("Hoy llueve mucho.", "deepl")
    _open(env)
    assert _translated(sid)[1:] == ("Hoy llueve mucho.", "deepl")
    assert asked == ["Avui plou molt."]
    # the line says something else now: that translation isn't its own
    _open(env, text=VTT.replace("molt", "poc"))
    assert "text_es" not in _segs(sid)[1]


def test_the_same_episode_in_another_language_is_another_session(env):
    sid = _open(env).json()["session_id"]
    env.post("/api/settings", json={"language": "fr"})
    assert _open(env, lang="fr").json()["session_id"] != sid


@pytest.mark.parametrize("kw,code", [
    ({"text": "nothing"}, 422), ({"site": "evil"}, 422), ({"episode": "../x"}, 422),
    ({"format": "exe"}, 422), ({"text": "x" * 6_000_000}, 422)])
def test_what_is_not_an_episode_is_refused(env, kw, code):
    assert _open(env, **kw).status_code == code
    assert main.db.count_sessions(main.CON, "asbplayer") == 0


def test_a_track_in_another_language_is_refused(env):
    """The study language changed while the file was on its way: it would be saved
    under the wrong language."""
    r = _open(env, lang="fr")
    assert r.status_code == 409 and r.json()["error_key"] == "err.subs_lang"


def test_the_guide_knows_the_extension_works(env):
    _open(env)
    g = env.get("/api/netflix/guide").json()
    assert g["ext"] is True and g["sites"] == ["netflix"]


def _close_and_open():
    """What closing the app and opening it again leaves in memory."""
    main._NF_STATE.clear()
    main._NF_STATE.update(main._nf_fresh())


def test_the_extension_is_still_there_after_closing_the_app(env):
    """The Streaming page asked for it again each time the app was opened."""
    env.get("/?embed=netflix")
    _close_and_open()
    assert env.get("/api/netflix/guide").json()["ext"] is True


@pytest.mark.parametrize("path, there", [
    ("netflix:80", True), ("disney:80", True), ("web:80", True), ("asbplayer:Episode 1", False)])
def test_the_episodes_it_brought_show_it_is_there(env, path, there):
    """From before the app remembered. asbplayer's came without it."""
    main.db.create_session(main.CON, language="ca", title="x", source_type="asbplayer", media_path=path,
                           srt_source="srt", model_size="-", duration_secs=1, transcript_json="[]")
    assert env.get("/api/netflix/guide").json()["ext"] is there


def test_not_being_able_to_note_it_down_does_not_stop_the_video(env, monkeypatch):
    def full(_):
        raise OSError("disk full")
    monkeypatch.setattr(config, "write_settings", full)
    assert env.get("/?embed=netflix").status_code == 200
    assert env.get("/api/netflix/guide").json()["ext"] is True


def test_guests_cannot_use_them():
    assert {"/api/streaming/open", "/api/streaming/clip"} <= main._ADMIN_POSTS


# ---------- the recording ----------

def _clip(env, sid, audio=b"webm", image=WEBP, **kw):
    data = {"session_id": sid, "segment_index": 0, "seg_start": 1.0, "start": 0.4, "end": 2.4} | kw
    files = {}
    if audio is not None:
        files["audio"] = ("a.webm", audio, "audio/webm")
    if image is not None:
        files["image"] = ("i.webp", image, "image/webp")
    return env.post("/api/streaming/clip", data=data, files=files)


@pytest.fixture
def cuts(monkeypatch):
    done = []

    def cut(src, start, end, out):
        done.append((open(src, "rb").read(), start, end))
        open(out, "wb").write(b"MP3")
    monkeypatch.setattr(media, "cut_recording", cut)
    return done


def test_the_line_keeps_its_sound_and_image(env, cuts):
    sid = _open(env).json()["session_id"]
    r = _clip(env, sid).json()
    assert cuts == [(b"webm", 0.4, 2.4)]
    assert r["segment_index"] == 0 and r["image_warning"] is None
    seg = _segs(sid)[0]
    assert (seg["audio_file"], seg["image_file"]) == (r["audio_file"], r["image_file"])
    assert (config.MEDIA_DIR / r["audio_file"]).read_bytes() == b"MP3"
    assert (config.MEDIA_DIR / r["image_file"]).read_bytes() == WEBP
    assert r["audio_file"].endswith(".mp3") and r["image_file"].endswith(".webp")
    assert sorted(p.name for p in config.MEDIA_DIR.iterdir()) == sorted(
        [r["audio_file"], r["image_file"]])               # the recording itself is not kept


def test_the_line_is_the_one_that_starts_there(env, cuts):
    """The list was replaced while it was recording: the index is an old one."""
    sid = _open(env).json()["session_id"]
    assert _clip(env, sid, segment_index=0, seg_start=4.0).json()["segment_index"] == 1
    assert _clip(env, sid, segment_index=0, seg_start=77.0).status_code == 400


def test_only_sound_or_only_image(env, cuts):
    sid = _open(env).json()["session_id"]
    r = _clip(env, sid, image=None).json()
    assert r["audio_file"] and r["image_file"] == ""
    r = _clip(env, sid, audio=None, segment_index=1, seg_start=4.0).json()
    assert r["audio_file"] == "" and r["image_file"]


def test_a_recording_that_cannot_be_read_says_so(env, monkeypatch):
    sid = _open(env).json()["session_id"]

    def cut(*a):
        raise subprocess.CalledProcessError(1, "ffmpeg")
    monkeypatch.setattr(media, "cut_recording", cut)
    r = _clip(env, sid, image=None)
    assert r.status_code == 502 and r.json()["error_key"] == "err.clip"
    assert not list(config.MEDIA_DIR.iterdir())


@pytest.mark.parametrize("kw", [
    {"image": b"GIF89a", "audio": None}, {"start": 3.0, "end": 2.0}, {"end": 500.0},
    {"audio": None, "image": None}])
def test_a_wrong_recording_is_refused(env, cuts, kw):
    sid = _open(env).json()["session_id"]
    assert _clip(env, sid, **kw).status_code in (400, 422)
    assert not list(config.MEDIA_DIR.iterdir()) and not cuts


def test_only_for_streaming_sessions(env, cuts):
    sid = main.db.create_session(main.CON, title="t", source_type="local", media_path="/x",
                                 srt_source="srt", model_size="-", duration_secs=1.0,
                                 transcript_json="[]", language="ca")
    assert _clip(env, sid).status_code == 404


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sin ffmpeg")
def test_a_real_recording_becomes_an_mp3_of_that_length(tmp_path):
    """The browser's webm has no index: jumping into it before opening it failed."""
    src, out = tmp_path / "a.webm", tmp_path / "a.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=4", "-c:a",
                    "libopus", "-live", "1", "-f", "webm", str(src)], check=True)
    media.cut_recording(str(src), 1.0, 3.0, str(out))
    assert media.duration(str(out)) == pytest.approx(2.5, abs=0.15)     # with 0.25 s on each side


def test_the_title_can_arrive_later(env):
    """The extension only sees it while Netflix's controls show."""
    sid = _open(env, title="Netflix").json()["session_id"]

    def rename(title, episode="81234567"):
        r = env.post("/api/streaming/title", json={"site": "netflix", "episode": episode, "title": title})
        return r.status_code, main.db.get_session(main.CON, sid)["title"]
    assert rename("  Harness  E1 ") == (200, "Harness E1")
    assert rename("") == (200, "Harness E1") and rename("Netflix") == (200, "Harness E1")
    assert rename("Otro", episode="9") == (200, "Harness E1"), "another episode's"


# ---------- with asbplayer as well ----------

@pytest.mark.parametrize("site, other", [("netflix", "disney"), ("disney", "netflix")])
def test_asbplayer_records_in_the_tab_of_that_site(env, monkeypatch, site, other):
    """These sessions are called by their number, not by the name of the subtitles
    asbplayer knows: without this, the order went to any tab."""
    tabs = {"netflix": "https://www.netflix.com/watch/1", "disney": "https://www.disneyplus.com/play/1"}

    def media_of(*sites):
        return {"media": [{"id": w, "url": tabs[w], "title": "x", "type": "streaming",
                           "loadedSubtitles": [{"fileName": "Harness"}]} for w in sites]}
    s = main.db.get_session(main.CON, _open(env, site=site).json()["session_id"])
    monkeypatch.setattr(main, "_asb_site", lambda m: next(
        (w for w, url in tabs.items() if m and m.get("url") == url), None))
    monkeypatch.setattr(main.asbws.HUB, "call", lambda *a, **k: media_of(other, site))
    assert main._asb_tab(dict(s))["id"] == site
    monkeypatch.setattr(main.asbws.HUB, "call", lambda *a, **k: media_of(other))
    with pytest.raises(main.asbws.AsbError):
        main._asb_tab(dict(s))


def test_what_asbplayer_records_reaches_the_card_that_asked(env, monkeypatch):
    """With both extensions on, asbplayer sends the recording under the name of its
    own subtitles: it was kept in another session of the same episode, and the card
    waited 14 s and came out without voice or picture."""
    from tests.test_netflix import FakeHub
    hub = FakeHub(cues=[{"text": t, "start": a, "end": b, "track": 0} for t, a, b in (
        ("Bon dia, Maria.", 1000, 3000), ("Avui plou molt.", 4000, 6000))])
    monkeypatch.setattr(main.asbws, "HUB", hub)
    monkeypatch.setattr(main, "_asb_capture_timeout", lambda seg: 0.2)
    sid = _open(env).json()["session_id"]
    r = env.post("/api/asbplayer/capture", json={"session_id": sid, "segment_index": 1})
    assert r.status_code == 200, r.text
    assert r.json()["audio_file"] and r.json()["image_file"]
    assert _segs(sid)[1]["audio_file"] == r.json()["audio_file"]
    assert "audio_file" not in _segs(sid)[0]
    assert len(env.get("/api/sessions").json()) == 1, "one episode, one session"


@pytest.mark.parametrize("recorded", [True, False])
def test_what_asbplayer_records_too_late_does_not_record_the_card_twice(env, cuts, monkeypatch, recorded):
    """It took so long that the extension recorded the line. Its recording replaced
    the good one, or opened the same episode as another session."""
    from tests.test_netflix import FakeHub
    hub = FakeHub(capture=False)
    monkeypatch.setattr(main.asbws, "HUB", hub)
    monkeypatch.setattr(main, "_asb_capture_timeout", lambda seg: 0.05)
    sid = _open(env).json()["session_id"]
    r = env.post("/api/asbplayer/capture", json={"session_id": sid, "segment_index": 1})
    assert r.json()["error_key"] == "err.asb_capture_timeout"
    if recorded:
        ours = _clip(env, sid, segment_index=1, seg_start=4.0).json()
    before = env.get("/api/asbplayer/events").json()["last"]
    hub.capture = True
    hub.call("mine-subtitle", {"postMineAction": 3, "fields": {"Frase": "Avui plou molt."}})
    line = _segs(sid)[1]
    if recorded:
        assert (line["audio_file"], line["image_file"]) == (ours["audio_file"], ours["image_file"])
    else:
        assert line["audio_file"], "nobody had recorded it: it is still good for the line"
    assert len(env.get("/api/sessions").json()) == 1, "one episode, one session"
    assert all(e["quiet"] for e in env.get(f"/api/asbplayer/events?after={before}").json()["events"])


def test_a_card_made_from_asbplayer_itself_goes_where_it_always_did(env, monkeypatch):
    from tests.test_netflix import FakeHub
    hub = FakeHub()
    monkeypatch.setattr(main.asbws, "HUB", hub)
    sid = _open(env).json()["session_id"]
    hub.call("mine-subtitle", {"postMineAction": 3, "fields": {"Frase": "Avui plou molt."}})
    assert not any(x.get("audio_file") for x in _segs(sid))


# ---------- its picture in the library ----------

# a real still WebP, one pixel
STILL = base64.b64decode("UklGRiQAAABXRUJQVlA4IBgAAAAwAQCdASoBAAEAAgA0JaQAA3AA/vuUAAA=")


def _animated():
    """An animated WebP like webp.js writes: each frame, a still one inside ANMF."""
    frame = bytes(12) + bytes([80, 0, 0, 0]) + STILL[12:]
    data = (b"WEBP" + b"VP8X" + struct.pack("<I", 10) + bytes([2]) + bytes(9)
            + b"ANIM" + struct.pack("<I", 6) + bytes(6)
            + (b"ANMF" + struct.pack("<I", len(frame)) + frame) * 2)
    return b"RIFF" + struct.pack("<I", len(data)) + data


def _thumb(env, sid):
    """The one the library shows, once made."""
    row = next(s for s in env.get("/api/sessions").json() if s["id"] == sid)
    return row["thumb"] and (config.MEDIA_DIR / f"thumb-{sid}.jpg").read_bytes()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg is not installed")
def test_the_first_picture_of_an_episode_is_its_thumbnail(env):
    """The library showed an empty television for everything on Netflix."""
    sid = _open(env).json()["session_id"]
    assert _thumb(env, sid) is None and _thumb(env, sid) is None
    # what earlier versions left when they found no video
    (config.MEDIA_DIR / f"thumb-{sid}.failed").touch()
    assert _clip(env, sid, audio=None, image=_animated()).status_code == 200
    assert _thumb(env, sid)[:2] == b"\xff\xd8"
    (config.MEDIA_DIR / f"thumb-{sid}.jpg").write_bytes(b"the first one")
    _clip(env, sid, audio=None, image=_animated())
    assert _thumb(env, sid) == b"the first one"


def test_a_picture_that_cannot_be_read_leaves_nothing_behind(env):
    sid = _open(env).json()["session_id"]
    assert _clip(env, sid, audio=None).status_code == 200
    assert _thumb(env, sid) is None
    env.delete(f"/api/sessions/{sid}")
    assert not list(config.MEDIA_DIR.glob("*thumb-*"))
