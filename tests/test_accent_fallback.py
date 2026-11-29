"""Palabras escritas sin sus acentos: «Adeu» por «adéu».

Caso real (29-nov-2026, Netflix, «Génesis» T1E1, subtítulos en catalán): la
línea era «Escol… Sí, sí. D'acord. Adeu.». El diccionario solo conoce «adéu»,
así que la tarjeta salió sin definición y con ParaulaES «adeo»: el traductor,
con la palabra sin acento, se inventa una. Con «adéu» dice «adiós».
"""
import json
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, languages, wikdict

GLOSSES = [
    ("adéu", "intj", "Adiós"),
    ("camí", "noun", "Camino."),
    ("soc", "verb", "Soy."),             # sin acento desde la reforma de 2016
    ("te", "pron", "Te."),               # «te» y «té» existen las dos
    ("té", "verb", "Tiene."),
    ("cantar", "verb", "Cantar."),
    ("cantés", "verb", "Cantase."),
    ("italià", "adj", "Italiano."),
    ("itàlia", "name", "Italia."),
    ("sèpia", "noun", "Sepia."),
    ("sépia", "noun", "Sepia (variante)."),
    ("かき", "noun", "Caqui."),          # «かぎ» (llave) no está
    ("мои", "pron", "Míos."),            # «мой» (mío) no está
]

# El traductor de verdad (CT2) no está en CI: lo que dijo en el caso real.
MT = {"adeu": "adeo", "adéu": "adiós", "te": "te", "té": "tiene",
      "itàlia": "Italia", "italià": "italiano"}


def _mt(text: str) -> str:
    return MT.get(text.lower(), text)


@pytest.fixture
def glosses(tmp_path, monkeypatch):
    """Índice de glosas hecho con el constructor de verdad, para catalán → español."""
    config.SETTINGS_PATH.write_text(
        json.dumps({"language": "ca", "base_language": "es"}), encoding="utf-8")
    dbp = tmp_path / "wikdict-ca.sqlite"
    wikdict.build_from_lines(
        (json.dumps({"word": w, "pos": p, "senses": [{"glosses": [g]}]})
         for w, p, g in GLOSSES), dbp)
    key = (languages.active_code(), languages.base_code())
    assert key == ("ca", "es")
    monkeypatch.setattr(wikdict, "_CONS", {
        key: [sqlite3.connect(str(dbp), check_same_thread=False)]})
    # sin el bidix de Apertium: lo descargaría
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary({}))
    main.CON = main.db.connect(tmp_path / "t.db")


def _info(selection: str, pos: str = "", lemma: str = "") -> dict:
    si = {"lemma": lemma or selection.lower(), "pos": pos, "separable": ""}
    with patch("app.main.nlp.selection_info", return_value=si), \
            patch("app.main.translate.translate", side_effect=_mt):
        return main._word_info(selection, selection)


# ---------- wikdict: entradas que solo cambian en los acentos ----------

def test_respellings_find_the_entry_written_with_accents(glosses):
    assert wikdict.respellings("adeu") == ["adéu"]
    assert wikdict.respellings("Adeu") == ["adéu"]            # inicio de frase
    assert wikdict.respellings("adéu") == ["adéu"]      # acento como marca aparte (NFD)
    assert wikdict.respellings("cami") == ["camí"]
    assert wikdict.respellings("zzz") == []


def test_respellings_also_drop_an_accent_the_entry_does_not_have(glosses):
    # la reforma de 2016 quitó acentos diacríticos («sóc» → «soc»), y los
    # textos de antes aún los llevan
    assert wikdict.respellings("sóc") == ["soc"]


def test_respellings_list_every_candidate(glosses):
    assert sorted(wikdict.respellings("italia")) == ["italià", "itàlia"]


def test_marks_that_make_another_letter_are_not_accents(glosses):
    # el dakuten (ぎ = き + ゛) y la breve de la й también son marcas
    # combinables, pero sin ellas es otra palabra
    assert wikdict.respellings("かぎ") == []
    assert wikdict.respellings("мой") == []


# ---------- el popup y la tarjeta ----------

@patch("app.main.ipa.ipa", return_value="")
@patch("app.main.translate.sentence", return_value="Escol… Sí, sí. De acuerdo. Adeu.")
@patch("app.main.translate.translate", side_effect=_mt)
@patch("app.main.nlp.selection_info",
       return_value={"lemma": "adeu", "pos": "", "separable": ""})
def test_popup_for_adeu_uses_the_entry_of_adeu_with_accent(_si, _tr, _sen, _ipa, glosses):
    r = TestClient(main.app).post("/api/lookup", json={
        "selection": "Adeu", "sentence": "Escol… Sí, sí. D'acord. Adeu."}).json()
    assert r["glosses"] == [{"es": "Adiós", "pos": "intj"}]
    assert r["word_es"] == "adiós"
    assert r["lemma"] == "adeu", "la clave del estado de la palabra no cambia"


def test_card_for_adeu_gets_definition_and_translation(glosses):
    info = _info("Adeu", lemma="adeu")
    assert main._card_word(info) == "adiós"                         # ParaulaES: era «adeo»
    assert main._definition_text("Adeu", "adeu", "") == "Adiós"     # Definicio: vacía
    assert info["lemma"] == "adeu"


def test_an_exact_entry_is_never_respelled(glosses):
    # «te» tiene entrada: no se cambia por «té» (tiene)
    info = _info("te", pos="PRON")
    assert (info["gloss_key"], info["word_es"]) == ("te", "te")
    assert main._definition_text("te", "te", "PRON") == "Te."
    # «cantes» no tiene entrada, pero su lema sí: gana «cantar», no «cantés»
    assert _info("cantes", pos="VERB", lemma="cantar")["gloss_key"] == "cantar"
    assert main._definition_text("cantes", "cantar", "VERB") == "Cantar."


def test_a_failing_dictionary_leaves_the_card_as_before(glosses, monkeypatch):
    # dos lecturas a la vez en la misma conexión (PR #24): sin glosas, pero
    # la tarjeta se hace igual
    def broken(term):
        raise sqlite3.InterfaceError("bad parameter or other API misuse")
    monkeypatch.setattr(wikdict, "respellings", broken)
    info = _info("Adeu", lemma="adeu")
    assert (info["gloss_key"], info["word_es"]) == ("adeu", "adeo")
    assert main._definition_text("Adeu", "adeu", "") == ""


def test_the_word_category_picks_between_candidates(glosses):
    assert _info("Italia", pos="PROPN")["gloss_key"] == "itàlia"
    assert _info("italia", pos="ADJ")["gloss_key"] == "italià"


def test_without_a_category_the_most_frequent_spelling_wins(glosses, monkeypatch):
    zipf = {"sèpia": 3.0, "sépia": 1.0}
    monkeypatch.setattr(main.nlp, "zipf", lambda w: zipf.get(w, 0.0))
    assert _info("sepia")["gloss_key"] == "sèpia"
    zipf.update({"sèpia": 1.0, "sépia": 3.0})
    assert _info("sepia")["gloss_key"] == "sépia"
