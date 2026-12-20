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

# idioma: (sustantivo, verbo, nivel de zipf 5,2, «common», franja 1–100)
WORDS = {
    "es": ("sustantivo", "verbo", "frecuente 4", "frecuente", "Frecuencia 1 – 100"),
    "ca": ("substantiu", "verb", "freqüent 4", "freqüent", "Freqüència 1 – 100"),
    "en": ("noun", "verb", "common 4", "common", "Frequency 1 – 100"),
}

SMALL = re.compile(r"<small>(.*?)</small>")


def _page(tmp_path, lang: str, code: str, responses=None):
    out = run_page(tmp_path, responses=responses, steps=[{"eval": (
        f'setUILang("{lang}"); SESSION = {{id: "s1"}}; {code}')}])
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


def _popup(tmp_path, lang: str, lookup: dict):
    meta, level, senses = _page(tmp_path, lang, (
        f"POP = {{segIndex: 0}}; renderPopupLookup({json.dumps(lookup)});"
        ' return [$("wp-meta").textContent, $("wp-level").innerHTML,'
        ' $("wp-senses").innerHTML];'))
    # la estrella es un icono: entre la palabra y el número no hay texto
    return meta, re.sub(r"<svg.*?</svg>", "", level), SMALL.findall(senses)


# ---------- la ventana de palabra ----------

@needs_node
@pytest.mark.parametrize("lang", WORDS)
def test_word_popup_says_category_and_frequency_in_words(tmp_path, lang):
    noun, verb, level, _, _ = WORDS[lang]
    meta, lvl, senses = _popup(tmp_path, lang, LOOKUP)
    assert meta == f"casa · {noun}"
    assert lvl == level
    assert senses == [noun, noun, verb]


@needs_node
def test_punctuation_and_unknown_tags_are_not_shown(tmp_path):
    lookup = dict(LOOKUP, pos="PUNCT",
                  senses=[{"es": "casa", "pos": ""}, {"es": "hogar", "pos": "zzz"}])
    meta, _, senses = _popup(tmp_path, "es", lookup)
    assert meta == "casa"
    assert senses == ["", ""]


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
    noun, verb, _, common, _ = WORDS[lang]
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
    assert re.findall(r'<div class="wband-h">(.*?) · 1</div>', html) == [WORDS[lang][4]]
