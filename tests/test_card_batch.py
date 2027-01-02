"""The cards of several words in one go (/api/cards/batch), and what the list of «Best
words» asks for before (/api/words/brief)."""
import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import config, jobs, main, media
from tests.test_record_again import Anki

LINES = [{"start": 10.0 * i, "end": 10.0 * i + 3, "text": f"Avui plou {w}.", "tokens": []}
         for i, w in enumerate(("molt", "poc", "fort", "arreu"))]


@pytest.fixture
def their(monkeypatch):
    a = Anki()
    monkeypatch.setattr(main.anki, "invoke", a.invoke)
    monkeypatch.setattr(main.anki, "find_port", lambda p=None: (8765, {}) if a.up else (None, {}))
    return a


@pytest.fixture
def cuts(monkeypatch):
    """What is asked of ffmpeg: (what, from, until)."""
    done = []
    monkeypatch.setattr(media, "cut_audio", lambda src, a, b, out, **k: done.append(("audio", a, b)))
    monkeypatch.setattr(media, "snapshot", lambda src, t, out, **k: done.append(("image", t, t)))
    monkeypatch.setattr(media, "animated_clip", lambda src, a, b, out, **k: done.append(("clip", a, b)))
    return done


@pytest.fixture
def env(tmp_path, monkeypatch, their, cuts):
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    config.MEDIA_DIR.mkdir()
    main.CON = main.db.connect(tmp_path / "t.db")
    monkeypatch.setattr(jobs, "JOBS", {})
    c = TestClient(main.app)
    c.post("/api/settings", json={"language": "ca"})
    monkeypatch.setattr(main.translate, "sentence", lambda t: "ES " + t)
    monkeypatch.setattr(main, "_word_info", lambda sel, frase: {
        "lemma": sel.lower(), "pos": "ADV", "headword": "", "gloss_key": sel.lower(), "word_es": "es " + sel,
        "sentence": frase, "own_form": False, "mt": False, "as_verb": False, "other": None, "reflexive": False})
    monkeypatch.setattr(main, "_definition_text", lambda *a: "")
    monkeypatch.setattr(main, "_word_senses", lambda sel, info, es: ([], info["word_es"], False))
    return c


def _session(source_type="local"):
    return main.db.create_session(
        main.CON, title="Merlí", source_type=source_type, media_path="/film.mp4", srt_source="srt",
        model_size="-", duration_secs=60, transcript_json=json.dumps(LINES), language="ca",
        tok_version=main.nlp.TOK_VERSION)


WORDS = ("molt", "poc", "fort", "arreu")


def _body(sid, *lines, **more):
    return {"session_id": sid, "words": [{"segment_index": i, "seg_start": LINES[i]["start"], "selection": WORDS[i],
                                          "lemma": WORDS[i]} for i in lines], **more}


def _wait(c, jid, secs=20):
    for _ in range(int(secs / 0.02)):
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("the job doesn't end")


def _batch(c, *a, **k):
    r = c.post("/api/cards/batch", json=_body(*a, **k))
    assert r.status_code == 200, r.text
    return _wait(c, r.json()["job_id"])


def _cards():
    """Without what no two cards share."""
    rows = [dict(r) for r in main.CON.execute("SELECT * FROM cards ORDER BY segment_index").fetchall()]
    for r in rows:
        for k in ("id", "created_at", "anki_note_id"):
            r.pop(k)
        r["audio_file"], r["image_file"] = r["audio_file"][-4:], r["image_file"][-4:]
    return rows


def test_they_are_the_same_cards_as_by_hand(env, their, cuts):
    """Also with the subtitles moved: the sound and the picture are those of the film."""
    sid = _session()
    for i in (0, 2):
        env.post("/api/cards/mine", json={"session_id": sid, "segment_index": i, "selection": WORDS[i],
                                          "seg_start": LINES[i]["start"], "offset": 2.5, "rate": 1.05})
    by_hand, hand_cuts = _cards(), cuts[:]
    main.CON.execute("DELETE FROM cards")
    main.CON.commit()
    cuts.clear()
    their.notes.clear()
    j = _batch(env, sid, 0, 2, offset=2.5, rate=1.05)
    assert j["status"] == "done"
    assert _cards() == by_hand and cuts == hand_cuts
    assert ("audio", 23.5, 26.65) in [(k, round(a, 2), round(b, 2)) for k, a, b in cuts]


def test_it_says_which_were_made_and_which_were_not(env, monkeypatch):
    sid, build = _session(), main._build_preview

    def one_breaks(s, idx, *a, **k):
        if idx == 1:
            raise RuntimeError("the disk is full")
        return build(s, idx, *a, **k)
    monkeypatch.setattr(main, "_build_preview", one_breaks)
    body = _body(sid, 0, 1, 2)
    body["words"].append({"segment_index": 1, "seg_start": 99.0, "selection": "lluny", "lemma": "lluny"})
    r = _wait(env, env.post("/api/cards/batch", json=body).json()["job_id"])["result"]
    assert [(m["lemma"], m["voice"], m["queued"], m["status"]) for m in r["made"]] == [
        ("molt", True, False, "learning"), ("fort", True, False, "learning")], "the next ones go on"
    assert [(m["lemma"], m["why"]) for m in r["missed"]] == [("poc", "failed"), ("lluny", "gone")]
    assert (r["total"], r["stopped"]) == (4, False)


def test_with_anki_closed_they_wait_in_the_queue(env, their):
    their.up = False
    r = _batch(env, _session(), 0, 1)["result"]
    assert [m["queued"] for m in r["made"]] == [True, True]
    assert len(main.db.pending_cards(main.CON)) == 2


def test_a_word_with_a_card_does_not_get_another(env, their):
    sid = _session()
    env.post("/api/cards/mine", json={"session_id": sid, "segment_index": 0, "selection": "molt"})
    env.post("/api/words/status", json={"lemma": "molt", "status": "unknown"})     # and even marked as new
    r = _batch(env, sid, 0, 1, 1)["result"]
    assert [m["lemma"] for m in r["made"]] == ["poc"]
    assert [(m["lemma"], m["why"]) for m in r["missed"]] == [("molt", "dup"), ("poc", "dup")]
    assert len(_cards()) == 2
    # the one Anki had already, from before LinguaMiner
    their.notes[99] = {"Paraula": "fort"}
    r = _batch(env, sid, 2)["result"]
    assert (r["made"], r["missed"][0]["why"]) == ([], "dup")


def _held(monkeypatch):
    """Making a card waits for `go`."""
    go, build, at_once, most = threading.Semaphore(0), main._build_preview, [0], [0]

    def slow(*a, **k):
        at_once[0] += 1
        most[0] = max(most[0], at_once[0])
        assert go.acquire(timeout=20)
        at_once[0] -= 1
        return build(*a, **k)
    monkeypatch.setattr(main, "_build_preview", slow)
    return go, most


def _until(what, secs=10):
    for _ in range(int(secs / 0.02)):
        if what():
            return
        time.sleep(0.02)
    raise AssertionError("it doesn't happen")


def test_pressed_twice_there_is_one_job(env, monkeypatch):
    go, _ = _held(monkeypatch)
    sid = _session()
    a = env.post("/api/cards/batch", json=_body(sid, 0, 1)).json()
    b = env.post("/api/cards/batch", json=_body(sid, 0, 1)).json()
    assert b == {"job_id": a["job_id"], "already_running": True}
    assert env.get("/api/cards/batch").json()["job_id"] == a["job_id"], "the page finds it again when reloaded"
    go.release(4)
    _wait(env, a["job_id"])
    assert len(_cards()) == 2
    got = env.get("/api/cards/batch").json()
    assert got == {"job_id": None, "words": ["molt", "poc"]}


def test_it_says_how_it_goes_and_can_be_stopped(env, monkeypatch):
    go, _ = _held(monkeypatch)
    jid = env.post("/api/cards/batch", json=_body(_session(), 0, 1, 2)).json()["job_id"]
    go.release()
    _until(lambda: len((env.get(f"/api/jobs/{jid}").json()["result"] or {}).get("made", [])) == 1)
    j = env.get(f"/api/jobs/{jid}").json()
    _until(lambda: env.get(f"/api/jobs/{jid}").json()["args"] == [2, 3])
    assert j["key"] == "job.cards" and j["status"] == "running"
    assert env.post(f"/api/cards/batch/{jid}/stop").json() == {"ok": True}
    go.release(3)
    r = _wait(env, jid)["result"]
    assert r["stopped"] and [m["lemma"] for m in r["made"]] == ["molt", "poc"], "the one being made is finished"
    assert r["missed"] == [] and len(_cards()) == 2


def test_changing_the_language_stops_it(env, monkeypatch):
    """The rest would go to the deck of the other language."""
    go, _ = _held(monkeypatch)
    jid = env.post("/api/cards/batch", json=_body(_session(), 0, 1)).json()["job_id"]
    monkeypatch.setattr(main, "_lang", lambda: "fr")
    go.release(2)
    assert _wait(env, jid)["result"]["stopped"] and len(_cards()) == 1


def test_a_guest_has_one_at_a_time_and_only_stops_theirs(env, monkeypatch):
    go, most = _held(monkeypatch)
    sid = _session()
    guest = TestClient(main.app, client=("192.168.1.77", 5000), headers={"host": "192.168.1.5"})
    mine = guest.post("/api/cards/batch", json=_body(sid, 0, 1)).json()["job_id"]
    assert guest.post("/api/cards/batch", json=_body(sid, 2)).json() == {"job_id": mine, "already_running": True}
    host = env.post("/api/cards/batch", json=_body(sid, 2)).json()["job_id"]
    assert host != mine and guest.get("/api/cards/batch").json()["job_id"] == mine
    assert guest.post(f"/api/cards/batch/{host}/stop").status_code == 404
    assert guest.post(f"/api/cards/batch/{mine}/stop").status_code == 200
    go.release(4)
    assert not _wait(env, host)["result"]["stopped"] and _wait(env, mine)["result"]["stopped"]
    assert most[0] == 1, "their cards take turns: never two sets of ffmpeg at once"


def test_what_cannot_be_asked_for(env):
    assert env.post("/api/cards/batch", json=_body("nope", 0)).status_code == 404
    assert env.post("/api/cards/batch", json={"session_id": _session(), "words": []}).status_code == 422
    assert env.post("/api/cards/batch/nope/stop").status_code == 404
    other = jobs.start(lambda jid: "it went on", label="url")
    assert env.post(f"/api/cards/batch/{other}/stop").status_code == 404
    assert _wait(env, other)["result"] == "it went on"


# ---------- the name and the meaning of each word in the list ----------

def test_the_list_says_what_the_card_will_say(env, monkeypatch):
    info = main._word_info
    monkeypatch.setattr(main, "_word_info", lambda sel, frase: {
        **info(sel, frase), "headword": "der Handschuh" if sel == "poc" else "", "word_es": "" if sel == "fort" else "es " + sel})
    monkeypatch.setattr(main, "_word_senses", lambda sel, info, es: ([("fuerte", "ADV")], info["word_es"], False))
    monkeypatch.setattr(main, "_active", lambda *a: 0)
    spent = []
    monkeypatch.setattr(main.deepl, "translate", lambda *a, **k: spent.append(a) or "")
    r = env.post("/api/words/brief", json=_body(_session(), 0, 1, 2)).json()
    assert r["words"] == [{"word": "", "es": "es molt"}, {"word": "der Handschuh", "es": "es poc"},
                          {"word": "", "es": "fuerte"}]
    assert spent == [], "DeepL's quota is for the words somebody looks up"


def test_a_line_that_is_gone_has_nothing_to_say(env):
    body = _body(_session(), 0)
    body["words"][0]["seg_start"] = 77.0
    assert env.post("/api/words/brief", json=body).json() == {"words": [{"word": "", "es": ""}]}
    assert env.post("/api/words/brief", json=_body("nope", 0)).status_code == 404


def test_a_card_can_be_made_without_playing_the_line_again(env, monkeypatch):
    """Over a page its cards go one behind another, and each has had its go at being
    recorded: asbplayer playing one more would do it over the next."""
    played = []
    monkeypatch.setattr(main, "_asb_record", lambda s, idx, note, frase: played.append(idx))
    monkeypatch.setattr(main.asbws, "HUB", type("Hub", (), {"connected": True})())
    sid = _session("asbplayer")
    body = {"session_id": sid, "segment_index": 1, "selection": "poc"}
    r = env.post("/api/cards/mine", json={**body, "replay": False}).json()
    assert (r["voice"], r["netflix"], played) == (False, "", [])
    r = env.post("/api/cards/mine", json={**body, "segment_index": 0, "selection": "molt"}).json()
    assert (r["netflix"], played) == ("requested", [0]), "with Q, as always"
    r = _batch(env, sid, 2)["result"]
    assert ([m["voice"] for m in r["made"]], played) == ([False], [0])


@pytest.mark.parametrize("lemma, known, word", [
    ("personn", False, "personne"),      # «personne ne sait»: spaCy makes one up
    ("chien", True, ""),                 # «chiens»: the page has that one already
    ("personne", False, "")])
def test_a_form_that_is_in_no_dictionary_is_not_shown(env, monkeypatch, lemma, known, word):
    said = "chiens" if known else "Personne"
    look = main._word_info
    monkeypatch.setattr(main, "_word_info", lambda sel, frase: {**look(sel, frase), "lemma": lemma})
    monkeypatch.setattr(main, "_known_word", lambda *terms: known)
    body = _body(_session(), 0)
    body["words"][0]["selection"] = said
    assert env.post("/api/words/brief", json=body).json()["words"][0]["word"] == word
