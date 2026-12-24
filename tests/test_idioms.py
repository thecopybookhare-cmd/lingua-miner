"""Los modismos corrientes van delante de la palabra suelta, y a la tarjeta.

«Il a pété un câble» enseñaba «pedar, peer», aunque la línea dijera «Se ha
vuelto loco»; y «casser les pieds», «romper», porque el traductor también lo
decía al pie de la letra.
"""
import pytest

import app.main as main
from app import expressions, idioms, languages
from tests.test_expressions import LEMMAS, _look, fr  # noqa: F401

LEMMAS_HERE = {"pété": ("péter", "VERB"), "casser": ("casser", "VERB"), "marre": ("marre", "NOUN"), "ai": ("avoir", "AUX"),
               "est": ("être", "AUX"), "fais": ("faire", "VERB"), "faites": ("fait", "ADJ"), "cassé": ("casser", "VERB"), "sortis": ("sortir", "VERB"), "tombe": ("tomber", "VERB")}


@pytest.mark.parametrize("word, sentence, line, entry, es", [
    ("pété", "Il a pété un câble.", "Se ha vuelto loco.", "péter un câble", "volverse loco, perder los estribos"),
    ("pieds", "Arrête de me casser les pieds.", "Deja de romperme los pies.", "casser les pieds", "dar la lata, molestar"),
    ("marre", "J'en ai marre.", "Estoy harto.", "en avoir marre", "estar harto"),
    ("bourre", "On est à la bourre !", "¡Estamos apurados!", "être à la bourre", "ir tarde, ir con prisa"),
    ("fais", "T'en fais pas.", "No te preocupes.", "s'en faire", "preocuparse"),
    ("auberge", "On n'est pas sortis de l'auberge.", "No salimos del albergue.", "sortir de l'auberge", "salir del apuro"),
    ("même", "Je viens quand même.", "Vengo de todos modos.", "quand même", "de todas formas, aun así"),
    ("lapin", "Il a posé un lapin.", "Puso un conejo.", "poser un lapin", "dejar plantado"),       # también en WikDict
])
def test_the_idiom_goes_first(fr, word, sentence, line, entry, es):  # noqa: F811
    for w, v in LEMMAS_HERE.items():
        fr.setitem(LEMMAS, w, v)
    x = _look(fr, word, sentence, line)["expression"]
    assert (x["entry"], x["es"], x["first"]) == (entry, es, True)


def test_the_line_can_ask_for_what_the_dictionary_adds(fr):  # noqa: F811
    fr.setitem(LEMMAS, "laissé", ("laisser", "VERB"))
    x = _look(fr, "tomber", "Tu as laissé tomber le verre.", "Has dejado caer el vaso.")["expression"]
    assert (x["entry"], x["es"].split(", ")[0]) == ("laisser tomber", "dejar caer")


@pytest.mark.parametrize("word, sentence", [
    ("pieds", "J'ai mal aux pieds."), ("câble", "Il a coupé un câble."), ("lapin", "Il a un lapin."), ("bourre", "Il est de la bourre."),
])
def test_the_word_alone_is_not_the_idiom(fr, word, sentence):  # noqa: F811
    assert _look(fr, word, sentence, "")["expression"] is None


@pytest.mark.parametrize("word, sentence", [
    ("coup", "Il sait quoi du coup d'Adèle ?"),            # el golpe de Adèle, no «así que»
    ("fais", "Je t'en fais une belle."),                   # te hago una
    ("chier", "Je me suis fait chier dessus."),
])
def test_what_comes_next_can_say_it_is_not_the_idiom(fr, word, sentence):  # noqa: F811
    for w, v in LEMMAS_HERE.items():
        fr.setitem(LEMMAS, w, v)
    assert _look(fr, word, sentence, "")["expression"] is None


@pytest.mark.parametrize("word, sentence, entry", [
    ("heure", "À tout à l'heure.", "à tout à l'heure"),        # hasta luego, no «hace un rato»
    ("heure", "Il était là tout à l'heure.", "tout à l'heure"),
    ("dit", "Ça te dit quelque chose ?", "ça te dit quelque chose"),       # ¿te suena?
    ("dit", "Ça te dit, un café ?", "ça te dit"),
    ("faites", "Vous en faites pas.", "s'en faire"),         # y no «en fait»
])
def test_the_longest_and_most_exact_one_wins(fr, word, sentence, entry):  # noqa: F811
    for w, v in {**LEMMAS_HERE, "faites": ("faire", "VERB")}.items():
        fr.setitem(LEMMAS, w, v)
    assert _look(fr, word, sentence, "")["expression"]["entry"] == entry


def test_en_fait_is_not_vous_en_faites(fr):  # noqa: F811
    fr.setitem(LEMMAS, "faites", ("fait", "ADJ"))
    assert "en fait" not in [x["entry"] for x in expressions.in_sentence("Vous en faites pas.")]


def test_only_for_people_who_translate_to_spanish(fr):  # noqa: F811
    fr.setattr(languages, "base_code", lambda: "en")
    assert expressions.find("câble", "Il pète un câble.", None) == []


@pytest.mark.parametrize("code", ["fr", "de", "ca", "en"])
def test_the_list_is_well_written(code):
    rows = idioms.entries(code)
    names = [n for n, _, _ in rows]
    assert rows and len(names) == len(set(names)), "sin repetir"
    assert all(n and es and "=" not in es and len(expressions.split(n)) > 1 for n, _, es in rows)


# ---------- la categoría de la ventana ----------

@pytest.mark.parametrize("word, sentence, pos", [
    ("relou", "Cette meuf est trop relou.", "ADJ"),       # decía «nombre propio»
    ("Paris", "Je vis à Paris.", "PROPN"),
])
def test_a_word_in_small_letters_is_no_proper_noun(fr, word, sentence, pos):  # noqa: F811
    fr.setitem(LEMMAS, word.lower(), (word, "PROPN"))
    fr.setattr(main, "_dict", lambda: main.dictionary.Dictionary(
        {"relou": [("pesado", "adj")], "paris": [("París", "np")], "Paris": [("París", "np")]}))
    assert _look(fr, word, sentence, "Vivo en París.")["pos"] == pos
