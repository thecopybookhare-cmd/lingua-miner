"""The subtitles of the files a person opens: an .srt in an old encoding, and the tracks a
video carries inside."""
import base64
import json
import re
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


@pytest.mark.parametrize("lang,raw,line", [
    ("ru", cue("Привет, как дела?").encode("cp1251"), "Привет, как дела?"),
    ("ja", cue("今日はとても寒いですね。").encode("cp932"), "今日はとても寒いですね。"),
    ("fr", cue("Où est la sœur du garçon ?").encode("utf-16"), "Où est la sœur du garçon ?"),
    ("fr", cue("Où étais-tu, ma chère sœur ? \0").encode().replace(b"\0", b"\xff"), "Où étais-tu, ma chère sœur ? \ufffd"),
])
def test_over_a_page_it_is_read_the_same(c, lang, raw, line):
    study(lang)
    body = {"site": "web", "episode": "film1", "title": "Film", "page": "https://ok.example/1", "lang": lang, "own": True, "duration": 60}
    r = c.post("/api/streaming/open", json={**body, "format": "file", "text": base64.b64encode(raw).decode()})
    s = c.get(f"/api/sessions/{r.json()['session_id']}").json()
    assert [x["text"] for x in s["transcript"]] == [line] and s["srt_source"] == "srt"
    r = c.post("/api/streaming/open", json={**body, "format": "file", "text": "a"})
    assert r.status_code == 422 and r.json()["error_key"] == "err.no_subs", "not even base64"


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


def test_an_ass_can_be_attached(c):
    study("fr")
    sid = db.create_session(main.CON, title="x", source_type="local", media_path="/x.mp4", srt_source="none",
                            model_size="-", duration_secs=60, transcript_json="[]", language="fr")
    r = c.post(f"/api/sessions/{sid}/subtitles", files={"file": ("Film.ASS", ASS.encode("cp1252"))})
    assert r.json() == {"segments": len(SAID)}


@pytest.mark.parametrize("name", ["a.srt", "a.vtt", "a.ass", "Film.FR.SRT", "a.ssa"])
def test_subtitles_opened_as_if_they_were_the_video_say_what_to_do(c, name):
    study("fr")
    before = sorted(config.DL_DIR.iterdir())
    r = c.post("/api/sessions/upload", files={"file": (name, srt(["Bonjour."]))})
    assert r.status_code == 400 and r.json()["error_key"] == "err.only_subs"
    assert db.list_sessions(main.CON) == [] and sorted(config.DL_DIR.iterdir()) == before


def test_only_what_can_be_opened_is_offered():
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")
    offered = {i: re.search(rf'id="{i}"[^>]* accept="([^"]*)"', html)[1].split(",") for i in ("file-input", "subs-input")}
    assert not set(subs.FILES) & set(offered["file-input"]) and set(offered["subs-input"]) == set(subs.FILES)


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


@pytest.mark.parametrize("tracks,silent", [
    ([sound(1, "eng", codec="ac3")], True),
    ([sound(1, "eng")], False),
    ([sound(1, "eng", "default"), sound(2, "fre", codec="dts")], True),        # the French one is kept
    # nothing in French: ffmpeg takes the one marked, or the one with more channels
    ([sound(1, "eng"), sound(2, "spa", "default", codec="eac3")], True),
    ([sound(1, "eng"), {**sound(2, "spa", codec="truehd"), "channels": 8}], True),
    ([sound(1, "eng"), sound(2, "spa", codec="ac3")], False),
    ([], False),
])
def test_the_sound_that_no_browser_plays(tracks, silent):
    assert media.unheard(tracks, media.sound_in(tracks, FR)) is silent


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
                            "-of", "csv=p=0", str(playing)], capture_output=True, text=True, encoding="utf-8").stdout.split()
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


def surround(path):
    """The same film with its sound as in a cinema, and the voice in the middle channel."""
    out = path.with_name("5.1 " + path.name)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-map", "0", "-c", "copy", "-af",
                    "aformat=channel_layouts=mono,pan=5.1|FC=c0", "-c:a", "ac3", str(out)], check=True, timeout=60)
    return out


def streams(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,channels", "-of", "json", str(path)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return [(x["codec_name"], x.get("channels")) for x in json.loads(out)["streams"]]


@needs_ffmpeg
def test_the_sound_of_a_cinema_is_heard_in_the_browser(c, tmp_path, ran):
    """It opened in silence: no browser plays AC3 inside an mp4."""
    study("fr")
    s, _ = bring(c, surround(film(tmp_path, "a.mkv", [(srt(LINES), "srt", "fre", "")], sounds=("fre",))))
    playing = db.get_session(main.CON, s["id"])["media_path"]
    assert streams(playing) == [("mpeg4", None), ("aac", 2)], "the picture as it was"
    assert said(s) == LINES and len(ran) == 1
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", playing, "-f", "s16le", "-c:a", "pcm_s16le", "-"], capture_output=True).stdout
    both = struct.unpack(f"<{len(raw) // 2}h", raw)
    assert min(max(both[::2]), max(both[1::2])) > 2000, "the voice is in both sides"      # it was 4096


@needs_ffmpeg
def test_a_sound_that_can_not_be_decoded_does_not_stop_the_film(c, tmp_path, monkeypatch):
    study("fr")
    mkv, real = surround(film(tmp_path, "a.mkv", [(srt(LINES), "srt", "fre", "")], sounds=("fre",))), media._ffmpeg
    monkeypatch.setattr(media, "_ffmpeg", lambda cmd, *a, **k: (69, "no", 0.0) if "aac" in cmd else real(cmd, *a, **k))
    s, _ = bring(c, mkv)
    assert streams(db.get_session(main.CON, s["id"])["media_path"]) == [("mpeg4", None), ("ac3", 6)] and said(s) == LINES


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


# ---------- in the player ----------

LINE = {"start": 1, "end": 2, "text": "Bonjour.", "tokens": []}
OPEN = {"id": "A", "title": "La grange.mkv", "source_type": "local", "srt_source": "none", "model_size": "-", "transcript": [],
        "word_statuses": {}, "duration_secs": 60, "resume_pos": 0, "media_url": "/media-file/A", "kept": False}
TRACKS = {"pictures": False, "tracks": [
    {"index": 4, "lang": "fre", "title": "", "forced": True, "deaf": False},
    {"index": 5, "lang": "fr-ca", "title": "<b>VFQ</b>", "forced": False, "deaf": False},
    {"index": 2, "lang": "", "title": "Ripeado", "forced": False, "deaf": True},
    {"index": 3, "lang": "", "title": "", "forced": False, "deaf": False}]}
PLAYER = """
  const posts = [], f = fetch;
  fetch = (u, o) => { if (o && o.method === 'POST') posts.push([String(u), typeof o.body === 'string' ? JSON.parse(o.body) : '']); return f(u, o); };
  const wait = async () => { for (let i = 0; i < 300; i++) await null; await new Promise((r) => setImmediate(r)); };
  setImmediate = (r) => Promise.resolve().then(r);
  const shown = (...ids) => ids.filter((id) => !$(id).hidden);
  await openSession('A'); await wait(); posts.length = 0;
"""


def player(tmp_path, code, session=None, tracks=None, **answers):
    from tests.fakebrowser import run_page
    r = run_page(tmp_path, [{"eval": PLAYER + code}], responses={
        "/api/settings": {"language": "fr", "languages": [], "ui_lang": "es"}, "/api/sessions/A": {**OPEN, **(session or {})},
        "/api/sessions/A/tracks": tracks or TRACKS, "POST /api/sessions/A/track": {"job_id": "J"},
        "/api/jobs/J": {"status": "done", "progress": 1, "key": "", "args": [], "message": "", "result": {"segments": 7}}, **answers})
    assert not r["errors"], r["errors"]
    return r["results"][0]


needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


@needs_node
def test_the_column_offers_the_ones_the_video_brings(tmp_path):
    rows, title, hint, on = player(tmp_path, """return [trackRows().map((r) => [r.index, r.name, r.note, r.on]),
      $('empty-title').textContent, $('empty-hint').textContent, shown('tracks', 'transcribe-btn', 'kept-btn')];""")
    assert rows == [[4, "Francés", "Solo los carteles", False], [5, "Francés canadiense", "<b>VFQ</b>", False],
                    [2, "Ripeado", "Para sordos", False], [3, "Subtítulos 4", "", False]]
    assert title == "Este vídeo trae subtítulos" and "Transcribir" in hint and on == ["tracks", "transcribe-btn"]


@needs_node
@pytest.mark.parametrize("pictures", [True, False])
def test_without_any_that_can_be_read_it_can_still_be_transcribed(tmp_path, pictures):
    title, hint, on = player(tmp_path, """return [$('empty-title').textContent, $('empty-hint').textContent,
      shown('tracks', 'transcribe-btn', 'tracks-btn')];""", tracks={"tracks": [], "pictures": pictures})
    assert title == "Este vídeo aún no tiene subtítulos" and on == ["transcribe-btn"]
    assert ("imágenes" in hint) == pictures and "Transcribir" in hint


@needs_node
def test_choosing_one_puts_it_on(tmp_path):
    got = player(tmp_path, """LIVE = { sid: 'A', jid: 'T' }; await useTrack(5); await wait();
      return [posts.filter((p) => p[0].endsWith('/track')), $('toast').textContent, LIVE];""")
    assert got == [[["/api/sessions/A/track", {"index": 5}]], "7 subtítulos cargados", None]


@needs_node
def test_if_it_can_not_be_read_it_says_so_and_nothing_changes(tmp_path):
    fail = {"status": "error", "progress": 0, "key": "err.track_empty", "args": [], "message": "x", "result": None}
    got = player(tmp_path, """LIVE = { sid: 'A', jid: 'T' }; await useTrack(5); await wait();
      return [$('toast').textContent, !!LIVE, $('tracks-says').textContent, trackRows().length];""", **{"/api/jobs/J": fail})
    assert got == ["Esos subtítulos están vacíos o no se pueden leer.", True, "", 4]


@needs_node
def test_with_one_on_the_menu_offers_the_others(tmp_path):
    got = player(tmp_path, """openMoreMenu(); const menu = shown('tracks-btn'); $('tracks-btn').onclick();
      const offer = [shown('subs-empty', 'tracks', 'redo-title', 'redo-cancel', 'empty-title', 'kept-btn'), $('redo-title').textContent];
      const on = trackRows().filter((r) => r.on).map((r) => r.index);
      await useTrack(5); return [menu, offer, on, posts.length, PANEL_MODE];""",
                 session={"transcript": [LINE], "srt_source": "track", "model_size": "5", "kept": True})
    assert got == [["tracks-btn"], [["subs-empty", "tracks", "redo-title", "redo-cancel", "kept-btn"], "Cambiar los subtítulos"],
                   [5], 0, "subs"], "the one there already is not read again"


@needs_node
def test_lines_arriving_do_not_close_the_list(tmp_path):
    got = player(tmp_path, """LIVE = { sid: 'A', jid: 'T' }; $('tracks-btn').onclick(); renderSegs();
      const during = [PANEL_MODE, shown('tracks', 'redo-title', 'transcribe-btn', 'empty-wait')];
      await useTrack(5); await wait(); return [during, PANEL_MODE];""", session={"transcript": [LINE], "srt_source": "whisper"})
    assert got == [["empty", ["tracks", "redo-title"]], "subs"]


@needs_node
def test_what_was_transcribed_can_be_asked_for(tmp_path):
    got = player(tmp_path, """$('model-select').value = 'small'; await $('kept-btn').onclick(); await wait(); return posts;""",
                 session={"transcript": [LINE], "srt_source": "track", "model_size": "5", "kept": True},
                 **{"POST /api/sessions/A/transcribe": {"job_id": None, "ready": True}})
    assert [p for p in got if p[0].endswith("/transcribe")] == [
        ["/api/sessions/A/transcribe", {"model": "small", "start": 0, "kept": True}]]


def test_a_file_that_opens_with_lines_says_so():
    """Like a link: they are on, and it can be transcribed instead."""
    js = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text(encoding="utf-8")
    handler = js[js.index('$("file-input").onchange'):]
    assert "openNew(res.session_id)" in handler[:handler.index("\n};")]
