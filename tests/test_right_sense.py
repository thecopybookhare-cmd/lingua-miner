"""The right sense, the same one in the popup and on the card.

Measured on 24 Dec 2026 with 344 sentences (scripts/translation_check): one in
every six cards came out wrong, and nearly always for the same reason. The popup
highlighted «mesa» and the card saved «tabla», which is what the translator says
for "table" without the sentence; or the first sense was absurd («avez» →
«depósito»), because they were shown in dictionary order.
"""
import pytest

import app.main as main
from app import basics, config, expressions, slang, wikdict


@pytest.fixture
def look(monkeypatch):
    """look(word, part of speech, line, translator, senses…) → (card, highlighted,
    list)."""
    config.write_settings({"language": "fr", "base_language": "es"})
    monkeypatch.setattr(slang, "lookup", lambda t: [])
    book: dict = {}
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary(book))
    monkeypatch.setattr(wikdict, "translations", lambda *a: [])

    def go(word, pos, line, mt, *senses, lemma="", wd=(), code="fr", sentence=""):
        config.write_settings({"language": code, "base_language": "es"})
        lemma = lemma or word
        book.clear()
        book[lemma.lower()] = [s if isinstance(s, tuple) else (s, {"NOUN": "n", "VERB": "vblex", "AUX": "vbhaver",
                       "ADJ": "adj", "ADV": "adv"}.get(pos, "")) for s in senses]
        monkeypatch.setattr(wikdict, "translations", lambda t, *a: list(wd) if t == lemma else [])
        info = {"lemma": lemma, "gloss_key": lemma, "headword": "", "pos": pos, "word_es": mt, "mt": True, "sentence": sentence}
        rows, card, _ = main._word_senses(word, info, line)
        at = main._active(rows, info, line, card)
        return card, rows[at][0], [es for es, _ in rows]
    return go


# ---------- the card carries what the popup highlights ----------

@pytest.mark.parametrize("word, pos, line, mt, senses, want", [
    ("table", "NOUN", "Tengo que recoger la mesa.", "tabla", ["tabla", "mesa", "índice"], "mesa"),
    ("mangé", "VERB", "¿Ya habéis comido?", "Comida", ["comer"], "comer"),
    ("cap", "NOUN", "Le duele la cabeza.", "jefe", ["jefe", "cabeza", "cabo"], "cabeza"),
    ("hängt", "VERB", "Depende del tiempo.", "colgar", ["colgar", "depender"], "depender"),
])
def test_the_card_has_the_meaning_the_popup_marks(look, word, pos, line, mt, senses, want):
    card, marked, _ = look(word, pos, line, mt, *senses)
    assert (card, marked) == (want, want)


def test_a_guess_that_nothing_backs_is_not_the_card(look):
    # «Klappe» → «la bola»: neither the sentence nor the dictionary says that
    assert look("Klappe", "NOUN", "¡Cállate!", "la bola", "pico", "pistón")[:2] == ("pico", "pico")


def test_when_the_dictionary_has_what_the_translator_says_it_is_that(look):
    # the sentence says none: the one both of them say wins, even if it comes later
    assert look("spinnt", "VERB", "Ese tipo está loco.", "girar", "hilar", "girar")[:2] == ("girar", "girar")


def test_the_word_given_back_is_no_translation(look):
    """«pixar» → «pixar»: the translator doesn't know it, though the line repeats it."""
    assert look("pixar", "VERB", "Quiero pixar.", "pixar", "mear", code="ca")[0] == "mear"
    # but «esperar» is the same in both languages, and the dictionary has it
    assert look("esperar", "VERB", "No sé qué dice.", "esperar", "aguardar", "esperar", code="ca")[0] == "esperar"


def test_what_the_line_says_and_no_dictionary_has_goes_first(look):
    """"embarassada" → «embarazada»: the dictionary only has «embarazar»."""
    card, marked, rows = look("chantier", "NOUN", "Trabaja en la obra.", "obra", "astillero")
    assert (card, marked) == ("obra", "obra") and rows == ["obra", "astillero"]


def test_a_little_word_the_line_happens_to_say_is_no_proof(look):
    # «a», «no», «la»: they are in any sentence
    assert look("avez", "AUX", "¿Alguna vez has ido a Lyon?", "a", "haber", "tener")[0] == "haber"


def test_a_marked_meaning_is_always_among_the_ones_shown(look):
    """The popup shows five: the sixth was highlighted where it can't be seen."""
    card, marked, rows = look("run", "VERB", "Agotaron el dinero.", "correr",
                              "correr", "andar", "marchar", "fluir", "dirigir", "agotar")
    assert (card, marked) == ("agotar", "agotar") and rows.index("agotar") < 5


def test_the_woman_in_the_line_is_not_a_boy(look):
    assert look("fille", "NOUN", "Me gusta mucho esa chica.", "niña", "hija", "chico")[:2] == ("chica", "chica")


def test_an_adjective_stays_in_its_dictionary_form(look):
    assert look("chère", "ADJ", "Es demasiado cara.", "querida", "caro", "querido")[0] == "caro"


# ---------- the order: the common one first ----------

def test_a_verb_shows_its_verbs_first(look):
    card, _, rows = look("avez", "AUX", "¿Qué te pasa?", "a", ("depósito", "n"), ("haber", "vbhaver"), ("tener", "vblex"))
    assert rows[-1] == "depósito" and card != "depósito"


def test_a_name_goes_last(look):
    _, marked, rows = look("va", "VERB", "Mañana será otro día.", "Vaya", ("Aller", "np"), ("ida", "n"), ("ir", "vblex"))
    assert rows == ["ir", "ida", "Aller"] and marked == "ir"


@pytest.mark.parametrize("code, word, pos, senses, want", [
    ("fr", "être", "AUX", ["estar", "ser"], "ser"),
    ("ca", "estar", "VERB", ["encontrar", "estar"], "estar"),
    ("ca", "haver", "AUX", ["caber", "haber"], "haber"),
    ("en", "break", "VERB", ["cambiar", "estropearse", "romper"], "romper"),
    ("en", "hurt", "VERB", ["herir", "lastimar"], "doler"),
    ("de", "liegen", "VERB", ["yacer", "estar"], "estar"),
])
def test_the_everyday_words_start_with_their_everyday_meaning(look, code, word, pos, senses, want):
    card, marked, rows = look(word, pos, "Algo que no la dice.", "xyz", *senses, code=code)
    assert (card, marked, rows[0]) == (want, want, want)
    assert set(senses) <= set(rows), "no se pierde ninguna"


def test_the_future_is_not_a_legacy(look):
    card, _, rows = look("will", "AUX", "Te llamaré mañana.", "legar", "legar", "desear", code="en")
    assert "futuro" in card and rows[0] == card


# ---------- does the sentence say it? ----------

@pytest.mark.parametrize("es, line", [
    ("quitarse", "Quítate los zapatos."), ("doler", "Me duele la espalda."),
    ("sentarse", "Siéntate aquí."), ("preguntarse", "Me pregunto dónde está."),
    ("mentir", "Creo que está mintiendo."), ("seguir", "Sigue recto."),
    ("ir", "Voy a buscarlo."), ("tener", "No tengo mucho tiempo."), ("ser", "Son muy caros."),
    ("oler", "Huele bien en la cocina."), ("poder", "¿Puedes ayudarme?"),
    ("venir", "Ven a mi casa."), ("tener", "Ten cuidado."), ("poner", "Pon la mesa."), ("saber", "No sé nada."),
])
def test_echoes_knows_spanish_verbs(es, line):
    config.write_settings({"base_language": "es"})
    words = {w.strip(".,¿?¡!").lower() for w in line.split()}
    assert expressions.echoes(es, words)


@pytest.mark.parametrize("word, pos, line, mt, senses, want", [
    ("escales", "NOUN", "Se ha caído por las escaleras.", "escaleras", ["escala", "escalera"], "escalera"),
    ("mois", "NOUN", "Está de tres meses.", "meses", ["mes"], "mes"),
    ("kommen", "VERB", "Mis padres son de Austria.", "venir", ["llegar", "ser", "venir"], "venir"),
    ("reichen", "VERB", "El dinero no es suficiente.", "ser suficiente", ["pasar"], "ser suficiente"),
    ("fille", "NOUN", "Esa chica es alta.", "niña", ["hija", "ser"], "chica"),
    ("embarassada", "VERB", "Estoy embarazada.", "embarazada", ["embarazar"], "embarazada"),
    ("mangé", "VERB", "¿Ya has comido?", "comido", ["comer"], "comer"),
    ("rappelle", "VERB", "Te llamaré en cinco minutos.", "llamando", ["recordar", "volver a llamar"], "volver a llamar"),
    ("quelqu'", "VERB", "¿Hola?", "algún", ["aproximadamente", "algún"], "alguien"),
])
def test_the_line_decides(look, word, pos, line, mt, senses, want):
    assert look(word, pos, line, mt, *senses)[:2] == (want, want)


@pytest.mark.parametrize("es, line", [
    ("ser", "Tengo sed."), ("ir", "Me duele la cabeza."), ("dolor", "Me duele la cabeza."),
    ("año", "Se cayó de ano."), ("estar", "Esta casa es grande."),
])
def test_echoes_does_not_hear_things(es, line):
    words = {w.strip(".,¿?¡!").lower() for w in line.split()}
    assert not expressions.echoes(es, words)


# ---------- basics.py ----------

def test_the_list_of_everyday_words_is_well_written():
    """A badly written line («word: es», a repeated one) raises no error: it is
    lost."""
    for code, kinds in basics._BOOK.items():
        for kind, text in kinds.items():
            lines = text.strip().splitlines()
            words = [line.split(" = ")[0] for line in lines]
            assert all(line.count(" = ") == 1 and line == line.strip() for line in lines), (code, kind)
            assert len(set(words)) == len(words), (code, kind, "repetida")
            assert all(w == w.lower() for w in words), (code, kind)
            assert all(es and es == es.strip() for es in sum(basics._read(text).values(), [])), (code, kind)


@pytest.mark.parametrize("code, word, pos, first", [
    ("en", "can", "AUX", "poder"), ("en", "like", "VERB", "gustar"), ("de", "Uhr", "NOUN", "hora"),
    ("fr", "soir", "NOUN", "noche"), ("en", "please", "INTJ", "por favor"),
])
def test_everyday_words(look, code, word, pos, first):
    card, marked, rows = look(word, pos, "Algo que no la dice.", "xyz", "disparate", code=code)
    assert (card, marked, rows[0]) == (first, first, first) and "disparate" in rows
