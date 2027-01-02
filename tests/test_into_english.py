"""Spanish for whoever speaks English: the meaning the line says, and not the first of the list.

All of this only existed into Spanish. Measured on 2 January 2027 with 135 sentences of our own,
one in every two or three words came out wrong: «Me pone nervioso» → "puts", «su» → "be", «pues» →
"So,", «pasa» → "raisin" and «jugar» → "mock".
"""
import re

import pytest

import app.main as main
from app import (
    config,
    counterpart,
    english,
    expressions,
    idioms,
    little_words,
    slang,
    spanish_verbs,
    translate,
    wikdict,
)


@pytest.fixture(autouse=True)
def _as_it_was():
    """The settings are everybody's: leave them as they were."""
    before = config.read_settings()
    yield
    config.write_settings(before)


@pytest.fixture
def look(monkeypatch):
    """look(word, part of speech, line, translator, senses…) → (card, highlighted, list)."""
    config.write_settings({"language": "es", "base_language": "en"})
    monkeypatch.setattr(slang, "lookup", lambda t: [])
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary({}))

    def go(word, pos, line, mt, *senses, lemma="", sentence=""):
        lemma = lemma or word
        kind = {"NOUN": "noun", "VERB": "verb", "AUX": "verb", "ADJ": "adj", "ADV": "adv"}.get(pos, "")
        monkeypatch.setattr(wikdict, "translations", lambda t, *a: [(s, kind) for s in senses] if t == lemma else [])
        info = {"lemma": lemma, "gloss_key": lemma, "headword": "", "pos": pos, "word_es": mt, "mt": True, "sentence": sentence}
        rows, card, _ = main._word_senses(word, info, line)
        at = main._active(rows, info, line, card)
        return card, rows[at][0] if rows else "", [es for es, _ in rows]
    return go


# ---------- English words in the forms a line has them ----------

@pytest.mark.parametrize("word, line", [
    ("go", "she went home"), ("go", "they're going"), ("realize", "i didn't realize"), ("realize", "he realized"),
    ("stop", "stopped crying"), ("carry", "he carries it"), ("lie", "he's lying"), ("child", "the children"),
    ("knife", "two knives"), ("city", "big cities"), ("happy", "the happiest day"), ("big", "a bigger one"),
    ("take", "someone took it"), ("box", "three boxes"), ("be", "i'm here"), ("be", "we were"), ("man", "three men"),
])
def test_a_word_is_known_in_any_form(word, line):
    assert english.inflected(word, english.words(line))


@pytest.mark.parametrize("word, line", [
    ("boring", "i'm bored"), ("bored", "a boring book"), ("account", "i can't count"), ("go", "a good one"),
    ("rest", "the restaurant"), ("see", "a seed"), ("leave", "a leaf"), ("new", "the news"),
])
def test_and_not_in_another_that_looks_like_it(word, line):
    assert not english.inflected(word, english.words(line))


@pytest.mark.parametrize("said, pos, want", [
    ("He's back.", "VERB", "be back"), ("I have", "VERB", "have"), ("You dare.", "VERB", "dare"), ("Finish it.", "VERB", "finish"),
    ("It hurts", "VERB", "hurt"), ("i went", "VERB", "go"), ("realized", "VERB", "realize"), ("to get up", "VERB", "get up"),
    ("The children", "NOUN", "child"), ("Glasses", "NOUN", "glasses"), ("debts", "NOUN", "debt"), ("News", "NOUN", "news"),
    ("Tired.", "ADJ", "tired"), ("Right away.", "ADV", "right away"), ("a mess", "NOUN", "mess"),
])
def test_what_the_translator_says_becomes_an_entry(said, pos, want):
    assert english.entry(said, pos in ("VERB", "AUX"), pos == "NOUN") == want


# ---------- the line decides ----------

@pytest.mark.parametrize("word, pos, line, mt, senses, lemma, want", [
    ("hora", "NOUN", "What time does it start?", "time", ["hour", "time"], "hora", "time"),
    ("salió", "VERB", "Everything turned out fine.", "He's out.", ["go out", "turn out"], "salir", "turn out"),
    ("niños", "NOUN", "The kids are asleep.", "children", ["boy", "kid", "child"], "niño", "kids"),
])
def test_the_sense_is_the_one_the_line_says(look, word, pos, line, mt, senses, lemma, want):
    card, marked, _ = look(word, pos, line, mt, *senses, lemma=lemma)
    assert (card, marked) == (want, want)


@pytest.mark.parametrize("word, pos, line, lemma, want", [
    ("llevaba", "VERB", "He was wearing a blue shirt.", "llevar", "wear"),
    ("llevó", "VERB", "She took me home.", "llevar", "take"),
    ("aburrido", "ADJ", "I'm bored.", "aburrido", "bored"),
    ("aburrido", "ADJ", "This book is so boring.", "aburrido", "boring"),
    ("pasa", "VERB", "What's happening here?", "pasar", "happen"),
    ("pero", "CCONJ", "But I don't want to.", "pero", "but"),
    ("jugar", "VERB", "Do you want a game?", "jugar", "play"),
    ("toca", "VERB", "She plays the guitar.", "tocar", "play"),
])
def test_the_everyday_words_have_their_everyday_meanings(look, word, pos, line, lemma, want):
    assert look(word, pos, line, "", "gibberish", lemma=lemma)[1] == want


@pytest.mark.parametrize("word, pos, line, sentence, want", [
    ("su", "DET", "Is this your car, sir?", "¿Es este su coche, señor?", "your"),
    ("su", "DET", "She lost her keys.", "Perdió sus llaves.", "her"),
    ("la", "PRON", "I saw her in the park.", "La vi en el parque.", "her"),
    ("la", "PRON", "I bought it yesterday.", "La compré ayer.", "it"),
    ("la", "DET", "The house is old.", "La casa es vieja.", "the"),
    ("desde", "ADP", "I haven't seen him since March.", "No lo veo desde marzo.", "since"),
    ("desde", "ADP", "From here you can see the sea.", "Desde aquí se ve el mar.", "from"),
    ("hasta", "ADP", "Even the kids know that.", "Hasta los niños lo saben.", "even"),
    ("sin", "ADP", "He left without a word.", "Se fue sin decir nada.", "without"),
    ("hay", "AUX", "There are a lot of people.", "Hay mucha gente.", "there are"),
    ("hay", "AUX", "There's a cat.", "Hay un gato.", "there is"),
    ("hemos", "AUX", "We've eaten already.", "Ya hemos comido.", "have"),
    ("había", "AUX", "There were two cats.", "Había dos gatos.", "there were"),
    ("había", "AUX", "He had left.", "Se había ido.", "had"),
    ("pues", "SCONJ", "Well, I don't know.", "Pues no lo sé.", "well"),
])
def test_the_small_words(look, word, pos, line, sentence, want):
    assert look(word, pos, line, "be", sentence=sentence)[1] == want


@pytest.mark.parametrize("word, sentence, want", [
    ("hace", "Hace dos años que no lo veo.", "for"), ("hace", "Lo vi hace dos años.", "ago"), ("hace", "Lo vi hace mucho.", "ago"),
    ("hacía", "Hacía tiempo que no venía.", "for"), ("lleva", "Lleva tres años aquí.", "have been"),
    ("llevo", "Llevo toda la vida esperando.", "have been"), ("tiene", "Mi hermano tiene veinte años.", "be"),
])
def test_time_changes_what_the_verb_means(word, sentence, want):
    config.write_settings({"language": "es", "base_language": "en"})
    assert little_words.senses("es", word, "VERB", sentence)[0] == want


@pytest.mark.parametrize("word, sentence", [
    ("hace", "Hace un pastel cada domingo."), ("lleva", "Lleva una camisa azul."), ("tiene", "Tiene dos perros."),
    ("tiene", "Tiene tres años de experiencia."),
])
def test_and_without_time_it_doesnt(word, sentence):
    config.write_settings({"language": "es", "base_language": "en"})
    assert little_words.senses("es", word, "VERB", sentence) == []


# ---------- a name stays a name ----------

def test_a_name_isnt_translated(look):
    assert look("Rosa", "PROPN", "Rosa isn't here.", "Pink", "rose", sentence="Hoy Rosa no está.")[0] == "Rosa"


# ---------- what no dictionary has, and the line says ----------

def test_the_word_of_the_line_that_stands_for_it(look, monkeypatch):
    monkeypatch.setattr(wikdict, "all_translations", lambda: [("nosy", "adj"), ("pry", "verb")])
    monkeypatch.setattr(wikdict, "signature", lambda: ["a"])
    monkeypatch.setattr(translate, "leaning", lambda text, word, line, small: [("what", .1), ("a", 0), ("nosy", 4.), ("woman", .2)])
    card, marked, _ = look("metiche", "ADJ", "What a nosy woman!", "mettish", sentence="¡Qué mujer más metiche!")
    assert (card, marked) == ("nosy", "nosy")


@pytest.mark.parametrize("words, at, kind, want", [
    ("she realized too late", 1, "verb", "realize"), ("he woke up early", 1, "verb", "wake up"),
    ("two knives", 1, "noun", "knife"), ("so tired today", 1, "adj", "tired"), ("i was there", 1, "verb", ""),
])
def test_what_the_card_would_say_of_it(monkeypatch, words, at, kind, want):
    config.write_settings({"language": "es", "base_language": "en"})
    monkeypatch.setattr(wikdict, "signature", lambda: ["b"])
    monkeypatch.setattr(wikdict, "all_translations", lambda: [
        ("realize", "verb"), ("wake up", "verb"), ("wake", "verb"), ("knife", "noun"), ("tired", "adj"), ("be", "verb")])
    said = counterpart.Said([(w, 3. if i == at else 0.) for i, w in enumerate(words.split())], at)
    assert counterpart.sense(said, kind, main.dictionary.Dictionary({})) == want


# ---------- idioms ----------

def _said(monkeypatch, line, **lemmas):
    """The idioms of a line with its words already apart; lemmas: {word: (lemma, part of speech)}."""
    config.write_settings({"language": "es", "base_language": "en"})
    monkeypatch.setattr(expressions, "_INDEX", {})
    monkeypatch.setattr(expressions.wikdict, "_cons", lambda: [])
    monkeypatch.setattr(expressions.slang, "_con", lambda: None)
    monkeypatch.setattr(expressions.slang, "infinitives", lambda w: [])
    small = {"me", "te", "se", "nos", "os", "lo", "la", "le"}
    rows = []
    for w in line.split():
        lemma, pos = lemmas.get(w.lower(), (w.lower(), "PRON" if w.lower() in small else "X"))
        rows.append({"t": w, "lemma": lemma, "pos": pos, "is_word": w[0].isalpha(), "zipf": 4., "ws": " "})
    monkeypatch.setattr(expressions.nlp, "tokenize", lambda text: rows)
    return [x["entry"] for x in expressions.in_sentence(line)]


DAR = {"di": ("dar", "VERB"), "da": ("dar", "VERB"), "dado": ("dar", "VERB"), "he": ("haber", "AUX"), "darte": ("dar", "VERB"),
       "date": ("dar", "VERB"), "das": ("dar", "VERB")}


@pytest.mark.parametrize("line, found, lemmas", [
    ("No me di cuenta de nada", True, DAR), ("Ni me he dado cuenta", True, DAR), ("Se da cuenta de todo", True, DAR),
    ("Deberías darte cuenta", True, DAR), ("Date cuenta de eso", True, DAR), ("Siempre te das cuenta", True, DAR),
    ("Le di cuenta de todo", False, DAR), ("Me da cuenta de todo", False, DAR),
])
def test_a_verb_with_se_is_done_to_oneself(monkeypatch, line, found, lemmas):
    """«darse cuenta»: «me di cuenta», «darte cuenta»… It was never found: the line never says «darse»."""
    assert ("darse cuenta" in _said(monkeypatch, line, **lemmas)) is found


@pytest.mark.parametrize("line, entry, lemmas", [
    ("Volvió a llamar", "volver a", {"volvió": ("volver", "VERB")}), ("Volvió a casa", "-volver a", {"volvió": ("volver", "VERB")}),
    ("Acabo de llegar", "acabar de", {"acabo": ("acabar", "VERB")}), ("Deja de gritar", "dejar de", {"deja": ("dejar", "VERB")}),
    ("No deja de ser cierto", "no dejar de ser", {"deja": ("dejar", "VERB")}),
    ("Hay que irse", "haber que", {"hay": ("haber", "AUX")}), ("Hay algo que decir", "-haber que", {"hay": ("haber", "AUX")}),
    ("Me caes bien", "caer bien", {"caes": ("caer", "VERB")}), ("Te echo de menos", "echar de menos", {"echo": ("echar", "VERB")}),
    ("Lo pasé muy bien", "pasarlo bien", {"pasé": ("pasar", "VERB"), "muy": ("muy", "ADV")}), ("Pasé muy bien la prueba", "-pasarlo bien", {"pasé": ("pasar", "VERB")}),
    ("No sé de nada", "-de nada", {}), ("De nada", "de nada", {}), ("Vive de una pensión", "-de una", {}),
    ("Tengo mucho sueño", "tener sueño", {"tengo": ("tener", "VERB")}), ("Tuve un sueño raro", "-tener sueño", {"tuve": ("tener", "VERB")}),
    ("Lo hizo por ti", "-por sí", {"ti": ("sí", "PRON")}), ("Me gusta tu casa", "me gusta", {"gusta": ("gustar", "VERB")}),
    ("A lo mejor viene", "a lo mejor", {}), ("Ya no vive aquí", "ya no", {}), ("Claro que sí", "claro que sí", {}),
    ("Ven a buscarme a las ocho.", "venir a buscar", {"ven": ("venir", "VERB"), "buscarme": ("buscarme", "VERB")}),
    ("Voy a buscarlo", "ir a buscar", {"voy": ("ir", "VERB")}),
])
def test_idioms_of_spanish(monkeypatch, line, entry, lemmas):
    found = _said(monkeypatch, line, **lemmas)
    assert (entry[1:] not in found) if entry[0] == "-" else entry in found, found


def test_every_idiom_is_well_written():
    rows = idioms.entries("es")
    assert len(rows) > 1000
    names = [(n, kind) for n, kind, _ in rows]
    assert len(set(names)) == len(names), [n for n in names if names.count(n) > 1][:5]
    for name, kind, en in rows:
        assert en and name == name.strip() and not en.endswith((",", ".")), name
        assert kind != "verb" or any(expressions._ES_VERB.search(w) for w in name.split()[:4]), name
        assert not any(c in en for c in "áéíóúñ¿¡"), name


def test_a_whole_sentence_of_the_dictionary_isnt_what_one_word_means(monkeypatch):
    """Wiktionary has «me gusta» → "i like you": clicking «gusta» in «Me gusta tu casa» showed that."""
    config.write_settings({"language": "es", "base_language": "en"})
    monkeypatch.setattr(wikdict, "translations", lambda t, *a: [("i like you", "phrase")] if t == "me gusta" else [])
    row = {"raw": "me gusta", "entry": "me gusta", "sure": False, "verb": False}
    assert expressions._meaning(row, None, alone=True) is None
    assert expressions._meaning(row, None)["es"] == "i like you"


# ---------- and into Spanish nothing changes ----------

def test_the_other_languages_keep_their_lists():
    config.write_settings({"language": "fr", "base_language": "en"})
    assert not main.languages.line_decides()
    config.write_settings({"language": "fr", "base_language": "es"})
    assert main.languages.line_decides()
    config.write_settings({"language": "es", "base_language": "en"})
    assert main.languages.line_decides()


# ---------- what the small model of Spanish gets wrong ----------

@pytest.mark.parametrize("line, word, came, want", [
    ("Me arrepiento de todo.", "arrepiento", ("arrepientir", "VERB"), ("arrepentir", "VERB")),
    ("¿Te atreves a saltar?", "atreves", ("atreves", "VERB"), ("atrever", "VERB")),
    ("Te echo de menos.", "echo", ("acer", "VERB"), ("echar", "VERB")),
    ("Siempre te quejas.", "quejas", ("queja", "NOUN"), ("quejar", "VERB")),
    ("Tengo quejas.", "quejas", ("queja", "NOUN"), ("queja", "NOUN")),
    ("La cuenta, por favor.", "cuenta", ("contar", "VERB"), ("cuenta", "NOUN")),
    ("La cuenta mal.", "cuenta", ("contar", "VERB"), ("contar", "VERB")),
    ("Una pregunta.", "pregunta", ("preguntar", "VERB"), ("pregunta", "NOUN")),
    ("Fui profesor muchos años.", "fui", ("ir", "AUX"), ("ser", "AUX")),
    ("Ayer fui al cine.", "fui", ("ir", "VERB"), ("ir", "VERB")),
    ("Juan fue ayer al cine.", "fue", ("ser", "AUX"), ("ser", "AUX")),
    ("Se fue.", "fue", ("ser", "AUX"), ("ir", "VERB")),
    ("Fue a buscarla.", "fue", ("ser", "AUX"), ("ir", "VERB")),
    ("Sé bueno.", "sé", ("saber", "VERB"), ("ser", "AUX")),
    ("Sé nadar.", "sé", ("saber", "VERB"), ("saber", "VERB")),
    ("No sé.", "sé", ("saber", "VERB"), ("saber", "VERB")),
])
def test_the_analyser_is_put_right(line, word, came, want):
    words = re.findall(r"\w+|[^\w\s]", line.lower())
    at = words.index(word)
    form = re.findall(r"\w+|[^\w\s]", line)[at]
    assert spanish_verbs.correct(form, *came, words[at - 1] if at else "", words[at + 1] if at + 1 < len(words) else "", line) == want


@pytest.mark.parametrize("word, sentence, want", [
    ("dejas", "¿Me dejas tu coche?", "lend"), ("dejas", "¿Me dejas entrar?", "let"), ("déjame", "Déjame ver.", "let"), ("dejas", "¿Dejas el trabajo?", ""),
    ("ponte", "Ponte el abrigo.", "put on"), ("pongo", "¿Qué me pongo?", "put on"), ("pones", "Te pones muy pesado.", "get"), ("pon", "Pon la mesa.", ""),
    ("pone", "Pone el abrigo ahí.", ""),
])
def test_what_comes_after_changes_the_verb(word, sentence, want):
    config.write_settings({"language": "es", "base_language": "en"})
    found = little_words.senses("es", word, "VERB", sentence)
    assert (found[0] if found else "") == want


@pytest.mark.parametrize("line, word, came, want", [
    ("¡Suelta el arma!", "suelta", ("suelta", "PROPN"), ("soltar", "VERB")),
    ("Tira de la cuerda.", "tira", ("tira", "PROPN"), ("tirar", "VERB")),
    ("Tú flipas.", "flipas", ("flipa", "NOUN"), ("flipar", "VERB")),
    ("¿Qué pintas tú aquí?", "pintas", ("pinta", "NOUN"), ("pintar", "VERB")),
    ("Ya bajo, espérame.", "bajo", ("bajo", "ADJ"), ("bajar", "VERB")),
    ("Es bajo y gordo.", "bajo", ("bajo", "ADJ"), ("bajo", "ADJ")),
    ("Está ya lleno.", "lleno", ("lleno", "ADJ"), ("lleno", "ADJ")),
    ("Cuenta de gastos.", "cuenta", ("cuenta", "NOUN"), ("cuenta", "NOUN")),
    ("Trabajo en un banco.", "trabajo", ("trabajo", "NOUN"), ("trabajar", "VERB")),
    ("Trabajo de noche.", "trabajo", ("trabajo", "NOUN"), ("trabajo", "NOUN")),
    ("Ui, perdona.", "ui", ("ui", "PROPN"), ("ui", "PROPN")), ("Largaos, por favor.", "largaos", ("largaos", "PROPN"), ("largar", "VERB")),
    ("Ahorro cien euros al mes.", "ahorro", ("ahorro", "NOUN"), ("ahorrar", "VERB")),
    ("¿Crees que vendrá?", "crees", ("crees", "PROPN"), ("creer", "VERB")), ("Vale, voy.", "vale", ("vale", "PROPN"), ("valer", "VERB")),
    ("¿Vas a venir?", "vas", ("vas", "NOUN"), ("ir", "VERB")), ("Siéntate aquí.", "siéntate", ("siéntate", "PROPN"), ("sentar", "VERB")),
    ("Tú, Marco, no.", "marco", ("marco", "PROPN"), ("marco", "PROPN")), ("Para mí no.", "para", ("para", "NOUN"), ("para", "NOUN")),
    ("¿Qué pasó?", "pasó", ("pasar", "VERB"), ("pasar", "VERB")), ("Puesto que llueve.", "puesto", ("puesto", "NOUN"), ("puesto", "NOUN")),
])
def test_a_verb_taken_for_a_noun(line, word, came, want):
    test_the_analyser_is_put_right(line, word, came, want)


@pytest.mark.parametrize("word, line, pos, lemma, head", [
    ("levanto", "Me levanto a las seis.", "VERB", "levantar", "levantarse"), ("levanto", "Levanto la mano.", "VERB", "levantar", "levantar"),
    ("acostarme", "Voy a acostarme.", "VERB", "acostar", "acostarse"), ("llamo", "Te llamo mañana.", "VERB", "llamar", "llamar"),
    ("llama", "¿Cómo se llama?", "VERB", "llamar", "llamarse"),
])
def test_what_one_does_to_oneself_is_another_verb(monkeypatch, word, line, pos, lemma, head):
    """«Me levanto» is to get up, and not to lift."""
    config.write_settings({"language": "es", "base_language": "en"})
    monkeypatch.setattr(main.nlp, "selection_info", lambda *a: {"lemma": lemma, "pos": pos, "separable": False})
    monkeypatch.setattr(translate, "translate", lambda t, *a: t)
    rows = [{"t": w, "lemma": lemma if w.lower() == word else w.lower(), "pos": pos if w.lower() == word else "X", "is_word": w[0].isalpha(), "zipf": 4., "ws": " ", "hy": False}
            for w in re.findall(r"\w+|[^\w\s]", line)]
    monkeypatch.setattr(main.nlp, "tokenize", lambda text: rows)
    info = main._word_info(word, line)
    assert info["headword"] == head and info["lemma"] == lemma
    first = main._everyday(word, [], info)[0][0]
    assert first == {"levantarse": "get up", "levantar": "lift", "acostarse": "go to bed", "llamar": "call", "llamarse": "be called"}[head]


@pytest.mark.parametrize("senses, line, want", [
    (("too", "too much"), "You talk too much.", "too much"), (("too", "too much"), "It's too hot, and much later.", "too"),
    (("put", "put on"), "Put your coat on.", "put on"), (("put", "put on"), "Put it on the table.", "put"),
    (("try", "try on"), "Can I try these shoes on?", "try on"), (("break", "break up"), "They're gonna break up.", "break up"),
    (("get", "get up"), "I got up at six.", "get up"),
])
def test_the_longest_the_line_says(senses, line, want):
    config.write_settings({"language": "es", "base_language": "en"})
    rows = [(x, "verb") for x in senses]
    assert senses[main._said_sense(rows, main._es_words(line), 9)] == want
