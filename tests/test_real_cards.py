"""What the app still got wrong in 787 cards already made, in 770 words taken at random
from real videos and in the 320 most used words of four languages (2 January 2027).
The lines here are made up; each one has the same problem as a real one."""
import pytest

import app.main as main
from app import config, counterpart, little_words, nlp, spanish, verbforms
from tests.test_idioms import _said
from tests.test_right_sense import look  # noqa: F401

# ---------- the small words ----------

@pytest.mark.parametrize("code, word, lemma, pos, line, mt, senses, want", [
    # the translator, with the word alone, took it for yew trees, and for a venue
    ("ca", "teus", "teu", "PRON", "Estos son los tuyos.", "tejos", ["tuyo"], "tuyos"),
    ("ca", "seu", "seu", "DET", "Su casa es grande.", "sede", ["sede", "suyo"], "su"),
    ("ca", "ens", "jo", "PRON", "Nos conocemos.", "ente", ["yo"], "nos"),
    ("ca", "si", "si", "SCONJ", "Si vienes, llámame.", "sí", ["sí", "si"], "si"),
    ("ca", "vosaltres", "tu", "PRON", "Lo hizo el otro.", "tejos", ["tú"], "vosotros"),
    ("de", "das", "der", "PRON", "Eso es una excepción.", "que", ["que", "el"], "eso"),
    ("de", "dich", "dich", "PRON", "Te quiero.", "a ti", ["a ti"], "te"),
    ("de", "daran", "daran", "ADV", "No creo en eso.", "al lado", ["al lado"], "en eso"),
    ("de", "davor", "davor", "ADV", "Tengo miedo de eso.", "antes", ["antes", "delante"], "de eso"),
])
def test_a_small_word_is_looked_up_by_its_form(look, code, word, lemma, pos, line, mt, senses, want):  # noqa: F811
    assert look(word, pos, line, mt, *senses, lemma=lemma, code=code)[:2] == (want, want)


@pytest.mark.parametrize("code, word, pos, sentence, want", [
    ("fr", "le", "DET", "Le chat dort.", "el"), ("fr", "le", "PRON", "Je le vois.", "lo"),
    ("fr", "en", "PRON", "J'en veux.", "de eso"), ("fr", "en", "ADP", "Il est en France.", ""),
    ("fr", "ton", "NOUN", "Regarde, ton copain arrive.", "tu"), ("fr", "ton", "NOUN", "Baisse d'un ton.", ""),
    ("ca", "els", "DET", "Els nens juguen.", "los"), ("ca", "l’", "PRON", "L’has vist?", "el"),
    ("de", "die", "DET", "Die Katze schläft.", "la"), ("de", "ihr", "PRON", "Ihr seid spät.", "vosotros"),
    ("en", "her", "DET", "That is her car.", "su"), ("en", "her", "PRON", "I saw her.", "la"),
    ("en", "table", "NOUN", "The table.", ""),
])
def test_a_small_word_depends_on_what_it_does(code, word, pos, sentence, want):
    assert (little_words.senses(code, word, pos, sentence) or [""])[0] == want


def test_a_letter_is_not_a_meaning():
    """«compte» said «v»."""
    assert [es for es, _ in main._entries([("v", "n"), ("cuenta", "n"), ("y", "cnjcoo")])] == ["cuenta", "y"]


def test_nobody_believes_the_translator_about_a_small_word_alone(look):  # noqa: F811
    assert look("aucunes", "PRON", "No hay nada.", "tejos", "ninguno", lemma="aucun")[:2] == ("ninguno", "ninguno")


def test_but_if_the_line_says_it_the_popup_marks_what_the_card_has(look):  # noqa: F811
    """The card said «ellos», and the popup highlighted «él»."""
    assert look("zzz", "PRON", "Habla con ellos.", "ellos", "él")[:2] == ("ellos", "ellos")


def test_a_german_der_after_a_comma_is_que(look):  # noqa: F811
    that = look("der", "PRON", "Ese no viene.", "que", "que", "el", code="de", sentence="Der kommt nicht.")
    which = look("der", "PRON", "El hombre que vino.", "que", "que", "el", code="de", sentence="Der Mann, der kam.")
    assert (that[0], which[0]) == ("ese", "que")


@pytest.mark.parametrize("code, word, lemma, sentence, line, want", [
    ("ca", "Va", "anar", "Va. Ja n'hi ha prou.", "Basta ya.", "venga"),
    ("ca", "Val", "valer", "Val, doncs quedem així.", "Vale, pues quedamos así.", "vale"),
    ("fr", "Tiens", "tenir", "Tiens, voilà Paul.", "Aquí está Paul.", "mira"),
    ("fr", "Allez", "aller", "Allez, on y va.", "Vamos.", "vamos"),
    ("de", "Komm", "kommen", "Komm.", "Vamos.", "vamos"),
])
def test_said_on_its_own_it_is_something_else(look, code, word, lemma, sentence, line, want):  # noqa: F811
    assert look(word, "VERB", line, "xyz", "disparate", lemma=lemma, code=code, sentence=sentence)[:2] == (want, want)


def test_in_a_sentence_it_is_the_verb(look):  # noqa: F811
    assert look("va", "VERB", "No va a la escuela.", "ir", "ir", lemma="anar", code="ca", sentence="No va a l'escola.")[0] == "ir"


def test_the_list_of_small_words_is_well_written():
    for (code, section), text in little_words.TEXTS.items():
        lines = text.strip().splitlines()
        words = [line.split(" = ")[0] for line in lines]
        assert all(line.count(" = ") == 1 and line == line.strip() and line.split(" = ")[0].islower() for line in lines), (code, section)
        assert len(set(words)) == len(words), (code, section, sorted(w for w in words if words.count(w) > 1))


# ---------- names ----------

@pytest.mark.parametrize("word, pos, line, mt, senses, sentence, want", [
    ("Carter", "PROPN", "El señor Carter se durmió.", "carretero", ["carretero"], "Mr. Carter fell asleep.", "Carter"),
    ("Gomes", "NOUN", "Yo soy el Gomes.", "goma", ["goma"], "Jo sóc el Gomes.", "Gomes"),
    ("Marc", "PROPN", "El Marco tiene razón.", "marco", [("Marc", "np"), ("marco", "n")], "En Marc té raó.", "Marc"),
    # the line translates it: it is not just a name
    ("Bad", "PROPN", "Es un chico malo.", "baño", ["baño"], "Er ist ein Bad Boy.", "baño"),
    # written the same in both languages, and at the start any word has a capital
    ("Hospital", "NOUN", "Hospital y cárcel.", "hospital", ["hospital"], "Hospital i presó.", "hospital"),
])
def test_somebody_is_not_a_carter(look, word, pos, line, mt, senses, sentence, want):  # noqa: F811
    assert look(word, pos, line, mt, *senses, code="en", sentence=sentence)[:2] == (want, want)


# ---------- as in a dictionary ----------

@pytest.mark.parametrize("word, lemma, pos, line, mt, senses, want", [
    ("sucks", "suck", "VERB", "Esta película apesta.", "Apesta", ["chupar"], "apestar"),
    ("stumbled", "stumble", "VERB", "Ella tropezó.", "tropezó", ["titubear"], "tropezar"),
    ("debts", "debt", "NOUN", "Tengo muchas deudas.", "deudas", ["adeudo"], "deuda"),
    ("Thanks", "thank", "NOUN", "Gracias, hombre.", "Gracias", ["agradecer"], "gracias"),
    ("glasses", "glass", "NOUN", "No veo sin gafas.", "gafas", ["vidrio"], "gafas"),
    ("magnifiques", "magnifique", "ADJ", "Mira lo hermosos que son.", "hermosos", ["magnífico"], "hermoso"),
    ("sotmeses", "sotmetre", "VERB", "Están sometidas a él.", "sometidas", ["someter"], "sometido"),
    ("embarassada", "embarassar", "VERB", "Estoy embarazada.", "embarazada", ["embarazar"], "embarazada"),
])
def test_a_card_says_it_as_a_dictionary_would(look, word, lemma, pos, line, mt, senses, want):  # noqa: F811
    assert look(word, pos, line, mt, *senses, lemma=lemma, code="en")[:2] == (want, want)


@pytest.mark.parametrize("senses, kept", [
    (["pida", "pedir", "preguntar"], ["pedir", "preguntar"]),
    (["agradecidos", "agradecido"], ["agradecido"]),
    (["•", "este"], ["este"]),
    (["vacaciones", "vacación"], ["vacaciones", "vacación"]),      # this plural is the word
    (["ser", "estar"], ["ser", "estar"]),
])
def test_a_sense_that_is_a_form_of_another_is_not_shown(senses, kept):
    assert [es for es, _ in main._entries([(es, "") for es in senses])] == kept


# ---------- what the line can't prove ----------

@pytest.mark.parametrize("word, pos, line, mt, senses, want", [
    ("pudor", "NOUN", "Qué pudor hace aquí.", "pudor", ["mal olor", "pudor"], "mal olor"),      # the line left it as it was
    ("Ai", "INTJ", "Ai, qué pena.", "AI", ["ay", "AI"], "ay"),
    ("truita", "NOUN", "Quiero trucha de patatas.", "trucha", ["tortilla", "trucha"], "tortilla"),
    ("esmorzar", "VERB", "¿Vamos a almorzar?", "almorzar", ["almorzar"], "desayunar"),
    ("quasi", "ADV", "Cuasi no llego.", "cuasi", ["cuasi"], "casi"),
])
def test_the_usual_slips_of_the_translator_are_not_believed(look, word, pos, line, mt, senses, want):  # noqa: F811
    card, marked, rows = look(word, pos, line, mt, *senses, code="ca")
    assert (card, marked) == (want, want) and {s.lower() for s in senses} <= {r.lower() for r in rows}


@pytest.mark.parametrize("code, sentence, line, said, against", [
    ("fr", "Rassurez-vous, tout va bien.", "No te preocupes, todo está bien.", "preocupes", True),
    ("fr", "Ne t'inquiète pas.", "No te preocupes.", "preocupes", False),
    ("ca", "No pateixis.", "No sufras.", "sufras", False),
    ("en", "Cheer up!", "¡No estés triste!", "triste", True),
    ("en", "Stay. I need you.", "Quédate. No, te necesito.", "necesito", False),      # the «no» is of something else
])
def test_calm_down_is_not_to_worry(code, sentence, line, said, against):
    """«Rassurez-vous» came out as «preocuparse», the opposite."""
    config.write_settings({"language": code, "base_language": "es"})
    assert counterpart.turned_round(sentence, line, said) == against


def test_a_verb_gets_the_verb_of_the_line_and_not_its_noun(look, monkeypatch):  # noqa: F811
    monkeypatch.setattr(counterpart, "find", lambda *a: counterpart.Said([("disminuyen", 3.0)], 0))
    monkeypatch.setattr(counterpart, "readings", lambda *a: [])
    monkeypatch.setattr(counterpart, "_vocabulary", lambda book: {"disminuir": counterpart._VERB, "disminución": counterpart._NOUN})
    got = look("decrease", "VERB", "Las opciones disminuyen.", "xyz", ("disminución", "n"), ("merma", "n"), code="en",
               sentence="The odds decrease.")
    assert got[:2] == ("disminuir", "disminuir")


# ---------- the words themselves ----------

@pytest.mark.parametrize("text, apart", [
    ("Tot bé?Sí, gràcies.", "Tot bé? Sí, gràcies."), ("Què fas?-Res.", "Què fas? - Res."), ("Mira!Ja ve.", "Mira! Ja ve."),
    ("Què ?!", "Què ?!"), ("Eh?", "Eh?"), ("A.B.C.", "A.B.C."),
])
def test_two_lines_in_one_are_two_sentences(text, apart):
    """«bé?Sí» was a single word, and its card said «bien?Sí»."""
    config.write_settings({"language": "ca", "base_language": "es"})
    assert nlp.loosen(text)[0] == apart


@pytest.mark.parametrize("word, sentence, lemma, pos, want", [
    ("Komm", "Komm.", "komm", "NOUN", "kommen"), ("Bleib", "Bleib.", "bleib", "PROPN", "bleiben"),
    ("warst", "Du warst sehr offen.", "warst", "ADV", "sein"), ("wurdet", "Ihr wurdet belohnt.", "wurden", "VERB", "werden"),
    ("klarzukommen", "Ich versuche, allein klarzukommen.", "klarzukommen", "VERB", "klarkommen"),
])
def test_german_verbs_it_did_not_know(word, sentence, lemma, pos, want):
    config.write_settings({"language": "de", "base_language": "es"})
    assert want in verbforms.misread(word, sentence, lemma, pos)


@pytest.mark.parametrize("word, want", [("deudas", "deuda"), ("límites", "límite"), ("luces", "luz"), ("gafas", "gafas"),
                                        ("gracias", "gracias"), ("lunes", "lunes"), ("canciones", "canción")])
def test_one_of_them(word, want):
    assert spanish.one(word) == want


# ---------- the idioms ----------

@pytest.mark.parametrize("line, lemmas, heard", [
    ("No em deixava veure la casa", {"deixava": ("deixar", "VERB"), "veure": ("veure", "VERB")}, False),
    ("Es deixa veure poc", {"deixa": ("deixar", "VERB"), "veure": ("veure", "VERB")}, True),
    ("Em deixo portar per tu", {"deixo": ("deixar", "VERB"), "portar": ("portar", "VERB")}, True),
    ("Et deixes portar massa", {"deixes": ("deixar", "VERB"), "portar": ("portar", "VERB")}, True),
    ("Et deixo portar la maleta", {"deixo": ("deixar", "VERB"), "portar": ("portar", "VERB")}, False),
    ("La paret té un forat", {"té": ("tenir", "VERB"), "forat": ("forat", "NOUN")}, None),
])
def test_to_let_see_is_not_to_let_oneself_be_seen(monkeypatch, line, lemmas, heard):
    found = _said(monkeypatch, "ca", line, **lemmas)
    assert bool({"deixar veure", "deixar portar", "deixar-se veure", "deixar-se portar"} & set(found)) == bool(heard)
    assert "tenir un forat" not in found             # a wall with a hole has no free time


def test_to_shout_a_lot_is_not_to_call(monkeypatch):
    assert "cridar tant" in _said(monkeypatch, "ca", "No cal cridar tant", cridar=("cridar", "VERB"))
