"""Palabras escritas sin sus acentos: «Adeu» por «adéu».

Caso real (29-nov-2026, Netflix, «Génesis» T1E1, subtítulos en catalán): la
línea era «Escol… Sí, sí. D'acord. Adeu.». El diccionario solo conoce «adéu»,
así que la tarjeta salió sin definición y con ParaulaES «adeo»: el traductor,
con la palabra sin acento, se inventa una. Con «adéu» dice «adiós». La frase
salía «Escol… Sí, sí. De acuerdo. Adeu.»: «Adeu» se quedaba sin traducir.
"""
import json
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app import config, forms, languages, wikdict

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
    ("mes", "noun", "Mes."),             # «més» (más) no tiene glosas, pero existe
    ("salvà", "name", "Salvà."),
    ("anglès", "adj", "Inglés."),
    ("かき", "noun", "Caqui."),          # «かぎ» (llave) no está
    ("мои", "pron", "Míos."),            # «мой» (mío) no está
]

# El bidix de Apertium: lemas que existen, tengan glosas o no.
BIDIX = {"adéu": [("adiós", "ij")], "més": [("más", "adv")],
         "salvar": [("salvar", "vblex")], "angle": [("ángulo", "n")]}

# El diccionario de formas de Softcatalà, en pequeño: forma, lema, etiqueta.
FORMS = """adeu adeu I
adéu adéu I
salva salva NCFS000
salva salvar VMIP3S00
angles angle1 NCMP000
"""

# El traductor de verdad (CT2) no está en CI: lo que dijo en el caso real.
MT = {"adeu": "adeo", "adéu": "adiós", "te": "te", "té": "tiene",
      "itàlia": "Italia", "italià": "italiano"}

LINE = "Escol… Sí, sí. D'acord. Adeu."
LINE_ES = "Escol… Sí, sí. De acuerdo. Adiós."


def _mt(text: str) -> str:
    return MT.get(text.lower(), text)


def _mt_sentence(text: str) -> str:
    """Como el traductor de verdad con esta línea: lo que no conoce, tal cual."""
    for ca, es in (("D'acord", "De acuerdo"), ("Adéu", "Adiós")):
        text = text.replace(ca, es)
    return text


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
    monkeypatch.setattr(main, "_dict", lambda: main.dictionary.Dictionary(BIDIX))
    main.CON = main.db.connect(tmp_path / "t.db")


@pytest.fixture
def forms_dict(tmp_path, monkeypatch):
    """El diccionario de formas, construido como el de verdad."""
    dbp = tmp_path / "forms.sqlite"
    forms.build(FORMS, dbp)
    monkeypatch.setattr(forms, "_CON", sqlite3.connect(str(dbp), check_same_thread=False))


def _info(selection: str, pos: str = "", lemma: str = "") -> dict:
    si = {"lemma": lemma or selection.lower(), "pos": pos, "separable": ""}
    with patch("app.main.nlp.selection_info", return_value=si), \
            patch("app.main.translate.translate", side_effect=_mt):
        return main._word_info(selection, selection)


def _session(tmp_path, source_type: str = "file", lines=(LINE,)) -> str:
    segs = [{"start": 2.0 * i, "end": 2.0 * i + 1.5, "text": t}
            for i, t in enumerate(lines)]
    return main.db.create_session(
        main.CON, language="ca", title="Gènesi", source_type=source_type,
        media_path=str(tmp_path / "v.mp4"), srt_source="srt", model_size="-",
        duration_secs=10, transcript_json=json.dumps(segs))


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
        "selection": "Adeu", "sentence": LINE}).json()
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


def test_a_word_the_bidix_knows_is_not_respelled(glosses):
    # el diccionario de glosas del catalán tiene unas 3.200 palabras: le falta
    # «més» y tiene «mes» (el mes del año). El bidix sí conoce «més».
    assert _info("més", pos="ADV")["gloss_key"] == "més"
    assert main._definition_text("més", "més", "ADV") == ""


def test_every_lemma_of_the_form_counts(glosses, forms_dict):
    # «salva» es también una forma de «salvar», y Softcatalà numera los
    # homógrafos: «angles» → «angle1» («angle» en el bidix)
    assert _info("salva")["gloss_key"] == "salva"
    assert _info("angles", lemma="angle1")["gloss_key"] == "angle1"
    assert _info("Adeu", lemma="adeu")["gloss_key"] == "adéu"       # «adeu» no existe


def test_a_failing_dictionary_leaves_the_card_as_before(glosses, monkeypatch):
    # dos lecturas a la vez en la misma conexión (PR #24): sin glosas, pero
    # la tarjeta se hace igual
    def broken(term):
        raise sqlite3.InterfaceError("bad parameter or other API misuse")
    monkeypatch.setattr(wikdict, "respellings", broken)
    info = _info("Adeu", lemma="adeu")
    assert (info["gloss_key"], info["word_es"]) == ("adeu", "adeo")
    assert main._definition_text("Adeu", "adeu", "") == ""
    with patch("app.main.translate.sentence", side_effect=lambda t: t):
        assert main._sentence_es(LINE) == LINE


def test_the_word_category_picks_between_candidates(glosses):
    assert _info("Italia", pos="PROPN")["gloss_key"] == "itàlia"
    assert _info("italia", pos="ADJ")["gloss_key"] == "italià"


def test_without_a_category_the_most_frequent_spelling_wins(glosses, monkeypatch):
    zipf = {"sèpia": 3.0, "sépia": 1.0}
    monkeypatch.setattr(main.nlp, "zipf", lambda w: zipf.get(w, 0.0))
    assert _info("sepia")["gloss_key"] == "sèpia"
    zipf.update({"sèpia": 1.0, "sépia": 3.0})
    assert _info("sepia")["gloss_key"] == "sépia"


# ---------- la traducción de la frase ----------

@patch("app.main.ipa.ipa", return_value="")
@patch("app.main.translate.sentence", side_effect=_mt_sentence)
@patch("app.main.translate.translate", side_effect=_mt)
@patch("app.main.nlp.selection_info",
       return_value={"lemma": "adeu", "pos": "", "separable": ""})
def test_popup_sentence_gets_the_accent_back(_si, _tr, _sen, _ipa, glosses):
    r = TestClient(main.app).post(
        "/api/lookup", json={"selection": "Adeu", "sentence": LINE}).json()
    assert r["sentence_es"] == LINE_ES                    # era «… De acuerdo. Adeu.»


def test_cards_and_dual_subtitles_translate_the_line_with_its_accent(glosses, tmp_path,
                                                                     monkeypatch):
    monkeypatch.setattr(main.translate, "sentence", _mt_sentence)
    monkeypatch.setattr(main.translate, "translate", _mt)
    monkeypatch.setattr(main.nlp, "selection_info",
                        lambda sel, ctx="": {"lemma": "adeu", "pos": "", "separable": ""})
    for f in ("cut_audio", "snapshot", "animated_clip"):
        monkeypatch.setattr(main.media, f, lambda *a, **k: None)
    monkeypatch.setattr(main.piper_tts, "speak", lambda t: "")
    c = TestClient(main.app)
    video, book = _session(tmp_path), _session(tmp_path, source_type="text")
    assert c.post(f"/api/sessions/{video}/segments/0/translate").json()["text_es"] == LINE_ES
    for sid in (video, book):
        p = c.post("/api/cards/preview", json={
            "session_id": sid, "segment_index": 0, "selection": "Adeu"}).json()
        assert p["frase_es"] == LINE_ES


def test_a_netflix_card_from_asbplayer_translates_the_line_with_its_accent(glosses,
                                                                          monkeypatch):
    # el caso real llegó por asbplayer: la nota trae la frase y no su traducción
    monkeypatch.setattr(main.translate, "sentence", _mt_sentence)
    note = {"modelName": config.NOTE_TYPE,
            "fields": {"Paraula": "", "Frase": LINE, "FraseES": ""}}
    card = main._enrich_note(note)
    assert note["fields"]["FraseES"] == LINE_ES          # era «… De acuerdo. Adeu.»
    assert card["frase_es"] == LINE_ES


def test_a_line_translated_before_the_fix_is_translated_again(glosses, tmp_path,
                                                             monkeypatch):
    # la traducción de cada línea se guarda en la sesión (subtítulos dobles):
    # la de «Adeu» se vuelve a pedir al abrirla; las demás se quedan
    monkeypatch.setattr(main.translate, "sentence", _mt_sentence)
    sid = _session(tmp_path, lines=(LINE, "D'acord."))
    segs = json.loads(main.db.get_session(main.CON, sid)["transcript_json"])
    segs[0].update(text_es="Escol… Sí, sí. De acuerdo. Adeu.", es_b="es")
    segs[1].update(text_es="De acuerdo.", es_b="es", es_v=main._ES_V)
    main.db.update_transcript(main.CON, sid, json.dumps(segs), "-", "srt",
                              tok_version=4)          # la versión de antes del arreglo
    c = TestClient(main.app)
    got = c.get(f"/api/sessions/{sid}").json()["transcript"]
    assert "text_es" not in got[0]
    assert got[1]["text_es"] == "De acuerdo."
    assert c.post(f"/api/sessions/{sid}/segments/0/translate").json()["text_es"] == LINE_ES


def test_respelling_keeps_the_case_and_leaves_real_or_ambiguous_words(glosses):
    with patch("app.main.translate.sentence", side_effect=lambda t: t):   # lo que se traduce
        assert main._sentence_es("Adeu, adeu! ADEU!") == "Adéu, adéu! ADÉU!"
        # «més» existe; «Italia» podría ser «italià» o «itàlia»
        assert main._sentence_es("N'hi ha més a Italia.") == "N'hi ha més a Italia."
