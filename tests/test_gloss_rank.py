"""Popup glosses ordered by the word's part of speech.

For «pero» WikDict gives apple, though, apple tree: it is the «pero» apple. The
conjunction ("but") isn't there. Unordered, the first thing someone learning
Spanish saw on tapping one of the most frequent words was "apple".
"""
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main
from app.main import _rank_glosses

PERO = [("apple", "noun"), ("though", "adv"), ("apple tree", "noun")]


def test_function_word_drops_glosses_of_a_homograph():
    assert _rank_glosses(PERO, "CCONJ", ("pero",)) == []


def test_function_word_keeps_matching_and_uncategorised():
    sobre = [("above", "prep"), ("envelope", "noun")]
    assert _rank_glosses(sobre, "ADP", ("sobre",)) == [("above", "prep")]
    sino = [("but", "")]                       # WikDict with no part of speech: may be valid
    assert _rank_glosses(sino, "CCONJ", ("sino",)) == [("but", "")]


def test_content_word_reorders_but_keeps_everything():
    rapido = [("quick, fast", "adj"), ("quickly, swiftly", "adv")]
    assert _rank_glosses(rapido, "ADV", ("rápido",)) == [
        ("quickly, swiftly", "adv"), ("quick, fast", "adj")]
    assert _rank_glosses(PERO, "NOUN", ("pero",)) == [
        ("apple", "noun"), ("apple tree", "noun"), ("though", "adv")]


def test_proper_noun_homograph_is_dropped_for_lowercase_words():
    como = [("as", ""), ("Como", "")]
    assert _rank_glosses(como, "SCONJ", ("como",)) == [("as", "")]
    madrid = [("Madrid", "name")]
    assert _rank_glosses(madrid, "PROPN", ("Madrid",)) == madrid   # clicked with a capital


def test_unknown_pos_changes_nothing():
    assert _rank_glosses(PERO, "", ("pero",)) == PERO
    assert _rank_glosses(PERO, "X", ("pero",)) == PERO


@patch("app.main.ipa.ipa", return_value="")
@patch("app.main.translate.sentence", side_effect=lambda t: "EN:" + t)
@patch("app.main.translate.translate", side_effect=lambda t: "but")
@patch("app.main.nlp.selection_info",
       return_value={"lemma": "pero", "pos": "CCONJ", "separable": False})
def test_popup_for_pero_does_not_say_apple(_an, _tr, _sen, _ipa, tmp_path, monkeypatch):
    from app import wikdict
    seen = {}

    def fake_lookup(t, limit=6):
        seen["limit"] = limit
        return PERO if t == "pero" else []
    monkeypatch.setattr(wikdict, "lookup", fake_lookup)
    main.CON = main.db.connect(tmp_path / "t.db")
    r = TestClient(main.app).post(
        "/api/lookup", json={"selection": "pero", "sentence": "Pero no quiero."}).json()
    assert r["glosses"] == []
    assert seen["limit"] > 6, "se piden más para poder ordenar y quedarse con 4"


# What the extracts really contain (English and Spanish Wiktionary)
WELLE = [("wave (of water)", "noun"), ("shaft (mechanical component)", "noun"),
         ("inflection of wellen:", "verb"), ("first-person singular present", "verb"),
         ("first/third-person singular subjunctive I", "verb"), ("singular imperative", "verb")]


def test_grammar_notes_are_dropped_when_there_is_a_meaning():
    """The back of «Wellen» said «inflection of wellen: first-person singular…»."""
    assert _rank_glosses(WELLE, "NOUN", ("welle",)) == WELLE[:2]
    besuchen = [("to visit, to see", "verb"), ("gerund of besuchen", "noun"),
                ("dative plural of Besuch", "noun")]
    assert _rank_glosses(besuchen, "VERB", ("besuchen",)) == besuchen[:1]
    marche = [("Paso, manera de andar.", "noun"),
              ("Tercera persona del singular (elle, on, il) del presente de indicativo de marcher.", "verb"),
              ("Participio pasado de marcher.", "verb")]
    assert _rank_glosses(marche, "NOUN", ("marche",)) == marche[:1]


def test_grammar_notes_stay_when_they_are_all_there_is():
    only = [("inflection of kompliziert:", "adj"), ("strong nominative plural", "adj")]
    assert _rank_glosses(only, "ADJ", ("komplizierte",)) == only


def test_a_note_about_this_use_of_the_word_stays():
    ete = [("Verano.", "noun"), ("Participio pasado de être.", "verb")]
    assert _rank_glosses(ete, "VERB", ("été",)) == ete[::-1]
    assert _rank_glosses(ete, "NOUN", ("été",)) == ete[:1]


def test_meanings_that_sound_like_grammar_stay():
    real = [("form of address", "noun"), ("present, gift", "noun"), ("part of a whole", "noun"),
            ("comparative degree of gut; better", "adj"), ("clipping of Handspiel", "noun"),
            ("Forma de dibujar o manera en que se dibuja algo.", "noun"), ("first-aid kit", "noun")]
    assert _rank_glosses(real, "", ()) == real
