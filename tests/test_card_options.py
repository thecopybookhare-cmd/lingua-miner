"""What the person chooses for their cards: of a word or of a sentence, with the translation
or only the definition, and in which note type."""
import json
import sqlite3
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import anki, config, failures, main
from tests.test_card_kinds import SENTENCE, Anki
from tests.test_note_types import MIGAKU

LINES = [{"start": 1.0, "end": 3.0, "text": "Angst vor den Wellen.", "tokens": []},
         {"start": 4.0, "end": 6.0, "text": "Die Kugel rollt.", "tokens": []}]


@pytest.fixture
def their(monkeypatch):
    a = Anki(Migaku=MIGAKU, Gaps=["Text", "Extra"], Basic=["Front", "Back"])
    a.types["Gaps"]["cards"] = {"Cloze": {"Front": "{{cloze:Text}}", "Back": "{{cloze:Text}}<br>{{Extra}}"}}
    a.up = True
    monkeypatch.setattr(anki, "invoke", a.invoke)
    monkeypatch.setattr(anki, "find_port", lambda p=None: (8765, {}) if a.up else (None, {}))
    return a


@pytest.fixture
def c(tmp_path, monkeypatch, their):
    failures.reset()
    config.SETTINGS_PATH.unlink(missing_ok=True)
    main.CON = main.db.connect(tmp_path / "t.db")
    client = TestClient(main.app)
    client.post("/api/settings", json={"language": "de"})
    monkeypatch.setattr(main.translate, "sentence", lambda t: "Miedo de las olas.")
    monkeypatch.setattr(main.piper_tts, "speak", lambda t: "")
    monkeypatch.setattr(main, "_word_info", lambda sel, frase: {
        "lemma": sel.lower(), "pos": "NOUN", "headword": "", "gloss_key": sel, "word_es": "ola", "own_form": False})
    monkeypatch.setattr(main, "_word_senses", lambda sel, info, frase_es: ([], "ola", None))
    monkeypatch.setattr(main, "_sense_rows", lambda senses, info: [])
    monkeypatch.setattr(main, "_active", lambda *a: -1)
    monkeypatch.setattr(main, "_definition_text", lambda *a: "onda de agua")
    monkeypatch.setattr(main.userdict, "lookup", lambda term: [])
    client.sid = main.db.create_session(
        main.CON, title="Am Meer", source_type="text", media_path="x", srt_source="-", model_size="-",
        duration_secs=6, transcript_json=json.dumps(LINES), language="de", tok_version=main.nlp.TOK_VERSION)
    yield client
    failures.reset()
    config.SETTINGS_PATH.unlink(missing_ok=True)


def _mine(c, word="Wellen", line=0, **more):
    return c.post("/api/cards/mine", json={"session_id": c.sid, "segment_index": line, "selection": word, **more}).json()


def _choose(c, **body):
    return c.post("/api/anki/note-type", json=body)


# ---------- word or sentence ----------

def test_the_kind_of_card_is_a_setting_and_each_card_keeps_its_own(c, their):
    their.up = False
    _mine(c)
    assert c.post("/api/settings", json={"card_kind": "sentence"}).json()["card_kind"] == "sentence"
    _mine(c, "Angst")
    _mine(c, "Kugel", 1, kind="word")                     # the button of the window says otherwise
    their.up = True
    c.post("/api/anki/flush")
    assert [(n["model"], n["fields"]["Paraula"]) for n in their.notes.values()] == [
        (config.NOTE_TYPE, "Wellen"), (SENTENCE, "Angst"), (config.NOTE_TYPE, "Kugel")]
    assert c.post("/api/settings", json={"card_kind": "poem"}).status_code == 400
    assert c.post("/api/cards/mine", json={"session_id": c.sid, "segment_index": 0, "selection": "x",
                                           "kind": "poem"}).status_code == 422


def test_the_editor_sends_the_kind_too(c, their):
    body = {"session_id": c.sid, "segment_index": 0, "paraula": "Wellen", "lema": "welle",
            "frase": LINES[0]["text"], "definicio": ""}
    c.post("/api/cards", json={**body, "kind": "sentence"})
    assert their.last["model"] == SENTENCE and "<b>Wellen</b>" in their.last["fields"]["Frase"]
    c.post("/api/cards", json=body)
    assert their.last["model"] == config.NOTE_TYPE


def test_a_database_from_before_has_word_cards(tmp_path):
    path = tmp_path / "old.db"
    con = main.db.connect(path)
    main.db.create_card(con, session_id="s", segment_index=0, paraula="gos", lema="gos", pos="", paraula_es="",
                        frase="El gos", frase_es="", freq_rank="", audio_file="", image_file="", font="")
    con.close()
    old = sqlite3.connect(path)
    old.execute("ALTER TABLE cards DROP COLUMN kind")
    old.commit()
    old.close()
    assert [x["kind"] for x in main.db.pending_cards(main.db.connect(path))] == ["word"]


def test_the_exported_file_has_both_note_types(c, their, tmp_path):
    their.up = False
    _mine(c)
    _mine(c, "Angst", kind="sentence")
    r = c.get("/api/cards/export.apkg")
    (tmp_path / "e.apkg").write_bytes(r.content)
    with zipfile.ZipFile(tmp_path / "e.apkg") as z:
        z.extract("collection.anki2", tmp_path)
    con = sqlite3.connect(tmp_path / "collection.anki2")
    models = {int(k): v for k, v in json.loads(con.execute("SELECT models FROM col").fetchone()[0]).items()}
    notes = {models[mid]["name"]: flds.split("\x1f") for mid, flds in con.execute("SELECT mid, flds FROM notes")}
    assert set(notes) == {config.NOTE_TYPE, SENTENCE}
    assert notes[config.NOTE_TYPE][0] == "Wellen" and notes[SENTENCE][0] == "<b>Angst</b> vor den Wellen."
    sentence = next(m for m in models.values() if m["name"] == SENTENCE)
    assert [f["name"] for f in sentence["flds"]] == config.NOTE_FIELDS_SENTENCE
    assert sentence["css"] == anki.styling("sentence")


# ---------- only the definition ----------

def _preview(c, word="Wellen"):
    return c.post("/api/cards/preview", json={"session_id": c.sid, "segment_index": 0, "selection": word}).json()


def test_with_both_the_card_is_as_always(c, their):
    _mine(c)
    f = their.last["fields"]
    assert (f["ParaulaES"], f["FraseES"], f["Definicio"]) == ("ola", "Miedo de las olas.", "onda de agua")


def test_only_the_definition_leaves_the_translations_out(c, their):
    c.post("/api/settings", json={"card_back": "definition"})
    p = _preview(c)
    assert (p["paraula_es"], p["frase_es"], p["definicio"]) == ("", "", "onda de agua")
    _mine(c)
    f = their.last["fields"]
    assert (f["ParaulaES"], f["FraseES"], f["Definicio"]) == ("", "", "onda de agua")
    # and the Words page still says what it means
    word = next(w for w in c.get("/api/words").json()["words"] if w["lemma"] == "wellen")
    assert word["meaning"] == "onda de agua"


def test_the_dictionary_of_the_person_goes_first(c, their, monkeypatch):
    c.post("/api/settings", json={"card_back": "definition"})
    monkeypatch.setattr(main.userdict, "lookup", lambda term: {"Wellen": [
        ("Bewegung des Wassers", "Duden"), ("x" * 900, "Duden"), ("otra", "Segundo")]}.get(term, []))
    lines = _preview(c)["definicio"].split("\n")
    assert lines[0] == "Bewegung des Wassers" and len(lines) == 2
    assert len(lines[1]) < 520 and lines[1].endswith("…")


def test_without_a_definition_the_card_has_the_translation(c, their, monkeypatch):
    c.post("/api/settings", json={"card_back": "definition"})
    monkeypatch.setattr(main, "_definition_text", lambda *a: "")
    _mine(c)
    f = their.last["fields"]
    assert (f["ParaulaES"], f["FraseES"], f["Definicio"]) == ("ola", "Miedo de las olas.", "")


def test_a_sense_that_was_clicked_goes_on_the_card(c, their):
    c.post("/api/settings", json={"card_back": "definition"})
    _mine(c, paraula_es="oleaje")
    f = their.last["fields"]
    assert (f["ParaulaES"], f["Definicio"]) == ("oleaje", "onda de agua")


def test_the_dictionary_form_stays_with_only_the_definition(c, their, monkeypatch):
    """«die Welle»: the article isn't a translation, and it has to be learnt."""
    c.post("/api/settings", json={"card_back": "definition"})
    info = main._word_info("Wellen", "")
    monkeypatch.setattr(main, "_word_info", lambda *a: {**info, "headword": "die Welle"})
    assert _preview(c)["paraula_es"] == "die Welle"


@pytest.mark.parametrize("pos,said", [("NOUN", "water falling\nheavy fall"), ("VERB", "precipitate as rain"),
                                      ("X", "water falling\nheavy fall\na series"), ("ADP", None)])
def test_english_is_explained_in_english(c, monkeypatch, pos, said):
    rows = [("water falling", "noun"), ("heavy fall", "noun"), ("a series", "noun"), ("precipitate as rain", "verb")]
    monkeypatch.setattr(main.wikdict, "has_definitions", lambda: True)
    monkeypatch.setattr(main.wikdict, "definitions", lambda term: rows if term == "rain" else [])
    monkeypatch.setattr(main, "_MOST_DEFINITIONS", 3 if pos == "X" else 2)
    info = {"lemma": "rain", "gloss_key": "rain", "pos": pos, "own_form": False}
    # «in», «at»: WordNet only has the inch and the astatine. Those go with the translation
    assert main._only_definition("rain", info) == (said or "")


# with the real rows of Open English WordNet, cut short
WORDNET = {
    "well": [("in good health", "adj"), ("in a good manner", "adv")],
    "better": [("superior to another", "adj"), ("someone who bets", "noun"), ("in a more excellent manner", "adv")],
    "light": [("of little weight", "adj"), ("electromagnetic radiation", "noun")],
    "lighter": [("a device for lighting cigarettes", "noun")],
    "find": [("come upon", "verb")], "found": [("set up", "verb")],
    "may": [("thorny Eurasian shrub", "noun"), ("the month following April", "name")],
    "china": [("high quality porcelain", "noun")],
    "go to": [("be present at", "verb")], "used to": [("in the habit of", "adj")],
    "get to": [("reach a goal", "verb")],
    "freak out": [("a wild delusion", "noun"), ("lose one's nerve", "verb")],
    "time out": [("a brief suspension of play", "noun")],
    "glass": [("a brittle transparent solid", "noun"), ("a container for drinking", "noun"), ("the quantity it holds", "noun")],
    "glasses": [("a frame that holds a pair of lenses", "noun")],
    "clothe": [("provide with clothes", "verb")], "clothes": [("clothing in general", "noun")],
}


@pytest.mark.parametrize("word, lemma, pos, said", [
    ("better", "well", "ADJ", "superior to another"),              # spaCy: from «well»
    ("better", "well", "ADV", "in a more excellent manner"),
    ("lighter", "light", "ADJ", "of little weight"),               # not the one for cigarettes
    ("found", "find", "VERB", "come upon"),
    ("May", "may", "PROPN", "the month following April"),
    ("China", "china", "PROPN", ""),                               # the country isn't in it
    ("gonna", "go to", "EXPR", ""), ("going to", "go to", "EXPR", ""), ("used to", "used to", "EXPR", ""),
    ("gotta", "get to", "EXPR", ""), ("got to", "get to", "EXPR", "reach a goal"),
    ("freaked out", "freak out", "EXPR", "lose one's nerve"),
    ("time out", "time out", "EXPR", "a brief suspension of play"),
    ("glasses", "glass", "NOUN", "a brittle transparent solid\na frame that holds a pair of lenses\na container for drinking"),
    ("clothes", "clothe", "NOUN", "clothing in general"),
])
def test_the_definition_is_the_one_of_that_word(monkeypatch, word, lemma, pos, said):
    monkeypatch.setattr(main.userdict, "lookup", lambda term: [])
    monkeypatch.setattr(main.wikdict, "has_definitions", lambda: True)
    monkeypatch.setattr(main.wikdict, "definitions", lambda term: WORDNET.get(term.lower(), []))
    info = {"lemma": lemma, "gloss_key": lemma, "pos": pos, "own_form": False}
    assert main._only_definition(word, info) == said


def test_the_cards_of_asbplayer_follow_the_setting(c, their):
    c.post("/api/settings", json={"card_back": "definition"})
    note = {"modelName": config.NOTE_TYPE, "fields": {"Paraula": "Wellen", "Frase": "Angst vor den Wellen."}}
    main._enrich_note(note)
    assert (note["fields"].get("ParaulaES", ""), note["fields"].get("FraseES", "")) == ("", "")
    assert note["fields"]["Definicio"] == "onda de agua"
    note["fields"] = {"Paraula": "Wellen", "Frase": "Angst vor den Wellen.", "ParaulaES": "mías", "FraseES": "mía"}
    main._enrich_note(note)
    assert (note["fields"]["ParaulaES"], note["fields"]["FraseES"]) == ("mías", "mía"), "what was typed stays"


def test_choosing_it_gets_the_dictionary_and_going_back_takes_its_notice_away(c, monkeypatch):
    calls = []
    monkeypatch.setattr(main, "_get_definitions", lambda: calls.append(main._settings()["card_back"]))
    c.post("/api/settings", json={"card_back": "definition"})
    c.post("/api/settings", json={"card_sentences": 2})
    c.post("/api/settings", json={"card_back": "both"})
    assert calls == ["definition", "both"]


# ---------- their note type ----------

def test_choosing_a_note_type_guesses_its_fields_and_the_next_card_goes_there(c, their):
    assert c.get("/api/anki/note-types").json() == {"up": True, "types": ["Basic", "Gaps", "Migaku"]}
    look = c.get("/api/anki/note-type", params={"name": "Migaku"}).json()
    assert look["fields"] == MIGAKU and look["places"]["word"] == "Target Word"
    r = _choose(c, kind="word", name="Migaku").json()
    assert r["places"] == look["places"]
    s = c.get("/api/settings").json()["note_types"]
    assert s["use"] == {"word": "Migaku", "sentence": ""} and s["fields"]["word"]["Migaku"] == look["places"]
    _mine(c)
    assert their.last["model"] == "Migaku" and their.last["fields"]["Target Word"] == "Wellen"
    _choose(c, kind="word", name="")
    _mine(c, "Angst")
    assert their.last["model"] == config.NOTE_TYPE
    # what they had set in the other one is remembered
    places = {**look["places"], "word_tr": "Notes" if "Notes" in MIGAKU else "Images"}
    assert _choose(c, kind="word", name="Migaku", places=places).json()["places"] == places
    # and the cards of a sentence have their own places in it
    assert _choose(c, kind="sentence", name="Migaku").json()["places"] == look["places"]
    assert c.get("/api/anki/note-type", params={"name": "Migaku"}).json()["places"] == places


def test_what_cannot_be_chosen_is_said(c, their):
    def error(**body):
        r = _choose(c, kind="word", **body)
        assert r.status_code in (400, 409)
        return r.json()["error_key"]
    assert error(name="Nope") == "err.note_type_gone"
    assert error(name="Gaps") == "err.note_type_cloze"
    assert error(name="Basic", places={"word": "Side"}) == "err.note_type_field"
    assert error(name="Basic", places={"word": "", "sentence": ""}) == "err.note_type_empty"
    their.up = False
    assert error(name="Basic") == "err.anki_closed"
    assert c.get("/api/anki/note-types").json() == {"up": False, "types": []}
    assert c.get("/api/settings").json()["note_types"]["use"] == {"word": "", "sentence": ""}
    # nor by the back door
    assert c.post("/api/settings", json={"note_types": {}}).status_code == 400


def test_a_guest_neither_sees_nor_chooses_them(c, their):
    guest = TestClient(main.app, client=("192.168.1.77", 5000))
    assert guest.get("/api/anki/note-types").json() == {"up": False, "types": []}
    assert guest.get("/api/anki/note-type", params={"name": "Migaku"}).status_code == 403
    assert guest.post("/api/anki/note-type", json={"kind": "word", "name": "Migaku"}).status_code == 403


def test_with_the_note_type_deleted_the_cards_wait_and_are_not_lost(c, their):
    _choose(c, kind="sentence", name="Migaku")
    migaku = their.types.pop("Migaku")
    r = _mine(c, kind="sentence")
    assert not r["sent_now"] and r["pending"] == 1
    assert _mine(c, "Kugel", 1, kind="word")["sent_now"], "the others go on arriving"
    health = c.get("/api/health").json()
    assert ["deg.note_type", "Migaku"] in health["degraded_keys"]
    # one that lost a field, the same
    their.types["Migaku"] = {**migaku, "fields": [f for f in MIGAKU if f != "Translation"]}
    assert _mine(c, "Angst", kind="sentence")["pending"] == 2
    # choosing another one sends them
    _choose(c, kind="sentence", name="Basic")
    assert [n["model"] for n in their.notes.values()] == [config.NOTE_TYPE, "Basic", "Basic"]
    assert c.get("/api/health").json()["degraded_keys"] == []


def test_the_design_in_settings_is_that_of_the_kind_in_use(c, their):
    _mine(c)
    _mine(c, "Angst", kind="sentence")
    their.types[SENTENCE]["css"] = ".card { color: gold; }"
    assert c.get("/api/anki/design").json()["css"] is False
    c.post("/api/settings", json={"card_kind": "sentence"})
    assert c.get("/api/anki/design").json()["css"] is True
    # and with a note type of theirs there is no design of ours to talk about
    _choose(c, kind="sentence", name="Basic")
    assert c.get("/api/anki/design").json() == {"cards": False, "css": False, "kept": False}


def test_asbplayer_records_into_the_fields_of_their_note_type(c, their, monkeypatch):
    """It is told to put the voice and the picture in the note just made, and it only knows
    the fields of our note type."""
    _choose(c, kind="word", name="Migaku")
    _mine(c)
    nid = next(iter(their.notes))
    monkeypatch.setattr(anki, "forward", lambda payload, pref=None: {
        "result": their.invoke(payload["action"], **payload["params"]), "error": None})
    main._ankiconnect({"action": "updateNoteFields", "params": {"note": {"id": nid, "fields": {
        "Audio": "[sound:n.mp3]", "Imatge": '<img src="n.jpg">', "Frase": "Angst vor den Wellen."}}}})
    f = their.last["fields"]
    assert f["Sentence Audio"] == "[sound:n.mp3]" and f["Screenshot"] == '<img src="n.jpg">'
    assert "Audio" not in f and f["Sentence"] == "Angst vor den Wellen."
    # in ours of a sentence, the word goes on being marked
    _mine(c, "Angst", kind="sentence")
    nid = list(their.notes)[-1]
    main._ankiconnect({"action": "updateNoteFields", "params": {"note": {"id": nid, "fields": {
        "Audio": "[sound:n.mp3]", "Frase": "Angst vor den Wellen."}}}})
    assert their.last["fields"]["Frase"] == "<b>Angst</b> vor den Wellen."
    assert their.last["fields"]["Audio"] == "[sound:n.mp3]"
