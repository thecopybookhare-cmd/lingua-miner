"""The subtitles of the files a person opens: an .srt in an old encoding, and the tracks a
video carries inside."""
import json
import shutil
import struct
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, db, jobs, media, subs

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="no ffmpeg")


@pytest.fixture
def c(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "CON", db.connect(tmp_path / "t.db"))
    return TestClient(main.app)


def study(lang):
    config.write_settings({"language": lang, "language_chosen": True})


def cue(text):
    return f"1\r\n00:00:01,000 --> 00:00:02,500\r\n{text}\r\n\r\n"


# ---------- the encoding of a file ----------

@pytest.mark.parametrize("lang,encoding,said", [
    ("fr", "utf-8", "Où est la sœur du garçon ?"),
    ("fr", "utf-8-sig", "Où est la sœur du garçon ?"),
    ("fr", "utf-16", "Où est la sœur du garçon ?"),             # with its mark, little endian
    ("fr", "cp1252", "Où est la sœur du garçon ?"),
    ("ca", "cp1252", "Això és l'última cançó, Núria."),
    ("es", "latin-1", "¿Mañana vendrá el pingüino?"),
    ("de", "cp1252", "Schöne Grüße, großer Bär."),
    ("ru", "cp1251", "Привет, как твои дела сегодня?"),
    ("ja", "cp932", "今日はとても寒いですね。"),
    ("ko", "cp949", "오늘은 날씨가 정말 춥네요."),
    ("zh", "gb18030", "你知道他今天为什么没有来吗？"),
    ("zh", "big5", "你知道他今天為什麼沒有來嗎？"),
    ("yue", "big5hkscs", "佢今日點解冇嚟呀？我唔知道。"),
    ("yue", "gb18030", "你知道他今天为什么没有来吗？"),
])
def test_a_file_is_read_in_its_encoding(lang, encoding, said):
    assert said in subs.read_text(cue(said).encode(encoding), lang)


def test_utf16_the_other_way_round():
    raw = b"\xfe\xff" + cue("Où est-elle ?").encode("utf-16-be")
    assert [x["text"] for x in subs.parse_subtitles(subs.read_text(raw, "fr"))] == ["Où est-elle ?"]


@pytest.mark.parametrize("lang", ["fr", "ru", "zh", "ja", "ko"])
def test_a_damaged_byte_does_not_spoil_a_good_file(lang):
    """Read whole as if it were an old one, every accent would come out wrong. Before,
    only the damaged letter did."""
    said = {"fr": "Où étais-tu, ma chère sœur ?", "ru": "Где ты был вчера?", "zh": "你昨天在哪里？",
            "ja": "昨日どこにいたの？", "ko": "어제 어디 있었어?"}[lang]
    raw = cue(said).encode() + b"2\r\n00:00:03,000 --> 00:00:04,000\r\n\xff.\r\n"
    text = subs.read_text(raw, lang)
    assert said in text and text.count("\ufffd") == 1


def test_what_fits_nowhere_is_read_as_before():
    raw = cue("abc").encode() + b"\xff\xff\xff"
    assert "abc" in subs.read_text(raw, "ja")


def test_an_attached_file_keeps_its_accents(c):
    study("fr")
    sid = db.create_session(main.CON, title="x", source_type="local", media_path="/x.mp4", srt_source="none",
                            model_size="-", duration_secs=60, transcript_json="[]", language="fr")
    r = c.post(f"/api/sessions/{sid}/subtitles", files={"file": ("a.srt", cue("Déjà vu, garçon.").encode("cp1252"))})
    assert r.json() == {"segments": 1}
    assert json.loads(db.get_session(main.CON, sid)["transcript_json"])[0]["text"] == "Déjà vu, garçon."


# ---------- the commands of an .ass ----------

ASS = """[Script Info]
ScriptType: v4.00+

[V4+ Styles]
Format: Name, Fontname, Fontsize
Style: Default,Arial,20

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "".join(f"Dialogue: {x}\n" for x in (
    r"0,0:00:01.00,0:00:02.50,Default,,0,0,0,,{\an8\fad(200,200)}Bonjour,\Nmon ami.",
    r"0,0:00:03.00,0:00:04.00,Kara,,0,0,0,karaoke,{\k20}Fran{\kf30}çois {\k40}chante",
    r"1,0:00:03.00,0:00:04.00,Sign,,0,0,0,,{\p1\c&H0000FF&}m 0 0 l 100 0 100 50{\p0}",
    r"0,0:00:05.00,0:00:06.00,Default,,0,0,0,,{\pos(10,20)}{\p1}m 0 0 l 9 9{\p0}Deux, trois",
    # the same sign in two layers, and moving: an event for each frame
    r"0,0:00:07.00,0:00:07.04,Sign,,0,0,0,,{\pos(1,1)}SORTIE",
    r"1,0:00:07.00,0:00:07.04,Sign,,0,0,0,,{\pos(1,1)}SORTIE",
    r"0,0:00:07.04,0:00:08.00,Sign,,0,0,0,,{\pos(2,1)}SORTIE"))
SAID = [(1, 2.5, "Bonjour, mon ami."), (3, 4, "François chante"), (5, 6, "Deux, trois"), (7, 8, "SORTIE")]


def test_only_what_is_said_comes_out_of_an_ass():
    assert [(x["start"], x["end"], x["text"]) for x in subs.parse_ass(ASS)] == SAID


def test_neither_does_an_srt_leave_its_commands():
    assert [x["text"] for x in subs.parse_subtitles(cue(r"{\an8}Bonjour {mon} ami"))] == ["Bonjour {mon} ami"]


# ---------- which track ----------

def sub(index, lang="", title="", *flags, codec="subrip", kind="subtitle"):
    """A track, as ffprobe tells it."""
    return media._track({"index": index, "codec_type": kind, "codec_name": codec, "tags": {"language": lang, "title": title},
                         "disposition": dict.fromkeys(flags, 1)})


def sound(index, lang="", *flags, codec="aac"):
    return sub(index, lang, "", *flags, codec=codec, kind="audio")


FR = ["fr", "fra", "fre"]


@pytest.mark.parametrize("tracks,wanted", [
    ([sub(2, "eng", "", "default"), sub(3, "fre")], [3]),
    ([sub(2, "fr-CA"), sub(3, "fra", "", "default")], [3, 2]),
    ([sub(2, "fre", "", "hearing_impaired"), sub(3, "fre")], [3, 2]),
    ([sub(2, "fre", "SDH", "default"), sub(3, "fre")], [3, 2]),
    # signs, or what the director says: only if they are asked for
    ([sub(2, "fre", "", "forced"), sub(3, "eng")], []),
    ([sub(2, "fre", "Forcés"), sub(3, "fre")], [3]),
    ([sub(2, "fre", "", "comment")], []),
    # nobody says they are in French
    ([sub(2, "", "Français"), sub(3, "eng")], []),
    ([sub(2, "fre", codec="hdmv_pgs_subtitle"), sub(3, "fre", codec="dvd_subtitle")], []),
])
def test_the_ones_in_the_language_studied(tracks, wanted):
    assert [t["index"] for t in media.lines_in(tracks, FR)] == wanted


@pytest.mark.parametrize("tracks,wanted", [
    ([sound(1, "eng", "default"), sound(2, "fre")], 2),
    ([sound(1, "fre", "comment"), sound(2, "fre")], 2),
    ([sound(1, "fre", "visual_impaired"), sound(2, "fre"), sound(3, "fre", "default")], 3),
    ([sound(1, "eng", "default"), sound(2, "")], None),
    ([sound(1, "fre")], None),                       # the only one: there is nothing to choose
])
def test_the_sound_in_the_language_studied(tracks, wanted):
    got = media.sound_in(tracks, FR)
    assert (got and got["index"]) == wanted


# ---------- opening a video ----------

LINES = ["Bonjour, je cherche une chambre.", "Il ne reste plus rien.", "Essayez chez le boulanger.",
         "Il a claqué la porte.", "Alors dormez dans la grange."]


def srt(lines, raw="utf-8"):
    return "".join(f"{i}\n00:00:0{i},000 --> 00:00:0{i},800\n{x}\n\n" for i, x in enumerate(lines, 1)).encode(raw)


def film(folder, name, tracks, sounds=(), codec="copy"):
    """A 2-second video with these tracks: [(what is inside the file, how it is called,
    language, title, flags)], and a sound of its own pitch for each of `sounds`."""
    args, maps, tags = ["-f", "lavfi", "-i", "testsrc=s=64x36:r=5:d=2"], ["-map", "0"], []
    for i, lang in enumerate(sounds):
        args += ["-f", "lavfi", "-i", f"sine=frequency={440 * (i + 1)}:sample_rate={(44100, 48000)[i % 2]}:duration=2"]
        maps += ["-map", str(i + 1)]
        tags += [f"-metadata:s:a:{i}", f"language={lang}"]
    for i, (raw, kind, lang, title, *flags) in enumerate(tracks):
        f = folder / f"in{i}.{kind}"
        f.write_bytes(raw)
        args += ["-f", kind, "-i", str(f)]
        maps += ["-map", str(i + 1 + len(sounds))]
        tags += [f"-metadata:s:s:{i}", f"language={lang}", f"-metadata:s:s:{i}", f"title={title}",
                 f"-disposition:s:{i}", flags[0] if flags else "0"]
    out = folder / name
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, *maps, "-c:v", "mpeg4", "-c:a", "aac", "-c:s", codec, *tags, str(out)],
                   check=True, timeout=60)
    return out


def job(c, r):
    assert "job_id" in r.json(), r.text
    for _ in range(600):
        j = c.get(f"/api/jobs/{r.json()['job_id']}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError(f"it doesn't end: {j}")


def bring(c, path):
    """Opens it, like «Abrir archivo». (its session, what it carries inside)"""
    with path.open("rb") as f:
        j = job(c, c.post("/api/sessions/upload", files={"file": (path.name, f)}))
    assert j["status"] == "done", j
    sid = j["result"]["session_id"]
    return c.get(f"/api/sessions/{sid}").json(), c.get(f"/api/sessions/{sid}/tracks").json()


def said(s):
    return [x["text"] for x in s["transcript"]]


@pytest.fixture
def ran(monkeypatch):
    """What ffmpeg was asked for."""
    cmds, real = [], media._ffmpeg
    monkeypatch.setattr(media, "_ffmpeg", lambda cmd, *a, **k: cmds.append(cmd) or real(cmd, *a, **k))
    return cmds


@needs_ffmpeg
def test_a_film_opens_with_its_own_subtitles(c, tmp_path, ran):
    study("fr")
    s, inside = bring(c, film(tmp_path, "La grange [VO] 50% d'été.mkv", [
        (srt(["Hello."] * 5), "srt", "eng", "English", "default"),
        (srt(["LA GRANGE"]), "srt", "fre", "", "forced"),
        (srt([f"(VOIX) {x}" for x in LINES]), "srt", "fre", "SDH", "hearing_impaired"),
        (srt(LINES), "srt", "fre", "Complets")], sounds=("eng", "fre")))
    assert said(s) == LINES and s["srt_source"] == "track" and s["transcript"][0]["tokens"]
    assert (s["transcript"][0]["start"], s["transcript"][0]["end"]) == pytest.approx((1, 1.8), abs=0.05)
    assert len(ran) == 1, "the film was read a single time"
    playing = Path(db.get_session(main.CON, s["id"])["media_path"])
    assert playing.suffix == ".mp4"
    heard = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=sample_rate",
                            "-of", "csv=p=0", str(playing)], capture_output=True, text=True).stdout.split()
    assert heard == ["48000"], "the French sound, and not the dubbed one"
    # and the rest can be chosen, the ones in French first
    assert [(t["lang"], t["title"], t["forced"], t["deaf"]) for t in inside["tracks"]] == [
        ("fre", "", True, False), ("fre", "SDH", False, True), ("fre", "Complets", False, False), ("eng", "English", False, False)]
    assert s["model_size"] == str(inside["tracks"][2]["index"]), "which one is on"
    assert not inside["pictures"]
    assert sorted(f.suffix for f in config.DL_DIR.iterdir()) == [".mkv", ".mp4"], "nothing else is left behind"


@needs_ffmpeg
def test_an_mp4_too_and_it_is_not_converted(c, tmp_path, ran):
    study("fr")
    s, inside = bring(c, film(tmp_path, "a.mp4", [(srt(["Hello."] * 5), "srt", "eng", ""), (srt(LINES), "srt", "fre", "")],
                              sounds=("eng", "fre"), codec="mov_text"))
    assert said(s) == LINES and len(inside["tracks"]) == 2
    assert [f.suffix for f in config.DL_DIR.iterdir()] == [".mp4"]


@needs_ffmpeg
def test_the_signs_nobody_marked_are_not_taken_for_the_dialogue(c, tmp_path):
    study("fr")
    s, _ = bring(c, film(tmp_path, "a.mkv", [(srt(["LA GRANGE"]), "srt", "fre", ""), (srt(LINES), "srt", "fre", "")]))
    assert said(s) == LINES


@needs_ffmpeg
def test_what_is_inside_can_be_ass_or_in_an_old_encoding(c, tmp_path):
    study("fr")
    s, inside = bring(c, film(tmp_path, "a.mkv", [(ASS.encode(), "ass", "fre", ""), (srt(LINES, "cp1252"), "srt", "eng", "")]))
    assert said(s) == [x[2] for x in SAID]
    job(c, c.post(f"/api/sessions/{s['id']}/track", json={"index": inside["tracks"][1]["index"]}))
    assert said(c.get(f"/api/sessions/{s['id']}").json()) == LINES


@needs_ffmpeg
def test_it_does_not_guess_the_language(c, tmp_path):
    study("fr")
    s, inside = bring(c, film(tmp_path, "a.mkv", [(srt(LINES), "srt", "", "Français"), (srt(LINES), "srt", "eng", "")]))
    assert s["transcript"] == [] and s["srt_source"] == "none"
    assert [(t["lang"], t["title"]) for t in inside["tracks"]] == [("", "Français"), ("eng", "")]


@needs_ffmpeg
def test_thirty_tracks_and_an_empty_one(c, tmp_path):
    study("fr")
    tracks = [(b"", "srt", "fre", "Vide")] + [(srt(["Hi."]), "srt", "eng", f"T{i}") for i in range(29)]
    s, inside = bring(c, film(tmp_path, "a.mkv", tracks))
    assert s["transcript"] == [] and len(inside["tracks"]) == 30
    j = job(c, c.post(f"/api/sessions/{s['id']}/track", json={"index": inside["tracks"][0]["index"]}))
    assert (j["status"], j["key"]) == ("error", "err.track_empty")
    assert c.get(f"/api/sessions/{s['id']}").json()["srt_source"] == "none"


def pictures():
    """A subtitle of a Blu-ray (PGS): two little squares."""
    def part(t, kind, body):
        return b"PG" + struct.pack(">IIBH", t * 90000, 0, kind, len(body)) + body
    rle = (b"\1" * 8 + b"\0\0") * 4
    shown = (0x16, struct.pack(">HHBHBBBBHBBHH", 64, 36, 16, 0, 128, 0, 0, 1, 0, 0, 0, 10, 10))
    where = (0x17, struct.pack(">BBHHHH", 1, 0, 10, 10, 8, 4))
    drawn = (0x15, struct.pack(">HBB", 0, 0, 0xC0) + (len(rle) + 4).to_bytes(3, "big") + struct.pack(">HH", 8, 4) + rle)
    return b"".join(part(1, k, b) for k, b in (shown, where, (0x14, bytes([0, 0, 1, 235, 128, 128, 255])), drawn, (0x80, b"")))


@needs_ffmpeg
def test_pictures_can_not_be_read(c, tmp_path):
    study("fr")
    s, inside = bring(c, film(tmp_path, "a.mkv", [(pictures(), "sup", "fre", "")]))
    assert s["transcript"] == [] and inside == {"tracks": [], "pictures": True}


@needs_ffmpeg
def test_with_others_that_can_be_read_pictures_are_not_mentioned(c, tmp_path):
    study("fr")
    _, inside = bring(c, film(tmp_path, "a.mkv", [(pictures(), "sup", "fre", ""), (srt(LINES), "srt", "eng", "")]))
    assert [t["lang"] for t in inside["tracks"]] == ["eng"] and not inside["pictures"]


# ---------- nothing of this stops the video from opening ----------

@needs_ffmpeg
def test_a_track_that_can_not_be_read_does_not_stop_the_conversion(c, tmp_path, monkeypatch):
    study("fr")
    real = media._ffmpeg

    def broken(cmd, *a, **k):
        return (1, "no", 0.0) if any("lines-" in x for x in cmd) else real(cmd, *a, **k)
    monkeypatch.setattr(media, "_ffmpeg", broken)
    s, inside = bring(c, film(tmp_path, "a.mkv", [(srt(LINES), "srt", "fre", "")]))
    assert s["transcript"] == [] and s["duration_secs"] > 1 and len(inside["tracks"]) == 1


@needs_ffmpeg
def test_nor_does_anything_that_fails_on_the_way(c, tmp_path, monkeypatch):
    study("fr")
    monkeypatch.setattr(subs, "parse_subtitles", lambda text: 1 / 0)
    s, _ = bring(c, film(tmp_path, "a.mkv", [(srt(LINES), "srt", "fre", "")]))
    assert s["transcript"] == [] and s["duration_secs"] > 1


@needs_ffmpeg
def test_a_file_cut_off_halfway_opens_with_what_it_has(c, tmp_path):
    study("fr")
    whole = film(tmp_path, "a.mkv", [(srt(LINES), "srt", "fre", "")])
    whole.write_bytes(whole.read_bytes()[:-300])
    got = said(bring(c, whole)[0])
    assert len(got) < 5 and got == LINES[:len(got)]


def test_without_ffprobe_there_is_nothing_inside(tmp_path, monkeypatch):
    monkeypatch.setattr(media, "_exe", lambda name: str(tmp_path / "nowhere"))
    assert media.inside(tmp_path / "a.mkv") == ([], 0.0)


# ---------- choosing another ----------

@pytest.fixture
def opened(c, tmp_path):
    study("fr")
    s, inside = bring(c, film(tmp_path, "a.mkv", [(srt(LINES), "srt", "fre", ""), (srt(["Hello."] * 3), "srt", "eng", "")]))
    return s["id"], {t["lang"]: t["index"] for t in inside["tracks"]}


@needs_ffmpeg
def test_another_track_replaces_the_lines(c, opened):
    sid, at = opened
    db.set_sync(main.CON, sid, 3.0, 1.0)                 # the ones before went late
    j = job(c, c.post(f"/api/sessions/{sid}/track", json={"index": at["eng"]}))
    assert j["result"] == {"segments": 3}
    s = c.get(f"/api/sessions/{sid}").json()
    assert said(s) == ["Hello."] * 3 and (s["srt_source"], s["model_size"]) == ("track", str(at["eng"]))
    assert s["sub_offset"] == 0
    assert sorted(f.suffix for f in config.DL_DIR.iterdir()) == [".mkv", ".mp4"]


@needs_ffmpeg
def test_what_was_transcribed_is_kept_and_can_come_back(c, opened):
    sid, at = opened
    mine = [{"start": 1, "end": 2, "text": "Ce que j'ai entendu.", "words": [], "tokens": [], "logprob": 0}]
    db.save_whisper(main.CON, sid, json.dumps(mine), "small", "[[0, 2000]]", main.nlp.TOK_VERSION)
    assert not c.get(f"/api/sessions/{sid}").json()["kept"]
    job(c, c.post(f"/api/sessions/{sid}/track", json={"index": at["eng"]}))
    assert c.get(f"/api/sessions/{sid}").json()["kept"]
    assert c.post(f"/api/sessions/{sid}/transcribe", json={"kept": True}).json() == {"job_id": None, "ready": True}
    s = c.get(f"/api/sessions/{sid}").json()
    assert said(s) == ["Ce que j'ai entendu."] and s["srt_source"] == "whisper" and not s["kept"]


@needs_ffmpeg
def test_a_transcription_under_way_stops(c, opened):
    sid, at = opened
    go = []
    jid = jobs.start(lambda jid: [time.sleep(0.01) for _ in iter(lambda: bool(go), True)], label=f"transcribe:{sid}")
    try:
        job(c, c.post(f"/api/sessions/{sid}/track", json={"index": at["fre"]}))
        assert sid in main._TR_STOP, "before its next save, it sees that others were put on"
    finally:
        go.append(1)
        main._TR_STOP.discard(sid)
    assert jobs.get(jid)


@needs_ffmpeg
def test_a_track_that_is_not_there(c, opened):
    sid, at = opened
    for index in (0, 99, -1):                              # 0: the picture
        r = c.post(f"/api/sessions/{sid}/track", json={"index": index})
        assert (r.status_code, r.json()["error_key"]) == (404, "err.track_gone")
    # the original was deleted by hand: the video still opens
    next(config.DL_DIR.glob("*.mkv")).unlink()
    assert c.get(f"/api/sessions/{sid}/tracks").json() == {"tracks": [], "pictures": False}
    assert c.post(f"/api/sessions/{sid}/track", json={"index": at["eng"]}).status_code == 404
    assert c.get("/api/sessions/nada/tracks").status_code == 404
    assert c.post("/api/sessions/nada/track", json={"index": 1}).status_code == 404


@needs_ffmpeg
def test_deleting_the_session_takes_the_original_too(c, opened):
    sid, _ = opened
    c.delete(f"/api/sessions/{sid}")
    assert list(config.DL_DIR.iterdir()) == []


def test_only_the_files_a_person_opened_are_looked_into(c, tmp_path, monkeypatch):
    monkeypatch.setattr(media, "inside", lambda src: pytest.fail("it isn't theirs"))
    for kind, path in (("stream", "https://a/b.mkv"), ("asbplayer", "web:1"), ("text", str(config.DL_DIR / "a.txt")),
                       ("local", str(tmp_path / "sample.mp4"))):
        sid = db.create_session(main.CON, title="x", source_type=kind, media_path=path, srt_source="none",
                                model_size="-", duration_secs=60, transcript_json="[]")
        assert c.get(f"/api/sessions/{sid}/tracks").json() == {"tracks": [], "pictures": False}


def test_guests_do_not_change_the_track(c, monkeypatch):
    monkeypatch.setattr(main, "_is_local_client", lambda request: False)
    assert c.post("/api/sessions/x/track", json={"index": 1}).json()["error_key"] == "err.host_only"


@needs_ffmpeg
def test_an_mp4_opens_without_ffmpeg(c, tmp_path, monkeypatch):
    """It isn't converted: until now it didn't need it."""
    study("fr")
    mp4, real = film(tmp_path, "a.mp4", [(srt(LINES), "srt", "fre", "")], codec="mov_text"), media._exe
    monkeypatch.setattr(media, "_exe", lambda name: "/nowhere/ffmpeg" if name == "ffmpeg" else real(name))
    s, _ = bring(c, mp4)
    assert s["transcript"] == [] and s["duration_secs"] > 1
