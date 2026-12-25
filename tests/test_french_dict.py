"""French → Spanish: words the Apertium dictionary doesn't have.

Real case (20 Dec 2026, Netflix, «¿Juego limpio o sucio?» S1E3–E4). The popup
showed what the translator says for the word on its own:

- «ficelée» in «on a une stratégie ficelée» → «1. aceituna»
- «sournoise» in «je la trouve très sournoise» → «1. asquerosa»
- «kiffes» in «Toi, tu kiffes.» → «forma de kiffe, sustantivo» and «1. kiffe»,
  and the sentence «Moi, perso... - Toi, tu kiffes.» came out
  «Yo, personalmente...»

and that same thing went onto the card. Neither the Apertium bidix (27,000
entries) nor the Spanish Wiktionary extract (7,600 words) has those words;
WikDict does: «sournois» → astuto, marrullero, insidioso…; «ficeler» → atar;
«kiffer» → molar.
"""
import json
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, languages, translate, wikdict

# The Spanish Wiktionary extract: definitions, few words.
KAIKKI = [("sourire", "noun", "Sonrisa."), ("sourire", "verb", "Sonreír.")]

# WikDict fr-es: groups of translations by sense.
WIKDICT = [
    ("fra/sournois__adjectif__1", "sournois", "astuto | marrullero | insidioso | sigiloso | solapado", 9.0),
    ("fra/sournois__adjectif__2", "sournois", "insidioso | subrepticio", 3.0),
    ("fra/ficeler__verbe__1", "ficeler", "atar", 2.0),
    ("fra/kiffer__verbe__1", "kiffer", "molar", 2.0),
    ("fra/soûler__verbe__1", "soûler", "alcoholizar", 2.0),
]

BIDIX = {"sourire": [("sonrisa", "n"), ("sonreír", "vblex")]}

# The real translator (CT2) is not in CI: what it said in the real case.
MT = {"ficelée": "aceituna", "sournoise": "asquerosa", "kiffes": "kiffes",
      "kiffe": "kiffe", "soûlée": "borracha", "sourire": "sonrisa"}


def _mt(text: str) -> str:
    return MT.get(text.lower(), text)


@pytest.fixture
def fr(tmp_path, monkeypatch):
    """French with Spanish base: the two sources, built like the real ones."""
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "es"}), encoding="utf-8")
    kaikki = tmp_path / "wikdict-fr.sqlite"
    wikdict.build_from_lines(
        (json.dumps({"word": w, "pos": p, "senses": [{"glosses": [g]}]})
         for w, p, g in KAIKKI), kaikki)
    src, wd = tmp_path / "fr-es.sqlite3", tmp_path / "wikdict-fr-wd.sqlite"
    con = sqlite3.connect(src)
    con.execute("CREATE TABLE translation_grouped (lexentry TEXT, written_rep TEXT,"
                " min_sense_num TEXT, sense_list TEXT, trans_list TEXT,"
                " score REAL, importance REAL)")
    con.executemany("INSERT INTO translation_grouped VALUES (?,?,'','',?,0,?)", WIKDICT)
    con.commit()
    con.close()
    wikdict.build_from_wikdict(src, wd)
    key = (languages.active_code(), languages.base_code())
    assert key == ("fr", "es")
    k_con = sqlite3.connect(str(kaikki), check_same_thread=False)
    w_con = sqlite3.connect(str(wd), check_same_thread=False)
    monkeypatch.setitem(wikdict._CONS, key, [k_con, w_con])
    monkeypatch.setitem(wikdict._WD, key, w_con)
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary(BIDIX))
    monkeypatch.setattr(main.translate, "translate", _mt)
    monkeypatch.setattr(main.ipa, "ipa", lambda w: "")
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda sel, ctx="": [])
    main.CON = main.db.connect(tmp_path / "t.db")


def _lookup(selection: str, lemma: str, pos: str, sentence: str, sentence_es: str) -> dict:
    with patch("app.main.nlp.selection_info",
               return_value={"lemma": lemma, "pos": pos, "separable": ""}), \
            patch("app.main.translate.sentence", return_value=sentence_es):
        return TestClient(main.app).post("/api/lookup", json={
            "selection": selection, "sentence": sentence}).json()


def _senses(r: dict) -> list[str]:
    return [s["es"] for s in r["senses"]]


# ---------- the sources ----------

def test_french_gets_wikdict_for_spanish_speakers():
    fr_ = languages.PROFILES["fr"]
    assert fr_["wikdict_extra"]["es"] == (
        "https://download.wikdict.com/dictionaries/sqlite/2/fr-es.sqlite3")


def test_english_gets_wikdict_for_spanish_speakers():
    # the Spanish Wiktionary has ~800 English expressions; WikDict, 24,000
    en = languages.PROFILES["en"]
    assert en["wikdict_extra"]["es"] == (
        "https://download.wikdict.com/dictionaries/sqlite/2/en-es.sqlite3")


def test_translations_are_the_words_wikdict_gives(fr):
    # one by one, without repeating «insidioso», and only WikDict's: Wiktionary's
    # are definitions («Sonrisa.»), not translations
    assert wikdict.translations("sournois") == [
        ("astuto", "adj"), ("marrullero", "adj"), ("insidioso", "adj"),
        ("sigiloso", "adj"), ("solapado", "adj"), ("subrepticio", "adj")]
    assert wikdict.translations("Ficeler") == [("atar", "verb")]
    assert wikdict.translations("sourire") == []
    assert wikdict.translations("") == []


def test_without_wikdict_there_are_no_translations(fr, monkeypatch):
    monkeypatch.setattr(wikdict, "_WD", {})
    assert wikdict.translations("sournois") == []


# ---------- the popup ----------

def test_sournoise_is_what_the_dictionary_says_not_what_the_translator_guesses(fr):
    r = _lookup("sournoise", "sournois", "ADJ",
                "Clémence, je la trouve très sournoise.",
                "Clemence, creo que es muy astuto.")
    assert "asquerosa" not in _senses(r)
    assert _senses(r)[:2] == ["astuto", "marrullero"]
    assert r["active"] == 0                       # the one the translated sentence uses
    assert r["word_es"] == "astuto"


def test_the_sense_the_line_uses_is_the_one_picked(fr):
    r = _lookup("sournoise", "sournois", "ADJ",
                "Clémence, je la trouve très sournoise.",
                "Clemence, creo que es muy solapada.")
    assert _senses(r)[r["active"]] == "solapado"
    assert r["word_es"] == "solapado"


def test_ficelee_is_tied_not_an_olive(fr):
    r = _lookup("ficelée", "ficeler", "VERB",
                "Pour deux jours au moins, on a une stratégie ficelée.",
                "Por un par de días, tenemos una estrategia afilada.")
    assert _senses(r) == ["atar"]
    assert r["word_es"] == "atar"


def test_a_translation_the_line_confirms_stays_first(fr):
    # «borracha» isn't in WikDict («soûler» → alcoholizar), but it is what the
    # translated sentence says: it is the right one, and goes first
    r = _lookup("soûlée", "soûler", "VERB",
                "Là, je suis soûlée.", "Ahora estoy borracha.")
    assert _senses(r) == ["borracha", "alcoholizar"]
    assert r["active"] == 0
    assert r["word_es"] == "borracha"


def test_a_word_the_bidix_knows_is_as_before(fr):
    r = _lookup("sourire", "sourire", "NOUN", "Vous avez le sourire.",
                "Tienes una sonrisa.")
    assert _senses(r) == ["sonrisa", "sonreír"]
    assert r["word_es"] == "sonrisa"


def test_a_word_no_dictionary_knows_keeps_the_translator(fr):
    r = _lookup("zzzz", "zzzz", "NOUN", "C'est zzzz.", "Es zzzz.")
    assert r["senses"] == []
    assert r["word_es"] == "zzzz"


def test_kiffes_is_the_verb_kiffer(fr, monkeypatch):
    # spaCy says «kiffe», noun; as a verb it says «kiffer», which does exist
    monkeypatch.setattr(main.nlp, "other_lemmas",
                        lambda sel, ctx="": [("kiffer", "VERB"), ("kiffe", "NOUN")])
    r = _lookup("kiffes", "kiffe", "NOUN", "Moi, perso... - Toi, tu kiffes.",
                "Yo, personalmente... - Tú eres un idiota.")
    assert r["headword"] == "kiffer"
    assert r["pos"] == "VERB"
    assert _senses(r) == ["molar"]
    assert r["word_es"] == "molar"
    assert r["lemma"] == "kiffe", "la clave del estado de la palabra no cambia"


def test_a_lemma_with_an_entry_is_not_second_guessed(fr, monkeypatch):
    asked = []
    monkeypatch.setattr(main.nlp, "other_lemmas",
                        lambda sel, ctx="": asked.append(sel) or [("sournoiser", "VERB")])
    r = _lookup("sournoise", "sournois", "ADJ", "Elle est sournoise.",
                "Es astuta.")
    assert r["headword"] == "" and r["pos"] == "ADJ"
    assert asked == []


def test_with_an_english_base_nothing_changes(fr):
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "fr", "base_language": "en"}), encoding="utf-8")
    r = _lookup("sournoise", "sournois", "ADJ", "Elle est sournoise.", "She is sly.")
    assert r["senses"] == []
    assert r["word_es"] == "asquerosa"


# ---------- the card ----------

def test_the_card_gets_the_dictionary_word(fr, monkeypatch, tmp_path):
    monkeypatch.setattr(main.translate, "sentence",
                        lambda t: "Clemence, creo que es muy astuto.")
    monkeypatch.setattr(main.nlp, "selection_info",
                        lambda sel, ctx="": {"lemma": "sournois", "pos": "ADJ",
                                             "separable": ""})
    for f in ("cut_audio", "snapshot", "animated_clip"):
        monkeypatch.setattr(main.media, f, lambda *a, **k: None)
    line = "Clémence, je la trouve très sournoise."
    sid = main.db.create_session(
        main.CON, language="fr", title="Juego", source_type="file",
        media_path=str(tmp_path / "v.mp4"), srt_source="srt", model_size="-",
        duration_secs=10,
        transcript_json=json.dumps([{"start": 0.0, "end": 2.0, "text": line}]))
    p = TestClient(main.app).post("/api/cards/preview", json={
        "session_id": sid, "segment_index": 0, "selection": "sournoise"}).json()
    assert p["paraula_es"] == "astuto"
    assert p["senses"][p["active"]]["es"] == "astuto"


def test_a_netflix_card_from_asbplayer_gets_the_dictionary_word(fr, monkeypatch):
    monkeypatch.setattr(main.translate, "sentence",
                        lambda t: "Clemence, creo que es muy astuto.")
    monkeypatch.setattr(main.nlp, "selection_info",
                        lambda sel, ctx="": {"lemma": "sournois", "pos": "ADJ",
                                             "separable": ""})
    note = {"modelName": config.NOTE_TYPE,
            "fields": {"Paraula": "sournoise",
                       "Frase": "Clémence, je la trouve très sournoise.",
                       "FraseES": "", "ParaulaES": ""}}
    main._enrich_note(note)
    assert note["fields"]["ParaulaES"] == "astuto"


# ---------- the sentence ----------

def _stops_at_dots(text: str) -> str:
    """Like the real model: after «...» it translates nothing more."""
    known = {"Moi, perso...": "Yo, personalmente...", "Toi, tu kiffes.": "A ti te mola."}
    for fr_, es in known.items():
        if text.startswith(fr_):
            return es
    return text


def test_each_speaker_of_a_line_is_translated(monkeypatch):
    monkeypatch.setattr(translate, "translate", _stops_at_dots)
    assert translate.sentence("Moi, perso... - Toi, tu kiffes.") == (
        "Yo, personalmente... - A ti te mola.")
    assert translate.sentence("- Moi, perso... - Toi, tu kiffes.") == (
        "- Yo, personalmente... - A ti te mola.")


def test_dashes_inside_a_sentence_are_not_speakers(monkeypatch):
    seen = []
    monkeypatch.setattr(translate, "translate", lambda t: seen.append(t) or t)
    for line in ("Dis-moi tout.", "Il est - je crois - parti.", "C'est 2 - 1."):
        translate.sentence(line)
    assert seen == ["Dis-moi tout.", "Il est - je crois - parti.", "C'est 2 - 1."]


def test_what_the_line_says_beats_any_other_translation(fr):
    # not even that of the German noun with its article or of the verb in the
    # infinitive, which don't come from the word on its own: the highlighted one
    # rules
    info = {"lemma": "sournois", "gloss_key": "sournois", "headword": "",
            "pos": "ADJ", "word_es": "taimado", "mt": False}
    senses, word_es, from_wd = main._word_senses("sournoise", info, "Es muy astuta.")
    assert from_wd and senses[0] == ("astuto", "adj")
    assert word_es == "astuto" and info["at"] == 0


def test_a_form_no_dictionary_has_is_its_verb_and_not_another_word_with_an_accent(fr, monkeypatch):
    """«la roue tourne»: spaCy says «tourn», an adjective. Neither is in any
    dictionary, but «tourné» is, and the card said «agrio»."""
    real = main.wikdict.lookup
    rows = {"tourné": [("agrio", "adj")]}
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary(
        BIDIX | {"tourner": [("girar", "vblex")]}))
    monkeypatch.setattr(main.wikdict, "lookup", lambda w, **k: rows.get(w.lower()) or real(w, **k))
    monkeypatch.setattr(main.wikdict, "respellings",
                        lambda w: ["tourné"] if w in ("tourne", "tourn") else [])
    r = _lookup("tourne", "tourn", "ADJ", "Un jour, la roue tourne.", "Un día, la rueda gira.")
    assert (r["headword"], r["pos"], r["word_es"]) == ("tourner", "VERB", "girar")
    assert r["lemma"] == "tourn", "the words already marked keep their mark"
    # a word written without its accent, that is no verb, is still that word
    monkeypatch.setattr(main.wikdict, "respellings", lambda w: ["tourné"] if w == "tourn" else [])
    r = _lookup("tourn", "tourn", "ADJ", "Le lait est tourn.", "La leche está agria.")
    assert r["headword"] != "tourner"


def test_a_noun_or_a_feminine_no_dictionary_has_is_not_a_verb(fr, monkeypatch):
    """«une copine» isn't copiner, nor «Prête ?» prêter."""
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary(
        BIDIX | {"copiner": [("amigarse", "vblex")], "prêter": [("prestar", "vblex")],
                 "prêt": [("listo", "adj")], "regard": [("mirada", "n")],
                 "regarder": [("mirar", "vblex")]}))
    for word, line in (("copine", "J'ai croisé une copine là."), ("prête", "Prête ? - Oui.")):
        assert _lookup(word, word, "NOUN", line, "")["headword"] == "", word
    assert _lookup("regarde", "regarde", "NOUN", "Ou là. Regarde, là.", "")["headword"] == "regarder"
