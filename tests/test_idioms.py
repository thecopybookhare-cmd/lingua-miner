"""Common idioms go ahead of the single word, and onto the card.

«Il a pété un câble» showed «pedar, peer», even though the line said «Se ha
vuelto loco»; and «casser les pieds», «romper», because the translator also said
it literally.
"""
import json

import pytest

import app.main as main
from app import config, expressions, idioms, languages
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
    ("lapin", "Il a posé un lapin.", "Puso un conejo.", "poser un lapin", "dejar plantado"),       # in WikDict too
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


@pytest.mark.parametrize("word, sentence, first", [
    ("froid", "J'ai froid.", False), ("temps", "Tu perds ton temps.", True), ("tête", "Tu fais la tête.", True),
])
def test_the_word_goes_first_if_the_idiom_adds_nothing(fr, word, sentence, first):  # noqa: F811
    """«Avoir froid» is «tener frío»: whoever clicks «froid» learns «frío». «Perder el tiempo» does add something."""
    fr.setattr(idioms, "entries", lambda code: [
        ("avoir froid", "verb", "tener frío"), ("perdre son temps", "verb", "perder el tiempo"), ("faire la tête", "verb", "estar de morros")])
    fr.setattr(expressions, "_INDEX", {})
    for w, v in {"perds": ("perdre", "VERB"), "temps": ("temps", "NOUN"), "tête": ("tête", "NOUN"), "fais": ("faire", "VERB"),
                 "ai": ("avoir", "VERB"), "froid": ("froid", "NOUN")}.items():
        fr.setitem(LEMMAS, w, v)
    fr.setattr(main, "_dict", lambda: main.dictionary.Dictionary(
        {"temps": [("tiempo", "n")], "froid": [("frío", "n")], "tête": [("cabeza", "n")]}))
    assert _look(fr, word, sentence)["expression"]["first"] is first


def test_the_idiom_stays_first_if_the_popup_would_say_another_sense(fr):  # noqa: F811
    """«Pass auf!» is «ten cuidado», and the popup highlighted «cuidar»: that one doesn't say it."""
    fr.setattr(idioms, "entries", lambda code: [("faire gaffe", "verb", "tener cuidado")])
    fr.setattr(expressions, "_INDEX", {})
    for w, v in {"gaffe": ("gaffe", "NOUN"), "fais": ("faire", "VERB")}.items():
        fr.setitem(LEMMAS, w, v)
    fr.setattr(main, "_dict", lambda: main.dictionary.Dictionary({"gaffe": [("cuidado", "n"), ("metedura", "n")]}))
    assert _look(fr, "gaffe", "Tu fais gaffe.", "Haces una metedura.")["expression"]["first"] is True
    assert _look(fr, "gaffe", "Tu fais gaffe.", "Tienes cuidado.")["expression"]["first"] is False


@pytest.mark.parametrize("word, sentence", [
    ("pieds", "J'ai mal aux pieds."), ("câble", "Il a coupé un câble."), ("lapin", "Il a un lapin."), ("bourre", "Il est de la bourre."),
])
def test_the_word_alone_is_not_the_idiom(fr, word, sentence):  # noqa: F811
    assert _look(fr, word, sentence, "")["expression"] is None


@pytest.mark.parametrize("word, sentence", [
    ("coup", "Il sait quoi du coup d'Adèle ?"),            # Adèle's blow, not «así que»
    ("fais", "Je t'en fais une belle."),                   # te hago una
    ("chier", "Je me suis fait chier dessus."),
])
def test_what_comes_next_can_say_it_is_not_the_idiom(fr, word, sentence):  # noqa: F811
    for w, v in LEMMAS_HERE.items():
        fr.setitem(LEMMAS, w, v)
    assert _look(fr, word, sentence, "")["expression"] is None


@pytest.mark.parametrize("word, sentence, entry", [
    ("heure", "À tout à l'heure.", "à tout à l'heure"),        # goodbye, not «hace un rato»
    ("heure", "Il était là tout à l'heure.", "tout à l'heure"),
    ("dit", "Ça te dit quelque chose ?", "ça te dit quelque chose"),       # ¿te suena?
    ("dit", "Ça te dit, un café ?", "ça te dit"),
    ("faites", "Vous en faites pas.", "s'en faire"),         # and not «en fait»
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


# ---------- the window's part of speech ----------

@pytest.mark.parametrize("word, sentence, pos", [
    ("relou", "Cette meuf est trop relou.", "ADJ"),       # it said «nombre propio»
    ("Paris", "Je vis à Paris.", "PROPN"),
])
def test_a_word_in_small_letters_is_no_proper_noun(fr, word, sentence, pos):  # noqa: F811
    fr.setitem(LEMMAS, word.lower(), (word, "PROPN"))
    fr.setattr(main, "_dict", lambda: main.dictionary.Dictionary(
        {"relou": [("pesado", "adj")], "paris": [("París", "np")], "Paris": [("París", "np")]}))
    assert _look(fr, word, sentence, "Vivo en París.")["pos"] == pos


# ---------- what never matched ----------

def _in(monkeypatch, code, toks):
    config.SETTINGS_PATH.write_text(json.dumps({"language": code, "base_language": "es"}), encoding="utf-8")
    monkeypatch.setattr(expressions, "_INDEX", {})
    monkeypatch.setattr(expressions.wikdict, "_cons", lambda: [])
    monkeypatch.setattr(expressions.slang, "_con", lambda: None)
    monkeypatch.setattr(expressions.slang, "infinitives", lambda w: [])
    rows = [{"t": t, "lemma": {"changed": "change", "Parla": "parlar"}.get(t, t.lower()), "pos": "VERB", "is_word": True, "zipf": 4.0, "ws": ws}
            for t, ws in toks]
    monkeypatch.setattr(expressions.nlp, "tokenize", lambda text: rows)
    return [x["entry"] for x in expressions.in_sentence("…")][:1]


@pytest.mark.parametrize("line, entry", [
    ("I changed my mind", "change one's mind"), ("Make up your mind", "make up one's mind"),
    ("For God 's sake", "for God's sake"), ("I do n't care", "I don't care"), ("You 're welcome", "you're welcome"),
    ("You 've got to be kidding", "you've got to be kidding"),
])
def test_the_ones_with_my_and_your_are_found(monkeypatch, line, entry):
    """«one's» was cut in two pieces, and no sentence has them."""
    assert _in(monkeypatch, "en", [(w, " ") for w in line.split()]) == [entry]


def test_catalan_als_is_one_word(monkeypatch):
    """spaCy makes two of it: «a» and «ls»."""
    toks = [("Estar", " "), ("fins", " "), ("a", ""), ("ls", " "), ("ous", "")]
    assert _in(monkeypatch, "ca", toks) == ["estar fins als ous"]


# ---------- what is not the idiom ----------

def _said(monkeypatch, code, line, **lemmas):
    """The idioms in a line with its words already apart; lemmas: {word: (lemma, pos)}."""
    config.SETTINGS_PATH.write_text(json.dumps({"language": code, "base_language": "es"}), encoding="utf-8")
    monkeypatch.setattr(expressions, "_INDEX", {})
    monkeypatch.setattr(expressions.wikdict, "_cons", lambda: [])
    monkeypatch.setattr(expressions.slang, "_con", lambda: None)
    monkeypatch.setattr(expressions.slang, "infinitives", lambda w: [])
    rows = []
    for w in line.split():
        lemma, pos = lemmas.get(w.lower().strip("'"), (w.lower(), "PRON"))
        rows.append({"t": w, "lemma": lemma, "pos": pos, "is_word": w[0].isalpha() or w[0] == "'", "zipf": 4.0,
                     "ws": "" if w.endswith("'") else " "})
    monkeypatch.setattr(expressions.nlp, "tokenize", lambda text: rows)
    return [x["entry"] for x in expressions.in_sentence(line)]


FAIT = {"fait": ("faire", "VERB"), "fais": ("faire", "VERB"), "ai": ("avoir", "AUX"), "avez": ("avoir", "VERB")}
TAKE = {"took": ("take", "VERB"), "slept": ("sleep", "VERB"), "got": ("get", "VERB"), "stopped": ("stop", "VERB")}


@pytest.mark.parametrize("code, line, entry, lemmas", [
    ("en", "It took place here", "take place", TAKE), ("en", "He took his place", "take one's place", TAKE),
    ("en", "We slept in today", "sleep in", TAKE), ("en", "I slept in an armchair", None, TAKE),
    ("en", "She got better", "get better", TAKE), ("en", "I got something better to do", None, TAKE),
    ("en", "He stopped by yesterday", "stop by", TAKE), ("en", "He was stopped by lightning", None, TAKE),
    ("en", "Not at all", "not at all", {}), ("en", "Guns manned at all times", "at all times", {}),
    ("fr", "De rien .", "de rien", {}), ("fr", "Il a envie de rien", None, {}), ("fr", "Merci , de rien", "de rien", {}),
    ("fr", "Tant que tu veux", "tant que", {}), ("fr", "En tant que votre reine", "en tant que", {}),
    ("fr", "Vous l' avez mal pris", None, FAIT),
    ("ca", "Merlí , a veure", "a veure", {}), ("ca", "La vas a veure demà", None, {}),
    ("ca", "Però sort que vens", "sort que", {}), ("ca", "La sort que tens", None, {}),
    ("ca", "Calla d' una vegada", "d'una vegada", {}), ("ca", "Més d' una vegada", "més d'una vegada", {}),
])
def test_the_words_around_say_if_it_is_the_idiom(monkeypatch, code, line, entry, lemmas):
    """Lines like these came up in real films."""
    assert next(iter(_said(monkeypatch, code, line, **lemmas)), None) == entry


@pytest.mark.parametrize("line, found", [
    ("Vous en voulez encore", False), ("Vous vous en voulez", True), ("Tu t' en veux", True), ("Pas de quoi vous en vouloir", True),
])
def test_vous_alone_is_who_does_it(monkeypatch, line, found):
    want = {w: ("vouloir", "VERB") for w in ("voulez", "veux", "vouloir")}
    assert ("s'en vouloir" in _said(monkeypatch, "fr", line, **want)) == found


@pytest.mark.parametrize("line, reflexive", [
    ("Je me fais chier", True), ("Tu me fais chier", False), ("Elle me fait chier", False),
    ("On se fait chier", True), ("Je ne me fais pas chier", True), ("Va te faire chier", True),
    ("Vous allez arrêter de me faire chier", False), ("Je vais te faire chier", False),
])
def test_me_and_te_are_oneself_only_with_their_own_subject(monkeypatch, line, reflexive):
    """«Elle me fait chier» is «fastidiar», and it was explained as «aburrirse»."""
    got = _said(monkeypatch, "fr", line, **FAIT, pas=("pas", "ADV"))
    assert got[0] == ("se faire chier" if reflexive else "faire chier")
    assert ("se faire chier" in got) == reflexive


NOUN = {w: (w, "NOUN") for w in ("mère", "peau", "ours")}


@pytest.mark.parametrize("line, found", [
    ("J' arrive !", "j'arrive"), ("J' arrive pas à dormir .", ""),           # two pieces, and «no consigo»
    ("Une petite fille joue .", ""), ("Ma petite-fille arrive .", "petite-fille"),
    ("Dans le temps , on chantait .", "dans le temps"), ("Ils finissent dans les temps .", ""),
    ("L' un d' entre nous ment .", ""), ("Ça reste entre nous .", "entre nous"),
    ("Ça va pas être simple .", ""),                                         # «aller simple» is a ticket
    ("Il faut vendre la peau de l' ours avant de l' avoir tué .", "vendre la peau de l'ours avant de l'avoir tué"),
])
def test_french_idioms_are_read_as_written(monkeypatch, line, found):
    assert (_said(monkeypatch, "fr", line, **NOUN, va=("aller", "VERB")) or [""])[0] == found


def test_an_idiom_inside_a_longer_one_is_not_listed(monkeypatch):
    assert _said(monkeypatch, "fr", "Viens tout de suite .") == ["tout de suite"]


@pytest.mark.parametrize("line, reflexive", [
    ("Ma mère me fait chier", False), ("Te fais pas chier", True), ("Me fais pas chier", False),
])
def test_with_no_pronoun_who_does_it_is_the_noun_or_the_order(monkeypatch, line, reflexive):
    got = _said(monkeypatch, "fr", line, **FAIT, **NOUN, pas=("pas", "ADV"))
    assert ("se faire chier" in got) is reflexive


# ---------- Catalan and German ----------

@pytest.mark.parametrize("toks, entry", [
    ([("Parla", " "), ("p", ""), ("els", " "), ("colzes", "")], "parlar pels colzes"),
    ([("Caure", " "), ("d", ""), ("el", " "), ("cel", "")], "caure del cel"),
    ([("Me", ""), ("'n", " "), ("vaig", "")], "me'n vaig"),
])
def test_catalan_contractions_are_read_as_written(monkeypatch, toks, entry):
    """spaCy cuts «pels», «del» and «me'n», and no idiom with them was ever found."""
    assert _in(monkeypatch, "ca", toks) == [entry]


@pytest.mark.parametrize("code, line, entry", [
    ("de", "Ende gut , alles gut .", "Ende gut, alles gut"), ("de", "Ende gut alles gut .", "Ende gut, alles gut"),
    ("ca", "Ulls que no veuen , cor que no sent .", "ulls que no veuen, cor que no sent"),
])
def test_an_idiom_can_have_a_comma(monkeypatch, code, line, entry):
    assert entry in _said(monkeypatch, code, line)


@pytest.mark.parametrize("code, line, entry, found", [
    ("de", "Es geht .", "es geht", True), ("de", "Es geht nach Hause .", "es geht", False),
    ("de", "Was hast du ?", "was hast du", True), ("de", "Was hast du gemacht ?", "was hast du", False),
    ("ca", "Què va , home !", "què va", True), ("ca", "Què va passar ?", "què va", False),
    ("ca", "I tot .", "i tot", True), ("ca", "I tot això ?", "i tot", False),
    ("ca", "Ja vaig !", "ja vaig", True), ("ca", "Ja vaig vendre el cotxe .", "ja vaig", False),
    ("ca", "Vol dir la seva .", "dir la seva", True), ("ca", "Vol dir la seva àvia .", "dir la seva", False),
])
def test_some_are_the_idiom_only_if_nothing_follows(monkeypatch, code, line, entry, found):
    assert (entry in _said(monkeypatch, code, line)) is found


@pytest.mark.parametrize("code, line, entry, found", [
    ("ca", "És d'hora .", "d'hora", True), ("ca", "Un quart d'hora .", "d'hora", False),
    ("ca", "A la fi ha vingut .", "a la fi", True), ("ca", "Fins a la fi del món .", "a la fi", False),
    ("de", "Letzte Nacht war es kalt .", "letzte Nacht", True), ("de", "Die letzte Nacht im Hotel .", "letzte Nacht", False),
    ("de", "Einfach so .", "einfach so", True), ("de", "Ich bin einfach so .", "einfach so", False),
])
def test_the_word_around_it_says_it_is_not_the_idiom(monkeypatch, code, line, entry, found):
    """«Un quart d'hora» is not «temprano», nor «fins a la fi del món» «al fin»."""
    assert (entry in _said(monkeypatch, code, line.replace("d'hora", "d' hora"))) is found


@pytest.mark.parametrize("line, entry, found", [
    ("Sie hat heute Geburtstag .", "Geburtstag haben", True),
    ("Sie hat den Geburtstag ihrer Mutter vergessen .", "Geburtstag haben", False),
    ("Weil er den Geburtstag vergessen hat .", "Geburtstag haben", False),
    ("Ich habe Hunger und gehe .", "Hunger haben", True), ("Ich habe Lust zu tanzen .", "Lust haben", True),
    ("Hast du Lust mitzukommen ?", "Lust haben", True), ("Ich habe Angst gehabt .", "Angst haben", True),
])
def test_a_german_haben_that_only_helps_another_verb(monkeypatch, line, entry, found):
    """«Hat den Geburtstag vergessen» is not «Geburtstag haben»: «cumplir años»."""
    monkeypatch.setattr(idioms, "entries", lambda code: [(entry, "verb", "…")])
    lemmas = {"hat": ("haben", "AUX"), "habe": ("haben", "AUX"), "hast": ("haben", "AUX"), "gehabt": ("haben", "VERB"),
              "vergessen": ("vergessen", "VERB"), "gehe": ("gehen", "VERB"), "und": ("und", "CCONJ"),
              "tanzen": ("tanzen", "VERB"), "mitzukommen": ("mitkommen", "VERB")}
    assert (entry in _said(monkeypatch, "de", line, **lemmas)) is found


VERBS = {"nimmt": ("nehmen", "VERB"), "geht": ("gehen", "VERB"), "rettete": ("retten", "VERB"), "dic": ("dir", "VERB"), "surts": ("sortir", "VERB")}


@pytest.mark.parametrize("code, line, entry", [
    ("de", "Er nimmt dich auf den Arm .", "auf den Arm nehmen"), ("de", "Das geht mir auf die Nerven .", "auf die Nerven gehen"),
    ("de", "Ich rettete meine Haut .", "seine Haut retten"),
    ("ca", "Jo dic la meva .", "dir la seva"), ("ca", "Sempre surts amb la teva .", "sortir amb la seva"),
])
def test_my_and_your_count_in_german_and_catalan_too(monkeypatch, code, line, entry):
    assert entry in _said(monkeypatch, code, line, **VERBS)
