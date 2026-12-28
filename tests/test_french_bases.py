"""spaCy's French lemmatizer makes up bases («couronne» → «couronn», «viens» → «vien»),
and the status of a word is stored by its base (app/french_bases.py)."""
import json
import re

import pytest

from app import config, db, french_bases, languages, main, nlp

A = [["e", ""], ["s", ""], ["es", ""]]
TABLES = french_bases.Tables(
    index={"noun": {"couronne", "personne", "gueule", "force", "remonte", "téléphone", "père"},
           "verb": {"penser", "remonter", "parler", "tourner", "router", "tortiller", "téléphoner", "forcer"},
           "adj": {"petit"}, "adv": set()},
    exc={"verb": {"viens": ["venir"], "attends": ["attendre"], "as": ["avoir"], "faites": ["faire"], "es": ["être"]},
         "noun": {}, "adj": {}, "adv": {}},
    rules={"noun": [["s", ""], ["x", ""]], "adj": A, "adv": [],
           "verb": [["e", "er"], ["es", "er"], ["as", "er"], ["é", "er"]]},
    lookup={"copines": ["copine"]})


@pytest.mark.parametrize("form, made, pos, line, base", [
    ("couronne", "couronn", "ADJ", "La fameuse couronne.", ("couronne", "NOUN")),
    ("Personne", "personn", "ADJ", "Personne ne bouge.", ("personne", "NOUN")),
    ("viens", "vien", "NOUN", "Tu viens ?", ("venir", "VERB")),
    ("as", "a", "ADJ", "Pourquoi tu m'as prise ?", ("avoir", "VERB")),
    ("faites", "faite", "NOUN", "Faites-moi sortir !", ("faire", "VERB")),
    ("attendre", "attendr", "ADJ", "Il faut attendre.", ("attendre", "VERB")),
    # a verb after its subject, and a noun when nothing says otherwise
    ("remonte", "remont", "ADJ", "On remonte.", ("remonter", "VERB")),
    ("remonte", "remont", "ADJ", "La grande remonte.", ("remonte", "NOUN")),
    ("téléphone", "téléphon", "ADJ", "C'est ton téléphone.", ("téléphone", "NOUN")),
    # -es: a verb only with «tu»
    ("penses", "pense", "NOUN", "Tu penses à quoi ?", ("penser", "VERB")),
    ("forces", "force", "NOUN", "Les forces de police.", ("force", "NOUN")),
    ("tortillas", "tortilla", "NOUN", "Du sel, des tortillas.", ("tortilla", "NOUN")),
    ("copines", "copine", "NOUN", "Mes copines.", ("copine", "NOUN")),
    # much commoner than the verb it could be from, which is another word
    ("route", "rout", "ADJ", "On fait fausse route.", ("route", "NOUN")),
    # in no table: the form itself, but the ending of a verb or of a plural can be right
    ("ouais", "ouai", "NOUN", "Ouais.", ("ouais", "NOUN")),
    ("ex", "e", "NOUN", "Chez son ex.", ("ex", "NOUN")),
    ("œuvres", "œuvre", "NOUN", "Ses œuvres.", ("œuvre", "NOUN")),
    ("kiffé", "kiffer", "VERB", "J'ai kiffé.", ("kiffer", "VERB")),
])
def test_a_made_up_base_gives_way_to_a_real_one(form, made, pos, line, base, monkeypatch):
    monkeypatch.setattr(languages, "active_code", lambda: "fr")
    assert french_bases.correct(form, made, pos, line, TABLES) == base


@pytest.mark.parametrize("form, lemma, pos", [
    ("petites", "petit", "ADJ"), ("pensé", "penser", "VERB"), ("viens", "venir", "VERB"), ("Paris", "paris", "PROPN")])
def test_what_spacy_gets_right_is_not_touched(form, lemma, pos):
    assert french_bases.correct(form, lemma, pos, "", TABLES) == (lemma, pos)


# ---------- what was stored before ----------

SPACY = {"couronne": ("couronn", "ADJ"), "personne": ("personn", "ADJ"), "personnes": ("personne", "NOUN"),
         "viens": ("vien", "NOUN"), "entre": ("entrer", "VERB")}
LINES = ["La couronne", "Deux personnes", "Personne ne bouge", "Tu viens", "Entre nous"]


def _tokens(text, right):
    out = []
    for w in re.findall(r"\w+", text):
        lemma, pos = SPACY.get(w.lower(), (w.lower(), "X"))
        if right:
            lemma, pos = french_bases.correct(w, lemma, pos, text, TABLES)
        out.append({"t": w, "ws": " ", "is_word": True, "lemma": lemma, "pos": pos})
    return out


@pytest.fixture
def stored(tmp_path, monkeypatch):
    """A DB from before: lines, cards and words under the made-up bases."""
    config.SETTINGS_PATH.write_text(json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    monkeypatch.setattr(languages, "active_code", lambda: "fr")
    monkeypatch.setattr(nlp, "_spacy", lambda: "the model")
    monkeypatch.setattr(french_bases.Tables, "of", classmethod(lambda cls, model: TABLES))
    monkeypatch.setattr(nlp, "tokenize", lambda text: _tokens(text, True))
    con = db.connect(tmp_path / "app.db")
    segs = [{"start": i, "end": i + 1, "text": t, "text_es": "", "tokens": _tokens(t, False)} for i, t in enumerate(LINES)]
    con.sid = db.create_session(con, title="t", source_type="text", media_path="", srt_source="text", model_size="",
                                duration_secs=9, transcript_json=json.dumps(segs), language="fr", tok_version=6)
    return con


def _tidy(con, tmp_path):
    return french_bases.tidy(con, tmp_path, lambda w: w == "entre")


def _backups(tmp_path):
    return list((tmp_path / "backups").glob("before-french-words-*.db"))


def test_the_same_word_under_several_names_ends_up_under_one(stored, tmp_path):
    for word, status in (("personn", "known"), ("personnes", "known"), ("couronn", "learning"), ("entre", "known"), ("tothom", "known")):
        db.set_word_status(stored, word, status, "fr")
    db.set_word_status(stored, "personn", "known", "ca")
    _tidy(stored, tmp_path)
    assert db.word_statuses(stored, "fr") == {"personne": "known", "couronne": "learning", "entre": "known", "tothom": "known"}
    assert db.word_statuses(stored, "ca") == {"personn": "known"}, "only French"


def test_what_was_marked_by_hand_wins(stored, tmp_path):
    db.set_word_status(stored, "personne", "known", "fr")
    db.set_word_status(stored, "personn", "learning", "fr", by_hand=True)
    _tidy(stored, tmp_path)
    assert db.word_statuses(stored, "fr") == {"personne": "learning"}
    assert db.words_by_hand(stored, "fr") == {"personne"}


def test_by_nobody_the_real_word_keeps_its_own(stored, tmp_path):
    db.set_word_status(stored, "personne", "known", "fr")
    db.set_word_status(stored, "personn", "learning", "fr")
    _tidy(stored, tmp_path)
    assert db.word_statuses(stored, "fr") == {"personne": "known"}


def test_the_lines_change_only_where_the_base_was_made_up(stored, tmp_path):
    was = stored.execute("SELECT updated_at FROM sessions").fetchone()[0]
    _tidy(stored, tmp_path)
    s = db.get_session(stored, stored.sid)
    assert [t["lemma"] for x in json.loads(s["transcript_json"]) for t in x["tokens"]] == [
        "la", "couronne", "deux", "personne", "personne", "ne", "bouge", "tu", "venir", "entrer", "nous"]
    assert s["tok_version"] == nlp.TOK_VERSION and s["updated_at"] == was, "the list of videos keeps its order"


def test_before_changing_anything_there_is_a_copy(stored, tmp_path):
    db.set_word_status(stored, "couronn", "learning", "fr")
    _tidy(stored, tmp_path)
    (copy,) = _backups(tmp_path)
    assert db.word_statuses(db.connect(copy), "fr") == {"couronn": "learning"}
    for day in range(1, 10):                         # the daily ones are thrown away, this one isn't
        (tmp_path / "backups" / f"app-2026010{day}.db").write_bytes(b"")
    db.backup_daily(stored, tmp_path)
    assert _backups(tmp_path) == [copy]


def test_without_the_copy_nothing_changes(stored, tmp_path, monkeypatch):
    db.set_word_status(stored, "couronn", "learning", "fr")

    def full(*a):
        raise OSError("No space left on device")
    monkeypatch.setattr(db, "copy_to", full)
    with pytest.raises(OSError):
        _tidy(stored, tmp_path)
    assert db.word_statuses(stored, "fr") == {"couronn": "learning"}
    assert db.get_session(stored, stored.sid)["tok_version"] == 6, "it will be tried again next time"


def test_once_tidy_there_is_nothing_to_do(stored, tmp_path):
    db.set_word_status(stored, "couronn", "learning", "fr")
    assert _tidy(stored, tmp_path) == {"couronn": "couronne"}
    _backups(tmp_path)[0].unlink()
    assert _tidy(stored, tmp_path) == {} and _backups(tmp_path) == []


def test_a_card_goes_with_its_word_and_anki_does_not_undo_it(stored, tmp_path):
    db.set_word_status(stored, "venir", "known", "fr")
    db.set_word_status(stored, "vien", "learning", "fr")
    card = db.create_card(stored, session_id=stored.sid, segment_index=3, paraula="viens", lema="vien", pos="NOUN",
                          paraula_es="venir", frase="Tu viens", frase_es="Vienes", freq_rank=1, audio_file="",
                          image_file="", font="", language="fr")
    _tidy(stored, tmp_path)
    assert db.get_card(stored, card)["lema"] == "venir"
    # a new card of «viens» would leave «venir» as not known on the next look at Anki
    assert db.word_statuses(stored, "fr") == {"venir": "known"} and db.words_by_hand(stored, "fr") == {"venir"}


def test_all_or_nothing(stored, tmp_path, monkeypatch):
    db.set_word_status(stored, "couronn", "learning", "fr")
    with pytest.raises(Exception, match="."):
        db.rename_words(stored, "fr", [], {}, {"couronn": None}, 7)
    assert db.word_statuses(stored, "fr") == {"couronn": "learning"}


def test_opening_the_app_in_french_tidies_and_in_another_language_does_not(monkeypatch):
    seen = []
    monkeypatch.setattr(main.translate, "is_downloaded", lambda *a: False)
    monkeypatch.setattr(main, "_gc_media", lambda: None)
    monkeypatch.setattr(nlp, "tokenize", lambda t: [])
    monkeypatch.setattr(main.expressions, "in_sentence", lambda s, b=None: [])
    monkeypatch.setattr(french_bases, "tidy", lambda con, folder, own: seen.append((con, folder)))
    for code in ("ca", "fr"):
        config.SETTINGS_PATH.write_text(json.dumps({"language": code, "base_language": "es"}), encoding="utf-8")
        main._warm_models()
    assert seen == [(main.CON, config.APP_DIR)]
