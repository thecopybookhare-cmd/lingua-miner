"""A card that came out without voice: which ones they are, and recording the line
again into the card that was already made."""
import json

import pytest
from fastapi.testclient import TestClient

from app import anki, asbws, config, main, media

LINES = [{"start": 1.0, "end": 3.0, "text": "Bon dia, Maria.", "tokens": []},
         {"start": 4.0, "end": 6.0, "text": "Avui plou molt.", "tokens": []}]


class Anki:
    """An open Anki, with what LinguaMiner asks of AnkiConnect."""

    def __init__(self):
        self.up, self.notes, self.media, self.calls = True, {}, {}, []

    def invoke(self, action, **p):
        if not self.up:
            raise OSError("closed")
        self.calls.append(action)
        if action == "modelNames":
            return [config.NOTE_TYPE]
        if action == "modelFieldNames":
            return config.NOTE_FIELDS
        if action == "deckNames":
            return ["LinguaMiner::Català"]
        if action == "storeMediaFile":
            self.media[p["filename"]] = p["data"]
        if action == "addNote":
            f = p["note"]["fields"]
            if any(n["Paraula"] == f["Paraula"] for n in self.notes.values()):
                raise anki.AnkiError("cannot create note because it is a duplicate")
            self.notes[len(self.notes) + 1] = dict(f)
            return len(self.notes)
        if action == "notesInfo":
            return [{"noteId": i, "fields": {k: {"value": v, "order": 0} for k, v in self.notes[i].items()}}
                    if i in self.notes else {} for i in p["notes"]]
        if action == "updateNoteFields":
            if p["note"]["id"] not in self.notes:
                raise anki.AnkiError("note was not found")
            self.notes[p["note"]["id"]].update(p["note"]["fields"])
        return None


@pytest.fixture
def their(monkeypatch):
    a = Anki()
    monkeypatch.setattr(anki, "invoke", a.invoke)
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}) if a.up else (None, {}))
    return a


@pytest.fixture
def env(tmp_path, monkeypatch, their):
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    config.MEDIA_DIR.mkdir()
    main.CON = main.db.connect(tmp_path / "t.db")
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "ca"})
    monkeypatch.setattr(main.translate, "sentence", lambda t: "ES")
    monkeypatch.setattr(main, "_word_info", lambda sel, frase: {
        "lemma": sel.lower(), "pos": "VERB", "headword": "", "gloss_key": sel.lower(), "word_es": "es"})
    monkeypatch.setattr(main, "_definition_text", lambda *a: "")
    return c


def _session(source_type="asbplayer", media_path="netflix:81234567", srt_source="netflix"):
    return main.db.create_session(
        main.CON, title="Merlí", source_type=source_type, media_path=media_path,
        srt_source=srt_source, model_size="-", duration_secs=6, transcript_json=json.dumps(LINES),
        language="ca", tok_version=main.nlp.TOK_VERSION)


def _mine(env, sid, word="plou", line=1):
    return env.post("/api/cards/mine", json={"session_id": sid, "segment_index": line,
                                             "selection": word}).json()


def _record(sid, line=1, audio="asb-1.mp3", image="asb-1.webp"):
    """What /api/streaming/clip leaves in the line."""
    for name in filter(None, (audio, image)):
        (config.MEDIA_DIR / name).write_bytes(b"x")
    segs = json.loads(main.db.get_session(main.CON, sid)["transcript_json"])
    segs[line].update(audio_file=audio, image_file=image)
    main.db.update_transcript(main.CON, sid, json.dumps(segs), "-", "netflix", main.nlp.TOK_VERSION)


def _day(env):
    return env.get("/api/cards/day", params={"date": main.db._now()[:10]}).json()["cards"]


def _again(env, cid):
    return env.post(f"/api/cards/{cid}/record-again")


def _row(cid):
    r = main.CON.execute("SELECT * FROM cards WHERE id=?", (cid,)).fetchone()
    return dict(r) if r else None


# ---------- which cards have no voice ----------

def test_a_card_of_a_line_nobody_recorded_has_no_voice(env):
    r = _mine(env, _session())
    assert r["sent_now"] and r["netflix"] == "offline"
    (c,) = _day(env)
    assert (c["id"], c["no_voice"], c["at"]) == (r["card_id"], True, 4.0)


def test_the_recorded_one_has_it(env):
    sid = _session()
    _record(sid)
    _mine(env, sid)
    (c,) = _day(env)
    assert (c["no_voice"], c["at"]) == (False, None)


def test_the_note_asbplayer_filled_in_has_its_voice(env, their, monkeypatch):
    """asbplayer in two windows records straight into the note: here audio_file
    stays empty, and the note is the one that knows."""
    def record(s, idx, note_id, frase):
        their.notes[note_id]["Audio"] = "[sound:asbplayer.mp3]"
    monkeypatch.setattr(main, "_asb_record", record)
    hub = type("Hub", (), {"connected": True})()
    monkeypatch.setattr(asbws, "HUB", hub)
    r = _mine(env, _session(media_path="asbplayer:Merlí.srt", srt_source="asbplayer"))
    assert r["netflix"] == "requested" and _row(r["card_id"])["audio_file"] == ""
    assert [c["no_voice"] for c in _day(env)] == [False]


def test_with_anki_closed_nothing_is_said_of_a_note_that_may_have_it(env, their):
    _mine(env, _session())
    their.up = False
    assert [c["no_voice"] for c in _day(env)] == [False]
    # one that never got to Anki can't have been filled in by anybody
    _mine(env, _session(), "molt")
    assert [(c["word"], c["no_voice"]) for c in _day(env)] == [("plou", False), ("molt", True)]


def test_a_note_deleted_in_anki_has_nothing_to_record(env, their):
    _mine(env, _session())
    their.notes.clear()
    assert [c["no_voice"] for c in _day(env)] == [False]


def test_a_text_has_no_voice_by_nature(env, monkeypatch):
    monkeypatch.setattr(main.piper_tts, "speak", lambda t: "")
    _mine(env, _session("text", "book.txt", "text"))
    assert [c["no_voice"] for c in _day(env)] == [False]


def test_the_cards_asbplayer_sends_by_itself_are_left_alone(env):
    main._record_card({"paraula": "gos", "lema": "gos", "pos": "", "paraula_es": "perro",
                       "frase": "Un gos.", "frase_es": "", "freq_rank": "", "font": ""}, 5)
    assert [c["no_voice"] for c in _day(env)] == [False]


def test_a_card_anki_refused_is_not_marked(env, their):
    their.notes[9] = {"Paraula": "plou", "Audio": ""}       # theirs, from before
    assert _mine(env, _session())["duplicate"]
    assert [c["no_voice"] for c in _day(env)] == [False]


def test_without_the_episode_id_there_is_no_way_back(env):
    _mine(env, _session(media_path="asbplayer:Merlí.srt", srt_source="asbplayer"))
    assert [(c["no_voice"], c["at"]) for c in _day(env)] == [(True, None)]


# ---------- the voice, into the card already made ----------

def test_the_recording_goes_into_the_note_that_is_already_there(env, their):
    sid = _session()
    cid = _mine(env, sid)["card_id"]
    assert their.notes[1]["Audio"] == ""
    _record(sid)
    assert _again(env, cid).json() == {"ok": True}
    assert len(their.notes) == 1 and their.calls.count("addNote") == 1
    assert their.notes[1]["Audio"] == "[sound:asb-1.mp3]"
    assert their.notes[1]["Imatge"] == '<img src="asb-1.webp">'
    assert their.notes[1]["Paraula"] == "plou" and their.notes[1]["Frase"] == "Avui plou molt."
    assert set(their.media) == {"asb-1.mp3", "asb-1.webp"}
    assert (_row(cid)["audio_file"], _row(cid)["image_file"]) == ("asb-1.mp3", "asb-1.webp")
    assert [c["no_voice"] for c in _day(env)] == [False]


def test_a_card_still_waiting_for_anki_leaves_with_its_voice(env, their):
    their.up = False
    sid = _session()
    r = _mine(env, sid)
    assert r["netflix"] == "pending"
    _record(sid)
    assert _again(env, r["card_id"]).json() == {"ok": True}
    their.up = True
    env.post("/api/anki/flush")
    assert [n["Audio"] for n in their.notes.values()] == ["[sound:asb-1.mp3]"]


def test_with_anki_closed_a_sent_card_stays_as_it_was(env, their):
    """Half done would be worse: it would count as having voice, and in Anki it
    wouldn't."""
    sid = _session()
    cid = _mine(env, sid)["card_id"]
    _record(sid)
    their.up = False
    r = _again(env, cid)
    assert r.status_code == 409 and r.json()["error_key"] == "err.anki_closed"
    assert _row(cid)["audio_file"] == ""
    their.up = True
    assert _again(env, cid).json() == {"ok": True}


def test_a_voice_that_is_already_there_is_not_replaced(env, their):
    """The second click, or a guest: it only fills in what is missing."""
    sid = _session()
    cid = _mine(env, sid)["card_id"]
    their.notes[1]["Audio"] = "[sound:mine.mp3]"
    _record(sid)
    assert _again(env, cid).json() == {"ok": True}
    assert their.notes[1]["Audio"] == "[sound:mine.mp3]"


def test_a_line_that_is_still_not_recorded_says_so(env):
    cid = _mine(env, _session())["card_id"]
    r = _again(env, cid)
    assert r.status_code == 502 and r.json()["error_key"] == "err.no_voice"
    assert _again(env, "nope").status_code == 404


def test_a_line_that_moved_is_found_and_one_that_is_gone_is_not_replaced(env):
    sid = _session()
    cid = _mine(env, sid)["card_id"]
    def put(*segs):
        main.db.update_transcript(main.CON, sid, json.dumps(segs), "-", "netflix", main.nlp.TOK_VERSION)
    other = {"start": 2.0, "end": 3.0, "text": "Una altra cosa.", "tokens": [], "audio_file": "other.mp3"}
    put(LINES[0], other)
    assert _again(env, cid).json()["error_key"] == "err.line_gone"
    put(LINES[0], other, LINES[1])
    _record(sid, 2)
    assert _again(env, cid).json() == {"ok": True}
    assert _row(cid)["audio_file"] == "asb-1.mp3"


# ---------- making the same card again ----------

def test_the_same_card_made_again_gives_its_voice_to_the_first(env, their):
    """Who goes back to the line makes the card as always: Anki refuses the second
    one, and its voice is what was missing."""
    sid = _session()
    first = _mine(env, sid)["card_id"]
    _record(sid)
    r = _mine(env, sid)
    assert (r["voiced"], r["duplicate"], r["sent_now"]) == (True, False, False)
    assert [n["Audio"] for n in their.notes.values()] == ["[sound:asb-1.mp3]"]
    assert _row(first)["audio_file"] == "asb-1.mp3"
    assert [c["id"] for c in _day(env)] == [first]


def test_also_when_both_waited_for_anki(env, their):
    their.up = False
    sid = _session()
    _mine(env, sid)
    _record(sid)
    _mine(env, sid)
    their.up = True
    env.post("/api/anki/flush")
    assert [n["Audio"] for n in their.notes.values()] == ["[sound:asb-1.mp3]"]
    assert len(_day(env)) == 1 and main.db.pending_cards(main.CON) == []


def test_the_voice_of_another_line_is_not_for_it(env, their):
    """The same word in another line: another sentence, another voice."""
    sid = _session()
    _mine(env, sid, "plou", 1)
    _record(sid, 0)
    r = _mine(env, sid, "plou", 0)
    assert (r["voiced"], r["duplicate"]) == (False, True)
    assert their.notes[1]["Audio"] == ""


# ---------- a video of theirs: cut again ----------

@pytest.fixture
def cuts(monkeypatch):
    """ffmpeg, that at first can't read the file."""
    done = {"ok": False, "audio": []}

    def cut(src, start, end, out, trim=False):
        if not done["ok"]:
            raise OSError("no such file")
        done["audio"].append((str(src), start, end))
        open(out, "wb").write(b"MP3")

    def picture(*a, **k):
        if not done["ok"]:
            raise OSError("no such file")
        open(next(x for x in a if str(x).startswith(str(config.MEDIA_DIR))), "wb").write(b"IMG")
    monkeypatch.setattr(media, "cut_audio", cut)
    monkeypatch.setattr(media, "snapshot", picture)
    monkeypatch.setattr(media, "animated_clip", picture)
    return done


def test_a_local_video_is_cut_again(env, their, cuts):
    cid = _mine(env, _session("local", "/films/a.mp4", "srt"))["card_id"]
    (c,) = _day(env)
    assert (c["no_voice"], c["at"], c["source_type"]) == (True, None, "local")
    assert _again(env, cid).json()["error_key"] == "err.no_voice"
    cuts["ok"] = True
    assert _again(env, cid).json() == {"ok": True}
    assert cuts["audio"] == [("/films/a.mp4", 4.0, 6.0)]
    assert their.notes[1]["Audio"] == f"[sound:{_row(cid)['audio_file']}]"
    assert their.notes[1]["Imatge"].endswith('.webp">')


def test_a_film_put_on_time_is_cut_where_the_line_is_said(env, cuts):
    sid = _session("local", "/films/a.mp4", "srt")
    cid = _mine(env, sid)["card_id"]
    env.post(f"/api/sessions/{sid}/sync", json={"offset": 10, "rate": 1.5})
    cuts["ok"] = True
    assert _again(env, cid).json() == {"ok": True}
    assert cuts["audio"] == [("/films/a.mp4", 16.0, 19.0)]


def test_the_voice_covers_the_whole_sentence_of_the_card(env, cuts):
    """With the previous line added by hand, or by the setting."""
    sid = _session("local", "/films/a.mp4", "srt")
    r = env.post("/api/cards", json={"session_id": sid, "segment_index": 1, "paraula": "plou",
                                     "lema": "ploure", "frase": "Bon dia, Maria. Avui plou molt."}).json()
    cuts["ok"] = True
    assert _again(env, r["card_id"]).json() == {"ok": True}
    assert cuts["audio"] == [("/films/a.mp4", 1.0, 6.0)]


def test_a_local_card_without_voice_is_marked_with_anki_closed_too(env, their, cuts):
    _mine(env, _session("local", "/films/a.mp4", "srt"))
    their.up = False
    assert [c["no_voice"] for c in _day(env)] == [True]


# ---------- the way back to the line ----------

@pytest.mark.parametrize("media_path, url", [
    ("netflix:81234567", "https://www.netflix.com/watch/81234567?t=4"),
    ("disney:ab-12", "https://www.disneyplus.com/play/ab-12")])
def test_the_episode_opens_at_the_line(env, monkeypatch, media_path, url):
    opened = []
    monkeypatch.setattr(main, "_in_chrome", lambda u: opened.append(u) or True)
    cid = _mine(env, _session(media_path=media_path, srt_source=media_path.split(":")[0]))["card_id"]
    assert env.post("/api/netflix/open", json={"card": cid}).json() == {"ok": True}
    assert opened == [url]


def test_only_a_card_with_its_episode_opens_one(env, monkeypatch):
    monkeypatch.setattr(main, "_in_chrome", lambda u: pytest.fail(u))
    cid = _mine(env, _session("local", "netflix:1", "srt"))["card_id"]
    for card in (cid, "nope"):
        assert env.post("/api/netflix/open", json={"card": card}).status_code == 404
