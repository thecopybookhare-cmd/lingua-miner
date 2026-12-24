"""Texts that came out in Spanish with the interface in English or Catalan."""
import json
import re
from pathlib import Path

import pytest

from tests.fakebrowser import needs_node, run_page

STATIC = Path(__file__).resolve().parent.parent / "static"


@needs_node
@pytest.mark.parametrize("lang, none, count, remove", [
    ("en", "None imported yet", "1,200 entries", "Remove"),
    ("ca", "Encara no n'hi ha cap", "1.200 entrades", "Treu"),
    ("es", "Aún no hay ninguno", "1.200 entradas", "Quitar"),
])
def test_the_list_of_your_dictionaries_speaks_the_language(tmp_path, lang, none, count, remove):
    out = run_page(tmp_path, steps=[{"eval": (
        f'setUILang("{lang}"); renderUserdicts([]); const a = $("set-userdict-list").innerHTML;'
        'renderUserdicts([{name: "Duden", slug: "duden", entries: 1200}]);'
        'return [a, $("set-userdict-list").innerHTML];')}])
    assert out["errors"] == [], out["errors"]
    empty, one = out["results"][0]
    assert none.replace("'", "&#39;") in empty.replace("'", "&#39;")
    assert count in one and f">{remove}</button>" in one


def test_progress_labels_come_from_the_translations():
    """pollJob(id, "Descargando…") looked the same in all three languages."""
    for f in ("app.js", "pages.js", "guide.js"):
        js = (STATIC / f).read_text(encoding="utf-8")
        assert not re.search(r'pollJob\([^,()]+, *["\'`]', js), f


@needs_node
def test_the_list_changes_with_the_language(tmp_path):
    """It was painted before the language was known and stayed in Spanish."""
    out = run_page(tmp_path, steps=[{"eval": (
        'setUILang("es"); renderUserdicts([]); SETTINGS.ui_lang = "en"; applySettings();'
        'return $("set-userdict-list").innerHTML;')}])
    assert out["errors"] == [], out["errors"]
    assert "None imported yet" in out["results"][0]


@needs_node
@pytest.mark.parametrize("selection, headword, plural, said", [
    ("Kugel", "die Kugel (pl. Kugeln)", False, "die Kugel (pl. Kugeln), "),
    ("Kugeln", "die Kugel (pl. Kugeln)", True, "plural of die Kugel (pl. Kugeln), "),
    ("ging", "gehen", False, "form of gehen, "),
    ("gehen", "gehen", False, "noun, "),
])
def test_a_word_is_not_a_form_of_itself(tmp_path, selection, headword, plural, said):
    r = {"selection": selection, "headword": headword, "lemma": headword, "pos": "NOUN",
         "grammar": {"plural": plural, "gender": ""}, "zipf": 4.0}
    out = run_page(tmp_path, steps=[{"eval": (
        f'setUILang("en"); return whatIsIt({json.dumps(r)}, "noun");')}])
    assert out["errors"] == [], out["errors"]
    assert out["results"][0].startswith(said)


def test_the_spanish_texts_are_not_in_catalan():
    js = (STATIC / "i18n.js").read_text(encoding="utf-8")
    es = js[js.index("es: {"):js.index("ca: {")]
    assert '"conj.btn": "Conjugación"' in es and "ció\"" not in es
