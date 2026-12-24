"""Inglés → español con WikDict: la palabra de la tarjeta, según lo que es en la frase.

El inglés no tiene bidix, así que todo sale de WikDict, que mezcla homógrafos:
«kind» trae antes «especie» (sustantivo) que «amable», y «can», «cerrar» y
«lata» antes que «poder». Las filas son las de verdad (en-es, dic-2026).
"""
import json
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, expressions, languages, slang, wikdict

WIKDICT = [
    ("Adjective", "like", "semejante | parecido | similar"),
    ("Noun", "like", "igual | similar"),
    ("Preposition", "like", "como | a lo | cual | mismo"),
    ("Verb", "like", "caer bien | caerle | cuajarle | gustarle"),
    ("Verb", "like", "gustarle | gustar"),
    ("Verb", "can", "cerrar"),
    ("Verb", "can", "despedir | echar"),
    ("Noun", "can", "lata"),
    ("Verb", "can", "poder"),
    ("Proper_noun", "may", "mayo"),
    ("Verb", "may", "poder"),
    ("Noun", "watch", "reloj | extensible"),
    ("Verb", "watch", "vigilar | aguaitar"),
    ("Verb", "watch", "mirar | aguaitar"),
    ("Noun", "kind", "especie | tipo"),
    ("Adjective", "kind", "amable"),
    ("Adjective", "back", "viejo | anterior | atrasado"),
    ("Verb", "back", "retroceder | atrás"),
    ("Noun", "back", "espalda | dorso | lomo"),
    ("Adverb", "back", "arredro | atrás"),
    ("Verb", "fly", "huir"),
    ("Verb", "fly", "volar"),
    ("Preposition", "about", "a propósito de | sobre | acerca de"),
    ("Preposition", "at", "en | a"),
    ("Adjective", "sorry", "apenado | afligido"),
    ("Interjection", "sorry", "perdón | lo siento"),
    ("Adjective", "fine", "fino | bueno"),
    ("Proper_noun", "Los Angeles", "Los Ángeles"),
    ("Proper_noun", "Christmas Eve", "Nochebuena"),
    ("Noun", "Christmas tree", "árbol de Navidad"),
    ("Prepositional_phrase", "on time", "a tiempo"),
    ("Proper_noun", "'s-Hertogenbosch", "Bolduque"),
]
MT = {"like": "como", "can": "puede", "may": "puede", "watch": "reloj", "kind": "tipo", "back": "atrás",
      "fly": "Volar.", "about": "acerca de", "at": "Vía oral", "fine": "Bien.", "sorry": "Lo siento."}


@pytest.fixture
def en(tmp_path, monkeypatch):
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "en", "base_language": "es"}), encoding="utf-8")
    src, wd = tmp_path / "en-es.sqlite3", tmp_path / "wikdict-en-wd.sqlite"
    con = sqlite3.connect(src)
    con.execute("CREATE TABLE translation_grouped (lexentry TEXT, written_rep TEXT,"
                " min_sense_num TEXT, sense_list TEXT, trans_list TEXT, score REAL, importance REAL)")
    con.executemany("INSERT INTO translation_grouped VALUES (?,?,'','',?,0,?)",
                    [(f"eng/{w}__{p}__1", w, t, 100 - n) for n, (p, w, t) in enumerate(WIKDICT)])
    con.commit()
    con.close()
    wikdict.build_from_wikdict(src, wd)
    key = (languages.active_code(), languages.base_code())
    w_con = sqlite3.connect(str(wd), check_same_thread=False)
    monkeypatch.setitem(wikdict._CONS, key, [w_con])
    monkeypatch.setitem(wikdict._WD, key, w_con)
    monkeypatch.setattr(slang, "_con", lambda: None)
    monkeypatch.setattr(expressions, "_INDEX", {})
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary({}))
    monkeypatch.setattr(main.translate, "translate",
                        lambda t: "Mayo" if t == "may" else MT.get(t.lower(), t))
    monkeypatch.setattr(main.ipa, "ipa", lambda w: "")
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda sel, ctx="": [])
    monkeypatch.setattr(main, "CON", main.db.connect(tmp_path / "t.db"))
    return monkeypatch


def _look(word, pos, sentence, es):
    with patch("app.main.nlp.selection_info",
               return_value={"lemma": word.lower(), "pos": pos, "separable": ""}), \
            patch("app.main.translate.sentence", return_value=es):
        return TestClient(main.app).post("/api/lookup", json={
            "selection": word, "sentence": sentence}).json()


@pytest.mark.parametrize("category, pos", [
    ("Noun", "noun"), ("Proper_noun", "name"), ("Adjective", "adj"), ("Adverb", "adv"), ("Verb", "verb"),
    ("Phrase", "phrase"), ("Prepositional_phrase", "prep_phrase"), ("Interjection", "intj"),
    ("Preposition", "prep"), ("Pronoun", "pron"), ("Conjunction", "conj"), ("Determiner", "det"),
    ("Numeral", "num"), ("Particle", "particle"), ("Proverb", "proverb")])
def test_english_categories_have_the_usual_names(category, pos):
    assert wikdict._wikdict_pos(f"eng/x__{category}__1") == pos
    assert wikdict._wikdict_pos(f"eng/'s-Hertogenbosch__{category}__1") == pos


@pytest.mark.parametrize("word, pos, sentence, es, meaning", [
    ("like", "VERB", "I like this house.", "Me gusta esta casa.", "gustar"),
    ("like", "ADP", "He eats like a pig.", "Come igual que un cerdo.", "igual"),   # lo dice la frase
    ("kind", "ADJ", "She is very kind.", "Ella es muy buena.", "amable"),
    ("watch", "VERB", "Watch out!", "¡Cuidado!", "vigilar"),
    ("watch", "NOUN", "My watch is broken.", "Se me ha roto.", "reloj"),
    # si el traductor y el diccionario coinciden, es esa: ni «arredro» ni «huir»
    ("back", "ADV", "I'll be right back.", "Ya vuelvo.", "atrás"),
    ("fly", "VERB", "Birds fly.", "Los pájaros vuelan.", "volar"),
    # la «a» de «a mí» no es la de «a propósito de»
    ("about", "ADP", "Tell me about it.", "Sobre eso, dímelo a mí.", "sobre"),
    # con las palabras pequeñas el traductor, sin la frase, no es de fiar
    # (en alemán, «zum» le salía «vía oral»): manda el diccionario
    ("about", "ADP", "What about it?", "¿Y eso?", "a propósito de"),
    ("at", "ADP", "Look at me.", "Mírame.", "en"),
    ("sorry", "ADJ", "I'm sorry.", "Lo siento mucho.", "lo siento"),
    ("fine", "ADJ", "I'm fine.", "Estoy bien.", "Bien"),            # sin el punto del traductor
    # los auxiliares: el traductor acierta más que la lista («can» es enlatar, cerrar…)
    ("can", "AUX", "I can help you.", "Yo te ayudo.", "puede"),
    ("May", "AUX", "May I come in?", "¿Se puede?", "puede"),
    ("may", "AUX", "May I?", "¿Me dejas?", "poder"),               # aquí el traductor dice el mes
])
def test_the_card_has_the_meaning_of_its_category(en, word, pos, sentence, es, meaning):
    r = _look(word, pos, sentence, es)
    assert r["word_es"] == meaning
    assert r["senses"][r["active"]]["es"] == meaning


def test_what_the_sentence_says_goes_first_whatever_its_category(en):
    """La ventana enseña cinco: «lo siento», de otra categoría, quedaba el último."""
    r = _look("sorry", "ADJ", "I'm sorry.", "Lo siento mucho.")
    assert [s["es"] for s in r["senses"]][:2] == ["lo siento", "apenado"]


def test_place_names_are_not_expressions(en):
    assert _look("Los", "PROPN", "She moved to Los Angeles.", "Se mudó a Los Ángeles.")["expression"] is None
    assert _look("Eve", "PROPN", "It's Christmas Eve.", "Es Nochebuena.")["expression"] is None


def test_expressions_keep_the_capitals_of_the_sentence(en):
    r = _look("tree", "NOUN", "We bought a Christmas tree.", "Compramos un árbol de Navidad.")
    assert r["expression"]["entry"] == "Christmas tree"
