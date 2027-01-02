"""When the translated line says none of the senses: which of its words is it?"""
from types import SimpleNamespace

import pytest

import app.main as main
from app import (
    config,
    counterpart,
    expressions,
    forms,
    slang,
    spanish,
    translate,
    verbforms,
    wikdict,
)
from app.dictionary import Dictionary

BOOK = {"a": [("unido", "adj"), ("vuelta", "n"), ("chico", "n"), ("sorpresa", "n"), ("cosa", "n"), ("cambio", "n"),
              ("pelirrojo", "adj"), ("chiflado", "adj")],
        "b": [(v, "vblex") for v in ("unir", "ver", "vestir", "vestirse", "acordar", "acordarse", "estropear", "coser",
                                     "volver", "venir", "cambiar", "robar", "doler", "dolerse", "enamorarse")]}


# ---------- the engine ----------

class _Pieces:
    """One piece per word, as SentencePiece writes them."""

    def encode(self, text, out_type=str):
        return ["▁" + w for w in text.split()]


class _Marian:
    """score_batch: with the gap, `drops` lose that much. Attention: row by row, `looks`."""

    def __init__(self, drops, looks=()):
        self.drops, self.looks, self.asked = drops, looks, []

    def score_batch(self, sources, targets):
        self.asked = sources
        return [SimpleNamespace(log_probs=[-1.0] * len(targets[0])),
                SimpleNamespace(log_probs=[-1.0 - self.drops.get(p.strip("▁."), 0) for p in targets[1]])]

    def translate_batch(self, sources, target_prefix, **options):
        assert options["return_attention"] and options["max_decoding_length"] == len(target_prefix[0])
        return [SimpleNamespace(attention=[self.looks])]


def _engine(tr, eos=True):
    eng = object.__new__(translate._Engine)
    eng.sp = eng.sp_out = _Pieces()
    eng.tr, eng.eos, eng.target_token, eng.nllb = tr, eos, None, None
    return eng


def test_the_word_that_falls_without_it_is_its_translation():
    tr = _Marian({"unidos": 4.0, "primos": .2})
    got = dict(_engine(tr).leaning("Mes cousins sont soudés .", "soudés", "Mis primos están unidos.", {"están"}))
    assert got["unidos"] == 4 and got["primos"] == pytest.approx(.2)
    assert tr.asked[1] == ["▁Mes", "▁cousins", "▁sont", "<unk>", "▁.", "</s>"]


def test_if_nothing_falls_it_is_where_the_translator_looks():
    # source: Ce type est relou </s>; line: Ese tío es pesado
    looks = [[.9, 0, 0, .1, 0], [.1, .8, 0, .1, 0], [0, 0, .7, .1, .2], [0, .1, .1, .8, 0]]
    got = dict(_engine(_Marian({"tío": .4}, looks)).leaning("Ce type est relou", "relou", "Ese tío es pesado", set()))
    assert got["pesado"] == pytest.approx(1.6) and got["tío"] == pytest.approx(.2)


def test_catalan_does_not_go_by_where_it_looks():
    got = dict(_engine(_Marian({"tío": .4}), eos=False).leaning("Aquest paio és pesat", "pesat", "Ese tío es pesado", set()))
    assert got["tío"] == pytest.approx(.4)


def test_without_a_translator_there_is_no_counterpart(monkeypatch):
    monkeypatch.setattr(translate, "_ENGINES", {})
    assert translate.leaning("Il a tout gâché.", "gâché", "Lo ha estropeado todo.", set()) == []


# ---------- how it goes on the card ----------

def _said(line, *leaning):
    """The words of the line; the first of `leaning` is the counterpart."""
    words = line.lower().split()
    return counterpart.Said([(w, 2.0 if w == leaning[0] else 1.0 if w in leaning else 0.0) for w in words],
                            words.index(leaning[0]))


@pytest.mark.parametrize("line, leaning, kind, want", [
    ("mis primos están muy unidos", ["unidos"], "verb", "unido"),
    ("lo han estropeado todo", ["estropeado"], "verb", "estropear"),
    ("ayer se vino abajo", ["abajo", "vino"], "verb", "venirse abajo"),
    ("mi madre se ha venido abajo", ["venido", "abajo"], "verb", "venirse abajo"),
    ("no paro de darle vueltas", ["vueltas"], "verb", "dar vueltas"),
    ("el tren viene enseguida", ["viene"], "verb", "venir"),
    ("no me acuerdo de nada", ["acuerdo"], "verb", "acordarse"),
    ("vístete ya", ["vístete"], "verb", "vestirse"),
    ("me duele mucho", ["duele"], "verb", "doler"),
    ("se enamoró de una casa", ["enamoró"], "verb", "enamorarse"),
    ("vaya sorpresas", ["sorpresas"], "noun", "sorpresa"),
    ("es una chiflada", ["chiflada"], "noun", "chiflado"),
    # not of this kind: another way of saying the sentence
    ("la chica pelirroja canta", ["pelirroja"], "noun", ""),
    ("son cosas nuestras", ["cosas"], "verb", ""),
    ("con el cambio", ["cambio"], "verb", ""),
    ("me robaron", ["robaron"], "noun", ""),
    ("es verdad", ["es"], "verb", ""),
    ("hace sol", ["hace"], "verb", ""),
    ("un tipo xilofante", ["xilofante"], "adj", ""),
])
def test_how_it_goes_on_the_card(monkeypatch, line, leaning, kind, want):
    config.write_settings({"base_language": "es"})
    monkeypatch.setattr(wikdict, "all_translations", lambda: [])
    assert counterpart.sense(_said(line, *leaning), kind, Dictionary(BOOK)) == want


# ---------- the choice ----------

@pytest.fixture
def look(monkeypatch):
    """look(word, part of speech, sentence, line, its counterpart, dictionary…) → (card, list)"""
    book: dict = {}
    for name in ("lookup", "infinitives"):
        monkeypatch.setattr(slang, name, lambda t: [])
    monkeypatch.setattr(wikdict, "translations", lambda *a: [])
    monkeypatch.setattr(wikdict, "all_translations", lambda: BOOK["a"] + BOOK["b"])
    monkeypatch.setattr(wikdict, "verbs_of", lambda t: [])
    monkeypatch.setattr(forms, "lookup", lambda t: [])
    monkeypatch.setattr(main.nlp, "other_lemmas", lambda *a: [])
    monkeypatch.setattr(main, "_dict", lambda: Dictionary(book))
    monkeypatch.setattr(translate, "leaning", lambda text, word, line, small: [
        (w, 3.0 if w == look.said else 0.0) for w in main.re.findall(r"\w+", line.lower())])

    def look(word, pos, sentence, line, said, code="fr", lemma="", mt="", **entries):
        config.write_settings({"language": code, "base_language": "es"})
        look.said = said
        book.clear()
        book.update(entries)
        lemma = lemma or word
        info = {"lemma": lemma, "gloss_key": lemma, "headword": "", "pos": pos, "word_es": mt, "mt": True,
                "sentence": sentence}
        rows, card, _ = main._word_senses(word, info, line)
        look.info = info
        return card, [es for es, _ in rows]
    return look


def test_what_the_line_says_goes_before_the_dictionary(look):
    assert look("soudés", "VERB", "Mes cousins sont soudés.", "Mis primos están unidos.", "unidos",
                lemma="souder", souder=[("soldar", "vblex")]) == ("unido", ["unido", "soldar"])


def test_if_the_line_says_a_sense_nothing_changes(look):
    assert look("soudés", "VERB", "Les tuyaux sont soudés.", "Los tubos están soldados.", "tubos",
                lemma="souder", souder=[("soldar", "vblex")]) == ("soldar", ["soldar"])


def test_the_sense_of_the_same_family_is_the_one(look):
    assert look("tort", "NOUN", "Ça lui fait du tort.", "Eso lo perjudica.", "perjudica",
                tort=[("culpa", "n"), ("perjuicio", "n")])[0] == "perjuicio"


def test_the_word_of_a_neighbour_is_not_its_own(look):
    assert look("repas", "NOUN", "Un repas surprise.", "Una sorpresa.", "sorpresa",
                repas=[("comida", "n")], surprise=[("sorpresa", "n")])[0] == "comida"


def test_an_everyday_word_keeps_its_everyday_meaning(look):
    assert look("preis", "NOUN", "Was für ein Preis!", "¡Vaya sorpresa!", "sorpresa", code="de",
                preis=[("galardón", "n")])[0] == "precio"


def test_in_catalan_the_dictionary_rules(look):
    assert look("noi", "NOUN", "Quin noi!", "¡Vaya sorpresa!", "sorpresa", code="ca", noi=[("chico", "n")])[0] == "chico"
    assert look("galifard", "NOUN", "Quin galifard!", "¡Vaya chico!", "chico", code="ca", mt="galifardo")[0] == "chico"


def test_a_form_of_two_words_is_the_one_the_line_says(look, monkeypatch):
    """«caus» is «cau», madriguera, and also the verb «caure»."""
    monkeypatch.setattr(forms, "lookup", lambda t: [("cau", "NOUN"), ("caure", "VERB")])
    card, _ = look("caus", "NOUN", "Sempre caus de peu.", "Siempre caes de pie.", "caes", code="ca", lemma="cau",
                   cau=[("madriguera", "n")], caure=[("caer", "vblex")])
    assert card == "caer" and (look.info["gloss_key"], look.info["pos"]) == ("caure", "VERB")
    assert look.info["lemma"] == "cau"                       # the "known" marks hang from it


def test_only_in_the_languages_where_it_was_measured(look):
    assert look("primos", "NOUN", "Que primos!", "¡Vaya sorpresa!", "sorpresa", code="pt",
                primos=[("chico", "n")])[0] == "chico"


def test_what_the_translator_left_as_it_was_says_nothing(look):
    assert look("chico", "ADJ", "Il est chico.", "Es chico.", "chico", chico=[("elegante", "adj")])[0] == "elegante"


# ---------- expressions ----------

def _expression(monkeypatch, sure):
    x = {"entry": "à la pointe", "es": "al estado del arte", "label": "", "en": "", "doubtful": False, "sure": sure,
         "joined": False}
    monkeypatch.setattr(expressions, "find", lambda *a: [x])
    monkeypatch.setattr(main, "_book", dict)
    return main._expression("pointe", "Ce labo est à la pointe.", [("vanguardia", "noun"), ("punta", "noun")],
                            "Ese laboratorio está a la vanguardia.", "vanguardia")


def test_what_the_line_says_belongs_to_the_whole_expression(monkeypatch):
    x = _expression(monkeypatch, sure=False)
    assert x["first"] and x["es"] == "vanguardia, al estado del arte"


def test_the_idioms_of_the_app_keep_their_own_translation(monkeypatch):
    assert _expression(monkeypatch, sure=True)["es"] == "al estado del arte"


# ---------- the Spanish and the dictionary it needs ----------

@pytest.mark.parametrize("form, verb", [
    ("queje", "quejar"), ("duermo", "dormir"), ("hizo", "hacer"), ("apúrate", "apurar"), ("siguieron", "seguir"),
    ("aplazó", "aplazar"), ("busqué", "buscar"), ("conozco", "conocer"), ("muestra", "mostrar"), ("ven", "venir"),
])
def test_the_infinitives_of_a_form(form, verb):
    assert verb in spanish.infinitives(form)


def test_words_of_a_family():
    assert spanish.related("perjuicio", "perjudicar") and not spanish.related("cosa", "coser")


def test_the_dictionary_says_which_verb_a_form_is_of(monkeypatch):
    monkeypatch.setattr(wikdict, "lookup", lambda t, limit=6: [
        ("Segunda persona del singular (tu) del presente de subjuntivo de aller.", "verb"), ("Ajo.", "noun")])
    assert wikdict.verbs_of("ailles") == ["aller"]


def test_a_sure_form_has_no_other_reading(monkeypatch):
    config.write_settings({"language": "ca", "base_language": "es"})
    monkeypatch.setattr(verbforms, "sure", lambda w: True)
    monkeypatch.setattr(verbforms, "infinitives", lambda w: ["voler"])
    assert counterpart.readings("vols", "Què vols?", "voler", "VERB") == []
