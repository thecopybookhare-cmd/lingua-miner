"""The verb table in the word window: its button, and the word that was clicked, marked."""
import json

import pytest

import app.main as main
from app import config, conjugation
from tests.fakebrowser import needs_node, run_page


@pytest.fixture(autouse=True)
def _as_it_was():
    before = config.read_settings()
    yield
    config.write_settings({k: before.get(k) for k in ("language", "base_language")})


def _html(tmp_path, code, verb, clicked, ui="es"):
    config.write_settings({"language": code, "base_language": "es"})
    table = conjugation.table(verb)
    out = run_page(tmp_path, steps=[{"eval": f'setUILang("{ui}"); return renderConjTable({json.dumps(table)}, {json.dumps(clicked)});'}])
    assert out["errors"] == [], out["errors"]
    return out["results"][0]


@needs_node
def test_the_word_that_was_clicked_is_marked(tmp_path):
    html = _html(tmp_path, "fr", "parler", "parlons")
    assert html.count("<mark>parlons</mark>") == 2 and html.count("<mark>") == 2       # nous parlons, and the order
    assert "Passé composé" in html and "como «hablé» o «he hablado»" in html and "como «hablé», solo en los libros" in html


@needs_node
@pytest.mark.parametrize("code, verb, clicked, marked", [
    ("fr", "aller", "allées", "allé"), ("es", "cansar", "cansada", "cansado"), ("fr", "se lever", "lève", "lève-toi"), ("es", "haber", "hay", "ha, hay"), ("es", "irse", "Vámonos", "vámonos")])
def test_marked_as_it_is_written_there(tmp_path, code, verb, clicked, marked):
    html = _html(tmp_path, code, verb, clicked)
    assert f"<mark>{marked}</mark>" in html


@needs_node
def test_nothing_to_explain_in_ones_own_language(tmp_path):
    assert "hablo»" not in _html(tmp_path, "es", "comer", "come") and "I spoke" in _html(tmp_path, "es", "comer", "come", ui="en")


@needs_node
def test_without_a_table_it_says_so(tmp_path):
    out = run_page(tmp_path, steps=[{"eval": 'setUILang("es"); return renderConjTable({}, "x");'}])
    assert "No tengo la tabla" in out["results"][0]


@pytest.mark.parametrize("code, info, sentence, selection, verb", [
    ("fr", {"lemma": "lever", "pos": "VERB"}, "Je me lève tôt.", "lève", "se lever"),
    ("fr", {"lemma": "lever", "pos": "VERB"}, "Il lève la main.", "lève", "lever"),
    ("fr", {"lemma": "être", "pos": "AUX"}, "Tu es là.", "es", "être"),
    ("fr", {"lemma": "porte", "pos": "VERB", "as_verb": True, "gloss_key": "porter"}, "Porte ça.", "Porte", "porter"),
    ("fr", {"lemma": "maison", "pos": "NOUN"}, "La maison.", "maison", ""),
    ("es", {"lemma": "levantar", "pos": "VERB", "headword": "levantarse"}, "Me levanto.", "levanto", "levantarse"),
    ("es", {"lemma": "llamar", "pos": "VERB"}, "Te llamo.", "llamo", "llamar"),
    ("de", {"lemma": "gehen", "pos": "VERB"}, "Ich gehe.", "gehe", "")])
def test_which_verb_the_button_opens(code, info, sentence, selection, verb):
    config.write_settings({"language": code, "base_language": "en" if code == "es" else "es"})
    assert main._verb_with_table(selection, sentence, {"gloss_key": info["lemma"]} | info) == verb
