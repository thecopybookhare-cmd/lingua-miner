"""El argot, cambiado por la palabra corriente solo para el traductor."""
import pytest

import app.main as main
from app import colloquial, config, slang


@pytest.fixture(autouse=True)
def french():
    config.write_settings({"language": "fr", "base_language": "es"})


@pytest.mark.parametrize("line, plain", [
    ("Mon reuf habite chez moi.", "Mon frère habite chez moi."),
    ("Les keufs arrivent !", "Les policiers arrivent !"),
    ("Zarbi, ce type.", "Bizarre, ce type."),
    ("J'ai plus de batterie.", "Je n'ai plus de batterie."),
    ("T'as plus d'argent ?", "Tu n'as plus d'argent ?"),
    ("Chuis pas d'humeur.", "Je ne suis pas d'humeur."),
    ("Chais pas.", "Je ne sais pas."),
    ("T'es ouf, toi !", "T'es fou, toi !"),
])
def test_slang_becomes_everyday_french(line, plain):
    assert colloquial.plain(line) == plain


@pytest.mark.parametrize("line", [
    "Ouf ! On est arrivés.", "Je vais au travail.", "Il a plus de 30 ans.", "J'ai plus faim que toi.", "Elle a plus de 100 livres.",
])
def test_everything_else_is_left_alone(line):
    assert colloquial.plain(line) == line


def test_other_languages_are_left_alone():
    config.write_settings({"language": "de", "base_language": "es"})
    assert colloquial.plain("Der Beur und die Tune.") == "Der Beur und die Tune."


def test_only_the_translator_gets_it(monkeypatch):
    seen = []
    monkeypatch.setattr(main.translate, "sentence", lambda t: seen.append(t) or "Mi hermano vive conmigo.")
    monkeypatch.setattr(main, "_respell_text", lambda t: t)
    assert main._sentence_es("Mon reuf habite chez moi.") == "Mi hermano vive conmigo."
    assert seen == ["Mon frère habite chez moi."]


@pytest.mark.parametrize("gloss, pos, es", [
    ("to get rid of, fire, shitcan", "verb", "despedir, echar"),
    ("ride; whip; wheels (an automobile)", "noun", "coche"),
    ("synonym of beur", "noun", "árabe, magrebí"),
    ("piece of clothing", "noun", "ropa"),
])
def test_glosses_the_translator_gets_wrong(gloss, pos, es, monkeypatch):
    monkeypatch.setattr(slang.translate, "from_english", lambda t: "deshacerse de, fuego")
    slang._ES.pop((gloss, pos), None)
    assert slang._spanish(gloss, pos) == es
