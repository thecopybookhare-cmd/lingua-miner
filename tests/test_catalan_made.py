"""Catalan words that are in no dictionary because they are made from one that is."""
import pytest

from app import basics, catalan_made, catalan_words

BOOK = {
    "noi": [("chico", "n")], "noia": [("chica", "n")], "estona": [("rato", "n")], "cervesa": [("cerveza", "n")], "moment": [("momento", "n")], "vaca": [("vaca", "n")],
    "racó": [("rincón", "n"), ("esquina", "n")], "llum": [("luz", "n")], "amic": [("amigo", "n")], "nit": [("noche", "n")],
    "mica": [("poco", "n")], "plaça": [("plaza", "n")], "pluja": [("lluvia", "n")], "cotxe": [("coche", "n")],
    "bo": [("bueno", "adj")], "clar": [("claro", "adj")], "maco": [("guapo", "adj")], "ric": [("rico", "adj")],
    "fàcil": [("fácil", "adj")], "divertit": [("divertido", "adj")], "feliç": [("feliz", "adj")], "molt": [("mucho", "adv")],
    "llarg": [("largo", "adj")], "car": [("caro", "adj"), ("pues", "conj")],
    "cansar": [("cansar", "vblex")], "emprenyar": [("cabrear", "vblex"), ("molestar", "vblex")], "obrir": [("abrir", "vblex")],
    "escriure": [("escribir", "vblex")], "convèncer": [("convencer", "vblex")], "llegir": [("leer", "vblex")],
    "trobar": [("echar de menos", "vblex"), ("encontrar", "vblex")],
}
VERBS = {"cansat": "cansar", "emprenyat": "emprenyar", "obert": "obrir", "escrit": "escriure", "convençut": "convèncer",
         "llegit": "llegir", "trobat": "trobar"}


@pytest.fixture
def made(monkeypatch):
    monkeypatch.setattr(catalan_made, "_verb", lambda word: VERBS.get(word, ""))
    return lambda word, kind="noun": [es for es, _ in catalan_made.senses(word, kind, lambda w: BOOK.get(w, []))]


@pytest.mark.parametrize("word, spanish", [
    ("noiet", "chiquito"), ("noieta", "chiquita"), ("estoneta", "ratito"), ("cerveseta", "cervecita"), ("momentet", "momentito"), ("vaqueta", "vaquita"),
    ("raconet", "rinconcito"), ("amiguet", "amiguito"), ("miqueta", "poquito"), ("placeta", "placita"),
    ("plugeta", "lluviecita"), ("cotxet", "cochecito"), ("niteta", "nochecita"), ("estonetes", "ratito"),
])
def test_diminutives(made, word, spanish):
    assert made(word)[0] == spanish


@pytest.mark.parametrize("word, spanish", [
    ("boníssim", "buenísimo"), ("claríssima", "clarísimo"), ("maquíssims", "guapísimo"), ("riquíssim", "riquísimo"),
    ("facilíssim", "facilísimo"), ("divertidíssim", "divertidísimo"), ("moltíssim", "muchísimo"),
    ("llarguíssim", "larguísimo"), ("felicíssim", "felicísimo"), ("caríssim", "carísimo"),
])
def test_superlatives(made, word, spanish):
    assert made(word, "adj")[0] == spanish


@pytest.mark.parametrize("word, spanish", [
    ("cansat", ["cansado"]), ("emprenyat", ["cabreado", "molestado"]), ("obert", ["abierto"]), ("escrit", ["escrito"]),
    ("convençut", ["convencido"]), ("llegit", ["leído"]), ("trobat", ["encontrado"]),
])
def test_participles(made, word, spanish):
    assert made(word, "adj") == spanish


def test_what_isn_t_made_from_another(made):
    assert made("planeta") == made("carquinyoli") == made("et") == made("íssim", "adj") == []


@pytest.mark.parametrize("word, kind, spanish", [
    ("merder", "noun", "lío"), ("aviam", "verb", "a ver"), ("emprenyar", "verb", "cabrear"), ("pinta", "noun", "pinta"),
    ("gelos", "noun", "celos"), ("agafar", "verb", "coger"),      # the last one was in the book already
])
def test_spoken_catalan_by_hand(word, kind, spanish):
    assert basics.senses("ca", word, kind)[0] == (spanish, kind)


def test_the_list_has_nothing_twice():
    for text in catalan_words.WORDS.values():
        words = [line.split(" = ")[0] for line in text.strip().splitlines()]
        assert len(words) == len(set(words)) and all(" = " in line for line in text.strip().splitlines())
