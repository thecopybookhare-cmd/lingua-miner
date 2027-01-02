"""«Viens !», «Oui.» and «Mira,» came out as somebody's name: the analyser learnt from
news, where a capital nearly always is one (app/sentence_starts.py)."""
import json
from types import SimpleNamespace

import pytest

from app import config, forms, french_bases, languages, nlp, sentence_starts

TABLES = french_bases.Tables(
    index={"noun": {"pierre", "couronne", "ferme", "écoute", "genre", "époque", "cours", "grève"}, "adv": {"demain"},
           "verb": {"écouter", "fermer", "regarder", "genrer", "lancer", "marier", "grever"}, "adj": {"beau", "ferme"}, "pron": {"moi"}},
    exc={"verb": {"viens": ["venir"]}, "adj": {"belle": ["beau"]}},
    rules={"verb": [["e", "er"], ["ez", "er"]]}, lookup={})
CATALAN = {"mira": [("mira", "NOUN"), ("mirar", "VERB")], "pol": [("pol", "NOUN")], "hola": [("hola", "INTJ")],
           "bona": [("bo", "ADJ"), ("bona", "INTJ")], "merda": [("merda", "NOUN")]}


def _model(small):
    """An analyser that says PROPN to every capital, and `small` to the rest."""
    def run(text):
        out, at = [], 0
        for w in text.split():
            core = w.rstrip(".,!?…")
            at = text.index(w, at)
            for piece in (core, w[len(core):]):
                if piece:
                    punct = not piece[0].isalnum()
                    lemma, pos = ("", "PUNCT") if punct else ("?", "PROPN") if piece[0].isupper() else small.get(piece, (piece, "NOUN"))
                    out.append(SimpleNamespace(text=piece, idx=at, i=len(out), lemma_=piece.lower() if lemma == "?" else lemma, pos_=pos,
                                               is_space=False, is_punct=punct, whitespace_=" "))
                    at += len(piece)
        return out
    return run


@pytest.fixture
def lang(monkeypatch):
    def use(code, small=None):
        config.SETTINGS_PATH.write_text(json.dumps({"language": code, "base_language": "es"}), encoding="utf-8")
        monkeypatch.setattr(nlp, "_spacy", lambda: _model(small or {}))
        monkeypatch.setattr(nlp, "_french_tables", lambda: TABLES)
        monkeypatch.setattr(forms, "lookup", lambda w: CATALAN.get(w.lower(), []) if code == "ca" else [])
        assert languages.active_code() == code
    return use


def _said(text, n=0):
    t = [x for x in nlp.tokenize(text) if x["is_word"]][n]
    return t["lemma"], t["pos"]


@pytest.mark.parametrize("text, base", [
    ("Viens !", ("venir", "VERB")), ("Regardez ça.", ("regarder", "VERB")),
    ("Écoute, demain.", ("écouter", "VERB")),             # also a noun, but not there
    ("Ferme la porte.", ("fermer", "VERB")),
    ("Oui.", ("oui", "INTJ")), ("Moi aussi.", ("moi", "PRON")), ("Demain.", ("demain", "ADV")),
    ("Genre demain.", ("genre", "NOUN")),
    ("Grève des trains.", ("grève", "NOUN")),             # «grever» exists, but hardly anybody says it
    ("Ecoute ça.", ("écouter", "VERB")),                  # as subtitles often write it
])
def test_the_first_word_is_a_word(lang, text, base):
    lang("fr", {"moi": ("moi", "PRON"), "demain": ("demain", "ADV")})
    assert _said(text) == base


def test_so_is_the_first_of_the_second_sentence(lang):
    lang("fr")
    assert _said("Non. Viens !", 1) == ("venir", "VERB")
    assert _said("Non ! — Viens !", 1) == ("venir", "VERB")


@pytest.mark.parametrize("text, n", [
    ("Pierre !", 0), ("Marie, demain.", 0),               # names that are also words
    ("Leslie !", 0),                                      # in no table
    ("Avec Viens.", 1),                                   # a capital in the middle is a name
    ("Belle Époque.", 0),                                 # with another capital after it
])
def test_a_name_is_still_a_name(lang, text, n):
    lang("fr")
    assert _said(text, n)[1] == "PROPN"


def test_an_order_to_somebody_is_not_part_of_their_name(lang):
    lang("fr")
    assert _said("Viens Pierre !") == ("venir", "VERB")
    assert _said("Viens Pierre !", 1)[1] == "PROPN"


@pytest.mark.parametrize("text, base", [
    ("Mira, demà.", ("mirar", "VERB")), ("Hola.", ("hola", "INTJ")), ("Merda!", ("merda", "NOUN")),
    ("Bona nit.", ("bo", "ADJ")), ("Pol!", ("pol", "PROPN")), ("Gerard!", ("gerard", "PROPN")),
])
def test_in_catalan_too(lang, text, base):
    lang("ca", {"bona": ("bo", "ADJ")})
    assert _said(text) == base


def test_other_languages_stay_as_they_were(lang):
    lang("it")
    assert _said("Viens !")[1] == "PROPN"


def test_all_in_capitals_says_nothing(lang):
    lang("fr")
    assert _said("VIENS ICI !")[1] == "PROPN"


def test_the_orders_of_the_list_are_verbs_of_the_first_group():
    assert all(w.endswith("e") for w in sentence_starts.ORDERS["fr"])
    for code in ("fr", "ca"):
        assert not set(sentence_starts.ORDERS[code]) & set(sentence_starts.NAMES[code])


def test_saved_lines_are_analysed_again():
    assert nlp.TOK_VERSION == 10


# ---------- what is glued to a word ----------

def _pieces(text):
    return [(t["t"], t["is_word"], bool(t["ws"])) for t in nlp.tokenize(text)]


def test_the_dash_of_a_dialogue_is_not_part_of_the_word(lang):
    """«-Viens !» was one piece, and not a word: it couldn't be tapped."""
    lang("fr")
    assert _pieces("-Viens !")[:2] == [("-", False, False), ("Viens", True, True)]
    assert _said("Oui. -Viens !", 1) == ("venir", "VERB")
    assert "".join(t["t"] + (" " if t["ws"] else "") for t in nlp.tokenize("Oui. -Viens !")).strip() == "Oui . -Viens !"


def test_nor_is_the_full_stop_of_a_short_word(lang):
    """spaCy takes «y.» and «set.» for abbreviations: «Vas-y.» had no «y»."""
    lang("fr")
    assert nlp.loosen("Vas-y.") == ("Vas-y .", {5})
    assert nlp.loosen("J'en ai sept.") == ("J'en ai sept .", {12})
    lang("ca")
    assert nlp.loosen("Tinc set.") == ("Tinc set .", {8})
    lang("en")
    assert nlp.loosen("So am I.") == ("So am I .", {7})
    assert nlp.loosen("Mary I. was queen.") == ("Mary I. was queen.", set())


@pytest.mark.parametrize("text", ["Viens-tu ?", "M. Dupont", "Il est -5 dehors.", "peut-être", "- Oui.", "à 7 h.", "Vas-y !"])
def test_the_rest_is_left_alone(lang, text):
    lang("fr")
    assert nlp.loosen(text) == (text, set())
