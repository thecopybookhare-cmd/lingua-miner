"""Los verbos del español que el modelo pequeño de spaCy no reconoce.

Está hecho con noticias: a principio de frase toma «Quiero» o «Dime» por nombres
propios, y con el pronombre pegado se inventa «tráemir». En las series es lo que
más se dice, y cada una contaba como una palabra nueva, sin definición.
"""
import pytest

from app import languages, nlp, spanish_verbs


@pytest.mark.parametrize("form, lemma, pos, want", [
    # al empezar la frase
    ("Quiero", "quiero", "PROPN", "querer"), ("Quieres", "quieres", "VERB", "querer"), ("Ven", "ven", "VERB", "venir"),
    ("Tengo", "tengo", "PROPN", "tener"), ("Oye", "oye", "INTJ", "oír"),
    # órdenes con pronombre
    ("Dime", "dime", "PROPN", "decir"), ("Hazlo", "hazlo", "VERB", "hacer"), ("dámelo", "dámelo", "NOUN", "dar"),
    ("Vete", "vete", "PROPN", "ir"), ("vámonos", "vámono", "NOUN", "ir"), ("Cállate", "cállate", "INTJ", "callar"),
    ("Déjame", "déjame", "PROPN", "dejar"), ("Tráeme", "tráemir", "VERB", "traer"), ("Perdóneme", "perdóneme", "NOUN", "perdonar"),
    ("díselo", "díselo", "NOUN", "decir"), ("Dígame", "dígame", "PROPN", "decir"), ("Sígueme", "sígueme", "PROPN", "seguir"),
    ("Olvidémoslo", "olvidémoslo", "PROPN", "olvidar"), ("Atrápalos", "atrápalo", "NOUN", "atrapar"),
    ("Créame", "créame", "PROPN", "creer"), ("créanme", "créanme", "VERB", "creer"),
    ("sentémonos", "sentémono", "NOUN", "sentar"),
    # con cambio de vocal: siéntate es de sentar; siéntete, de sentir
    ("Siéntate", "siéntate", "PROPN", "sentar"), ("siéntese", "siéntese", "VERB", "sentar"), ("siéntete", "siéntete", "VERB", "sentir"),
    ("levántate", "levántatir", "VERB", "levantar"), ("Suéltame", "suéltame", "NOUN", "soltar"), ("vístete", "vístete", "VERB", "vestir"),
    # infinitivos y gerundios
    ("verte", "verter", "VERB", "ver"), ("decírtelo", "decírtelo", "NOUN", "decir"), ("ayudarnos", "ayudarno", "ADJ", "ayudar"),
    ("deciros", "deciros", "NOUN", "decir"), ("veros", "veros", "NOUN", "ver"), ("irnos", "irno", "ADJ", "ir"),
    ("irme", "irme", "VERB", "ir"), ("oírte", "oírte", "NOUN", "oír"), ("diciéndome", "diciéndome", "VERB", "decir"),
    ("mirándola", "mirándola", "ADJ", "mirar"), ("viéndolo", "viéndolo", "NOUN", "ver"), ("comiéndoselo", "x", "NOUN", "comer"),
])
def test_verbs_go_to_their_infinitive(form, lemma, pos, want):
    assert spanish_verbs.correct(form, lemma, pos) == (want, "VERB")


@pytest.mark.parametrize("word, pos", [(w, p) for p, ws in {
    "NOUN": "tomate chocolate suerte parte arte muerte corte escándalo película capítulo sílaba cárceles árboles sales son mujeres "
            "dios terceros pésame cábala pétalo pétalos óvalo cuernos carteros",
    "PROPN": "María Carlos Marte Ángela Ángeles Duarte Nápoles Clara Dante", "PRON": "éste éstos", "X": "píxeles Ángelo",
    "ADJ": "primeros internos poderosos mentirosos modernos enteros elegante fuerte importante fáciles útiles",
    "ADV": "fácilmente rápidamente delante aparte", "VERB": ""}.items() for w in ws.split()])
def test_other_words_are_left_alone(word, pos):
    assert spanish_verbs.correct(word, word.lower(), pos) == (word.lower(), pos)


@pytest.mark.parametrize("form, lemma", [("Vale", "valer"), ("cuenta", "contar"), ("fue", "ser"), ("sienta", "sentir"), ("vino", "venir")])
def test_what_the_model_gets_right_stays(form, lemma):
    assert spanish_verbs.correct(form, lemma, "VERB") == (lemma, "VERB")


def test_good_evening_is_good():
    assert spanish_verbs.correct("Buenas", "buenas", "PROPN") == ("bueno", "ADJ") == spanish_verbs.correct("Buenos", "buenos", "PROPN")


def test_subtitles_and_the_level_list_use_it(monkeypatch):
    monkeypatch.setattr(languages, "active_code", lambda: "es")
    assert nlp._correct("Quiero", "quiero", "PROPN") == ("querer", "VERB")
    monkeypatch.setattr(languages, "active_code", lambda: "it")
    assert nlp._correct("Quiero", "quiero", "PROPN") == ("quiero", "PROPN")
