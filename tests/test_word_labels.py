"""Categoría gramatical y frecuencia en palabras, en el idioma de la interfaz.

La ventana de palabra, el panel de tarjeta y la pestaña «Palabras» enseñaban
etiquetas en crudo: «NOUN» de spaCy, «n» o «vblex» de Apertium, la frecuencia
en inglés («common»), el nivel en español («media ★3») y «Rank 1 – 100» en
los tres idiomas.

Las respuestas de búsqueda y de vista previa imitan las de /api/lookup y
/api/cards/preview, con sus mismas claves: las de verdad necesitan los modelos
de lenguaje, que la CI no tiene.
"""
import json
import re

import pytest

from tests.fakebrowser import needs_node, run_page, server

LOOKUP = {   # /api/lookup de «cases»
    "selection": "cases", "lemma": "casa", "pos": "NOUN", "headword": "casa",
    "zipf": 5.2, "freq_rank": "common", "active": 0,
    "senses": [{"es": "casa", "pos": "n"}, {"es": "hogar", "pos": "n"},
               {"es": "casar", "pos": "vblex"}],
    "glosses": [], "userdefs": [], "word_es": "casa", "sentence_es": "",
    "ipa": "", "tts": False,
}
PREVIEW = {  # /api/cards/preview de la misma palabra
    "paraula": "cases", "lema": "casa", "pos": "NOUN", "headword": "casa",
    "paraula_es": "casas", "senses": LOOKUP["senses"], "active": 0,
    "frase": "Les cases.", "frase_es": "Las casas.", "definicio": "",
    "exemples": "", "freq_zipf": 5.2, "freq_rank": "common", "audio_file": "",
    "image_file": "", "clip_file": "", "font": "vídeo @ 0:01",
}

# idioma: (sustantivo, verbo, «common», franja 1–100)
WORDS = {
    "es": ("sustantivo", "verbo", "frecuente", "Frecuencia 1 – 100"),
    "ca": ("substantiu", "verb", "freqüent", "Freqüència 1 – 100"),
    "en": ("noun", "verb", "common", "Frequency 1 – 100"),
}

FORM = {"es": "forma de casa", "ca": "forma de casa", "en": "form of casa"}

SMALL = re.compile(r"<small>(.*?)</small>")


def _page(tmp_path, lang: str, code: str, responses=None):
    out = run_page(tmp_path, responses=responses, steps=[{"eval": (
        f'setUILang("{lang}"); SESSION = {{id: "s1"}}; {code}')}])
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


def _popup(tmp_path, lang: str, lookup: dict):
    meta, senses = _page(tmp_path, lang, (
        f"POP = {{segIndex: 0}}; renderPopupLookup({json.dumps(lookup)});"
        ' return [$("wp-meta").textContent, $("wp-senses").innerHTML];'))
    return meta, SMALL.findall(senses)


# ---------- la ventana de palabra ----------

@needs_node
@pytest.mark.parametrize("lang", WORDS)
def test_word_popup_says_category_and_frequency_in_words(tmp_path, lang):
    noun, verb, common, _ = WORDS[lang]
    meta, senses = _popup(tmp_path, lang, LOOKUP)
    assert meta == f"{FORM[lang]}, {noun}, {common}"
    assert senses == [verb]              # solo la que es otra cosa que la palabra


@needs_node
def test_word_popup_says_what_form_it_is(tmp_path):
    """Como en la maqueta: «claus» es plural de «clau», femenino. Si la palabra
    ya es la del diccionario, no lo repite."""
    def meta(**kw):
        return _popup(tmp_path, "es", dict(LOOKUP, **kw))[0]
    assert meta(grammar={"plural": True, "gender": "f"}) == "plural de casa, sustantivo femenino, frecuente"
    assert meta(selection="Casa", grammar={"plural": False, "gender": "f"}) == "sustantivo femenino, frecuente"
    assert meta(selection="vaig", lemma="anar", headword="anar", pos="VERB",
                grammar={"plural": False, "gender": ""}) == "forma de anar, verbo, frecuente"


def test_grammar_comes_from_the_sentence(monkeypatch):
    from app import nlp

    class Token:
        def __init__(self, text, **morph):
            self.text, self.morph = text, self
            self._m = morph

        def get(self, key):
            return self._m.get(key, [])

    words = [Token("les", Number=["Plur"]), Token("Claus", Number=["Plur"], Gender=["Fem"]), Token("aquí")]
    monkeypatch.setattr(nlp, "_spacy", lambda: (lambda text: words))
    assert nlp.grammar("claus", "Les Claus aquí") == {"plural": True, "gender": "f"}
    assert nlp.grammar("aquí", "Les Claus aquí") == {"plural": False, "gender": ""}
    assert nlp.grammar("les claus", "x") == nlp.grammar("porta", "x") == {}
    monkeypatch.setattr(nlp, "_spacy", lambda: None)
    assert nlp.grammar("claus", "Les claus") == {}


@needs_node
def test_punctuation_and_unknown_tags_are_not_shown(tmp_path):
    lookup = dict(LOOKUP, pos="PUNCT",
                  senses=[{"es": "casa", "pos": ""}, {"es": "hogar", "pos": "zzz"}])
    meta, senses = _popup(tmp_path, "es", lookup)
    assert meta == f"forma de casa, {WORDS['es'][2]}"
    assert senses == []


SPACY = ["NOUN", "PROPN", "VERB", "AUX", "ADJ", "ADV", "PRON", "DET", "ADP",
         "CCONJ", "SCONJ", "NUM", "INTJ", "PART"]
# las de los diccionarios de Apertium (spa-cat, fra-spa)
APERTIUM = ["n", "np", "vblex", "vbser", "vbhaver", "vbmod", "adj", "adv",
            "preadv", "prn", "det", "detnt", "predet", "pr", "cnjcoo", "cnjsub",
            "cnjadv", "num", "ij", "rel"]
HIDDEN = ["PUNCT", "SYM", "X", "SPACE", "", "zzz", "constructor"]
SAME = [("NOUN", "n"), ("PROPN", "np"), ("VERB", "vblex"), ("AUX", "vbhaver"),
        ("ADJ", "adj"), ("ADV", "adv"), ("PRON", "prn"), ("DET", "det"),
        ("ADP", "pr"), ("CCONJ", "cnjcoo"), ("SCONJ", "cnjsub"), ("NUM", "num"),
        ("INTJ", "ij")]


@needs_node
@pytest.mark.parametrize("lang", WORDS)
def test_every_tag_has_a_word_and_both_taggers_agree(tmp_path, lang):
    labels = _page(tmp_path, lang, (
        f"return Object.fromEntries({json.dumps(SPACY + APERTIUM + HIDDEN)}"
        ".map((p) => [p, posLabel(p)]));"))
    for tag in SPACY + APERTIUM:
        assert labels[tag] and labels[tag] != tag and "pos." not in labels[tag], tag
    assert all(labels[tag] == "" for tag in HIDDEN), labels
    for a, b in SAME:
        assert labels[a] == labels[b], (a, b)


# ---------- el panel de tarjeta ----------

def _card(tmp_path, lang: str, preview: dict):
    meta, senses = _page(tmp_path, lang, (
        'SEGS = [{}]; await mine(0, "cases");'
        ' return [$("c-meta").textContent, $("senses").innerHTML];'),
        responses={"POST /api/cards/preview": preview})
    return meta, SMALL.findall(senses)


@needs_node
@pytest.mark.parametrize("lang", WORDS)
def test_card_panel_says_category_and_frequency_in_words(tmp_path, lang):
    noun, verb, common, _ = WORDS[lang]
    meta, senses = _card(tmp_path, lang, PREVIEW)
    assert meta == f"casa · {noun} · {common} (zipf 5.2) · vídeo @ 0:01"
    assert senses == [noun, noun, verb]


@needs_node
def test_card_panel_keeps_a_frequency_it_does_not_know(tmp_path):
    """Desde asbplayer la frecuencia sale del campo Freq de la nota: puede ser
    cualquier cosa, y se enseña tal cual."""
    meta, _ = _card(tmp_path, "es", dict(PREVIEW, freq_rank="1520"))
    assert meta == "casa · sustantivo · 1520 (zipf 5.2) · vídeo @ 0:01"


# ---------- la pestaña «Palabras» ----------

@needs_node
@pytest.mark.parametrize("lang", WORDS)
def test_words_tab_names_its_bands_by_frequency(tmp_path, lang):
    ranks = server(tmp_path).get("/api/vocab/ranks").json()
    assert ranks["ranks"]["de"] <= 100                # «de»: de las 100 primeras
    seg = {"tokens": [{"t": "de", "is_word": True, "lemma": "de", "zipf": 7.0}]}
    html = _page(tmp_path, lang, (
        f"SEGS = [{json.dumps(seg)}]; await renderWords();"
        ' return $("words-list").innerHTML;'),
        responses={"/api/vocab/ranks": ranks})
    assert re.findall(r'<div class="wband-h">(.*?) · 1</div>', html) == [WORDS[lang][3]]


@needs_node
def test_a_book_shows_one_speaker(tmp_path):
    out = run_page(tmp_path, steps=[{"eval": (
        'setUILang("es"); const see = (view, r) => { VIEW = view; voiceButtons(r);'
        ' return [$("wp-replay").hidden, $("wp-say").hidden, $("wp-replay").title]; };'
        ' return [see("reader", { tts: true }), see("reader", { ipa: "x" }), see("reader", {}),'
        '         see("player", { tts: true }), see("player", {})];')}])
    assert out["errors"] == [], out["errors"]
    book, ipa, mute, video, video_mute = out["results"][0]
    assert book == [False, True, "Pronunciar palabra"]
    assert ipa[:2] == [False, False] and mute[:2] == [True, True]
    assert video[:2] == [False, False] and video[2].startswith("Escuchar la frase")
    assert video_mute[:2] == [False, True], "la frase del vídeo se oye aunque no haya voz"
